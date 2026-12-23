"""Independent check: value of the positions found in Avant's published strategy wallets.

Only positions with a reliable price are counted: Aave V3, Spark and Aave V4 (valued by the market's own oracle), Morpho Blue
(collateral valued by the market's oracle, loan token at its market price), stablecoins held in the wallet, and savUSD held on
Avalanche (valued at its onchain rate). Everything else stays in the unverified part. A gap is not proof of a shortfall.
"""
from concurrent.futures import ThreadPoolExecutor

from . import config as K
from .evm import addr, enc, last_block_before, multicall, u
from .net import FetchError, gql, http_json

STABLES = {                                                   # plain wallet balances that are counted, with decimals
    "eth": [["USDC", "0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48", 6], ["USDT", "0xdac17f958d2ee523a2206206994597c13d831ec7", 6],
            ["USDe", "0x4c9edd5852cd905f086c759e8383e09bff1e68b3", 18], ["RLUSD", "0x8292bb45bf1ee4d140127049757c2e0ff06317ed", 18],
            ["PYUSD", "0x6c3ea9036406852006290770bedfcaba0e23a0e8", 6]],
    "avax": [["USDC", "0xb97ef9ef8734c71904d8002f8b6bc66dd9c48a6e", 6], ["USDT", "0x9702230a8ea53601f5cd2dc00fdbc13d4df4a8c7", 6]],
    "base": [["USDC", "0x833589fcd6edb6e08f4c7c32d4f71b54bda02913", 6]],
}
MORPHO_CHAINS = ("eth", "base", "robinhood", "monad")          # chains where a position above $100 has been seen
SLUG = {"eth": "ethereum", "base": "base", "robinhood": "robinhood", "monad": "monad", "avax": "avax"}
Q = ("query($u:[String!],$s:Int){marketPositions(first:200,skip:$s,where:{userAddress_in:$u}){pageInfo{countTotal} "
     "items{user{address} market{marketId morphoBlue{address} chain{id}}}}}")
OWNER = {w: f for f, c in K.FAMS.items() for w in c["wallets"]}


def discover_positions(old):
    """[chain, Morpho contract, market id, wallet] ever used by a published wallet. New pairs come from Morpho's API while it exists;
    known pairs are kept for good and always read from the contract. Returns (pairs, True when the API answered)."""
    ids = {c["id"]: k for k, c in K.CHAINS.items()}
    out = {tuple(x) for x in old}
    try:
        skip = 0
        while True:
            j = gql(K.MORPHO_API, Q, {"u": sorted(OWNER), "s": skip}, tries=3)["marketPositions"]
            for x in j["items"]:
                m = x["market"]
                if m["chain"]["id"] in ids:
                    out.add((ids[m["chain"]["id"]], m["morphoBlue"]["address"].lower(), m["marketId"], x["user"]["address"].lower()))
            skip += 200
            if skip >= j["pageInfo"]["countTotal"]:
                return sorted(out), True
    except (FetchError, KeyError, TypeError):
        return sorted(out), False

def llama_prices(tokens, ts):
    """{(chain, address): usd} at a timestamp."""
    keys = {f"{SLUG[c]}:{a}": (c, a) for c, a in tokens if c in SLUG}
    if not keys:
        return {}
    j = http_json(f"{K.LLAMA_PRICE}{ts}/{','.join(keys)}?searchWidth=6h")
    got = {k.lower(): v for k, v in j.get("coins", {}).items()}
    return {t: got[k.lower()]["price"] for k, t in keys.items() if k.lower() in got}


def read_day(ts, pairs, savusd_rate):
    """Positions of every published wallet, all families, at the last block at or before ts."""
    ws, rows, loans, blocks, skipped = sorted(OWNER), [], [], {}, []

    def one(chain):
        b = blocks[chain] = last_block_before(chain, ts + 1)
        q = [(("v3", name), p, w) for name, p in K.AAVE_POOLS.get(chain, []) for w in ws]
        q += [(("v4", "Aave"), p, w) for p in K.AAVE_V4.get(chain, []) for w in ws]
        calls = [(p, enc("getUserAccountData(address)", w)) for _, p, w in q]
        tok = [(sym, a, dec, w) for sym, a, dec in STABLES.get(chain, []) for w in ws]
        if chain == "avax":
            tok += [("savUSD", K.FAMS["avUSD"]["senior"], 18, w) for w in ws if OWNER[w] != "avUSD"]
        calls += [(a, enc("balanceOf(address)", w)) for _, a, _, w in tok]
        ms = [x for x in pairs if x[0] == chain]
        calls += [(x[1], enc("position(bytes32,address)", x[2], x[3])) for x in ms]
        r, out, ln = multicall(chain, calls, b), [], []
        for ((kind, name), _, w), h in zip(q, r):
            c, d = ((u(h) or 0) / 1e8, (u(h, 1) or 0) / 1e8) if kind == "v3" else ((u(h, 3) or 0) / 1e26, (u(h, 4) or 0) / 1e53)
            out.append([name, chain, w, "Aave V4 account" if kind == "v4" else "Lending account", c, d])
        for (sym, _, dec, w), h in zip(tok, r[len(q):]):
            v = (u(h) or 0) / 10 ** dec * (savusd_rate if sym == "savUSD" else 1)
            out.append(["Avant" if sym == "savUSD" else "Wallet balance", chain, w, sym, v, 0.0])
        for x, h in zip(ms, r[len(q) + len(tok):]):
            if h and any(u(h, i) for i in range(3)):
                ln.append(((x[0], x[2], x[1]), x[3], u(h) or 0, u(h, 1) or 0, u(h, 2) or 0))
        return out, ln
    chains = sorted(set(K.AAVE_POOLS) | {x[0] for x in pairs if x[0] in MORPHO_CHAINS} | set(STABLES))
    with ThreadPoolExecutor(len(chains)) as ex:
        for chain, f in [(c, ex.submit(one, c)) for c in chains]:
            try:
                a, b = f.result()
                rows += a
                loans += b
            except FetchError as e:
                skipped.append([chain, str(e)[:160]])
    rows += [[x["protocol"], x["chain"], x["wallet"], x["what"], x["assets"], x["debt"]] for x in morpho_rows(loans, blocks, ts, skipped)]
    rows = [[OWNER[x[2]], *x[:4], round(x[4], 2), round(x[5], 2)] for x in rows if max(x[4], x[5]) >= 100]
    return {"rows": sorted(rows, key=lambda x: (x[0], -x[5])), "blocks": blocks, "skipped": skipped}

def morpho_rows(loans, blocks, ts, skipped):
    out, info = [], {}
    for chain in sorted({x[0][0] for x in loans}):
        try:
            ms, b = sorted({x[0] for x in loans if x[0][0] == chain}), blocks[chain]
            p = multicall(chain, [(m[2], enc("idToMarketParams(bytes32)", m[1])) for m in ms], b)
            mk = multicall(chain, [(m[2], enc("market(bytes32)", m[1])) for m in ms], b)
            tok = [(addr(h, 0), addr(h, 1), addr(h, 2)) for h in p]
            d = multicall(chain, [c for a, col, o in tok for c in ((a, enc("decimals()")), (o, enc("price()")), (a, enc("symbol()")), (col, enc("symbol()")))], b)
            px = llama_prices({(chain, a) for a, _, _ in tok}, ts)
            for i, m in enumerate(ms):
                info[m] = (tok[i][0], u(d[4 * i]), u(d[4 * i + 1]), [u(mk[i], k) or 0 for k in range(4)], px.get((chain, tok[i][0])), _sym(d[4 * i + 3]), _sym(d[4 * i + 2]))
        except FetchError as e:
            skipped.append([chain, "Morpho: " + str(e)[:150]])
    for m, w, sh, bs, col in loans:
        if m not in info:
            continue
        _, dec, oracle, (tsa, tss, tba, tbs), price, csym, lsym = info[m]
        if price is None:
            skipped.append([m[0], f"Morpho {csym}/{lsym}: no market price for {lsym}"])
            continue
        unit = price / 10 ** dec
        sup = sh * tsa / tss * unit if tss else 0.0
        debt = bs * tba / tbs * unit if tbs else 0.0
        coll = col * (oracle or 0) / 1e36 * unit
        if col and not oracle:
            skipped.append([m[0], f"Morpho {csym}/{lsym}: market oracle returned nothing"])
            continue
        if sup + coll + debt > 1:
            out.append({"protocol": "Morpho", "chain": m[0], "wallet": w, "what": f"{csym}/{lsym}", "assets": coll + sup, "debt": debt})
    return out


def _sym(h):
    from .evm import text
    return "".join(c for c in (text(h) or "?") if 31 < ord(c) < 127)[:24]
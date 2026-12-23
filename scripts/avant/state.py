"""Contract state at the end of each UTC day, read at one block per chain and day.

The end of day D is the last block with a timestamp before D+1 00:00 UTC. Values are raw integers in token units.
Short keys (per family): bs/ss/js supplies of base, senior, junior; sa senior totalAssets; un unvested rewards; sb base held by the
senior vault; si base in the cooldown silo; cd cooldown seconds; jp junior price; jt its timestamp; jq junior held by request managers;
lb/ls/lj balances of the bridge lock contracts; jw base held by each published junior wallet; rb/rs reserve fund base and senior tokens.
"""
from . import config as K, series as S
from .evm import enc, last_block_before, block_ts, multicall, u


def _bal(token, who):
    return (token, enc("balanceOf(address)", who))


def family_calls(c):
    q = [("bs", c["base"], "totalSupply()"), ("ss", c["senior"], "totalSupply()"), ("sa", c["senior"], "totalAssets()"),
         ("un", c["senior"], "getUnvestedAmount()"), ("cd", c["senior"], "cooldownDuration()"), ("js", c["junior"], "totalSupply()")]
    out = [(k, (a, enc(s)), 0) for k, a, s in q]
    out += [("sb", _bal(c["base"], c["senior"]), 0), ("si", _bal(c["base"], c["silo"]), 0)]
    out += [("jp", (c["price"], enc("lastPrice()")), 0), ("jt", (c["price"], enc("lastPrice()")), 1)]
    out += [("jq", _bal(c["junior"], a), None) for a in c["req"]]
    for k, role in (("lb", "base"), ("ls", "senior"), ("lj", "junior")):
        out += [(k, _bal(c[role], a), None) for a in c["locks"][role]]
    out += [("jw", _bal(c["base"], a), None) for a in c["junior_wallets"]]
    if c["reserve"]:
        out += [("rb", _bal(c["base"], c["reserve"]), 0), ("rs", _bal(c["senior"], c["reserve"]), 0)]
    return out


def extra_calls(chain):
    """Prices, and savUSD held on Avalanche by strategy wallets of the other product families."""
    if chain != "avax":
        return []
    out = [("btc", (K.FEED_BTC, enc("latestRoundData()")), 1), ("btct", (K.FEED_BTC, enc("latestRoundData()")), 3),
           ("eth", (K.FEED_ETH, enc("latestRoundData()")), 1), ("etht", (K.FEED_ETH, enc("latestRoundData()")), 3)]
    sav = K.FAMS["avUSD"]["senior"]
    out += [("x:" + f, _bal(sav, w), None) for f in ("avBTC", "avETH", "avkBTC") for w in K.FAMS[f]["wallets"]]
    return out


def read(chain, items, block):
    """items: [(key, call, word index or None to collect a list)] -> {key: int or [int]}. A reverted call (contract not deployed) is 0."""
    res, out = multicall(chain, [c for _, c, _ in items], block), {}
    for (k, _, i), h in zip(items, res):
        if i is None:
            out.setdefault(k, []).append(u(h) or 0)
        else:
            out[k] = u(h, i) or 0
    return out


def day_state(chain, d):
    b = last_block_before(chain, S.day_start_ts(S.add_days(d, 1)))
    fams = [f for f, c in K.FAMS.items() if c["chain"] == chain]
    items = [(f + "." + k, c, i) for f in fams for k, c, i in family_calls(K.FAMS[f])] + extra_calls(chain)
    r = read(chain, items, b)
    if chain == "avax" and not r["avUSD.bs"]:
        raise RuntimeError(f"{d}: avUSD supply read as zero at block {b}")
    # wallet lists compress to totals plus the non-zero entries
    return {"d": d, "block": b, "ts": block_ts(chain, b), "v": {k: v for k, v in r.items() if any(v if isinstance(v, list) else [v])}}


def bridge_items(chain):
    """Supplies of bridged copies on one chain, plus the share of savUSD and savETH held by Morpho there."""
    out = [(t, (a[chain], enc("totalSupply()")), 0) for t, a in K.BRIDGED.items() if chain in a]
    if chain in ("eth", "base"):
        out.append(("morpho:savUSD", _bal(K.BRIDGED["savUSD"][chain], K.MORPHO), 0))
    if chain == "eth":
        out.append(("morpho:savETH", _bal(K.FAMS["avETH"]["senior"], K.MORPHO), 0))
    return out


BRIDGE_CHAINS = sorted({c for a in K.BRIDGED.values() for c in a})


def bridge_day(chain, d):
    b = last_block_before(chain, S.day_start_ts(S.add_days(d, 1)))
    r = read(chain, bridge_items(chain), b)
    return {"d": d, "block": b, "v": {k: v for k, v in r.items() if v}}

# ---------------------------------------------------------------- the one avUSD pool with a usable price (Curve, Ethereum)
def pool_day(d):
    """Curve frxUSD/avUSD: balances, the pool's own moving-average price and what a sale of avUSD would really return."""
    b, p = last_block_before("eth", S.day_start_ts(S.add_days(d, 1))), K.CURVE_POOL
    items = [("bal0", (p, enc("balances(uint256)", 0)), 0), ("bal1", (p, enc("balances(uint256)", 1)), 0), ("px", (p, enc("price_oracle(uint256)", 0)), 0)]
    items += [(f"dy{n}", (p, enc("get_dy(int128,int128,uint256)", 1, 0, n * 1000 * 10 ** 18)), 0) for n in K.SELL_SIZES]
    return {"d": d, "block": b, "v": {k: v for k, v in read("eth", items, b).items() if v}}
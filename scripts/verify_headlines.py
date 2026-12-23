"""Recompute the headline figures from raw sources with separate code, and compare them with the published files.

Nothing from scripts/avant is imported. It finds the day's last block by its own binary search, sends single eth_call requests
to a different node than the pipeline prefers, and reads explorers and APIs directly.

Usage: python scripts/verify_headlines.py [live URL]     (default: the local data folder)
"""
import datetime
import json
import os
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASE = next((a.rstrip("/") for a in sys.argv[1:] if a.startswith("http")), None)
NODE = {"Avalanche": ["https://avalanche.gateway.tenderly.co", "https://api.avax.network/ext/bc/C/rpc"], "Ethereum": ["https://ethereum-public.nodies.app", "https://mainnet.gateway.tenderly.co"], "Ink": ["https://rpc-qnd.inkonchain.com", "https://ink.gateway.tenderly.co"]}
T = {"avUSD": ("Avalanche", "24de8771bc5ddb3362db529fc3358f2df3a0e346", "06d47f3fb376649c3a9dafe069b3d6e35572219e", "dd1cdfa52e7d8474d434cd016fd346701db6b3b9", "7b4e8103bddd5bca79513fda22892bee53ba9777", "d98e1faf532b9c481c56741ab3ac47ec18d8f43a"),
     "avBTC": ("Avalanche", "fd2c2a98009d0cbed715882036e43d26c4289053", "649342c6bff544d82df1b2ba3c93e0c22cdeba84", "a7c10c510df4b1702e1f36451dd29d7c3edc760c", "40b418cf176731089b2537d027a14c78a86f2166", "94963a9497eaa4172889d244c62f20dedeeea2a1"),
     "avETH": ("Ethereum", "9469470c9878bf3d6d0604831d9a3a366156f7ee", "da06ee2dacf9245aa80072a4407debdea0d7e341", "2e8b7190ee84e7ac757ddff42ba14d4eae24b865", "985b5ef57dbe19b4ee1ed43b9adeb1a61f2f6f23", "4a6f696a6f921921dc959d19e911a2034063cfda"),
     "avkBTC": ("Ink", "8c4774fc52477fe4bdb46a5189bfecca64bad5f2", "4cb97da6f8a9f9371a33a78df9b1968c61f141cf", "41b44772b8835b46dcd16242d60993922b23f118", "5a033e09f82f0301110f6b33254c2e85d5cbc2ca", None)}
FEEDS = {"avBTC": ("Avalanche", "2779d32d5166baaa2b2b658333ba7e6ec0c65743"), "avkBTC": ("Avalanche", "2779d32d5166baaa2b2b658333ba7e6ec0c65743"), "avETH": ("Avalanche", "976b3d034e162d8bd72d6b9c989d545b839003b0")}
SUPPLY, ASSETS, PRICE, ROUND, BAL = "0x18160ddd", "0x01e1d114", "0x053f14da", "0xfeaf968c", "0x70a08231" + "0" * 24


def get(url, body=None, tries=6, timeout=40):
    for i in range(tries):
        try:
            q = urllib.request.Request(url, data=json.dumps(body).encode() if body else None, headers={"User-Agent": "Mozilla/5.0 (compatible; check/1.0)", "Content-Type": "application/json"})
            with urllib.request.urlopen(q, timeout=timeout) as r:
                return json.load(r)
        except Exception:  # noqa: BLE001
            if i == tries - 1:
                raise
            time.sleep(2 + 3 * i)


def rpc(chain, method, params):
    for i in range(24):                                       # one try per node, then the other node
        j = {}
        try:
            j = get(NODE[chain][i % 2], {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}, 1, 12)
        except Exception:  # noqa: BLE001
            pass
        if j.get("result") not in (None, "0x"):
            return j["result"]
        time.sleep(0.3 + 0.25 * i)
    raise RuntimeError(f"{chain} {method} failed")


def call(chain, to, data, block, word=0):
    h = rpc(chain, "eth_call", [{"to": "0x" + to, "data": data}, hex(block)])
    return int(h[2 + 64 * word:66 + 64 * word], 16)


def last_block(chain, ts):
    """Largest block with a timestamp below ts, by secant steps with a bisection fallback."""
    def when(n):
        return int(rpc(chain, "eth_getBlockByNumber", [hex(n), False])["timestamp"], 16)
    hi = int(rpc(chain, "eth_blockNumber", []), 16) - 5
    th, lo = when(hi), max(1, hi - 3_000_000 if chain != "Ethereum" else hi - 300_000)
    tl, k = when(lo), 0
    while hi - lo > 1:
        mid = lo + (hi - lo) // 2 if k % 3 == 2 else min(hi - 1, max(lo + 1, lo + int((hi - lo) * (ts - tl) / max(1, th - tl))))
        t, k = when(mid), k + 1
        lo, tl, hi, th = (mid, t, hi, th) if t < ts else (lo, tl, mid, t)
    return lo


def published(name):
    if BASE:
        return get(f"{BASE}/data/{name}.json?t={int(time.time())}")
    with open(os.path.join(ROOT, "data", name + ".json"), encoding="utf-8") as f:
        return json.load(f)


def main():
    meta, over = published("meta"), published("overview")
    day = datetime.datetime.strptime(meta["last_complete_day"], "%Y-%m-%d").replace(tzinfo=datetime.timezone.utc)
    ends = {k: int((day + datetime.timedelta(days=1 - n)).timestamp()) for k, n in (("now", 0), ("d7", 7), ("d30", 30))}
    jobs = [(c, k) for c in NODE for k in ends]
    with ThreadPoolExecutor(6) as ex:
        blk = dict(zip(jobs, ex.map(lambda j: last_block(j[0], ends[j[1]]), jobs)))
    rows = []

    def add(name, pub, own, tol=0.01, second="direct contract calls"):
        d = abs(pub - own) / max(abs(pub), abs(own), 1e-12) * 100
        rows.append((name, pub, own, d, tol, second))

    def family(f):
        ch, base, sen, jun, pr, res = T[f]
        out = {}
        for k in ends:
            b = blk[ch, k]
            s = {"bs": call(ch, base, SUPPLY, b) / 1e18, "ss": call(ch, sen, SUPPLY, b) / 1e18, "sa": call(ch, sen, ASSETS, b) / 1e18, "js": call(ch, jun, SUPPLY, b) / 1e18, "jp": call(ch, pr, PRICE, b) / 1e18}
            s["rv"] = (call(ch, base, BAL + res, b) + call(ch, sen, BAL + res, b) * s["sa"] / s["ss"]) / 1e18 if res else 0.0
            s["px"] = call(FEEDS[f][0], FEEDS[f][1], ROUND, blk[FEEDS[f][0], k], 1) / 1e8 if f in FEEDS else 1.0
            out[k] = s
        return out
    with ThreadPoolExecutor(4) as ex:
        raw = dict(zip(T, ex.map(family, T)))
    total = {k: sum(raw[f][k]["bs"] * raw[f][k]["px"] for f in T) for k in ends}
    P = over["protocol"]
    add("TVL, all products", P["tvl"]["value"], total["now"])
    add("TVL change 7D, points", P["tvl"]["d7"], (total["now"] / total["d7"] - 1) * 100, 0.5)
    add("TVL change 30D, points", P["tvl"]["d30"], (total["now"] / total["d30"] - 1) * 100, 0.5)
    for f in T:
        n, w, k, L = raw[f]["now"], raw[f]["d7"], over["families"][f]["kpis"], over["families"][f]["layers"]
        jv = n["js"] * n["jp"]
        add(f"{f} supply", k["supply"]["value"], n["bs"])
        add(f"{f} share staked, %", k["staked"]["value"], n["sa"] / n["bs"] * 100)
        add(f"{f} senior yield 7D, %", k["yield7"]["value"], ((n["sa"] / n["ss"] / (w["sa"] / w["ss"])) ** (365 / 7) - 1) * 100)
        add(f"{f} junior value", k["junior"]["value"], jv)
        add(f"{f} junior buffer, % of senior", k["buffer_senior"]["value"], jv / n["sa"] * 100)
        add(f"{f} first-loss cushion, % of supply", L["first_loss_pct"], (jv + n["rv"]) / n["bs"] * 100)
        if raw[f]["d30"]["bs"] > 0:
            add(f"{f} supply change 30D, points", k["supply"]["d30"], (n["bs"] / raw[f]["d30"]["bs"] - 1) * 100, 0.5)
        if n["rv"]:
            add(f"{f} reserve fund", k["reserve"]["value"], n["rv"])
        t = get("https://app.avantprotocol.com/api/metrics/" + f.lower())["transparency"]
        if t["nav"]["periodEnd"][:10] == over["families"][f]["backing"]["as_of"]:
            add(f"{f} reported net NAV", over["families"][f]["backing"]["nav"], t["nav"]["netNav"], 0.001, "Avant API, read again")
            add(f"{f} reported leverage", over["families"][f]["backing"]["leverage"], t["leverage"]["assetsUsd"] / t["nav"]["netNav"], 0.01, "Avant API, read again")
    own = get("https://app.avantprotocol.com/api/tvl")
    add("TVL against Avant's own figure (now)", P["tvl"]["value"], float(own), 4, "Avant TVL API")
    llama = get("https://api.llama.fi/protocol/avant-protocol")["currentChainTvls"]
    add("TVL against DefiLlama (now)", P["tvl"]["value"], sum(v for c, v in llama.items() if "-" not in c), 5, "DefiLlama TVL API")
    fees = {datetime.datetime.fromtimestamp(t, datetime.timezone.utc).strftime("%Y-%m-%d"): v for t, v in get("https://api.llama.fi/summary/fees/avant-protocol")["totalDataChart"]}
    add("Fees, last 30 days", P["fees30"]["value"], sum(fees.get((day - datetime.timedelta(days=i)).strftime("%Y-%m-%d"), 0) for i in range(30)), 0.5, "DefiLlama fees API, single source")
    for f, role, url in (("avUSD", "senior", "https://api.routescan.io/v2/network/mainnet/evm/43114/erc20/0x" + T["avUSD"][2] + "/holders?limit=1&count=true"),
                         ("avUSD", "base", "https://api.routescan.io/v2/network/mainnet/evm/43114/erc20/0x" + T["avUSD"][1] + "/holders?limit=1&count=true")):
        add(f"{f} {role} holders", over["families"][f]["kpis"]["holders_" + role]["value"], int(get(url)["count"]), 3, "explorer, now")
    bad = 0
    print(f"Published data through {meta['last_complete_day']}\n{'figure':44} {'published':>18} {'recomputed':>18} {'diff %':>9}  second path")
    for name, a, b, d, tol, second in rows:
        bad += d > tol
        print(f"{name:44} {a:18,.4f} {b:18,.4f} {d:9.4f}  {'' if d <= tol else 'OVER TOLERANCE '}{second}")
    print(f"{len(rows) - bad} of {len(rows)} within tolerance")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
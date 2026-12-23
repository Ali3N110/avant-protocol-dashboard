"""Re-read random past days with separate code and compare them with the published chart data.

Usage: python scripts/audit_history.py [days per product] [live URL]
"""
import datetime
import os
import random
import sys
import time
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import verify_headlines as V  # noqa: E402

NODES = {"Avalanche": ["https://avalanche.gateway.tenderly.co", "https://api.avax.network/ext/bc/C/rpc"], "Ethereum": ["https://ethereum-public.nodies.app", "https://mainnet.gateway.tenderly.co"], "Ink": ["https://rpc-qnd.inkonchain.com", "https://rpc-gel.inkonchain.com"],
         "Base": ["https://base.gateway.tenderly.co", "https://mainnet.base.org"], "Plasma": ["https://9745.rpc.thirdweb.com", "https://rpc.plasma.to"], "Monad": ["https://143.rpc.thirdweb.com", "https://rpc.monad.xyz"], "Robinhood": ["https://rpc.mainnet.chain.robinhood.com", "https://robinhood.drpc.org"]}
V.NODE.update(NODES)
V.BASE = next((a.rstrip("/") for a in sys.argv[1:] if a.startswith("http")), None)
DAYS = next((int(a) for a in sys.argv[1:] if a.isdigit()), 5)


def history(job):
    f, day, d = job
    ch, base, sen, jun, pr, res = V.T[f]
    i, end = d["dates"].index(day), int((datetime.datetime.strptime(day, "%Y-%m-%d").replace(tzinfo=datetime.timezone.utc) + datetime.timedelta(days=1)).timestamp())
    head = int(V.rpc(ch, "eth_blockNumber", []), 16) - 5
    when = lambda n: int(V.rpc(ch, "eth_getBlockByNumber", [hex(n), False])["timestamp"], 16)
    hi, lo = head, V_FIRST[ch]
    th, tl, k = when(hi), when(lo), 0
    while hi - lo > 1:
        m = lo + (hi - lo) // 2 if k % 3 == 2 else min(hi - 1, max(lo + 1, lo + int((hi - lo) * (end - tl) / (th - tl)) + (3 if k % 2 else -3)))
        t, k = when(m), k + 1
        lo, tl, hi, th = (m, t, hi, th) if t < end else (lo, tl, m, t)
    out = []
    for name, col, val in (("supply", "supply", lambda: V.call(ch, base, V.SUPPLY, lo) / 1e18), ("senior assets", "senior", lambda: V.call(ch, sen, V.ASSETS, lo) / 1e18),
                           ("junior tokens", "junior_tokens", lambda: V.call(ch, jun, V.SUPPLY, lo) / 1e18), ("junior price", "junior_price", lambda: V.call(ch, pr, V.PRICE, lo) / 1e18)):
        p = d[col][i]
        if p in (None, 0):
            continue
        v = val()
        out.append((f"{f} {name} {day}", p, v, abs(p - v) / p * 100))
    return out


V_FIRST = {"Avalanche": 53120573, "Ethereum": 23115000, "Ink": 52554000}


def main():
    data, jobs = {f: V.published(f) for f in V.T}, []
    for f, d in data.items():
        jobs += [(f, x, d) for x in random.sample(d["dates"][3:], DAYS)]
    with ThreadPoolExecutor(8) as ex:
        rows = [r for x in ex.map(history, jobs) for r in x]
    bad = [r for r in rows if r[3] > 0.001]
    print(f"{len(jobs)} random product days, {len(rows)} values, {len(bad)} differ by more than 0.001%")
    for r in bad:
        print("  ", *r)
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()

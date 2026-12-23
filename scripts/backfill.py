"""Backfill step runner: python scripts/backfill.py state:avax | bridge:eth | replay:avUSD"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from avant import config as K, replay, series as S, state, wallets  # noqa: E402
from avant.store import DayFile, load, save  # noqa: E402

CACHE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "cache")


def state_days(chain, last):
    start = min(c["start"] for c in K.FAMS.values() if c["chain"] == chain)
    DayFile(os.path.join(CACHE, "state", chain)).fill(S.day_range(start, last), lambda d: state.day_state(chain, d))


def bridge_days(chain, last):
    DayFile(os.path.join(CACHE, "bridge", chain)).fill(S.day_range(K.BRIDGE_FIRST.get(chain, K.BRIDGE_START), last), lambda d: state.bridge_day(chain, d), workers=3)


def pool_days(chain, last):
    DayFile(os.path.join(CACHE, "pool")).fill(S.day_range(K.POOL_START, last), state.pool_day)


def replay_chain(chain, last):
    rows = DayFile(os.path.join(CACHE, "state", chain)).rows
    ends = [(rows[d]["block"], d) for d in sorted(rows) if d <= last]
    assert ends[-1][1] == last and len(ends) == len(S.day_range(ends[0][1], last)), "fill the daily state first"
    replay.ChainReplay(CACHE, chain, replay.tokens_of(chain)).run(K.LOG_RPC[chain]["first"], ends)

def wallet_days(_, last):
    path = os.path.join(CACHE, "morpho_positions.json")
    pairs, _ = wallets.discover_positions(load(path, []))
    save(path, pairs)
    st = DayFile(os.path.join(CACHE, "state", "avax")).rows

    def one(d):
        v = st[d]["v"]
        return {"d": d, **wallets.read_day(S.day_start_ts(S.add_days(d, 1)) - 1, pairs, v["avUSD.sa"] / v["avUSD.ss"])}
    DayFile(os.path.join(CACHE, "wallets")).fill(S.day_range(K.WALLET_START, last), one, workers=3, batch=6)


if __name__ == "__main__":
    last = S.last_complete_day()
    for job in sys.argv[1:]:
        kind, arg = job.split(":")
        {"state": state_days, "bridge": bridge_days, "pool": pool_days, "replay": replay_chain, "wallets": wallet_days}[kind](arg, last)
        print(job, "done", flush=True)

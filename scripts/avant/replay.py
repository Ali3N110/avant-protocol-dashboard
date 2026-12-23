"""Replay every event of a token from its first block: balances, holders, mints, burns, stakes and rewards per UTC day.

This is the second, independent path for supplies and for the vault: the eth_call state in state.py must match it exactly.
"""
import os
from bisect import bisect_left
from concurrent.futures import ThreadPoolExecutor

from . import config as K, series as S
from .evm import logs, topic, words
from .store import DayFile, load, save

ZERO = "0x" + "0" * 40
T_TRANSFER = topic("Transfer(address,address,uint256)")
T_DEPOSIT = topic("Deposit(address,address,uint256,uint256)")
T_WITHDRAW = topic("Withdraw(address,address,address,uint256,uint256)")
T_REWARD = topic("RewardsReceived(uint256)")
KINDS = {"mint": 0, "burn": 1, "stake": 2, "unstake": 3}


def _a(t):
    return "0x" + t[-40:].lower()


BIG = {"USD": 100_000, "ETH": 50, "BTC": 1}                    # single events from this size on are listed with their transaction


def tokens_of(chain):
    out = []
    for c in K.FAMS.values():
        if c["chain"] == chain:
            out += [(n, c[r], BIG[c["unit"]] * 10 ** 18) for n, r in zip(c["names"], ("base", "senior", "junior"))]
    return out


class Replay:
    def __init__(self, cache, name, address, big, st=None):
        """big: raw amount from which a single event is kept in the list of large events."""
        self.name, self.address, self.big = name, address, big
        st = st or {"day": None, "cur": None, "bal": {}, "events": []}
        self.day, self.cur, self.events = st["day"], st["cur"], st["events"]
        self.bal = {a: int(v) for a, v in st["bal"].items()}
        self.days = DayFile(os.path.join(cache, "replay", name))

    def _new(self, d):
        return {"d": d, "mint": 0, "burn": 0, "stake": 0, "unstake": 0, "reward": 0, "nmint": 0, "nburn": 0, "nstake": 0, "nunstake": 0, "n": 0}

    def _close(self, out):
        """Balances at the end of the day turn into the holder figures."""
        v = sorted((b for b in self.bal.values() if b > 0), reverse=True)
        out.append({**self.cur, "supply": sum(v), "holders": len(v), "top1": v[0] if v else 0, "top10": sum(v[:10])})
        self.day = self.cur["d"]

    def advance(self, d, out):
        """Close every day before d. Days without events still get a row."""
        if self.cur is None:
            self.cur = self._new(d if self.day is None else S.add_days(self.day, 1))
        while self.cur["d"] < d:
            self._close(out)
            self.cur = self._new(S.add_days(self.cur["d"], 1))

    def finish(self, last_day, out):
        if self.cur or self.day:
            self.advance(S.add_days(last_day, 1), out)
    def _event(self, kind, amt, r):
        self.cur[kind] += amt
        self.cur["n" + kind] += 1
        if amt >= self.big:
            self.events.append([KINDS[kind], self.cur["d"], str(amt), r["transactionHash"]])

    def apply(self, r):
        t, c = r["topics"], self.cur
        if t[0] == T_TRANSFER and len(t) == 3:
            f, to, v = _a(t[1]), _a(t[2]), int(r["data"], 16)
            c["n"] += 1
            if f == ZERO:
                self._event("mint", v, r)
            else:
                self.bal[f] = self.bal.get(f, 0) - v
                if self.bal[f] < 0:
                    raise RuntimeError(f"{self.name}: negative balance for {f}; the event history has a hole")
                if not self.bal[f]:
                    del self.bal[f]
            if to == ZERO:
                self._event("burn", v, r)
            elif v:
                self.bal[to] = self.bal.get(to, 0) + v
        elif t[0] == T_DEPOSIT:
            self._event("stake", words(r["data"])[0], r)
        elif t[0] == T_WITHDRAW:
            self._event("unstake", words(r["data"])[0], r)
        elif t[0] == T_REWARD:
            c["reward"] += words(r["data"])[0]

    def state(self):
        return {"day": self.day, "cur": self.cur, "events": self.events, "bal": {a: str(v) for a, v in sorted(self.bal.items())}}


class ChainReplay:
    """All tokens of one chain, read together straight from RPC nodes in fixed block ranges, in block order."""

    def __init__(self, cache, chain, tokens):
        """tokens: [(name, address, big)]"""
        self.chain, self.path = chain, os.path.join(cache, "replay", chain + ".json")
        st = load(self.path, {"last": None, "tokens": {}})
        self.last = st["last"]
        self.tokens = {a: Replay(cache, n, a, big, st["tokens"].get(n)) for n, a, big in tokens}

    def _save(self):
        save(self.path, {"last": self.last, "tokens": {t.name: t.state() for t in self.tokens.values()}})

    def run(self, first_block, day_ends, log=print, batch=48):
        """day_ends: [(last block of the day, day)] in order, from the daily state file, so each log lands on the same day as the state."""
        end_block, last_day = day_ends[-1]
        ends = [b for b, _ in day_ends]
        size, start = K.LOG_RPC[self.chain]["range"], (self.last or first_block - 1) + 1
        ranges = [(a, min(a + size - 1, end_block)) for a in range(start, end_block + 1, size)]
        out = {a: [] for a in self.tokens}
        for i in range(0, len(ranges), batch):
            with ThreadPoolExecutor(K.LOG_RPC[self.chain]["workers"]) as ex:
                parts = list(ex.map(lambda r: logs(self.chain, list(self.tokens), *r), ranges[i:i + batch]))
            for r in (r for part in parts for r in part):
                t = self.tokens[r["address"].lower()]
                t.advance(day_ends[bisect_left(ends, r["_k"][0])][1], out[t.address])
                t.apply(r)
            self.last = ranges[min(i + batch, len(ranges)) - 1][1]
            if self.last == end_block:
                for t in self.tokens.values():
                    t.finish(last_day, out[t.address])
            for t in self.tokens.values():
                t.days.put(out[t.address])
                out[t.address] = []
            self._save()
            log(f"  {self.chain}: block {self.last} of {end_block}, " + ", ".join(f"{t.name} {len(t.bal)}" for t in self.tokens.values()), flush=True)
        return self
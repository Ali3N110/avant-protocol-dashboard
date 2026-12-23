"""Bring every onchain cache up to the last finished UTC day, then read the contracts once more at the chain head."""
import os
from concurrent.futures import ThreadPoolExecutor

from . import config as K, replay, series as S, state, wallets
from .evm import addr, enc, head, multicall, u, words
from .net import rpc
from .store import DayFile, load, save

E18 = 10 ** 18


class Caches:
    def __init__(self, root):
        self.root = root
        self.state = {c: DayFile(os.path.join(root, "state", c)) for c in ("avax", "eth", "ink")}
        self.bridge = {c: DayFile(os.path.join(root, "bridge", c)) for c in state.BRIDGE_CHAINS}
        self.pool = DayFile(os.path.join(root, "pool"))
        self.wallets = DayFile(os.path.join(root, "wallets"))
        self.replay, self.morpho_api_ok = {}, None

    def first(self, chain):
        return min(c["start"] for c in K.FAMS.values() if c["chain"] == chain)

    def _state_then_replay(self, chain, last):
        self.state[chain].fill(S.day_range(self.first(chain), last), lambda d: state.day_state(chain, d))
        rows = self.state[chain].rows
        ends = [(rows[d]["block"], d) for d in S.day_range(self.first(chain), last)]
        self.replay[chain] = replay.ChainReplay(self.root, chain, replay.tokens_of(chain)).run(K.LOG_RPC[chain]["first"], ends)

    def _wallets(self, last):
        path = os.path.join(self.root, "morpho_positions.json")
        pairs, self.morpho_api_ok = wallets.discover_positions(load(path, []))
        save(path, pairs)
        st = self.state["avax"].rows

        def one(d):
            v = st[d]["v"]
            return {"d": d, **wallets.read_day(S.day_start_ts(S.add_days(d, 1)) - 1, pairs, v["avUSD.sa"] / v["avUSD.ss"])}
        self.wallets.fill(S.day_range(K.WALLET_START, last), one, workers=2, batch=4)

    def update(self, last):
        with ThreadPoolExecutor(8) as ex:
            jobs = [ex.submit(self._state_then_replay, c, last) for c in self.state]
            jobs += [ex.submit(self.bridge[c].fill, S.day_range(K.BRIDGE_FIRST.get(c, K.BRIDGE_START), last), lambda d, c=c: state.bridge_day(c, d), 2) for c in self.bridge]
            jobs.append(ex.submit(self.pool.fill, S.day_range(K.POOL_START, last), state.pool_day, 2))
            for j in jobs:
                j.result()
        self._wallets(last)                                    # needs the vault rate of the day


def live():
    """Supplies, prices and decimals at the chain head, for comparison with sources that only show current values."""
    out = {}
    for chain in ("avax", "eth", "ink"):
        b = head(chain) - 3
        fams = [(f, c) for f, c in K.FAMS.items() if c["chain"] == chain]
        r = multicall(chain, [x for _, c in fams for x in ((c["base"], enc("totalSupply()")), *((c[k], enc("decimals()")) for k in ("base", "senior", "junior")))], b)
        for i, (f, _) in enumerate(fams):
            out[f] = {"supply": u(r[4 * i]) / E18, "decimals": [u(x) for x in r[4 * i + 1:4 * i + 4]], "block": b}
        if chain == "avax":
            p = multicall(chain, [(K.FEED_BTC, enc("latestRoundData()")), (K.FEED_ETH, enc("latestRoundData()"))], b)
            out["px"] = {"USD": 1.0, "BTC": u(p[0], 1) / 1e8, "ETH": u(p[1], 1) / 1e8}
    return out


def check_balances(chain, tokens, block, top=250):
    """balanceOf for the largest holders of every replayed token at the last block of the day. Returns {token: [checked, mismatches]}."""
    out, q = {}, []
    for t in tokens.values():
        big = sorted(t.bal, key=lambda a, t=t: -t.bal[a])[:top]
        q += [(t, a) for a in big]
        out[t.name] = [len(big), 0]
    for (t, a), h in zip(q, multicall(chain, [(t.address, enc("balanceOf(address)", a)) for t, a in q], block)):
        if u(h) != t.bal[a]:
            out[t.name][1] += 1
    return out


def control(block_eth=None):
    """Who controls the contracts today, read live. One row per fact; nothing here is taken from the docs."""
    out = {"contracts": [], "owners": {}}
    for f, c in K.FAMS.items():
        ch, b = c["chain"], head(c["chain"]) - 3
        q = [(n, c[k], k) for n, k in ((c["names"][0], "base"), (c["names"][1], "senior"), (c["names"][2], "junior"), (c["names"][0] + " minting", "mint"),
                                      (c["names"][2] + " price storage", "price"))]
        q.append((c["names"][2] + " request manager", c["req"][0], "req"))
        r = multicall(ch, [x for _, a, _ in q for x in ((a, enc("owner()")), (a, enc("pendingOwner()")), (a, enc("defaultAdminDelay()")))], b)
        for i, (n, a, kind) in enumerate(q):
            o, d = addr(r[3 * i]), u(r[3 * i + 2])
            out["contracts"].append({"family": f, "chain": ch, "name": n, "address": a, "kind": kind, "owner": o, "transfer_delay_hours": None if d is None else d / 3600})
            if o and (ch, o) not in out["owners"]:
                out["owners"][ch, o] = len(rpc(ch, "eth_getCode", [o, hex(b)])) // 2 - 1
        p = multicall(ch, [(c["price"], enc("upperBoundPercentage()")), (c["price"], enc("lowerBoundPercentage()")), (c["senior"], enc("cooldownDuration()")),
                           (c["req"][0], enc("burnRequestTTL()")), (c["mint"], enc("maxMintPerBlock()")), (c["mint"], enc("maxRedeemPerBlock()"))], b)
        out.setdefault("params", {})[f] = {"junior_up_pct": u(p[0]) / 1e16, "junior_down_pct": u(p[1]) / 1e16, "senior_cooldown_hours": u(p[2]) / 3600,
                                           "max_mint_per_block": None if u(p[4]) is None else u(p[4]) / E18, "max_redeem_per_block": None if u(p[5]) is None else u(p[5]) / E18}
    out["owners"] = [{"chain": c, "address": a, "code_bytes": n} for (c, a), n in out["owners"].items()]
    return out


def pharaoh_pool(block):
    """The savUSD/avUSD pool on Pharaoh, and the avUSD inside the position that a published junior wallet owns there."""
    c, nft = K.FAMS["avUSD"], K.PHARAOH_NFT
    r = multicall("avax", [(c["base"], enc("balanceOf(address)", K.PHARAOH_POOL)), (c["senior"], enc("balanceOf(address)", K.PHARAOH_POOL)), (K.PHARAOH_POOL, enc("slot0()")),
                           (nft[0], enc("ownerOf(uint256)", nft[1])), (nft[0], enc("positions(uint256)", nft[1]))], block)
    q, held = (u(r[2]) or 0) / 2 ** 96, 0.0
    if addr(r[3]) in c["junior_wallets"] and r[4]:
        w = words(r[4])
        lo, hi, liq = w[3] - (2 ** 256 if w[3] >> 255 else 0), w[4] - (2 ** 256 if w[4] >> 255 else 0), w[5]
        a, b = 1.0001 ** (lo / 2), 1.0001 ** (hi / 2)
        held = liq * max(0.0, min(q, b) - a) / E18             # avUSD is token1 of the pool
    return {"avusd": (u(r[0]) or 0) / E18, "savusd": (u(r[1]) or 0) / E18, "price": q ** 2, "junior_position": held}
"""Keccak, ABI encoding, Multicall3 at a fixed block, UTC day boundaries and paged event logs. Standard library only."""
import threading

from . import config as K
from .net import FetchError, http_json, rpc

MULTICALL = "0xca11bde05977b3631167028862be2a173976ca11"
_ROT = [[0, 36, 3, 41, 18], [1, 44, 10, 45, 2], [62, 6, 43, 15, 61], [28, 55, 25, 21, 56], [27, 20, 39, 8, 14]]
_M = (1 << 64) - 1


def _round_constants():
    out, r = [], 1
    for _ in range(24):
        c = 0
        for j in range(7):
            if r & 1:
                c ^= 1 << ((1 << j) - 1)
            r = (r << 1) ^ (0x171 if r & 0x80 else 0)
        out.append(c)
    return out


_RC = _round_constants()


def _rol(x, n):
    return ((x << n) | (x >> (64 - n))) & _M if n else x


def keccak(b):
    a, rate = [[0] * 5 for _ in range(5)], 136
    p = bytearray(b) + b"\x01"
    p += bytes(-len(p) % rate)
    p[-1] |= 0x80
    for o in range(0, len(p), rate):
        for i in range(17):
            a[i % 5][i // 5] ^= int.from_bytes(p[o + 8 * i:o + 8 * i + 8], "little")
        for rc in _RC:
            c = [a[x][0] ^ a[x][1] ^ a[x][2] ^ a[x][3] ^ a[x][4] for x in range(5)]
            d = [c[x - 1] ^ _rol(c[(x + 1) % 5], 1) for x in range(5)]
            a = [[a[x][y] ^ d[x] for y in range(5)] for x in range(5)]
            t = [[0] * 5 for _ in range(5)]
            for x in range(5):
                for y in range(5):
                    t[y][(2 * x + 3 * y) % 5] = _rol(a[x][y], _ROT[x][y])
            a = [[t[x][y] ^ ((~t[(x + 1) % 5][y]) & _M & t[(x + 2) % 5][y]) for y in range(5)] for x in range(5)]
            a[0][0] ^= rc
    return b"".join(a[i % 5][i // 5].to_bytes(8, "little") for i in range(4))


_sel = {}


def sel(sig):
    if sig not in _sel:
        _sel[sig] = keccak(sig.encode()).hex()[:8]
    return _sel[sig]


def topic(sig):
    return "0x" + keccak(sig.encode()).hex()


def pad(x):
    return (format(x, "x") if isinstance(x, int) else x.lower().replace("0x", "")).rjust(64, "0")


def enc(sig, *args):
    return sel(sig) + "".join(pad(a) for a in args)


def words(h):
    h = h[2:]
    return [int(h[i:i + 64], 16) for i in range(0, len(h) - 63, 64)]


def u(h, i=0):
    """i-th 32-byte word of a call result as an integer; None when the call reverted or returned nothing."""
    return None if h is None or len(h) < 66 + 64 * i else int(h[2 + 64 * i:66 + 64 * i], 16)


def addr(h, i=0):
    return None if h is None or len(h) < 66 + 64 * i else "0x" + h[2 + 64 * i + 24:66 + 64 * i].lower()


def text(h):
    if h is None or len(h) < 130:
        return None
    b = bytes.fromhex(h[2:])
    n = int.from_bytes(b[32:64], "big")
    return b[64:64 + n].decode(errors="replace")


def multicall(chain, calls, block, chunk=250):
    """[(address, calldata)] -> [hex result or None when that call reverted], all read at one block."""
    out = []
    for c0 in range(0, len(calls), chunk):
        part = calls[c0:c0 + chunk]
        heads, body, off = [], "", 32 * len(part)
        for to, d in part:
            n = len(d) // 2
            t = pad(to) + pad(1) + pad(96) + pad(n) + d + "00" * (-n % 32)
            heads.append(pad(off))
            body += t
            off += len(t) // 2
        data = "0x" + sel("aggregate3((address,bool,bytes)[])") + pad(32) + pad(len(part)) + "".join(heads) + body
        r = rpc(chain, "eth_call", [{"to": MULTICALL, "data": data}, hex(block)])[2:]

        def w(i, r=r):
            return int(r[2 * i:2 * i + 64], 16)
        base = w(0)
        if w(base) != len(part):
            raise FetchError("multicall: wrong number of results")
        for i in range(len(part)):
            p = base + 32 + w(base + 32 + 32 * i)
            q = p + w(p + 32)
            out.append("0x" + r[2 * q + 64:2 * q + 64 + 2 * w(q)] if w(p) else None)
    return out


_ts, _tslock = {}, threading.Lock()


def block_ts(chain, n):
    k = (chain, n)
    if k not in _ts:
        _ts[k] = int(rpc(chain, "eth_getBlockByNumber", [hex(n), False])["timestamp"], 16)
    return _ts[k]


def head(chain):
    return int(rpc(chain, "eth_blockNumber", []), 16)


def _hint(chain, ts):
    if chain not in ("avax", "eth"):
        return None
    try:
        u = K.ROUTESCAN.format(id=K.CHAINS[chain]["id"])
        j = http_json(f"{u}?module=block&action=getblocknobytime&closest=after&timestamp={ts}", kind="routescan", tries=2, timeout=25)
        return int(j["result"])
    except (FetchError, ValueError, KeyError, TypeError):
        return None


def last_block_before(chain, ts):
    """Last block with timestamp < ts. An explorer or interpolation gives the guess; block timestamps always confirm it."""
    n = _hint(chain, ts)
    if n:
        for _ in range(6):
            if block_ts(chain, n) < ts:
                n += 1
            elif block_ts(chain, n - 1) >= ts:
                n -= 1
            else:
                return n - 1
    with _tslock:
        known = [(t, b) for (c, b), t in _ts.items() if c == chain]
    if not any(t >= ts for t, _ in known):
        h = head(chain) - 5
        known.append((block_ts(chain, h), h))
    hi_t, hi = min(((t, b) for t, b in known if t >= ts), default=(None, None))
    if hi is None:
        raise FetchError(f"{chain}: chain head is before {ts}")
    lo_t, lo = max(((t, b) for t, b in known if t < ts), default=(None, None))
    step = 50000
    while lo is None:                                         # walk back until a block before ts is found
        b = max(hi - step, 1)
        t = block_ts(chain, b)
        if t < ts:
            lo_t, lo = t, b
        else:
            rate = (hi - b) / max(hi_t - t, 1)                # blocks per second here: aim just before the target, not far behind it
            hi_t, hi, step = t, b, int((t - ts) * rate * 1.1) + 500
    turn = 0
    while hi - lo > 1:                                        # block_ts(lo) < ts <= block_ts(hi)
        if turn % 3 == 2:
            m = (lo + hi) // 2
        else:                                                 # aim just past the target so both ends close in
            rate = (hi - lo) / max(hi_t - lo_t, 1)
            m = lo + int((ts - lo_t) * rate) + (2 if turn % 2 == 0 else -2)
        m = min(max(m, lo + 1), hi - 1)
        t = block_ts(chain, m)
        if t < ts:
            lo_t, lo = t, m
        else:
            hi_t, hi = t, m
        turn += 1
    return lo


def _norm(r):
    i = r["logIndex"]
    r["_k"] = (int(r["blockNumber"], 16), int(i, 16) if len(i) > 2 else 0)
    r["topics"] = [t for t in r["topics"] if t]
    return r


def logs(chain, addresses, a, b):
    """Every log of the given contracts in blocks [a, b], from nodes that serve wide ranges."""
    q = {"address": addresses, "fromBlock": hex(a), "toBlock": hex(b)}
    rows = rpc(chain, "eth_getLogs", [q], urls=K.LOG_RPC[chain]["rpc"], tries=30, timeout=10)
    for r in rows:
        if any(r.get(k) in (None, "") for k in ("data", "topics", "blockNumber", "logIndex", "transactionHash")) or r.get("removed"):
            raise FetchError(f"{chain}: incomplete log in blocks {a} to {b}")
        _norm(r)
    return sorted(rows, key=lambda r: r["_k"])
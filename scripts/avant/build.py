"""Collect, derive, validate, publish. Nothing reaches /data unless every required check passes; the last good data stays otherwise."""
import json
import os
import shutil
import sys
import traceback
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

from . import collect, config as K, findings, model as M, series as S, sources as Q, wallets
from .store import load
from .validate import Report

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATA, E18 = os.path.join(ROOT, "data"), 10 ** 18
CHAIN_NAME = {k: v["name"] for k, v in K.CHAINS.items()}
FKEYS = tuple(K.FAMS)


def stamp():
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def cols(series, dates, digits=6):
    out = {"dates": dates}
    for k, s in series.items():
        out[k] = [None if s.get(d) is None else round(s[d], digits) for d in dates]
    return out


# ---------------------------------------------------------------- derive
def prices(caches, last):
    rows = caches.state["avax"].rows
    px = {"USD": {}, "BTC": {}, "ETH": {}}
    for d in S.day_range(caches.first("avax"), last):
        v = rows[d]["v"]
        px["USD"][d] = 1.0
        px["BTC"][d], px["ETH"][d] = v["btc"] / 1e8, v["eth"] / 1e8
    return px


def family(f, caches, px, last):
    c = K.FAMS[f]
    s = M.family_series(f, caches.state[c["chain"]].rows, px[c["unit"]])
    s = {k: {d: v for d, v in x.items() if d <= last} for k, x in s.items()}
    for role, n in zip(("base", "senior", "junior"), c["names"]):
        rows = caches.replay[c["chain"]].tokens[c[role]].days.rows
        rows = {d: r for d, r in rows.items() if d <= last and d >= min(s["supply"])}
        s["holders_" + role] = {d: r["holders"] for d, r in rows.items()}
        s["top10_" + role] = {d: r["top10"] / r["supply"] * 100 for d, r in rows.items() if r["supply"]}
        if role == "base":
            s["mint"] = {d: r["mint"] / E18 for d, r in rows.items()}
            s["burn"] = {d: r["burn"] / E18 for d, r in rows.items()}
            s["net_mint"] = {d: (r["mint"] - r["burn"]) / E18 for d, r in rows.items()}
        if role == "senior":
            for k in ("stake", "unstake", "reward"):
                s[k] = {d: r[k] / E18 for d, r in rows.items()}
            s["net_stake"] = {d: (r["stake"] - r["unstake"]) / E18 for d, r in rows.items()}
    s["yield7"], s["yield30"] = M.growth(s["rate"], 7), M.growth(s["rate"], 30)
    if s.get("junior_price"):
        # junior yield is posted once a week, so any 7-day window can hold zero or two postings: use 28 days
        s["junior_yield28"] = M.growth(s["junior_price"], 28)
        s["yield28"] = M.growth(s["rate"], 28)
        s["spread"] = {d: v - s["yield28"][d] for d, v in s["junior_yield28"].items() if d in s["yield28"]}
    return s


def big_events(f, caches, last, n=15):
    """Largest single mints, redemptions, stakes and unstakes of the last 90 days."""
    c, since, out = K.FAMS[f], S.add_days(last, -89), []
    toks = caches.replay[c["chain"]].tokens
    names = {0: "Mint", 1: "Redemption", 2: "Stake", 3: "Unstake"}
    for role, kinds in (("base", (0, 1)), ("senior", (2, 3))):
        for k, d, amt, tx in toks[c[role]].events:
            if k in kinds and since <= d <= last:
                out.append([d, names[k], int(amt) / E18, tx])
    return sorted(out, key=lambda x: -x[2])[:n]


def wallet_series(caches, last):
    """Daily totals of the positions found in the published wallets, per family."""
    out = {f: {k: {} for k in ("w_assets", "w_debt", "w_net", "w_leverage")} for f in FKEYS}
    for d, r in sorted(caches.wallets.rows.items()):
        if d > last or r["skipped"]:                           # a day with an unread chain is not comparable
            continue
        for f in FKEYS:
            a = sum(x[5] for x in r["rows"] if x[0] == f)
            b = sum(x[6] for x in r["rows"] if x[0] == f)
            for k, v in (("w_assets", a), ("w_debt", b), ("w_net", a - b)):
                out[f][k][d] = v
            if a - b > 1000:
                out[f]["w_leverage"][d] = a / (a - b)
    return out


LOC_CHAIN = {"Robinhood": "robinhood", "Plasma": "plasma", "Ink": "ink", "Ethereum": "eth", "Monad": "monad", "Avalanche": "avax", "Base": "base"}


READ = ({("Aave", c) for c in (*K.AAVE_POOLS, *K.AAVE_V4)} - {("Aave", None)}) | {("Spark", "eth"), ("Avant", "avax")} | {("Morpho", c) for c in wallets.MORPHO_CHAINS}


def verification(f, snap, caches):
    """Reported net value by protocol and chain next to what the wallets hold onchain at the end of the snapshot day."""
    day = snap["as_of"][:10]
    rec = caches.wallets.rows.get(day)
    if not rec:
        return None
    found = {}
    for fam, proto, chain, _, _, a, b in rec["rows"]:
        if fam == f:
            found[proto, chain] = found.get((proto, chain), 0) + a - b
    rows, used = [], set()
    for e in snap["location"]:
        for ch, v in e["chains"].items():
            if abs(v) < 10000:
                continue
            k = (e["name"], LOC_CHAIN.get(ch))
            got = found.get(k)
            if got is not None:
                used.add(k)
            rows.append({"protocol": e["name"], "chain": ch, "reported": v, "found": None if got is None else round(got, 2), "read": k in READ})
        rest = e["value"] - sum(e["chains"].values())          # in transit or without a chain in the report
        if abs(rest) >= 10000:
            rows.append({"protocol": e["name"], "chain": "Not stated", "reported": round(rest, 2), "found": None, "read": False})
    extra = [{"protocol": p, "chain": CHAIN_NAME[c], "reported": None, "found": round(v, 2)} for (p, c), v in found.items() if (p, c) not in used and abs(v) >= 10000]
    # a position counts as verified only up to the reported amount, so an excess in one place never hides a gap elsewhere
    ver = sum(min(r["found"], r["reported"]) for r in rows if r["found"] is not None and r["reported"] > 0)
    total = sum(found.values())
    return {"as_of": day, "rows": sorted(rows, key=lambda r: -abs(r["reported"])), "extra": extra, "verified": round(ver, 2), "found": round(total, 2),
            "verified_pct": round(ver / snap["nav"] * 100, 2), "skipped": rec["skipped"], "positions": [
                {"protocol": p, "chain": CHAIN_NAME[c], "wallet": w, "what": what, "assets": a, "debt": b}
                for fam, p, c, w, what, a, b in rec["rows"] if fam == f and max(a, b) >= 10000]}


def exposure(snap):
    """Reported exposure by asset (gross), protocol (net) and chain (net)."""
    asset, asset_debt, proto, chain = {}, {}, {}, {}
    for e in snap["breakdown"]:
        (asset if e["value"] > 0 else asset_debt).setdefault(e["name"], 0)
        if e["value"] > 0:
            asset[e["name"]] += e["value"]
        else:
            asset_debt[e["name"]] += e["value"]
    for e in snap["location"]:
        proto[e["name"]] = proto.get(e["name"], 0) + e["value"]
        rest = e["value"]
        for ch, v in e["chains"].items():
            chain[ch] = chain.get(ch, 0) + v
            rest -= v
        if abs(rest) > 1:
            chain["Not stated"] = chain.get("Not stated", 0) + rest

    def top(x, base, n=8):
        r = sorted(x.items(), key=lambda kv: -abs(kv[1]))
        out = [{"name": k, "value": round(v, 2), "pct": round(v / base * 100, 2)} for k, v in r[:n] if abs(v) >= 1000]
        o = sum(v for _, v in r) - sum(z["value"] for z in out)
        return out + ([{"name": "Other", "value": round(o, 2), "pct": round(o / base * 100, 2)}] if abs(o) >= 1000 else [])
    return {"assets": top(asset, snap["assets"]), "debts": top(asset_debt, -snap["debt"]), "protocols": top(proto, snap["nav"]), "chains": top(chain, snap["nav"])}


def cross_holdings(snaps, caches, senior_value, last):
    """savUSD that Avant's other products report as their own assets, and how much of it was seen onchain."""
    rows = []
    for f in ("avETH", "avBTC", "avkBTC"):
        snap = snaps[f]
        rep = sum(e["value"] for e in snap["breakdown"] if e["name"] == "savUSD" and e["value"] > 0)
        rec = caches.wallets.rows.get(snap["as_of"][:10], {"rows": []})
        seen = sum(x[5] for x in rec["rows"] if x[0] == f and x[4].startswith("savUSD") and x[6] + x[5] > 0 and (x[1] == "Avant" or x[6] > 0 or x[4] == "savUSD"))
        rows.append({"family": f, "as_of": snap["as_of"][:10], "reported": round(rep, 2), "seen": round(seen, 2)})
    t = sum(r["reported"] for r in rows)
    return {"rows": rows, "reported": round(t, 2), "seen": round(sum(r["seen"] for r in rows), 2), "senior_assets": round(senior_value, 2), "pct": round(t / senior_value * 100, 2)}


# ---------------------------------------------------------------- validate
def validate(rep, caches, fams, px, last, ext, live, snaps, tvl):
    first30, first90 = S.day_range(S.add_days(last, -29), last), S.day_range(S.add_days(last, -89), last)
    dec = [f"{f}: {live[f]['decimals']}" for f in FKEYS if live[f]["decimals"] != [18, 18, 18]]
    rep.require("decimals", "Every Avant token uses 18 decimals", not dec, "; ".join(dec))
    for chain, cr in caches.replay.items():
        st = caches.state[chain].rows
        for f, c in K.FAMS.items():
            if c["chain"] != chain:
                continue
            for role, key, n in zip(("base", "senior", "junior"), ("bs", "ss", "js"), c["names"]):
                rows = cr.tokens[c[role]].days.rows
                days = [d for d in st if d <= last and st[d]["v"].get(f"{f}.{key}")]
                bad = [d for d in days if rows.get(d, {}).get("supply") != st[d]["v"][f"{f}.{key}"]]
                rep.require(f"supply_{n}", f"{n}: contract supply equals all mints minus all burns, every day", days and not bad, f"{len(days)} days checked, {len(bad)} differ {bad[:3]}")
            days = [d for d in st if d <= last and st[d]["v"].get(f"{f}.sa")]
            g = lambda d, k: st[d]["v"].get(f"{f}.{k}", 0)     # noqa: E731,B023
            bad = [d for d in days if g(d, "sb") - g(d, "un") != g(d, "sa")]
            rep.require(f"vault_{f}", f"{c['names'][1]}: totalAssets equals the {f} in the vault minus unvested rewards, every day", days and not bad, f"{len(days)} days, {len(bad)} differ {bad[:3]}")
        m = collect.check_balances(chain, cr.tokens, st[last]["block"])
        rep.require(f"balances_{chain}", f"{CHAIN_NAME[chain]}: rebuilt balances of the largest holders equal balanceOf", not any(x[1] for x in m.values()),
                    ", ".join(f"{k} {v[0]} checked, {v[1]} differ" for k, v in m.items()))
    for f in FKEYS:
        s = fams[f]
        g = S.gaps(s["supply"])
        rep.require(f"days_{f}", f"{f}: no missing days", not g and max(s["supply"]) == last, str(g[:5]))
        for k in ("supply", "senior", "junior", "reserve", "silo"):
            rep.sanity_nonneg(f"{f}_{k}", s[k])
        for k in ("supply", "senior"):
            rep.flag_jumps(f"{f}_{k}", s[k])
        neg = [d for d, v in s["elsewhere"].items() if v < -1e-9 * s["supply"][d]]
        rep.require(f"parts_{f}", f"{f}: vault, cooldown and the rest add up to the supply without a negative part, every day", not neg, str(neg[-3:]))
        over = [d for d, v in s["junior"].items() if v > s["supply"][d]]
        rep.require(f"junior_{f}", f"{f}: the junior claim is never larger than the whole supply (last 90 days)", not any(d in over for d in first90), str(over[-3:]))
        est = {d: sum(s["reward"].get(x, 0) / s["senior"][S.add_days(x, -1)] for x in S.day_range(S.add_days(d, -29), d) if s["senior"].get(S.add_days(x, -1))) * 365 / 30 * 100 for d in (last,)}
        simple = (s["rate"][last] / s["rate"][S.add_days(last, -30)] - 1) * 365 / 30 * 100
        rep.reconcile(f"yield_{f}", f"{c_name(f, 1)}: 30-day yield from the vault rate and from the rewards paid in", round(simple, 4), round(est[last], 4), 8)
    bridge_checks(rep, caches, last, ext)
    live_tvl = {f: live[f]["supply"] * live["px"][K.FAMS[f]["unit"]] for f in FKEYS}
    by_chain = {}
    for f in FKEYS:
        n = CHAIN_NAME[K.FAMS[f]["chain"]]
        by_chain[n] = by_chain.get(n, 0) + live_tvl[f]
    pair(rep, "tvl_avant", "Total TVL now: contracts and Avant's own TVL figure", sum(live_tvl.values()), ext["avant_tvl"], 3)
    for n, v in by_chain.items():
        cur = None if ext["llama_tvl"][0] is None else ext["llama_tvl"][0][1].get(n)
        pair(rep, f"tvl_llama_{n.lower()}", f"{n} TVL now: contracts and DefiLlama", v, (cur, ext["llama_tvl"][1]), 5)
    if ext["llama_tvl"][0]:
        hist = ext["llama_tvl"][0][0].get("Avalanche", {})
        days = [d for d in first90 if d in hist]
        # DefiLlama stamps a day with its first reading, so it is compared with our end of the day before
        rep.compare_series("tvl_history", "Avalanche TVL, last 90 days: end of day and DefiLlama's reading at the start of the next day",
                           {d: tvl["avalanche"].get(S.add_days(d, -1)) for d in days}, {d: hist[d] for d in days}, days, 5, hard=False)
    for u, key in (("BTC", "bitcoin"), ("ETH", "ethereum")):
        v, why = ext["px_" + u]
        pair(rep, "price_" + u, f"{u} price at the end of {last}: Chainlink on Avalanche and DefiLlama", px[u][last], (v, why), 1.5)
    st = caches.state["avax"].rows[last]
    age = max(st["ts"] - st["v"]["btct"], st["ts"] - st["v"]["etht"]) / 3600
    rep.require("price_age", "Chainlink prices were updated within the last 25 hours", age <= 25, f"{age:.1f} hours")
    fees, total = ext["fees"]
    days = [d for d in total if d <= last]
    rep.compare_series("fees_sum", "Fees: products add up to DefiLlama's total, every day", {d: sum(p.get(d, 0) for p in fees.values()) for d in days}, {d: total[d] for d in days},
                       [d for d in days if total[d] > 10], 1)
    rep.require("fees_days", "Fees: the last finished day is present", last in total, f"latest day {max(days)}")
    # DefiLlama counts the rewards paid into the senior vaults and adds back the 10% performance fee
    own, llama = senior_rewards(fams, px, first30) / 0.9, sum(total.get(d, 0) for d in first30)
    rep.reconcile("fees_onchain", "Fees over 30 days: DefiLlama, and rewards paid into the senior vaults / 0.9 (before the 10% fee)", round(llama), round(own), 5)
    for f in FKEYS:
        s = snaps[f]
        rep.reconcile(f"nav_{f}", f"{f}: reported gross assets minus debt equal the reported net NAV", s["assets"] - s["debt"], s["nav"], 0.1)
        rep.reconcile(f"nav_parts_{f}", f"{f}: reported positions by location add up to the reported net NAV", sum(e["value"] for e in s["location"]), s["nav"], 1.5)
        age = (S.day_start_ts(last) - S.day_start_ts(s["as_of"][:10])) / 86400
        rep.note(f"snapshot_age_{f}", f"{f}: Avant's transparency snapshot is at most 14 days old", age <= 14, f"{age:.0f} days old ({s['as_of'][:10]})")
        wk = [r for r in ext["weekly"][f] if r[1] is not None and r[2] is not None][-12:]
        if wk:
            dif = sum(abs(r[1] - r[2]) for r in wk) / len(wk)
            rep.note(f"weekly_{f}", f"{c_name(f, 1)}: Avant's reported weekly yield is within 1 point of the onchain rate (mean of the last 12 weeks)", dif <= 1, f"mean gap {dif:.2f} points")
    r = caches.wallets.rows[last]
    rep.note("wallets_read", "All chains with strategy wallets could be read", not r["skipped"], str(r["skipped"][:2]))
    rep.note("morpho_api", "Morpho's API answered, so new markets can be found", bool(caches.morpho_api_ok), "known markets are still read from the contract")
    for n, (v, why) in ext["holders"].items():
        f, role, _, _ = K.token(n)
        ours = fams[f]["holders_" + role][last]
        if v is None:
            rep.skipped(f"holders_{n}", f"{n}: holder count", why)
        else:
            rep.reconcile(f"holders_{n}", f"{n}: holders rebuilt from events and the explorer's current count", ours, v, 3, hard=False)


def c_name(f, i):
    return K.FAMS[f]["names"][i]


def pair(rep, cid, name, a, got, tol):
    v, why = got
    if v is None:
        rep.skipped(cid, name, why)
    else:
        rep.reconcile(cid, name, round(a, 4), round(v, 4), tol)


def senior_rewards(fams, px, days):
    """USD rewards paid into the senior vaults of the products DefiLlama covers, from the vaults' own events."""
    return sum(fams[f]["reward"].get(d, 0) * px[K.FAMS[f]["unit"]][d] for f in ("avUSD", "avBTC", "avETH") for d in days)


def bridge_checks(rep, caches, last, ext):
    """Tokens locked on the native chain against the bridged supply on all other chains, on every day of the last 30."""
    for n in K.BRIDGED:
        f, role, chain, _ = K.token(n)
        key = f"{f}.l{role[0]}"
        locked, minted = {}, {}
        for d in S.day_range(S.add_days(last, -29), last):
            L = caches.state[chain].rows[d]["v"].get(key, [])
            locked[d] = (L[0] if n != "savkBTC" else sum(L)) / E18 if L else 0.0
            minted[d] = sum(caches.bridge[c].rows[d]["v"].get(n, 0) for c in K.BRIDGED[n]) / E18
        if max(locked.values()) < 1e-6 and max(minted.values()) < 1e-6:
            continue
        # a transfer that is under way at midnight is locked but not yet minted (or the other way round)
        floor = {"USD": 2000, "BTC": 0.05, "ETH": 2}[K.FAMS[f]["unit"]]
        over = [d for d in locked if abs(locked[d] - minted[d]) > max(floor, 0.02 * max(locked[d], minted[d]))]
        rep._add(f"bridge_{n}", f"{n}: tokens locked at home equal the bridged supply on all other chains (30 days, transfers under way allowed)",
                 "fail" if last in over and len(over) > 1 else "warn" if over else "pass", a=round(locked[last], 4), b=round(minted[last], 4), diff_pct=_d(locked[last], minted[last]), tolerance_pct=2,
                 detail=f"days over tolerance: {over[:4]}" if over else "")
    v, why = ext["stellar"]
    L = caches.state["avax"].rows[last]["v"]["avUSD.ls"][2] / E18
    if v is None:
        rep.skipped("bridge_stellar", "savUSD on Stellar", why)
    else:
        rep.reconcile("bridge_stellar", "savUSD on Stellar: tokens locked on Avalanche and Stellar's own supply now", L, v, 5, hard=False)


def _d(a, b):
    m = max(abs(a), abs(b))
    return round(abs(a - b) / m * 100, 4) if m else 0.0


# ---------------------------------------------------------------- publish
def fetch_external(last):
    ts = S.day_start_ts(S.add_days(last, 1)) - 1
    with ThreadPoolExecutor(6) as ex:
        m = {f: ex.submit(Q.metrics, f) for f in FKEYS}
        h = {n: ex.submit(Q.attempt, Q.holder_count, K.token(n)[2], K.token(n)[3]) for n in K.HOLDER_TOKENS}
        px = {u: ex.submit(Q.attempt, lambda k: Q.http_json(f"{K.LLAMA_PRICE}{ts}/coingecko:{k}")["coins"][f"coingecko:{k}"]["price"], k) for u, k in (("BTC", "bitcoin"), ("ETH", "ethereum"))}
        fees, tvl, own = ex.submit(Q.llama_fees), ex.submit(Q.attempt, Q.llama_tvl), ex.submit(Q.attempt, Q.avant_tvl)
        ste, live, ctl = ex.submit(Q.attempt, Q.stellar_supply), ex.submit(collect.live), ex.submit(collect.control)
        return {"metrics": {f: x.result() for f, x in m.items()}, "holders": {n: x.result() for n, x in h.items()}, "px_BTC": px["BTC"].result(), "px_ETH": px["ETH"].result(),
                "fees": fees.result(), "llama_tvl": tvl.result(), "avant_tvl": own.result(), "stellar": ste.result(), "live": live.result(), "control": ctl.result()}


FAM_COLS = ("supply", "senior", "junior", "elsewhere", "vault", "silo", "junior_tokens", "junior_held", "junior_queue", "junior_price", "reserve", "supply_usd", "staked", "rate", "buffer_senior", "buffer_all",
            "first_loss", "yield7", "yield28", "yield30", "junior_yield28", "spread", "mint", "burn", "net_mint", "stake", "unstake", "reward", "net_stake", "holders_base", "holders_senior", "holders_junior",
            "top10_base", "top10_senior", "top10_junior", "w_assets", "w_debt", "w_net", "w_leverage")
KPI = (("supply", False), ("staked", True), ("yield7", True), ("buffer_all", True), ("buffer_senior", True), ("junior", False), ("holders_senior", False), ("holders_base", False), ("reserve", False))


def outputs(caches, fams, px, last, ext, snaps, archives, ver, rep):
    files, start = {}, min(fams["avUSD"]["supply"])
    dates = S.day_range(start, last)
    tvl = {"tvl_" + f: fams[f]["supply_usd"] for f in FKEYS}
    tot, native, flow, price = {}, {"avalanche": {}, "ethereum": {}, "ink": {}}, {}, {}
    key = {"avax": "avalanche", "eth": "ethereum", "ink": "ink"}
    for d in dates:
        tot[d] = sum(x.get(d, 0) for x in tvl.values())
        for f in FKEYS:
            k = key[K.FAMS[f]["chain"]]
            native[k][d] = native[k].get(d, 0) + tvl["tvl_" + f].get(d, 0)
    for f in FKEYS:
        a, b = M.split_change(fams[f]["supply"], px[K.FAMS[f]["unit"]])
        for d in a:
            flow[d], price[d] = flow.get(d, 0) + a[d], price.get(d, 0) + b[d]
    full = {k: {d: x.get(d, 0) for d in dates} for k, x in tvl.items()}
    files["protocol"] = cols({**full, "tvl": tot, **{"tvl_" + k: x for k, x in native.items()}, "flow": {d: flow.get(d, 0) for d in dates}, "price": {d: price.get(d, 0) for d in dates}}, dates, 2)

    fees, total = ext["fees"]
    fd = S.day_range(min(total), last)
    fc = {("fee_" + p): {d: fees.get(p, {}).get(d, 0) for d in fd} for p in ("avUSD", "avBTC", "avETH")}
    fc["fees"] = {d: total.get(d) for d in fd}
    fc["fees30"] = {d: S.window_sum(fc["fees"], d, 30) for d in fd}
    files["fees"] = cols(fc, fd, 2)
    months = sorted({d[:7] for d in fd})
    files["fees"]["monthly"] = [{"month": m, "partial": m == last[:7] and S.add_days(last, 1)[:7] == m, **{p: round(sum(fc["fee_" + p][d] for d in fd if d[:7] == m), 2) for p in ("avUSD", "avBTC", "avETH")},
                                 "total": round(sum(fc["fees"][d] or 0 for d in fd if d[:7] == m), 2)} for m in months]

    bd = S.day_range(K.BRIDGE_START, last)
    where = {k: {} for k in ("avalanche", "ethereum", "base", "monad", "berachain", "sei", "stellar", "other")}
    use = {"total": {}, "morpho": {}, "morpho_pct": {}}
    for d in bd:
        v = caches.state["avax"].rows[d]["v"]
        L, sup = v["avUSD.ls"], v["avUSD.ss"]
        b = {c: caches.bridge[c].rows.get(d, {"v": {}})["v"] for c in caches.bridge}
        # Sei nodes keep no old state: its part is what the shared bridge pool locks minus the copies on every other chain it serves
        sei = max(0, L[0] - sum(b[c].get("savUSD", 0) for c in K.BRIDGED["savUSD"] if c != "sei"))
        parts = {"avalanche": sup - sum(L), "ethereum": b["eth"].get("savUSD", 0), "base": b["base"].get("savUSD", 0), "monad": b["monad"].get("savUSD", 0), "berachain": b["bera"].get("savUSD", 0), "sei": sei, "stellar": L[2]}
        parts["other"] = sup - sum(parts.values())
        for k, x in parts.items():
            where[k][d] = x / E18
        use["total"][d] = sup / E18
        use["morpho"][d] = (b["eth"].get("morpho:savUSD", 0) + b["base"].get("morpho:savUSD", 0)) / E18
        use["morpho_pct"][d] = use["morpho"][d] / use["total"][d] * 100
    files["where"] = cols({**where, **use}, bd, 4)

    pool = caches.pool.rows
    pd = [d for d in S.day_range(K.POOL_START, last)]
    pc = {"price": {}, "avusd_in_pool": {}, "frxusd_in_pool": {}, "pool": {}, "impact10": {}, "impact50": {}}
    for d in pd:
        v = pool[d]["v"]
        if not (v.get("px") and v.get("bal0") and v.get("bal1")):    # created but not funded on both sides yet
            continue
        pc["price"][d], pc["avusd_in_pool"][d], pc["frxusd_in_pool"][d] = v["px"] / E18, v["bal1"] / E18, v["bal0"] / E18
        pc["pool"][d] = (v["bal1"] + v["bal0"]) / E18
        for n in (10, 50):
            if v.get(f"dy{n}"):
                pc[f"impact{n}"][d] = (1 - v[f"dy{n}"] / (n * 1000 * E18)) * 100
    files["peg"] = cols(pc, pd, 6)

    ph = collect.pharaoh_pool(caches.state["avax"].rows[last]["block"])
    over = {"families": {}}
    for f in FKEYS:
        s, c, u = fams[f], K.FAMS[f], K.FAMS[f]["unit"]
        p, snap = px[u], snaps[f]
        sd = snap["as_of"][:10]
        fd2 = S.day_range(min(s["supply"]), last)
        doc = cols({k: s.get(k, {}) for k in FAM_COLS}, fd2)
        wk = ext["weekly"][f]
        doc["weekly"] = {"dates": [r[0] for r in wk], **{k: [None if r[i] is None else round(r[i], 4) for r in wk] for i, k in enumerate(("senior_reported", "senior_onchain", "junior_reported", "junior_onchain"), 1)}}
        hist = [{"as_of": x["as_of"][:10], "assets": x["assets"], "debt": x["debt"], "nav": x["nav"], "leverage": x["assets"] / x["nav"],
                 "supply_usd": s["supply_usd"].get(x["as_of"][:10])} for x in archives[f]]
        res = s["reserve"][last]
        shared = c["reserve"] is None
        on_sd = (s["supply"][sd], s["reserve"][sd], s["junior"][sd], snap["assets"] / p[sd])       # gross figures belong to the snapshot day, so do these
        doc["backing"] = {"as_of": sd, "nav": snap["nav"], "assets": snap["assets"], "debt": snap["debt"], "leverage": round(snap["assets"] / snap["nav"], 4),
                          "supply_usd": round(s["supply_usd"][sd], 2), "nav_cover_pct": round(snap["nav"] / s["supply_usd"][sd] * 100, 3), "ratio_reported": snap["assets_to_debt_pct"], "archive": hist}
        doc["exposure"], doc["verification"] = exposure(snap), ver[f]
        doc["events"] = big_events(f, caches, last)
        doc["stress"] = M.stress((s["supply"][last], res, s["junior"][last]), on_sd)
        doc["layers"] = {"reserve": res, "junior": s["junior"][last], "ahead": s["supply"][last] - res - s["junior"][last], "supply": s["supply"][last], "price": p[last],
                         "on_snapshot": {"supply": on_sd[0], "reserve": on_sd[1], "junior": on_sd[2], "gross": on_sd[3]}, "snapshot_price": p[sd], "reserve_shared": shared,
                         "first_loss_pct": round((res + s["junior"][last]) / s["supply"][last] * 100, 3), "first_loss_gross_pct": round((on_sd[1] + on_sd[2]) / on_sd[3] * 100, 3)}
        doc["junior_place"] = {"found": s["junior_held"][last], "pool": ph["junior_position"] if f == "avUSD" else 0.0, "claim": s["junior"][last]}
        doc["exit"] = {"cooldown_hours": s["cooldown"][last], "silo": s["silo"][last], "junior_queue": s["junior_queue"][last]}
        doc["unit"], doc["names"], doc["chain"], doc["last"] = u, c["names"], CHAIN_NAME[c["chain"]], last
        files[f] = doc
        k = {}
        for name, pts in KPI:
            z = s[name]
            k[name] = {"value": z.get(last), "d7": M.change(z, last, 7, pts), "d30": M.change(z, last, 30, pts), "points": pts}
        over["families"][f] = {"kpis": k, "backing": {x: doc["backing"][x] for x in ("as_of", "nav", "assets", "debt", "leverage", "nav_cover_pct")}, "layers": doc["layers"], "unit": u, "names": c["names"],
                               "chain": doc["chain"], "top_asset": doc["exposure"]["assets"][0], "yield30": s["yield30"].get(last), "verified_pct": ver[f] and ver[f]["verified_pct"], "price": p[last]}
    f30 = files["fees"]["fees30"]
    over["protocol"] = {"tvl": {"value": tot[last], "d7": M.change(tot, last, 7), "d30": M.change(tot, last, 30)},
                        "fees30": {"value": f30[-1], "d7": None if not f30[-8] else (f30[-1] / f30[-8] - 1) * 100, "d30": None if not f30[-31] else (f30[-1] / f30[-31] - 1) * 100},
                        "flow30": sum(flow[d] for d in S.day_range(S.add_days(last, -29), last)), "price30": sum(price[d] for d in S.day_range(S.add_days(last, -29), last))}
    over["cross"] = cross_holdings(snaps, caches, fams["avUSD"]["senior"][last], last)
    over["pharaoh"] = {**ph, "rate": fams["avUSD"]["rate"][last]}
    over["pool"] = {k: files["peg"][k][-1] for k in ("price", "avusd_in_pool", "frxusd_in_pool", "impact10", "impact50")}
    over["formulas"] = M.FORMULAS
    over.update(findings.build(over, files, fams, last))
    files["overview"] = over
    files["control"] = {"checked_at": stamp(), **ext["control"]}
    files["meta"] = {"generated_at": stamp(), "last_complete_day": last, "start": start, "snapshots": {f: snaps[f]["as_of"] for f in FKEYS}, "snapshot_archive_start": min(a[0]["as_of"][:10] for a in archives.values()),
                     "wallet_start": K.WALLET_START, "where_start": K.BRIDGE_START, "pool_start": K.POOL_START}
    return files


def unchanged(files, folder=DATA):
    """True when the published files already say the same. Check times and the live side of the checks do not count as data."""
    if load(os.path.join(folder, "health.json"), {}).get("status") != "ok" or os.path.exists(os.path.join(folder, "validation_failed.json")):
        return False
    skip = ("checked_at", "generated_at")
    for n, x in files.items():
        old, new = load(os.path.join(folder, n + ".json")), json.loads(json.dumps(x))
        if not isinstance(old, dict) or {k: v for k, v in old.items() if k not in skip} != {k: v for k, v in new.items() if k not in skip}:
            return False
    return True


def publish(files, rep):
    stage = os.path.join(DATA, ".staging")
    shutil.rmtree(stage, ignore_errors=True)
    os.makedirs(stage)
    files["validation"] = rep.as_dict()
    s = rep.as_dict()["summary"]
    files["health"] = {"status": "ok", "checked_at": stamp(), "last_success": stamp(), "last_good_day": rep.last_day, "passed": s["pass"], "warnings": s["warn"], "failed_checks": []}
    for n, x in files.items():
        with open(os.path.join(stage, n + ".json"), "w", encoding="utf-8", newline="\n") as f:
            json.dump(x, f, separators=(",", ":") if n not in ("health", "meta", "validation") else None, indent=1 if n in ("health", "meta", "validation") else None, allow_nan=False)
            f.write("\n")
    for n in files:
        os.replace(os.path.join(stage, n + ".json"), os.path.join(DATA, n + ".json"))
    shutil.rmtree(stage, ignore_errors=True)
    bad = os.path.join(DATA, "validation_failed.json")
    if os.path.exists(bad):
        os.remove(bad)


def mark_failed(error, rep=None):
    p = os.path.join(DATA, "health.json")
    h = load(p, {"last_success": None, "last_good_day": None, "passed": 0, "warnings": 0})
    h.update(status="failed", checked_at=stamp(), error=str(error)[:300], failed_checks=[c["id"] for c in rep.checks if c["status"] == "fail"] if rep else [])
    with open(p, "w", encoding="utf-8", newline="\n") as f:
        json.dump(h, f, indent=1)
        f.write("\n")
    if rep:
        with open(os.path.join(DATA, "validation_failed.json"), "w", encoding="utf-8", newline="\n") as f:
            json.dump(rep.as_dict(), f, indent=1)
            f.write("\n")


def run(last=None):
    last = last or os.environ.get("AVANT_LAST_DAY") or S.last_complete_day()
    old = load(os.path.join(DATA, "meta.json"), {}).get("last_complete_day")
    if old and old > last:
        raise RuntimeError(f"refusing to publish {last} over newer data ({old})")
    print("last finished UTC day:", last, flush=True)
    caches = collect.Caches(os.path.join(DATA, "cache"))
    caches.update(last)
    print("external sources", flush=True)
    ext = fetch_external(last)
    px = prices(caches, last)
    fams = {f: family(f, caches, px, last) for f in FKEYS}
    ws = wallet_series(caches, last)
    for f in FKEYS:
        fams[f].update(ws[f])
    snaps, archives, ver = {}, {}, {}
    ext["weekly"] = {}
    for f in FKEYS:
        weekly, snap = ext["metrics"][f]
        old_snaps = Q.archived(os.path.join(DATA, "archive"), f)
        if snap["as_of"][:10] > last:                          # Avant is ahead of our last finished day: use the snapshot before it
            archives[f] = [x for x in old_snaps if x["as_of"][:10] <= last]
            snap = archives[f][-1]
        else:
            archives[f] = [x for x in old_snaps if x["as_of"][:10] != snap["as_of"][:10]] + [snap]
            archives[f].sort(key=lambda x: x["as_of"])
        snaps[f] = snap
        ver[f] = verification(f, snap, caches)
        ext["weekly"][f] = M.weekly_yields(weekly, fams[f]["rate"], fams[f].get("junior_price", {}), last)
    tvl = {"avalanche": {d: fams["avUSD"]["supply_usd"].get(d, 0) + fams["avBTC"]["supply_usd"].get(d, 0) for d in fams["avUSD"]["supply_usd"]}}
    rep = Report(last)
    validate(rep, caches, fams, px, last, ext, ext["live"], snaps, tvl)
    rep.print()
    if rep.failed():
        mark_failed("validation failed", rep)
        print("VALIDATION FAILED: nothing published")
        return 2
    files = outputs(caches, fams, px, last, ext, snaps, archives, ver, rep)
    if unchanged(files):
        print("checked, nothing new since", last)
        return 0
    publish(files, rep)
    for f in FKEYS:                                            # snapshots are archived only together with data that passed
        Q.archive(os.path.join(DATA, "archive"), f, snaps[f])
    print("published", last)
    return 0


def main():
    try:
        return run()
    except Exception as e:  # noqa: BLE001 (whatever goes wrong, the last good data stays and the page says so)
        traceback.print_exc()
        mark_failed(f"{type(e).__name__}: {e}")
        return 1


if __name__ == "__main__":
    sys.exit(main())

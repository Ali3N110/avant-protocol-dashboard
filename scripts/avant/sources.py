"""Off-chain sources. Every response is checked for shape before use; text in them is data and is never acted on."""
import os
import re

from . import config as K, series as S
from .net import FetchError, http_json
from .store import load, save


class ShapeError(RuntimeError):
    pass


def need(ok, what):
    if not ok:
        raise ShapeError(what)


def _num(x, what):
    need(isinstance(x, (int, float)) and not isinstance(x, bool) and x == x, f"{what} is not a number")
    return float(x)


def _label(x):
    return re.sub(r"[^\w .,+/()&$-]", "", str(x))[:40].strip()


def _iso(d, what):
    m = re.fullmatch(r"(\d{2})/(\d{2})/(\d{4})", str(d))
    need(m, f"{what}: unexpected date {str(d)[:20]}")
    return f"{m[3]}-{m[1]}-{m[2]}"


def metrics(fam, raw=None):
    """Avant's own API for one product: weekly yields and the latest transparency snapshot, normalized."""
    c = K.FAMS[fam]
    j = raw or http_json(K.AVANT_METRICS + c["api"])
    try:
        rows, t = j["yieldComparison"]["data"]["all"], j["transparency"]
        sk, jk = c["names"][1].lower(), c["names"][2].lower()
        need(isinstance(rows, list) and rows, "yield rows")
        weekly = []
        for x in rows:
            need(sk in x, f"yield key {sk}")
            weekly.append([_iso(x["date"], "yield"), None if x[sk] is None else _num(x[sk], sk), None if x.get(jk) is None else _num(x[jk], jk)])
        end = t["nav"]["periodEnd"]
        need(re.match(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}", end), "periodEnd")
        snap = {"as_of": end[:19] + "Z", "nav": _num(t["nav"]["netNav"], "netNav"), "assets": _num(t["leverage"]["assetsUsd"], "assetsUsd"),
                "debt": _num(t["leverage"]["liabilitiesUsd"], "liabilitiesUsd"), "assets_to_debt_pct": _num(t["leverage"]["coveragePercent"], "coveragePercent")}
        for part in ("breakdown", "location"):
            snap[part] = [{"category": _label(g["category"]), "name": _label(e["label"]), "value": round(_num(e["value"], part), 2),
                           "chains": {_label(x["name"]): round(_num(x["value"], part), 2) for x in e["chains"]}}
                          for g in t[part]["detailedData"] for e in g["entries"]]
            need(t[part]["updatedAtIso"][:10] == end[:10], f"{part} and NAV have different dates")
    except (KeyError, TypeError, IndexError) as e:
        raise ShapeError(f"{fam}: {type(e).__name__} {e}") from None
    return sorted(weekly), snap


def archive(root, fam, snap):
    """Keep every new snapshot under its own date. An existing file is only replaced when Avant changed the same date's figures."""
    p = os.path.join(root, fam, snap["as_of"][:10] + ".json")
    old = load(p)
    if old != snap:
        if old:
            save(p.replace(".json", ".revised.json"), old, indent=1)
        save(p, snap, indent=1)
    return archived(root, fam)


def archived(root, fam):
    d = os.path.join(root, fam)
    return [load(os.path.join(d, f)) for f in sorted(os.listdir(d)) if re.fullmatch(r"\d{4}-\d{2}-\d{2}\.json", f)] if os.path.isdir(d) else []


def llama_fees():
    """{product: {day: usd}} from DefiLlama's breakdown. The unfinished day is cut by the caller."""
    j, out = http_json(K.LLAMA_FEES), {}
    need(isinstance(j.get("totalDataChartBreakdown"), list) and j["totalDataChartBreakdown"], "fees breakdown")
    for ts, chains in j["totalDataChartBreakdown"]:
        for prods in chains.values():
            for name, v in prods.items():
                p = _label(name).replace("Avant ", "")
                out.setdefault(p, {})[S.utc_day(ts)] = out.get(p, {}).get(S.utc_day(ts), 0) + _num(v, "fee")
    total = {S.utc_day(ts): _num(v, "fee") for ts, v in j["totalDataChart"]}
    return out, total


def llama_tvl():
    """{chain: {day: usd}} (last point of each day) and the current values."""
    j, out = http_json(K.LLAMA_TVL, timeout=90), {}
    for chain, x in j["chainTvls"].items():
        if "-" not in chain and chain not in ("borrowed", "staking", "pool2"):
            out[chain] = {S.utc_day(p["date"]): _num(p["totalLiquidityUSD"], "tvl") for p in x["tvl"]}
    need("Avalanche" in out, "Avalanche TVL")
    return out, {k: _num(v, "tvl") for k, v in j["currentChainTvls"].items() if "-" not in k}


def avant_tvl():
    v = _num(http_json(K.AVANT_TVL), "Avant TVL")
    need(1e6 < v < 1e10, f"Avant TVL out of range: {v}")
    return v


def holder_count(chain, token):
    """Current holder count from an explorer."""
    if chain == "ink":
        return int(http_json(f"{K.BLOCKSCOUT['ink']}/api/v2/tokens/{token}", kind="blockscout")["holders_count"])
    return int(http_json(K.ROUTESCAN_HOLDERS.format(id=K.CHAINS[chain]["id"], token=token), kind="routescan")["count"])


def stellar_supply():
    r = http_json(K.HORIZON)["_embedded"]["records"][0]
    return sum(float(v) for v in r["balances"].values()) + sum(float(r.get(k) or 0) for k in ("claimable_balances_amount", "liquidity_pools_amount", "contracts_amount"))


def attempt(fn, *a):
    """(value, None) or (None, reason): for sources whose absence is reported, not fatal."""
    try:
        return fn(*a), None
    except (FetchError, ShapeError, KeyError, TypeError, ValueError, IndexError) as e:
        return None, f"{type(e).__name__}: {str(e)[:140]}"
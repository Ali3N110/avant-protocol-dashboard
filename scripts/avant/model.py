"""Pure functions: from raw contract reads to the published figures. No network here, so tests can cover all of it.

Every ratio the page shows is defined once, in FORMULAS, and the page prints that text next to the number.
"""
from . import config as K, series as S

E18 = 10 ** 18
FORMULAS = {
    "staked": "Senior vault assets / base token supply",
    "junior_value": "Junior token supply x junior price from the PriceStorage contract",
    "buffer_senior": "Junior value / senior vault assets",
    "buffer_all": "Junior value / (base token supply - junior value)",
    "first_loss": "(Reserve fund + junior value) / base token supply",
    "first_loss_gross": "(Reserve fund + junior value) / reported gross assets, all on the snapshot date",
    "rate": "totalAssets / totalSupply of the senior vault",
    "yield7": "(rate today / rate 7 days earlier) ^ (365 / 7) - 1",
    "leverage": "Reported gross assets / reported net NAV",
    "nav_cover": "Reported net NAV / (base token supply x price) on the snapshot date",
}


def family_series(f, rows, px):
    """rows: {day: raw state}; px: {day: USD price of the unit}. Returns {column: {day: value}} in token units unless named _usd."""
    out, p = {}, f + "."

    def put(k, d, v):
        out.setdefault(k, {})[d] = v
    for d in sorted(rows):
        v = rows[d]["v"]
        g = lambda k: v.get(p + k, 0) / E18                    # noqa: E731
        lst = lambda k: sum(v.get(p + k, [])) / E18            # noqa: E731
        bs = g("bs")
        if not bs:
            continue
        ss, sa, js, jp = g("ss"), g("sa"), g("js"), g("jp")
        rate, jv = sa / ss if ss else None, js * jp
        rv = g("rb") + g("rs") * (rate or 0)
        vault, silo = g("sb"), g("si")
        elsewhere = bs - vault - silo
        for k, x in (("supply", bs), ("senior", sa), ("senior_tokens", ss), ("unvested", g("un")), ("vault", vault), ("silo", silo), ("junior_tokens", js),
                     ("junior", jv), ("elsewhere", elsewhere), ("junior_held", lst("jw")), ("junior_queue", lst("jq") * jp), ("reserve", rv),
                     ("lock_base", lst("lb")), ("lock_senior", lst("ls")), ("lock_junior", lst("lj")), ("supply_usd", bs * px[d])):
            put(k, d, x)
        put("staked", d, sa / bs * 100)
        if rate:
            put("rate", d, rate)
        if jp and js:
            put("junior_price", d, jp)
            if sa:
                put("buffer_senior", d, jv / sa * 100)
            if bs > jv:
                put("buffer_all", d, jv / (bs - jv) * 100)
        put("first_loss", d, (rv + jv) / bs * 100)
        put("cooldown", d, v.get(p + "cd", 0) / 3600)
    return out


def growth(s, days, end=None):
    """Annualized compound growth of a rate series over `days`, for each day (or for one day)."""
    def at(d):
        a, b = s.get(S.add_days(d, -days)), s.get(d)
        return ((b / a) ** (365 / days) - 1) * 100 if a and b else None
    return at(end) if end else {d: at(d) for d in s if at(d) is not None}


def released_yield(reward, unvested, senior, end, days=30):
    """Simple annualized yield from the rewards released to stakers, in percent.
    A reward paid into the vault is released over the next hours, so a day's release is what was paid in plus what was still
    locked the evening before, minus what is still locked now. Each release is divided by the vault assets of the evening before.
    Counting a reward on the day it is paid goes wrong when a large stake arrives between the payment and the release."""
    t = 0.0
    for d in S.day_range(S.add_days(end, 1 - days), end):
        p = S.add_days(d, -1)
        if senior.get(p):
            t += (reward.get(d, 0) + unvested.get(p, 0) - unvested.get(d, 0)) / senior[p]
    return t * 365 / days * 100


def weekly_yields(reported, rate, jprice, last):
    """Avant's weekly figures next to the same week recomputed onchain. Senior: the 7 days that start on the epoch date.
    Junior: the 7 days that end on the epoch date, because junior yield is paid once at the end of the week."""
    rows = []
    for d, s, j in reported:
        a, b = S.add_days(d, -1), S.add_days(d, 6)
        on_s = ((rate[b] / rate[a]) ** (365 / 7) - 1) * 100 if b <= last and rate.get(a) and rate.get(b) else None
        pa, pb = jprice.get(S.add_days(d, -7)), jprice.get(d)
        on_j = ((pb / pa) ** (365 / 7) - 1) * 100 if pa and pb and pb != pa else None
        rows.append([d, s, on_s, j, on_j])
    return rows


def split_change(tokens, px):
    """Daily USD change of a holding split into token flow and price move: flow = change in tokens x today's price, price = the rest."""
    flow, price = {}, {}
    days = sorted(tokens)
    for a, b in zip(days, days[1:]):
        flow[b] = (tokens[b] - tokens[a]) * px[b]
        price[b] = tokens[a] * (px[b] - px[a])
    return flow, price


def waterfall(loss, reserve, junior, supply):
    """Who absorbs a loss (all in the same unit): reserve fund, then junior, then senior and base tokens together.
    A loss larger than every claim leaves a rest that falls on the lenders ("beyond")."""
    r = min(loss, reserve)
    j = min(loss - r, junior)
    s = min(loss, supply) - r - j
    ahead = supply - reserve - junior                          # reserve and junior claims are base tokens too
    return {"loss": loss, "reserve": r, "junior": j, "senior": s, "beyond": max(loss - supply, 0.0), "junior_pct": j / junior * 100 if junior else None, "senior_pct": s / ahead * 100 if ahead > 0 else None}


def stress(now, snapshot, shocks=(1, 2, 5, 10, 15)):
    """now: (supply, reserve, junior) on the last day; the loss is a share of net backing (= base token supply).
    snapshot: (supply, reserve, junior, gross assets) on the snapshot day; the loss is a share of gross assets with debt unchanged."""
    s, r, j = now
    out = {"net": [{"shock": x, **waterfall(s * x / 100, r, j, s)} for x in shocks]}
    s, r, j, gross = snapshot
    out["gross"] = [{"shock": x, **waterfall(gross * x / 100, r, j, s)} for x in shocks]
    return out

def change(s, d, days, points=False):
    a, b = s.get(S.add_days(d, -days)), s.get(d)
    if a is None or b is None or (not points and not a):
        return None
    return b - a if points else (b - a) / abs(a) * 100
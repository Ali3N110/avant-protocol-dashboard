"""Sentences for the top of the page. Wording follows the data; it describes levels and changes and never gives causes or a verdict on safety."""
MON = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


def money(v):
    a, s = abs(v), "-" if v < 0 else ""
    return s + (f"${a / 1e9:.2f}B" if a >= 999.95e6 else f"${a / 1e6:.1f}M" if a >= 1e6 else f"${a / 1e3:.0f}K" if a >= 1e3 else f"${a:.0f}")


def units(v, unit):
    if unit == "USD":
        return money(v)
    a = f"{v:,.0f}" if abs(v) >= 1000 else f"{v:,.1f}" if abs(v) >= 100 else f"{v:,.2f}"
    return f"{a} {unit}"


def day(d):
    return f"{MON[int(d[5:7]) - 1]} {int(d[8:10])}, {d[:4]}"


def pct(v):
    return f"{v:.1f}%"


def move(now, before, eps=0.05, digits=1):
    """', up from 12.1% 30 days earlier' for values that are already percentages."""
    if before is None:
        return ""
    if abs(now - before) < eps:
        return ", unchanged from 30 days earlier"
    return f", {'up' if now > before else 'down'} from {before:.{digits}f}% 30 days earlier"


def headline(f):
    """f: one family of overview.json. Returns (verdict, sentence)."""
    x, b, (base, senior, junior) = f["layers"], f["backing"], f["names"]
    first = x["reserve"] + x["junior"]
    who = f"The {junior} tranche" if x["reserve_shared"] or x["reserve"] <= 0 else f"Avant's reserve fund and the {junior} tranche"
    verdict = f"The first-loss cushion is {pct(x['first_loss_pct'])} of {base}"
    grown = x["supply"] / x["on_snapshot"]["supply"] - 1            # since the snapshot: a large change makes the gross figures stale
    if abs(grown) <= 0.1:
        verdict += f", but only {pct(x['first_loss_gross_pct'])} of the assets it runs" if x["first_loss_gross_pct"] < x["first_loss_pct"] / 2 else f" and {pct(x['first_loss_gross_pct'])} of the assets it runs"
    s = (f"{base} is backed by DeFi strategies that borrow. Avant reports {money(b['assets'])} of assets, {money(b['debt'])} of debt and {money(b['nav'])} net on {day(b['as_of'])}, "
         f"which is {b['leverage']:.1f}x leverage. {who} would take the first {units(first, f['unit'])} of losses before {senior} and {base} holders.")
    if abs(grown) > 0.1:
        s += f" {base} supply has {'grown' if grown > 0 else 'fallen'} by {abs(grown) * 100:,.0f}% since that snapshot, so the reported figures no longer describe today's size."
    return verdict, s


def build(over, files, fams, last):
    """Returns {"findings": [...]} and adds a verdict and a sentence to every family."""
    for f in over["families"].values():
        f["verdict"], f["sentence"] = headline(f)
    u, s = over["families"]["avUSD"], fams["avUSD"]
    b, k, out = u["backing"], u["kpis"], []

    j = k["junior"]
    ago = None if j["d30"] is None else j["value"] / (1 + j["d30"] / 100)
    text = f"Junior capital is worth {money(j['value'])}"
    if ago and abs(j["d30"]) >= 0.1:
        text += f", {'up' if j['d30'] > 0 else 'down'} from {money(ago)} 30 days earlier"
    p = k["buffer_senior"]
    text += f". That is {pct(p['value'])} of savUSD assets{move(p['value'], None if p['d30'] is None else p['value'] - p['d30'])}."
    out.append({"title": "The junior buffer", "text": text, "source": "onchain"})

    v = files["avUSD"]["verification"]
    text = f"Avant reports {money(b['nav'])} of net assets against {money(files['avUSD']['backing']['supply_usd'])} of avUSD on {day(b['as_of'])} ({pct(b['nav_cover_pct'])})."
    if v:
        text += f" Reading the published wallets at the end of the same day confirms {money(v['verified'])}, or {pct(v['verified_pct'])}. The rest was not readable here, which is not proof of a shortfall."
    out.append({"title": "Backing", "text": text, "source": "mixed"})

    big = files["avUSD"]["exposure"]["assets"][0]
    c = over["cross"]
    out.append({"title": "Concentration", "text": f"{big['name']} makes up {big['pct']:.0f}% of the reported gross assets. Avant's own ETH and BTC products report holding {money(c['reported'])} of savUSD, "
                f"equal to {c['pct']:.0f}% of savUSD assets, so the products are linked.", "source": "reported"})

    y, y28, j28 = s["yield30"].get(last), s["yield28"].get(last), s["junior_yield28"].get(last)
    from .series import add_days
    if y is not None:
        prev = s["yield30"].get(add_days(last, -30))
        text = f"savUSD earned {y:.2f}% a year over the last 30 days, measured from the vault rate{move(y, prev, digits=2)}."
        if j28 is not None and y28 is not None:
            text += f" Over 28 days avUSDx earned {j28:.2f}% and savUSD {y28:.2f}%, so taking the first loss paid {abs(j28 - y28):.1f} points {'more' if j28 >= y28 else 'less'}."
        out.append({"title": "Yield", "text": text, "source": "onchain"})
    return {"findings": out}
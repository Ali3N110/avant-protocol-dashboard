"""Open the site in headless Chrome and confirm every chart, table and block draws, for every product and range.

Serves the repo on localhost, loads index.html with ?render=all (no lazy loading) for each
view, and reads the rendered DOM. Fails if any chart card shows an error or never draws.
No dependencies beyond Python and a Chrome/Chromium/Edge binary.

Usage: python scripts/check_render.py [--browser PATH]
"""
import argparse
import functools
import http.server
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VIEWS = [("avUSD all", "range=0"), ("avUSD 1Y", "range=365"), ("avUSD 90D", "range=90"), ("avUSD 30D", "range=30"), ("avUSD 7D", "range=7"),
         ("avBTC all", "p=avBTC&range=0"), ("avETH all", "p=avETH&range=0"), ("avkBTC all", "p=avkBTC&range=0"), ("avkBTC 7D", "p=avkBTC&range=7")]
CANDIDATES = ["google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "chrome", "msedge",
              r"C:\Program Files\Google\Chrome\Application\chrome.exe",
              r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
              r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"]


def find_browser(explicit):
    for c in ([explicit] if explicit else []) + CANDIDATES:
        p = shutil.which(c) or (c if os.path.isfile(c) else None)
        if p:
            return p
    sys.exit("no Chrome/Chromium/Edge found; pass --browser")


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


def dump(browser, url):
    with tempfile.TemporaryDirectory() as prof:
        r = subprocess.run([browser, "--headless=new", "--disable-gpu", "--no-sandbox", "--no-first-run",
                            f"--user-data-dir={prof}", "--window-size=1280,900",
                            "--virtual-time-budget=30000", "--dump-dom", url],
                           capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180)
    return r.stdout


# Blocks that must be filled from the data.
BLOCKS = [("kpis", r'id="kpis"[^>]*>\s*<div class="kpi">'), ("findings", r'id="findings"[^>]*>\s*<li>'), ("products", r'id="products"[^>]*>.*?<td>Supply</td>'),
          ("ladder", r'id="ladder"[^>]*>\s*<div class="whole">'), ("facts", r'id="control-facts"[^>]*>\s*<li>')] + [
    (t, rf'id="{t}"[^>]*>\s*<div class="card[^"]*"><div class="scroll">(<table>|<details>)') for t in
    ("t-stress-net", "t-stress-gross", "t-backing", "t-archive", "t-verify", "t-positions", "t-assets", "t-debts", "t-protocols", "t-chains", "t-change", "t-events", "t-exit",
     "t-junior", "t-cross", "t-months", "t-control", "checks")]

def check(dom):
    cards = re.findall(r'<article class="card[^"]*" id="c-(\w+)">(.*?)</article>', dom, re.S)
    drawn, nodata, failed, stuck = [], [], [], []
    for cid, html in cards:
        if "chart-error" in html:
            failed.append(cid)
        elif 'class="uplot' in html:
            drawn.append(cid)
        elif "No data in this range" in html:
            nodata.append(cid)
        else:
            stuck.append(cid)
    return cards, drawn, nodata, failed, stuck


def one(browser, port, view, again=True):
    dom = dump(browser, f"http://127.0.0.1:{port}/?render=all&{view[1]}")
    empty = [b for b, pat in BLOCKS if not re.search(pat, dom, re.S)]
    odd = re.findall(r">[^<>]*\b(?:NaN|undefined|null|Infinity)\b[^<>]*<", re.sub(r"<script.*?</script>", "", dom, flags=re.S))
    r = check(dom)
    if again and (not r[0] or r[4] or empty) and not r[3]:       # the browser itself stopped early on a busy machine: one more try
        return one(browser, port, view, False)
    return r, empty, odd[:3]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--browser")
    args = ap.parse_args()
    browser = find_browser(args.browser)
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=ROOT))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    port, bad = srv.server_address[1], False
    try:
        with ThreadPoolExecutor(2) as ex:
            for (name, _), ((cards, drawn, nodata, failed, stuck), empty, odd) in zip(VIEWS, ex.map(lambda v: one(browser, port, v), VIEWS)):
                ok = cards and not failed and not stuck and not empty and not odd
                bad |= not ok
                print(f"{'PASS' if ok else 'FAIL'}  {name:12} {len(drawn)}/{len(cards)} drawn"
                      + (f", no data in range: {','.join(nodata)}" if nodata else "") + (f", ERROR: {','.join(failed)}" if failed else "") + (f", never drew: {','.join(stuck)}" if stuck else "")
                      + (f", empty blocks: {','.join(empty)}" if empty else "") + (f", broken text: {odd}" if odd else "") + ("" if cards else " (page did not build any chart card)"))
    finally:
        srv.shutdown()
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
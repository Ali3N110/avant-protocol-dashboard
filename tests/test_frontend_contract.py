"""The published JSON must hold every column the page reads, day by day, and the parts must add up to the totals.

Also: every chart placed in index.html is defined, every defined chart is placed, and no long dashes or judgement words reach the page.
"""
import json
import os
import re
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FAMS = ("avUSD", "avBTC", "avETH", "avkBTC")


def read(*p):
    with open(os.path.join(ROOT, *p), encoding="utf-8") as f:
        return f.read()


def data(name, cache={}):  # noqa: B006
    if name not in cache:
        cache[name] = json.loads(read("data", name + ".json"))
    return cache[name]


def charts():
    src = read("assets", "charts.js")
    return json.loads(src[src.index("window.CHARTS =") + len("window.CHARTS ="):].strip().rstrip(";"))


def blocks():
    """(chart id, definition, file name, data block) for every product a chart can show."""
    for cid, c in charts().items():
        for n in FAMS if c["file"] == "@" else (c["file"],):
            f = data(n)
            yield cid, c, n, f.get(c["path"]) if c.get("path") else f


class FrontendContract(unittest.TestCase):
    def test_every_column_exists_and_has_every_day(self):
        problems = []
        for cid, c, n, b in blocks():
            if not b or "dates" not in b:
                problems.append(f"{cid}/{n}: block missing")
                continue
            keys = {s[0] for v in c["views"] for s in v["series"]} | {v["total"] for v in c["views"] if v.get("total")}
            problems += [f"{cid}/{n}: column '{k}' missing or wrong length" for k in keys if len(b.get(k, [])) != len(b["dates"])]
        self.assertEqual(problems, [], "\n" + "\n".join(problems))

    def test_stacks_add_up_to_their_total(self):
        for cid, c, n, b in blocks():
            for v in c["views"]:
                if v["type"] != "stack":
                    continue
                for i, d in enumerate(b["dates"]):
                    t = b[v["total"]][i] or 0
                    s = sum(b[k[0]][i] or 0 for k in v["series"])
                    self.assertAlmostEqual(s, t, delta=max(0.001, abs(t) * 2e-3 if cid == "fees" else abs(t) * 1e-6), msg=f"{cid}/{n} {v.get('id', '')} {d}")

    def test_every_chart_says_where_it_comes_from(self):
        for cid, c in charts().items():
            self.assertIn(c["from"], ("onchain", "reported", "llama", "mixed"), cid)
            self.assertTrue(c["def"] and c["src"], cid)

    def test_page_places_every_chart_once(self):
        placed = re.findall(r'data-chart="(\w+)"', read("index.html"))
        self.assertEqual(len(placed), len(set(placed)))
        self.assertEqual(set(placed), set(charts()))

    def test_sections_load_the_files_their_charts_need(self):
        c = charts()
        for files, body in re.findall(r'<section id="\w+" class="sec" data-files="([^"]+)"(.*?)</section>', read("index.html"), re.S):
            for cid in re.findall(r'data-chart="(\w+)"', body):
                self.assertIn(c[cid]["file"], files.split(","), cid)

    def test_all_files_end_on_the_same_day(self):
        m = data("meta")
        for n in (*FAMS, "protocol", "fees", "where", "peg"):
            self.assertEqual(data(n)["dates"][-1], m["last_complete_day"], n)

    def test_plain_text(self):
        text = read("index.html") + read("assets", "app.js") + read("assets", "charts.js") + read("README.md") + json.dumps(data("overview"), ensure_ascii=False)
        self.assertNotRegex(text, "[\u2013\u2014]")
        self.assertNotRegex(text.lower(), r"\b(unsafe|solvent|insolvent|insolvency|guaranteed returns?)\b")

    def test_overview(self):
        o = data("overview")
        self.assertIn(len(o["findings"]), (3, 4))
        for f in FAMS:
            x = o["families"][f]
            self.assertTrue(x["verdict"] and x["sentence"])
            self.assertGreater(x["layers"]["supply"], 0)
            b = x["backing"]
            self.assertAlmostEqual(b["assets"] - b["debt"], b["nav"], delta=b["nav"] * 0.002)

    def test_stress_rows_add_up(self):
        for f in FAMS:
            for rows in data(f)["stress"].values():
                self.assertEqual([r["shock"] for r in rows], [1, 2, 5, 10, 15])
                for r in rows:
                    self.assertAlmostEqual(r["reserve"] + r["junior"] + r["senior"] + r["beyond"], r["loss"], delta=max(1e-6, r["loss"] * 1e-9))


if __name__ == "__main__":
    unittest.main()
"""Unit tests for the parts that turn raw reads into published figures. No network."""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
from avant import config as K, evm, findings, model as M, replay, series as S, sources as Q  # noqa: E402
from avant.store import DayFile  # noqa: E402
from avant.validate import Report  # noqa: E402

E = 10 ** 18


def state(**kw):
    v = {"avUSD.bs": 1000 * E, "avUSD.ss": 500 * E, "avUSD.sa": 600 * E, "avUSD.sb": 601 * E, "avUSD.un": 1 * E, "avUSD.cd": 86400, "avUSD.js": 100 * E, "avUSD.jp": 13 * E // 10,
         "avUSD.si": 20 * E, "avUSD.rb": 4 * E, "avUSD.rs": 5 * E, "avUSD.jq": [0, 2 * E], "avUSD.jw": [60 * E], "avUSD.lb": [0], "avUSD.ls": [1, 2, 3], "avUSD.lj": [0]}
    v.update({"avUSD." + k: x for k, x in kw.items()})
    return {"v": v}


class Evm(unittest.TestCase):
    def test_keccak_and_selectors(self):
        self.assertEqual(evm.keccak(b"").hex(), "c5d2460186f7233c927e7db2dcc703c0e500b653ca82273b7bfad8045d85a470")
        self.assertEqual(evm.sel("totalSupply()"), "18160ddd")
        self.assertEqual(evm.sel("balanceOf(address)"), "70a08231")
        self.assertEqual(evm.topic("Transfer(address,address,uint256)"), "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef")

    def test_words(self):
        h = "0x" + format(5, "064x") + format(7, "064x")
        self.assertEqual((evm.u(h), evm.u(h, 1), evm.u(h, 2), evm.u(None)), (5, 7, None, None))


class Tranches(unittest.TestCase):
    def test_every_ratio(self):
        s = M.family_series("avUSD", {"2026-01-01": state()}, {"2026-01-01": 1.0})
        g = lambda k: s[k]["2026-01-01"]  # noqa: E731
        self.assertAlmostEqual(g("rate"), 1.2)
        self.assertAlmostEqual(g("junior"), 130)
        self.assertAlmostEqual(g("buffer_senior"), 130 / 600 * 100)
        self.assertAlmostEqual(g("buffer_all"), 130 / 870 * 100)
        self.assertAlmostEqual(g("reserve"), 4 + 5 * 1.2)
        self.assertAlmostEqual(g("first_loss"), (10 + 130) / 1000 * 100)
        self.assertAlmostEqual(g("staked"), 60)
        self.assertAlmostEqual(g("junior_queue"), 2.6)
        self.assertAlmostEqual(g("elsewhere") + g("silo") + g("vault"), 1000)

    def test_no_junior_yet(self):
        s = M.family_series("avUSD", {"2026-01-01": state(js=0, jp=0)}, {"2026-01-01": 1.0})
        self.assertNotIn("junior_price", s)
        self.assertNotIn("buffer_senior", s)


class Stress(unittest.TestCase):
    def test_order_of_losses(self):
        w = M.waterfall(5, 10, 130, 1000)
        self.assertEqual((w["reserve"], w["junior"], w["senior"]), (5, 0, 0))
        w = M.waterfall(100, 10, 130, 1000)
        self.assertEqual((w["reserve"], w["junior"], w["senior"]), (10, 90, 0))
        w = M.waterfall(200, 10, 130, 1000)
        self.assertEqual((w["reserve"], w["junior"], w["senior"]), (10, 130, 60))
        self.assertAlmostEqual(w["senior_pct"], 60 / 860 * 100)
        self.assertAlmostEqual(w["reserve"] + w["junior"] + w["senior"], w["loss"])

    def test_gross_loss_beyond_all_claims_falls_on_lenders(self):
        t = M.stress((1000, 10, 130), (1000, 10, 130, 8000))
        self.assertAlmostEqual(t["net"][3]["loss"], 100)
        self.assertAlmostEqual(t["gross"][0]["loss"], 80)
        last = t["gross"][-1]
        self.assertAlmostEqual(last["loss"], 1200)
        self.assertAlmostEqual(last["beyond"], 200)
        self.assertAlmostEqual(last["reserve"] + last["junior"] + last["senior"], 1000)
        self.assertAlmostEqual(last["senior_pct"], 100)


class Publish(unittest.TestCase):
    def test_only_new_data_is_published(self):
        import json
        from avant.build import unchanged
        with tempfile.TemporaryDirectory() as d:
            def put(n, x):
                with open(os.path.join(d, n + ".json"), "w", encoding="utf-8") as f:
                    json.dump(x, f)
            put("health", {"status": "ok"})
            put("meta", {"generated_at": "a", "day": 1})
            self.assertTrue(unchanged({"meta": {"generated_at": "b", "day": 1}}, d))
            self.assertFalse(unchanged({"meta": {"generated_at": "b", "day": 2}}, d))
            self.assertFalse(unchanged({"meta": {"generated_at": "b", "day": 1}, "new": {}}, d))
            put("health", {"status": "failed"})
            self.assertFalse(unchanged({"meta": {"generated_at": "b", "day": 1}}, d))


class Yields(unittest.TestCase):
    def test_growth(self):
        s = {"2026-01-01": 1.0, "2026-01-08": 1.002}
        self.assertAlmostEqual(M.growth(s, 7, "2026-01-08"), (1.002 ** (365 / 7) - 1) * 100)
        self.assertIsNone(M.growth(s, 7, "2026-01-01"))

    def test_reward_counts_when_released(self):
        # a vault of 25 grows to 216 on the last day, just after a large reward is paid in that is still locked at midnight
        days = S.day_range("2026-01-01", "2026-01-31")
        last = days[-1]
        reward = {d: 0.0015 for d in days}
        unvested = {d: 0.0015 for d in days}
        senior = {d: 25.0 for d in days}
        plain = 0.0015 / 25 * 365 * 100
        self.assertAlmostEqual(M.released_yield(reward, unvested, senior, last), plain)
        reward[last] = unvested[last] = 0.0135
        senior[last] = 216.0
        self.assertAlmostEqual(M.released_yield(reward, unvested, senior, last), plain)
        reward[days[10]] += 0.01                               # a reward that never reaches the rate must still show up
        self.assertGreater(M.released_yield(reward, unvested, senior, last), plain * 1.08)

    def test_week_alignment(self):
        days = S.day_range("2026-01-01", "2026-01-31")
        rate = {d: 1 + 0.001 * i for i, d in enumerate(days)}
        price = {d: 1.0 if d < "2026-01-15" else 1.003 for d in days}
        r = M.weekly_yields([["2026-01-15", 5.0, 9.0], ["2026-01-29", 5.0, 9.0]], rate, price, "2026-01-31")
        self.assertAlmostEqual(r[0][2], ((rate["2026-01-21"] / rate["2026-01-14"]) ** (365 / 7) - 1) * 100)
        self.assertAlmostEqual(r[0][4], (1.003 ** (365 / 7) - 1) * 100)
        self.assertIsNone(r[1][2])                             # the week is not over yet
        self.assertIsNone(r[1][4])                             # no price update in that week

    def test_flow_and_price_add_up(self):
        tok, px = {"2026-01-01": 10, "2026-01-02": 12}, {"2026-01-01": 100, "2026-01-02": 90}
        f, p = M.split_change(tok, px)
        self.assertAlmostEqual(f["2026-01-02"] + p["2026-01-02"], 12 * 90 - 10 * 100)
        self.assertAlmostEqual(f["2026-01-02"], 180)


class Sources(unittest.TestCase):
    RAW = {"yieldComparison": {"data": {"all": [{"date": "12/10/2026", "savusd": 7, "avusdx": None}, {"date": "12/17/2026", "savusd": 8.0, "avusdx": 12.0}]}},
           "transparency": {"nav": {"netNav": 100.0, "periodEnd": "2026-12-22T23:59:59.000Z"}, "leverage": {"assetsUsd": 800.0, "liabilitiesUsd": 700.0, "coveragePercent": 114.3},
                            "breakdown": {"updatedAtIso": "2026-12-22T00:00:00Z", "detailedData": [{"category": "Stables", "entries": [{"label": "USDe<script>", "value": 800, "chains": [{"name": "Ink", "value": 800}]}]}]},
                            "location": {"updatedAtIso": "2026-12-22T00:00:00Z", "detailedData": [{"category": "Lending", "entries": [{"label": "Aave", "value": 100, "chains": []}]}]}}}

    def test_shape(self):
        w, s = Q.metrics("avUSD", self.RAW)
        self.assertEqual(w, [["2026-12-10", 7.0, None], ["2026-12-17", 8.0, 12.0]])
        self.assertEqual((s["as_of"], s["nav"]), ("2026-12-22T23:59:59Z", 100.0))
        self.assertNotIn("<", s["breakdown"][0]["name"])

    def test_changed_shape_is_refused(self):
        bad = {**self.RAW, "transparency": {}}
        with self.assertRaises(Q.ShapeError):
            Q.metrics("avUSD", bad)

    def test_archive_keeps_every_date(self):
        with tempfile.TemporaryDirectory() as d:
            _, s = Q.metrics("avUSD", self.RAW)
            Q.archive(d, "avUSD", s)
            a = Q.archive(d, "avUSD", {**s, "as_of": "2026-12-29T23:59:59Z", "nav": 101.0})
            self.assertEqual([x["nav"] for x in a], [100.0, 101.0])


class Replay(unittest.TestCase):
    def test_tokens_have_unique_addresses(self):
        a = [c[k] for c in K.FAMS.values() for k in ("base", "senior", "junior")]
        self.assertEqual(len(a), len(set(a)))
        self.assertTrue(all(x == x.lower() and len(x) == 42 for x in a))
        self.assertEqual({x[1] for x in replay.tokens_of("avax")}, {K.FAMS[f][k] for f in ("avUSD", "avBTC") for k in ("base", "senior", "junior")})


class Text(unittest.TestCase):
    FAM = {"layers": {"reserve": 1e6, "junior": 13e6, "first_loss_pct": 15.8, "first_loss_gross_pct": 1.9, "reserve_shared": False, "supply": 89e6, "on_snapshot": {"supply": 89e6}},
           "backing": {"as_of": "2026-12-22", "assets": 742e6, "debt": 652e6, "nav": 90e6, "leverage": 8.24}, "names": ["avUSD", "savUSD", "avUSDx"], "unit": "USD"}

    def test_headline(self):
        v, s = findings.headline(self.FAM)
        self.assertEqual(v, "The first-loss cushion is 15.8% of avUSD, but only 1.9% of the assets it runs")
        self.assertIn("first $14.0M of losses", s)
        self.assertIn("$742.0M of assets, $652.0M of debt and $90.0M net on Dec 22, 2026", s)

    def test_stale_snapshot_is_said(self):
        f = {**self.FAM, "layers": {**self.FAM["layers"], "supply": 500e6}}
        v, s = findings.headline(f)
        self.assertEqual(v, "The first-loss cushion is 15.8% of avUSD")
        self.assertIn("grown by 462% since that snapshot", s)

    def test_direction_follows_the_data(self):
        self.assertIn("up from 10.0%", findings.move(12, 10))
        self.assertIn("down from 12.0%", findings.move(10, 12))
        self.assertIn("unchanged", findings.move(10, 10.01))

    def test_no_judgement_words(self):
        v, s = findings.headline(self.FAM)
        self.assertNotRegex((v + s).lower(), r"\b(safe|unsafe|solvent|insolvent|risky|guaranteed)\b")


class Checks(unittest.TestCase):
    def test_report(self):
        r = Report("2026-12-22")
        r.reconcile("a", "a", 100, 101, 2)
        self.assertFalse(r.failed())
        r.reconcile("b", "b", 100, 120, 2)
        self.assertTrue(r.failed())

    def test_recent_jump_blocks(self):
        r = Report("2026-12-22")
        r.flag_jumps("x", {"2026-12-20": 1.0, "2026-12-21": 50.0})
        self.assertTrue(r.failed())

    def test_dayfile_resumes(self):
        with tempfile.TemporaryDirectory() as d:
            DayFile(d).fill(["2026-01-31", "2026-02-01"], lambda x: {"d": x, "v": 1}, log=lambda *a, **k: None)
            seen = []
            DayFile(d).fill(["2026-01-31", "2026-02-01", "2026-02-02"], lambda x: seen.append(x) or {"d": x, "v": 2}, log=lambda *a, **k: None)
            self.assertEqual(seen, ["2026-02-02"])


if __name__ == "__main__":
    unittest.main()

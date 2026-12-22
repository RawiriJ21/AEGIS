"""Checks for the offline relative-strength comparison using generated data."""
from contextlib import redirect_stderr, redirect_stdout
from datetime import date
from io import StringIO
import json
import unittest
from unittest.mock import patch

import regimes
import strength
import test_pairs
from test_regime_reconciliation import Data, World, run


class Ranking(unittest.TestCase):
    def setUp(self):
        self.w = World("2020-01-02", "2021-04-30", "A", "B", "C")
        self.day = date(2021, 2, 1)
        self.i = self.w.days.index(self.day)
        self.start = self.w.days[self.i-21]
        self.w.set("A", str(self.start), close=8000)
        self.w.set("B", str(self.start), close=12500)
        self.w.set("A", str(self.day), close=10200)
        self.w.set("B", str(self.day), close=18000)
        self.w.set("A", "2021-02-09", opening=9000)
        self.w.set("B", "2021-02-09", opening=11000)

    def compare(self):
        series = self.w.series()
        events, _ = regimes.channel(series, {self.day: "falling"})
        return strength.compare(series, events)

    def test_long_rank_ignores_breakout_and_future_returns(self):
        row, = self.compare()
        self.assertEqual(row["selected"], ["A"])
        self.assertEqual((row["start"], row["end"]), (str(self.start), "2021-01-29"))
        spy = 10000*((40000-self.i+1)/(40000-self.i+21)-1)
        self.assertAlmostEqual(row["scores_bp"]["A"], 2500-spy)
        self.assertAlmostEqual(row["scores_bp"]["B"], -2000-spy)
        self.assertAlmostEqual(row["net_bp"]["top"], -1000-9.5-500*7/365)
        self.assertAlmostEqual(row["net_bp"]["baseline"], -10-500*7/365)
        self.assertAlmostEqual(row["net_bp"]["delta"], -999.5)
        self.assertAlmostEqual(row["stressed_bp"]["delta"], -999)
        self.w.set("A", "2021-02-09", opening=20000)
        self.w.set("B", str(self.day), close=10100)
        new, = self.compare()
        self.assertEqual(new["scores_bp"], row["scores_bp"])
        self.assertEqual(new["selected"], row["selected"])
        self.assertGreater(new["net_bp"]["delta"], 0)

    def test_weakest_short_and_separate_single_long(self):
        for name in "AB":
            self.w.set(name, str(self.day), close=9000)
        self.w.set("C", str(self.day), close=11000)
        single, short = self.compare()
        self.assertEqual((single["status"], single["names"]), ("single", ["C"]))
        self.assertEqual(short["selected"], ["B"])
        self.assertAlmostEqual(short["net_bp"]["top"], -1000-10.5-300*7/365)

    def test_partial_ties_share_weight_and_all_tied_have_no_comparison(self):
        self.w.set("C", str(self.day), close=16000)
        self.w.set("C", str(self.start), close=8000)
        row, = self.compare()
        self.assertEqual(row["selected"], ["A", "C"])
        self.assertAlmostEqual(row["net_bp"]["delta"], -499.75)
        self.w.set("B", str(self.start), close=8000)
        tied, = self.compare()
        self.assertEqual(tied["status"], "all_tied")
        self.assertNotIn("net_bp", tied)

    def test_missing_start_excludes_whole_date_without_compressing_time(self):
        self.w.missing.add(("B", str(self.start)))
        row, = self.compare()
        self.assertEqual(row["status"], "missing_history")
        self.assertNotIn("selected", row)

    def test_unknown_winner_or_peer_never_causes_reselection(self):
        for name in "AB":
            self.w.missing = {(name, "2021-02-04")}
            row, = self.compare()
            self.assertEqual((row["status"], row["selected"]), ("unknown", ["A"]))
            self.assertEqual(row["unknown"], {name: "missing stock bar"})
            self.assertNotIn("net_bp", row)

    def test_archive_end_retains_choice(self):
        series = {n: bars[:self.i+1] for n, bars in self.w.series().items()}
        events, _ = regimes.channel(series, {self.day: "falling"})
        row, = strength.compare(series, events)
        self.assertEqual(row["selected"], ["A"])
        self.assertEqual(row["unknown"], dict.fromkeys("AB", "archive end"))

    def test_parent_groups_and_date_totals_reconcile(self):
        data = Data(self.w.series())
        doc = strength.report(1, data)
        for trend, sides in run(data.series, 2021)["channel"]["groups"].items():
            for side, stats in sides.items():
                s = doc["groups"][trend][side]
                self.assertEqual(s["dates"], sum(s[k] for k in
                                 ("single", "missing_history", "all_tied", "unknown", "scored")))
                signals = sum(len(r["names"]) for r in doc["comparisons"]
                              if r["signal"] in doc["dates"][trend] and r["side"] == side)
                self.assertEqual(signals, stats["signals"])

    def test_minimum_basket_count_visible_even_when_only_pick_remains(self):
        self.w.missing = {(n, "2021-02-04") for n in "BC"}
        events, _ = regimes.channel(self.w.series(), {self.day: "falling"})
        c = regimes.controls(events, {str(self.day): 0})
        with redirect_stdout(StringIO()) as out:
            regimes.fairer({"falling": {"long": c}})
        self.assertIn("Min N", out.getvalue())
        self.assertRegex(out.getvalue(), r"falling\s+long\s+1\s+1\s")
        self.assertEqual(c["selection"]["mean"], 0)


class Audit(unittest.TestCase):
    def test_dates_not_names_and_blocks_not_signal_numbers(self):
        rows, position = [], {}
        for i in range(8):
            day = str(i)
            position[day] = 20*i
            result = dict(top=i*2, baseline=i, delta=i)
            rows.append(dict(signal=day, status="scored", names=list(range(i+2)),
                             net_bp=result, stressed_bp=result))
        rows.append(dict(signal="end", status="unknown"))
        s = strength.summary(rows, position)
        self.assertEqual((s["dates"], s["scored"], s["unknown"]), (9, 8, 1))
        d = s["net_bp"]["delta"]
        self.assertEqual((s["net_bp"]["top"], d["mean"], d["blocks"]), (7, 3.5, 8))
        self.assertIsNotNone(d["low"])
        position["7"] = 121
        self.assertIsNone(strength.summary(rows, position)["net_bp"]["delta"]["low"])
        self.assertIsNone(strength.summary([], {})["net_bp"]["top"])

    def test_primary_checks_are_strict_and_handle_empty_data(self):
        empty = strength.summary([], {})
        self.assertFalse(any(strength.checks(empty, {"2021": empty}).values()))
        sample = dict(net_bp=dict(delta=dict(blocks=8, low=0.001)),
                      stressed_bp=dict(top=0.001), scored=10)
        years = {"2021": sample, "2022": sample}
        self.assertTrue(all(strength.checks(sample, years).values()))
        years["2022"] = empty
        self.assertFalse(strength.checks(sample, years)["two years"])
        sample["net_bp"]["delta"].update(blocks=7, low=None)
        sample["stressed_bp"]["top"] = 0
        self.assertFalse(any(strength.checks(sample, years).values()))
        sample["net_bp"]["delta"].update(blocks=8, low=0)
        self.assertFalse(strength.checks(sample, years)["positive lower bound"])

    def test_offline_cli_with_and_without_pinned_data(self):
        t = test_pairs.Workflow()
        self.addCleanup(t.doCleanups)
        t.setUp()

        def cli(*args):
            with patch("market.paper_credentials") as keys, patch("feeds.download") as get, \
                    redirect_stdout(StringIO()) as out, redirect_stderr(StringIO()) as err:
                code = strength.main(args, root=t.root, now=t.now)
            keys.assert_not_called()
            get.assert_not_called()
            return code, out.getvalue(), err.getvalue()

        self.assertEqual(cli()[0], 1)
        with patch("market.paper_credentials", return_value=True), patch("feeds.download", side_effect=t.pages()):
            self.assertEqual(t.cli("--refresh")[0], 0)
        code, out, err = cli()
        self.assertEqual(code, 0, err)
        self.assertIn("Falling SPY", out)
        code, raw, err = cli("--format", "json")
        self.assertEqual(code, 0, err)
        doc = json.loads(raw)
        self.assertEqual(doc["schema"], "aegis.strength.v1")
        self.assertEqual(len(doc["dates"]["rising"]), 1255)
        self.assertGreater(len(doc["comparisons"]), 0)
        self.assertEqual(raw, cli("--format", "json")[1])
        code, out, err = cli("--concentration")
        self.assertEqual(code, 0, err)
        self.assertIn("Omit run", out)
        code, extended, err = cli("--concentration", "--format", "json")
        self.assertEqual(code, 0, err)
        audit = json.loads(extended)
        for label, sides in audit.pop("concentration").items():
            for side, fields in sides.items():
                sample = doc["groups"][label][side]
                self.assertEqual(fields["full"]["dates"], sample["scored"])
                self.assertEqual(fields["full"]["net_bp"]["delta"], sample["net_bp"]["delta"]["mean"])
        self.assertEqual(audit, doc)

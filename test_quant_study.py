"""Offline tests of the fixed participation rule and the cost of sitting out."""
from contextlib import redirect_stderr
from io import StringIO
import json
import subprocess
import unittest

import quant_study as q
import test_open_comparison as opening
import test_stock_validation as fx
from test_setup_study import candle, broken, replay

SPLITS = {"events": []}


def prior():
    return [(str(i), {"AMD": [candle(0, v=v), candle(1, v=99999)]})
            for i, v in enumerate((100, 200, 300, 400, 10000))]


class Evidence(unittest.TestCase):
    def test_same_clock_uses_median_and_exact_parity(self):
        for volume, decision in ((299, "skip"), (300, "keep")):
            m = q.measure("AMD", "long", [candle(0, v=volume)], prior(), "5", SPLITS)
            self.assertEqual(m["decision"], decision)
            self.assertEqual(m["reference_shares"], 300)
            self.assertEqual(m["signed_distance_bps"], 0)
            self.assertEqual(m["turnover_proxy_usd"], volume*52)

    def test_volume_weighting_and_both_sides(self):
        prefix = [candle(0, v=100), candle(1, o=5300, h=5350, l=5250, c=5300, v=300)]
        for side, expected in (("long", "keep"), ("short", "skip")):
            m = q.measure("AMD", side, prefix, prior(), "5", SPLITS)
            self.assertEqual(m["decision"], expected)
            self.assertEqual(m["vwap_proxy_usd"], 52.75)
            self.assertEqual(m["shares"], 400)
            self.assertAlmostEqual(abs(m["signed_distance_bps"]), 10000*.25/52.75, places=5)

    def test_missing_history_and_zero_denominators_are_unrated(self):
        for data in (prior()[:-1], prior()[1:]+[("4", {})], prior()[:4]+[("5", prior()[0][1])],
                     [(str(i), {"AMD": [candle(0, v=0)]}) for i in range(5)]):
            self.assertEqual(q.measure("AMD", "short", [candle(0)], data, "5", SPLITS)["decision"], "unrated")
        data = prior()
        data[2][1]["AMD"].pop()
        self.assertEqual(q.measure("AMD", "long", [candle(0), candle(1)], data, "5", SPLITS)["reason"],
                         "history gap")
        self.assertEqual(q.measure("AMD", "short", [candle(0, v=0)], data, "5", SPLITS)["reason"], "no volume")

    def test_split_boundaries(self):
        for date, expected in (("0", "keep"), ("1", "unrated"), ("5", "unrated"), ("6", "keep")):
            splits = dict(events=[dict(symbol="AMD", ex_date=date)])
            self.assertEqual(q.measure("AMD", "long", [candle(0)], prior(), "5", splits)["decision"], expected)
        self.assertEqual(q.measure("AMD", "long", [candle(0)], prior(), "5", None)["reason"], "no split run")

    def test_next_open_and_exit_cannot_change_decision(self):
        signals = []
        for second in (candle(1, h=5500), candle(1, l=5100), candle(1, h=5500, l=5100),
                       candle(1, o=5600, h=5600)):
            bars = [broken(close=5200, volume=100), second]
            signals.append(q.observe(replay(bars), bars, prior(), "5", SPLITS))
        self.assertTrue(all(m == signals[0] and m["decision"] == "skip" for m in signals))


def trade(symbol, decision, value):
    m = (dict(status=value) if isinstance(value, str) else
         dict(status="modelled", net_r=value, risk_usd=1, net_usd=value, costs_usd=.125))
    return dict(symbol=symbol, side="long", quant=dict(decision=decision), setups=dict(exit_30=m))


class Attribution(unittest.TestCase):
    def test_paired_totals_and_whole_group_deletion(self):
        result = q.summarize([fx.day("1", trade("A", "skip", -2), trade("B", "skip", 1)),
                              fx.day("2", trade("A", "skip", -.5), trade("B", "keep", .5)),
                              fx.day("3", trade("C", "unrated", -9), trade("A", "skip", "unresolved"),
                                     trade("B", "skip", "no_entry"))])
        self.assertEqual((result["unrated"], result["unresolved"], result["no_entry"]), (1, 1, 1))
        self.assertEqual((result["avoided_losses"], result["missed_wins"], result["removed"]), (2, 1, 3))
        self.assertEqual(result["delta_r"], 1.5)
        self.assertEqual(result["double_cost_delta_r"], 1.875)
        self.assertEqual(result["kept"]["mean_double_cost_r"], .375)
        self.assertEqual(result["uniform_delta_r"], .75)
        self.assertEqual(result["excess_delta_r"], .75)
        self.assertEqual(result["without_date_delta_r"], [.5, 1])
        self.assertEqual(result["without_stock_delta_r"], [-1, 2.5])

    def test_less_trading_can_help_but_select_worse_than_random(self):
        r = q.summarize([fx.day("1", trade("A", "skip", -.25), trade("B", "keep", -.75))])
        self.assertEqual(r["delta_r"], .25)
        self.assertEqual(r["excess_delta_r"], -.25)

    def test_empty_all_skipped_and_no_skips(self):
        empty = q.summarize([])
        self.assertIsNone(empty["delta_r"])
        self.assertIsNone(empty["baseline"]["sum_r"])
        for decision in ("keep", "skip"):
            r = q.summarize([fx.day("1", trade("A", decision, 0))])
            self.assertIsNone(r["excess_delta_r"])
            self.assertIsNone(r["without_date_delta_r"])
            self.assertEqual(r["delta_r"], 0)
            self.assertEqual(r["kept"]["mean_r"], None if decision == "skip" else 0)


class QuantCLI(unittest.TestCase):
    def setUp(self):
        self.cli = fx.Validation()
        self.addCleanup(self.cli.doCleanups)
        self.cli.setUp()

    def test_strict_conflict_and_empty_holdout(self):
        self.cli.fetch(fx.TWO, fx.pages(bars=opening.path())+fx.pages("2026-11-24"))
        doc = json.loads(self.cli.offline(fx.SPLIT+" --quant --format json", 2))
        self.assertEqual(doc["quant_model"], q.MODEL)
        self.assertEqual(doc["periods"]["in_sample"]["quant"]["unresolved"], 1)
        self.assertEqual(doc["periods"]["holdout"]["quant"]["trades"], [])
        out = self.cli.offline(fx.SPLIT+" --quant --summary-only", 2)
        self.assertEqual(out.count("No rated trades"), 2)
        self.assertNotIn("Minute replay", out)

    def test_baseline_unchanged_and_reports_offline(self):
        self.cli.fetch(fx.REFRESH, fx.pages())
        old = json.loads(self.cli.offline(fx.RUN+" --setups --format json"))
        new = json.loads(self.cli.offline(fx.RUN+" --quant --format json"))
        self.assertNotIn("quant", old)
        self.assertEqual(old["setups"], new["setups"])
        self.assertEqual(new["quant"]["unrated"], 1)
        for fmt in ("text", "html"):
            out = self.cli.offline(fx.RUN+" --quant --format "+fmt)
            self.assertIn("Shadow test v1", out)
            self.assertIn("warmup", out)

    def test_unsupported_flags_and_conflicting_presets(self):
        with redirect_stderr(StringIO()):
            for cmd in (fx.REFRESH, "scan", fx.RUN+" --compare-opens"):
                with self.assertRaises(SystemExit):
                    self.cli.offline(cmd+" --quant")
        for flag in ("--refresh", "--december", "--october"):
            res = subprocess.run(["bash", "examples/validate-stocks.sh", "--combined", "--quant", flag],
                                 capture_output=True, text=True)
            self.assertIn("Usage", res.stderr)
            self.assertEqual(res.returncode, 1)

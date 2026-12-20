"""Execution, observation windows and risk aggregation on generated bars."""
from contextlib import redirect_stdout, redirect_stderr
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from aegis import Bar
from backtest.execution import simulate
from backtest.report import backtest, performance
import market
from sessions import DAYS
import snapshots
from test_backtest import fixture, DAY, NOW


class TouchTests(unittest.TestCase):
    def play(self, *bars, window=3, hold=1):
        end = DAYS.index(DAY) + 1
        days = DAYS[end-len(bars):end]
        signal = Bar(DAYS[end-len(bars)-1], 1050, 1100, 1000, 1050, 10000)
        plan = dict(entry_low=980, entry_high=1000, invalidation=900, target1=1200)
        prices = {d: Bar(d, *b, 10000) for d, b in zip(days, bars) if b}
        return simulate(plan, signal, days, prices, hold, 0, entry_model="touch", valid_days=window)[0]

    def test_no_credit_for_possible_pre_entry_high(self):
        row = self.play((1210, 1250, 980, 1030))
        self.assertEqual((row["entry"], row["outcome"], row["exit"]), (10, "timeout", 10.3))
        self.assertTrue(row["uncertain_target"])

    def test_close_confirms_target_after_entry(self):
        row = self.play((1100, 1250, 990, 1210))
        self.assertEqual((row["entry_kind"], row["outcome"]), ("touch", "target"))

    def test_both_levels_stop_first(self):
        row = self.play((1100, 1250, 900, 1210))
        self.assertEqual(row["net_r"], -1)
        self.assertTrue(row["ambiguous"])

    def test_below_floor_cancels_even_if_price_recovers(self):
        row = self.play((979, 1250, 950, 1200))
        self.assertEqual(row["reason"], "opened_below_zone")

    def test_wait_and_hold_are_separate(self):
        missed = (1100, 1150, 1010, 1080)
        hit = (1100, 1150, 990, 1040)
        self.assertEqual(self.play(missed, hit, window=1)["outcome"], "no_entry")
        self.assertEqual(self.play(missed, hit, window=2, hold=2)["outcome"], "pending")
        row = self.play(missed, hit, (1040, 1080, 920, 980), window=2, hold=2)
        self.assertEqual((row["outcome"], row["exit"]), ("timeout", 9.8))
        self.assertEqual(self.play(missed, None, hit)["outcome"], "unavailable")
        self.assertEqual(self.play(missed)["outcome"], "pending")

    def test_filters_and_comparison(self):
        record = fixture()
        result = backtest(4, record, NOW, compare=True, valid_days=3)
        self.assertEqual(result["reports"][0], backtest(4, record, NOW))
        self.assertEqual(result["reports"][2], backtest(4, record, NOW, entry_model="touch", valid_days=3))
        self.assertIn("below_min_score", backtest(4, record, NOW, min_score=100)["screening"])
        self.assertIn("regime_filtered", backtest(4, record, NOW, regime="bearish")["screening"])
        self.assertEqual(backtest(4, record, NOW, min_score=40, regime="mixed")["stats"]["closed"], 1)

    def test_quality(self):
        record = fixture()
        record["bars"]["AAPL"][-3][1:5] = [3000, 3100, 2900, 3000]
        doc = backtest(4, record, NOW, compare=True, valid_days=3)
        self.assertEqual(doc["quality_issues"][0]["state"], "manual_review")
        self.assertEqual(doc["status"], "PARTIAL")
        self.assertTrue(all(r["outcomes"]["unavailable"] for r in doc["reports"]))

    def test_exit_day_drawdown_and_profit_factor(self):
        rows = [dict(exit_day=d, net_r=r, ambiguous=False, uncertain_target=False)
                for d, r in ((3, -2), (1, 4), (2, -5), (2, 3))]
        stats = performance(rows)
        self.assertEqual(stats["max_closed_drawdown_r"], 4)
        self.assertEqual(stats["profit_factor"], 1)
        self.assertEqual(stats["expectancy_r"], 0)
        self.assertIsNone(performance(rows[1:2])["profit_factor"])
        self.assertIsNone(performance([])["max_closed_drawdown_r"])

    def test_invalid_options(self):
        for opts in [dict(valid_days=0), dict(entry_model="touch", valid_days=11),
                     dict(min_score=-1), dict(min_score=101), dict(regime="other")]:
            with self.assertRaises(ValueError):
                backtest(4, fixture(), NOW, **opts)
        for cmd in ("refresh --min-score 0", "backtest --run 4 --valid-days 2",
                    "backtest --run 4 --entry open --compare-entries"):
            with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                market.main(cmd.split(), now=NOW)

    def test_cli(self):
        with TemporaryDirectory() as td:
            root = Path(td) / "private"
            snapshots.save(fixture(), root)
            with redirect_stdout(io.StringIO()) as out:
                status = market.main("backtest --run 1 --compare-entries --format json".split(), root=root, now=NOW)
            self.assertEqual(status, 0)
            reports = json.loads(out.getvalue())["reports"]
            self.assertEqual([r["rules"]["valid_days"] for r in reports], [1, 1, 3])

"""Synthetic daily ranges and minute paths for the fixed one-ATR stop audit."""
from contextlib import redirect_stderr
from datetime import date
from io import StringIO
import json
import unittest
from unittest.mock import Mock

from aegis import Bar
import risk_study as risk
import sessions
import snapshots
from test_intraday_study import COSTS
from test_setup_study import broken, candle, replay
import test_splits as splits
import test_stock_validation as fx

DAY = date(2026, 11, 23)
PREVIOUS = sessions.DAYS[sessions.DAYS.index(DAY)-1]
DATES = sessions.window(PREVIOUS)
CLEAN = dict(events=[])


def daily(width=50):
    h = Mock()
    h.through.return_value = [Bar(d, 5200, 5200+width, 5200, 5200, 1000) for d in DATES]
    return h


def run_path(bars, width=50, short=False):
    row = replay(bars, short)
    if short:
        bars = [[i, 10000-o, 10000-l, 10000-h, 10000-c, v] for i, o, h, l, c, v in bars]
    row["risk"] = risk.evaluate(row, bars, daily(width), DAY, CLEAN, COSTS)
    return row


class Volatility(unittest.TestCase):
    def test_prior_only_and_gap_in_true_range(self):
        h = daily()
        h.through.return_value[-1] = Bar(PREVIOUS, 5300, 5350, 5300, 5300, 1000)
        v = risk.prior_range(h, "AMD", DAY, CLEAN)
        h.through.assert_called_once_with("AMD", PREVIOUS)
        self.assertAlmostEqual(v["atr_usd"], .5+1/14)
        self.assertGreater(v["fast_slow"], 1)
        self.assertEqual(v["cap_cents"], 57)

    def test_missing_and_flat_are_unrated(self):
        h = daily()
        h.through.return_value.pop(3)
        self.assertEqual(risk.prior_range(h, "AMD", DAY, CLEAN)["reason"], "daily gap")
        result = run_path([broken(), candle(1)], 0)["risk"]
        self.assertEqual(result["status"], "unrated")
        self.assertNotIn("cap_r", result)

    def test_split_boundaries_and_symbol(self):
        for sym, day, valid in (("AMD", DATES[0], True), ("AMD", DATES[1], False),
                                ("AMD", DAY, False), ("AMD", date(2026, 11, 24), True), ("CLF", DAY, True)):
            events = dict(events=[dict(symbol=sym, ex_date=str(day))])
            self.assertEqual("atr_usd" in risk.prior_range(daily(), "AMD", DAY, events), valid)

    def test_same_entry_and_original_r_for_long_and_short(self):
        for short in (True, False):
            row = run_path([broken(), candle(1), candle(2, h=5500)], short=short)
            base, r = row["setups"]["exit_30"], row["risk"]
            self.assertEqual(r["stop_atr"], 2)
            self.assertEqual(r["cap_stop"], 48.5 if short else 51.5)
            alt = r["execution"]
            self.assertEqual((base["entry_reference"], base["target"]), (alt["entry_reference"], alt["target"]))
            self.assertEqual(alt["exit_reason"], "stop")
            self.assertEqual(base["exit_reason"], "target")
            self.assertAlmostEqual(r["cap_r"], alt["net_usd"]/base["risk_usd"])
            self.assertNotEqual(r["cap_r"], alt["net_r"])
            self.assertAlmostEqual(r["delta_r"], r["cap_r"]-base["net_r"])
            self.assertAlmostEqual(r["double_delta_r"], r["delta_r"]+base["costs_usd"]-alt["costs_usd"])

    def test_no_widening_no_later_prices_in_stop(self):
        for second in (candle(1, h=5400), candle(1, l=5100)):
            r = run_path([broken(), second], 250)["risk"]
            self.assertFalse(r["tightened"])
            self.assertEqual(r["cap_stop"], 51)
            self.assertEqual(r["range_at_break_atr"], .84)
            self.assertEqual(r["delta_r"], 0)

    def test_gap_fills_at_open_and_close_cap_is_unchanged(self):
        row = run_path([broken(), candle(1, l=5180), candle(2, o=5050, l=5040)])
        m = row["risk"]["execution"]
        self.assertEqual((m["exit_reason"], m["exit_reference"]), ("gap_stop", 50.5))
        self.assertEqual(row["risk"]["delta_r"], 0)
        row = run_path([broken()]+[candle(i, l=5180) for i in range(1, 32)])
        self.assertEqual(row["risk"]["execution"]["exit_minute"], 30)

    def test_excursions_ignore_exit_wicks_and_later_bars(self):
        row = run_path([broken(), candle(1, h=5300, l=5180), candle(2, h=5800, l=5110),
                        candle(3, h=6000, l=5000)])
        r = row["risk"]
        self.assertEqual((r["favourable_r"], r["adverse_r"]), (3, .2))
        self.assertEqual(r["status"], "ambiguous")
        self.assertNotIn("cap_r", r)
        timed = run_path([broken(), candle(1)])["risk"]
        self.assertEqual((timed["favourable_r"], timed["adverse_r"]), (.5, .5))

    def test_panel_never_drops_unmatched_baseline_or_scores_unknowns(self):
        uncertain = run_path([broken(), candle(1, h=5500)])
        unknown = run_path([broken(), candle(1, l=5100, h=5500)])
        flat = run_path([broken(), candle(1)], 0)
        no_entry = run_path([candle(0)])
        out = risk.summarize([fx.day(str(i), r) for i, r in enumerate([uncertain, unknown, flat, no_entry])])
        self.assertEqual((out["pairs"], out["ambiguous"], out["unrated"]), (0, 1, 1))
        self.assertEqual((out["unresolved"], out["no_entry"], len(out["trades"])), (1, 1, 2))
        self.assertIsNone(out["base_r"])
        self.assertIsNone(out["delta_r"])
        self.assertIsNone(out["without_opening_r"])
        self.assertIsNone(out["stocks"]["AMD"]["without_r"])

    def test_omit_whole_stock_and_opening_minute_separately(self):
        a = run_path([broken(), candle(1), candle(2, h=5500)])
        b = run_path([candle(0), broken(1), candle(2, l=5100)])
        b["symbol"] = "CLF"
        r = risk.summarize([fx.day("1", a, b)])
        self.assertEqual(r["pairs"], 2)
        self.assertEqual((r["improved"], r["worse"]), (1, 1))
        self.assertEqual(r["without_opening_r"], b["setups"]["exit_30"]["net_r"])
        self.assertEqual(r["stocks"]["AMD"]["without_r"], r["without_opening_r"])


class RiskCLI(unittest.TestCase):
    def setUp(self):
        self.cli = fx.Validation()
        self.addCleanup(self.cli.doCleanups)
        self.cli.setUp()
        snapshots.save(splits.collect(self.cli.fx.h, splits.page([])), self.cli.fx.root)

    def test_original_study_unchanged_and_no_network(self):
        self.cli.fetch(fx.REFRESH, fx.pages())
        cmd = fx.RUN+" --splits 1"
        a = json.loads(self.cli.offline(cmd+" --setups --format json"))
        b = json.loads(self.cli.offline(cmd+" --risk --format json"))
        self.assertNotIn("risk", a)
        self.assertEqual(a["setups"], b["setups"])
        self.assertEqual(b["risk_model"], risk.MODEL)
        self.assertIn("Risk audit v1", self.cli.offline(cmd+" --risk --summary-only"))
        self.assertIn("Cap R", self.cli.offline(cmd+" --risk --details --format html"))

    def test_split_period_empty_and_conflicting_flags(self):
        self.cli.fetch(fx.TWO, fx.pages()+fx.pages("2026-11-24"))
        output = self.cli.offline(fx.SPLIT+" --risk --splits 1 --summary-only")
        self.assertEqual(output.count("Exit 30m ·"), 2)
        self.assertIn("No paired estimates", output)
        with redirect_stderr(StringIO()):
            for cmd in ("scan", fx.RUN, fx.REFRESH, fx.RUN+" --splits 1 --compare-opens", fx.RUN+" --splits 1 --quant"):
                with self.assertRaises(SystemExit):
                    self.cli.offline(cmd+" --risk")

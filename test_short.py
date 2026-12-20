"""Bearish breakdown model: offline, generated prices only."""
from contextlib import redirect_stdout, redirect_stderr
from copy import deepcopy
from datetime import date
from fractions import Fraction
from tempfile import TemporaryDirectory
from pathlib import Path
from unittest.mock import patch
import io
import json
import unittest

from aegis import Bar
from backtest.execution import simulate
from backtest.report import backtest
from market import main
from sessions import DAYS
import snapshots
from swing.entry import assess
from swing.levels import scenario
from swing.report import build_swing, find_replay
from swing.scoring import score, WEIGHTS, SHORT_MODEL
from swing.sizing import Budget
from test_swing import candidate, sample, NOW, DAY


def bearish_snapshot():
    record = sample()
    for series in record["bars"].values():
        for bar in series[:20]:
            bar[1:5] = [5500, 5600, 5400, 5500]
        for bar in series[20:-4]:
            bar[1:5] = [5000, 5100, 4900, 5000]
        series[-4][1:] = [4990, 5000, 4780, 4800, 5_000_000]
        series[-3][1:] = [4890, 4910, 4700, 4750, 2_000_000]
        series[-2][1:] = [4750, 4800, 4600, 4650, 2_000_000]
        series[-1][1:] = [4650, 4750, 4600, 4700, 2_000_000]
    return record


def signal_date(record):
    return date.fromisoformat(record["bars"]["AAPL"][-4][0])


class ShortSignals(unittest.TestCase):
    def test_strict_prior_twenty_breakdown_not_candle_colour_or_wick(self):
        row = candidate()
        row["indicators"]["values"]["atr14"] = 1
        row["bars"][-1].update(open=52, low=45, high=53)
        for close in (51, 49, 50):
            row["metrics"]["close"] = close
            self.assertIsNone(scenario(row, "short")[0])
        row["bars"][-1]["open"] = 47
        row["metrics"]["close"] = 48.9
        plan, error = scenario(row, "short")
        self.assertIsNone(error)
        self.assertEqual((plan["low20"], plan["high20"]), (4900, 5100))
        self.assertEqual((plan["entry_low"], plan["entry_high"], plan["invalidation"]), (4890, 4900, 5000))
        self.assertEqual((plan["target1"], plan["target2"], plan["risk"], plan["reward"]), (4800, 4700, 110, 90))
        self.assertIsNone(scenario(row)[0])  # default long remains unchanged

    def test_invalid_downside_levels_abstain(self):
        row = candidate()
        row["metrics"]["close"] = 45
        row["indicators"]["values"]["atr14"] = 100
        self.assertIsNone(scenario(row, "short")[0])
        row["indicators"]["values"]["atr14"] = 0
        self.assertIsNone(scenario(row, "short")[0])
        for bar in row["bars"][:-1]:
            bar["high"] = 150
        row["indicators"]["values"]["atr14"] = 1
        self.assertIsNone(scenario(row, "short")[0])  # target 2 would be <= 0

    def test_bearish_rubric_and_regime(self):
        row = candidate()
        row["metrics"].update(close=48, move_pct=-5)
        row["indicators"]["values"].update(atr14=2, sma20=50, ema20=50,
                                            rsi14=40, macd=-1, macd_histogram=-0.1)
        plan, _ = scenario(row, "short")
        plan.update(high5=5050, risk=100, reward=300)
        total, parts = score(row, plan, "bearish")
        self.assertEqual(total, 100)
        self.assertEqual({k: v["maximum"] for k, v in parts.items()}, WEIGHTS)
        self.assertEqual(score(row, plan, "mixed")[0], 95)
        self.assertEqual(score(row, plan, "bullish")[0], 90)
        row["indicators"]["values"].update(rsi14=20, macd=1, macd_histogram=1)
        self.assertEqual(score(row, plan, "bearish")[1]["momentum"]["points"], 0)

    def test_entry_high_invalidates_and_exact_threshold_passes(self):
        plan = dict(direction="short", close=980, entry_low=1000, entry_high=1020,
                    atr=100, invalidation=1100, reward=150, risk=100)
        self.assertEqual(assess(plan, Fraction(3, 2))["status"], "approaching_entry")
        self.assertEqual(assess(plan, Fraction(3, 2), close=1000, low=800, high=1099)["group"], "in_zone")
        self.assertEqual(assess(plan, 0, close=1000, high=1100)["status"], "invalidated")
        self.assertEqual(assess(plan, 0, close=1100)["status"], "invalidated")
        self.assertEqual(assess(plan, 0, close=1030)["status"], "monitoring")
        self.assertFalse(assess(plan, Fraction(1500001, 1000000))["passes_min_rr"])

    def test_frozen_replay_and_no_future_leak(self):
        r = bearish_snapshot()
        day = signal_date(r)
        later = date.fromisoformat(r["bars"]["AAPL"][-3][0])
        doc = build_swing(1, r, NOW, day, "AAPL", direction="short")
        self.assertEqual((doc["model"], doc["regime"], doc["counts"]["ranked"]), (SHORT_MODEL, "bearish", 1))
        r["bars"]["AAPL"][-3][2] = 5200
        self.assertEqual(doc, build_swing(1, r, NOW, day, "AAPL", direction="short"))
        check = build_swing(1, r, NOW, day, "AAPL", direction="short", check_on=later)
        self.assertEqual(doc["rows"][0]["levels"], check["rows"][0]["levels"])
        self.assertEqual(doc["rows"][0]["score"], check["rows"][0]["score"])
        self.assertEqual(check["rows"][0]["entry"]["status"], "invalidated")
        self.assertEqual(find_replay(1, r, NOW, "AAPL", direction="short")["session"], str(day))

    def test_filtered_history_and_gap_gate_unchanged(self):
        r = bearish_snapshot()
        day = signal_date(r)
        r["bars"]["AAPL"][-4][-1] = 2_000_000
        self.assertEqual(build_swing(1, r, NOW, day, "AAPL", direction="short")["rows"][0]["state"], "filtered")
        r["bars"]["AAPL"][-4][1:6] = [3000, 3100, 2900, 3000, 5_000_000]
        self.assertEqual(build_swing(1, r, NOW, day, "AAPL", direction="short")["rows"][0]["state"], "manual_review")

    def test_guard_sizing_and_direction(self):
        with self.assertRaises(ValueError):
            build_swing(1, bearish_snapshot(), NOW, selection="AAPL", direction="short",
                        budget=Budget.parse("1000", "20", "0.6"))
        with self.assertRaises(ValueError):
            build_swing(1, bearish_snapshot(), NOW, direction="both")


class ShortExecution(unittest.TestCase):
    def play(self, *bars, model="open", window=1, hold=3, cost=0):
        end = DAYS.index(DAY) + 1
        dates = DAYS[end-len(bars):end]
        signal = Bar(DAYS[end-len(bars)-1], 950, 970, 930, 950, 10000)
        plan = dict(direction="short", entry_low=1000, entry_high=1020,
                    invalidation=1100, target1=800)
        prices = {day: Bar(day, *bar, 10000) for day, bar in zip(dates, bars) if bar}
        return simulate(plan, signal, dates, prices, hold, cost, entry_model=model, valid_days=window)[0]

    def test_target_and_signed_r_after_costs(self):
        result = self.play((1000, 1050, 800, 850), cost=10)
        self.assertEqual((result["outcome"], result["gross_r"], result["net_r"]),
                         ("target", 2, Fraction(1982, 1000)))

    def test_open_inside_boundaries_and_outside(self):
        for opening in (999, 1021):
            self.assertEqual(self.play((opening, 1050, 800, 850))["reason"], "open_outside_zone")
        for opening in (1000, 1020):
            self.assertEqual(self.play((opening, 1050, 800, 850))["entry"], opening/100)

    def test_stop_first_when_both_touched(self):
        row = self.play((1000, 1100, 800, 850))
        self.assertEqual((row["outcome"], row["net_r"], row["ambiguous"]), ("stop", -1, True))

    def test_adverse_gap_and_favourable_cap(self):
        first = (1000, 1050, 950, 1000)
        row = self.play(first, (1150, 1200, 800, 850))
        self.assertEqual((row["outcome"], row["net_r"]), ("stop_gap", Fraction(-3, 2)))
        row = self.play(first, (790, 1200, 780, 1100))
        self.assertEqual((row["outcome"], row["exit"], row["net_r"]), ("target", 8, 2))

    def test_upward_touch_does_not_credit_possible_pre_entry_low(self):
        row = self.play((950, 1020, 790, 970), model="touch", hold=1)
        self.assertEqual((row["entry"], row["outcome"], row["uncertain_target"]), (10, "timeout", True))
        row = self.play((950, 1020, 790, 800), model="touch")
        self.assertEqual((row["entry_kind"], row["outcome"]), ("touch", "target"))
        row = self.play((950, 1100, 790, 800), model="touch")
        self.assertEqual((row["outcome"], row["ambiguous"]), ("stop", True))

    def test_above_zone_cancels_and_wait_window_expires(self):
        self.assertEqual(self.play((1021, 1050, 980, 990), model="touch")["reason"], "opened_above_zone")
        miss = (950, 990, 900, 940)
        hit = (950, 1000, 930, 940)
        self.assertEqual(self.play(miss, hit, model="touch")["reason"], "zone_not_reached")
        self.assertEqual(self.play(miss, hit, model="touch", window=2)["outcome"], "pending")
        self.assertEqual(self.play(miss, hit, model="touch", window=2, hold=1)["outcome"], "timeout")

    def test_timeout_loss_and_pending(self):
        first = (1000, 1090, 950, 1050)
        self.assertEqual(self.play(first, hold=1)["net_r"], Fraction(-1, 2))
        self.assertEqual(self.play(first)["outcome"], "pending")
        self.assertIsNone(self.play(first)["net_r"])

    def test_missing_and_gap_review(self):
        first = (1000, 1050, 950, 1000)
        for missing, reason in ((None, "missing_bar"), ((1300, 1310, 1290, 1300), "gap_review")):
            row = self.play(first, missing)
            self.assertEqual((row["outcome"], row["reason"], row["net_r"]), ("unavailable", reason, None))


class ShortBacktest(unittest.TestCase):
    def test_default_long_and_comparison_independent(self):
        r = bearish_snapshot()
        self.assertEqual(backtest(1, r, NOW), backtest(1, r, NOW, direction="long"))
        result = backtest(1, r, NOW, "AAPL", direction="short", compare=True, valid_days=3)
        self.assertEqual(result["signal_model"], SHORT_MODEL)
        first, _, third = result["reports"]
        self.assertEqual(first, backtest(1, r, NOW, "AAPL", direction="short"))
        self.assertEqual(third, backtest(1, r, NOW, "AAPL", direction="short", entry_model="touch", valid_days=3))
        self.assertEqual(first["rules"]["risk_basis"], "stop_minus_zone_low")
        self.assertEqual(first["outcomes"], {"target": 1})
        self.assertGreater(first["stats"]["mean_net_r"], 0)
        self.assertEqual(first["rows"][0]["direction"], "short")
        self.assertEqual(third["execution_model"], "zone_touch_from_below.v1")
        json.dumps(result, allow_nan=False)

    def test_filters_and_cutoff(self):
        r = bearish_snapshot()
        day = signal_date(r)
        initial = backtest(1, r, NOW, "AAPL", direction="short", as_of=day)
        self.assertEqual(initial["outcomes"], {"pending": 1})
        r["bars"]["AAPL"][-3][1:5] = [4900, 5500, 4200, 4800]
        self.assertEqual(initial, backtest(1, r, NOW, "AAPL", direction="short", as_of=day))
        self.assertEqual(backtest(1, r, NOW, "AAPL", direction="short", min_rr=1.5)["screening"]["below_min_rr"], 1)
        self.assertEqual(backtest(1, r, NOW, "AAPL", direction="short", min_score=100)["screening"]["below_min_score"], 1)
        self.assertEqual(backtest(1, r, NOW, "AAPL", direction="short", regime="bullish")["screening"]["regime_filtered"], 1)

    def test_cli_json_text_and_offline_read_only(self):
        r = bearish_snapshot()
        original = deepcopy(r)
        with TemporaryDirectory() as td:
            root = Path(td) / "private"
            snapshots.save(r, root)
            before = (root / "daily.sqlite3").read_bytes()
            with patch("socket.socket", side_effect=AssertionError("network")):
                for fmt in ("text", "json"):
                    with redirect_stdout(io.StringIO()) as out:
                        status = main(f"backtest --run 1 --direction short --compare-entries --format {fmt}".split(), root=root, now=NOW)
                    self.assertEqual(status, 0)
                    if fmt == "json":
                        self.assertEqual(json.loads(out.getvalue())["direction"], "short")
                    else:
                        self.assertIn("Direction: SHORT", out.getvalue())
                        self.assertIn("stop minus zone low", out.getvalue())
                day = signal_date(r)
                with redirect_stdout(io.StringIO()) as out:
                    self.assertEqual(main(f"swing --run 1 --direction short --as-of {day} --details".split(), root=root, now=NOW), 0)
                self.assertIn("Short-only research", out.getvalue())
                self.assertIn("breakdown retest", out.getvalue())
            self.assertEqual((root / "daily.sqlite3").read_bytes(), before)
            self.assertEqual(snapshots.load("market-history", 1, root)[1], original)

    def test_cli_rejects_direction_in_wrong_mode_and_short_sizing(self):
        for cmd in ("scan --direction short", "refresh --direction long", "swing --direction short --size --symbols AAPL"):
            with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                main(cmd.split(), now=NOW)

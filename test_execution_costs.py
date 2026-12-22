"""Offline cost scenarios. All minute paths are synthetic, including those using reported levels."""
import json
import unittest
from unittest.mock import patch

import day_review
import execution_costs as costs
import minute_review
import test_intraday as fixtures
from test_intraday import bar

BASE = costs.assumptions(3, 2)
FREE = costs.assumptions(0, 0)


def price_review(idea, side, daily, bars, expected=390):
    candle = dict(zip(("open", "high", "low", "close"), daily))
    row = day_review._result(idea, side, dict(state="filtered", bars=[candle]))
    row["sequence"] = minute_review.sequence(row, bars, expected)
    return row


def simulate(rows, settings=BASE, short=False, count=390):
    levels = dict(symbol="SIM", trigger=53, invalidation=51, target=55)
    if short:
        levels.update(trigger=47, invalidation=49, target=45)
        rows = [[i, 10000-o, 10000-low, 10000-h, 10000-c, v] for i, o, h, low, c, v in rows]
    daily = (rows[0][1]/100, max(r[2] for r in rows)/100, min(r[3] for r in rows)/100, rows[-1][4]/100)
    row = price_review(levels, "short" if short else "long", daily, rows, count)
    return costs.simulate(row, rows, settings)


class OpeningDisagreement(unittest.TestCase):
    def setUp(self):
        self.idea = dict(symbol="NVDA", trigger=182.88, invalidation=190, target=175.76)
        self.daily = (185.50, 187.23, 183.33, 185.54)
        self.bars = [bar(i, 18723, 18333, 18546) for i in range(390)]

    def replay(self):
        return price_review(self.idea, "short", self.daily, self.bars)

    def test_complete_quiet_range_no_inferred_trade(self):
        row = self.replay()
        seq = row["sequence"]
        self.assertEqual(seq["status"], "no_break")
        self.assertTrue(seq["open_mismatch"])
        self.assertIn("185.46 vs daily 185.50", seq["reason"])
        self.assertEqual(costs.simulate(row, self.bars, BASE), {"status": "no_entry"})

    def test_shortened_data_stays_blocked(self):
        self.bars.pop()
        self.assertEqual(self.replay()["sequence"]["status"], "price_conflict")

    def test_minute_outside_daily_stays_blocked(self):
        self.bars[6][3] = 18287
        self.assertEqual(self.replay()["sequence"]["status"], "price_conflict")

    def test_trigger_or_invalidation_still_blocked(self):
        for high, low in ((187.23, 182.87), (190, 183.33)):
            self.daily = (185.50, high, low, 185.54)
            self.bars[1][2:4] = round(high*100), round(low*100)
            row = self.replay()
            self.assertEqual(row["sequence"]["status"], "price_conflict")
            self.assertNotIn("net_usd", costs.simulate(row, self.bars, BASE))


class Simulation(unittest.TestCase):
    def test_full_spread_and_two_sided_slippage(self):
        bars = [bar(0, 5400), bar(1, 5500, 5300, 5350)]
        for short in (False, True):
            r = simulate(bars, short=short)
            self.assertEqual(r["entry_reference"], 46.50 if short else 53.50)
            self.assertEqual(r["exit_reference"], 45 if short else 55)
            self.assertEqual(r["entry_minute"], 1)
            self.assertEqual(r["exit_minute"], 1)
            self.assertEqual(r["gross_usd"], 1.5)
            self.assertEqual(r["gross_r"], .6)
            total = 91.5 if short else 108.5
            self.assertAlmostEqual(r["spread_usd"], total*0.00015)
            self.assertAlmostEqual(r["slippage_usd"], total*0.0002)
            self.assertAlmostEqual(r["net_usd"], 1.5-total*0.00035)
            self.assertAlmostEqual(r["net_r"], r["net_usd"]/2.5, places=6)

    def test_no_windfall_on_target_gap(self):
        r = simulate([bar(0, 5400), bar(1, 5400, 5300, 5350), bar(2, 5700, 5600, 5600)])
        self.assertEqual(r["exit_reference"], 55)

    def test_stop_gap_uses_worse_open_on_both_sides(self):
        for short in (False, True):
            r = simulate([bar(0, 5400), bar(1, 5400, 5300, 5350), bar(2, 5550, 4900, 5000)], FREE, short)
            self.assertEqual(r["exit_reason"], "gap_stop")
            self.assertEqual(r["net_usd"], -3.5)
            self.assertEqual(r["net_r"], -1.4)

    def test_missing_or_ambiguous_minute_no_result(self):
        for end in (bar(1, 5500, 5100), bar(2, 5500)):
            self.assertEqual(simulate([bar(0, 5400), end]), {"status": "unresolved"})

    def test_never_enter_during_the_break_bar(self):
        self.assertEqual(simulate([bar(0, 5500)]), {"status": "resolved_before_entry"})
        self.assertEqual(simulate([bar(0, 5400)], count=1), {"status": "session_ended"})

    def test_no_entry_at_or_beyond_exit_boundaries(self):
        for at in (5100, 5000, 5500, 5600):
            r = simulate([bar(0, 5400), bar(1, 5600, 5000, at)])
            self.assertEqual(r["status"], "outside_at_entry")
            self.assertNotIn("net_r", r)

    def test_opened_beyond_trigger_or_cancelled(self):
        for row in (bar(0, 5400, 5200, 5350), bar(0, low=5100)):
            self.assertEqual(simulate([row]), {"status": "no_entry"})

    def test_exit_uses_final_minute_close(self):
        rows = [bar(i) for i in range(210)]
        rows[-2] = bar(208, 5400)
        rows[-1][4] = 5201
        result = simulate(rows, count=210)
        self.assertEqual(result["exit_reason"], "time_exit")
        self.assertEqual(result["exit_minute"], 209)
        self.assertEqual(result["gross_usd"], .01)
        self.assertLess(result["net_usd"], 0)
        self.assertFalse(result["beyond_trigger_at_entry"])

    def test_two_opening_breaks_with_different_daily_paths(self):
        # The next opens are invented for this test. Neither comes from a user snapshot.
        for ticker, trigger, stop, target, daily, minute in (
                ("SOFI", 25.89, 25.36, 26.42, (25.77, 27.14, 25.31, 26.36), 14),
                ("CLF", 12.98, 12.55, 13.41, (12.92, 13.01, 12.55, 12.64), 31)):
            idea = dict(symbol=ticker, trigger=trigger, invalidation=stop, target=target)
            t = round(trigger*100)
            rows = [bar(i, t+2, t-15, t+1) for i in range(390)]
            rows[0][1] = round(daily[0]*100)
            rows[minute][3] = round(daily[2]*100)
            rows[minute+1][2] = round(daily[1]*100)
            rows[-1] = bar(389, round(daily[3]*100), round(daily[3]*100), round(daily[3]*100))
            row = price_review(idea, "long", daily, rows)
            review = dict(intraday={"start": "2025-10-06T09:30:00-04:00", "run": 1}, run=1,
                          feed="sip", rows=[row], reviewed=[])
            rendered = " ".join(line for _, line in day_review.lines(review))
            self.assertIn("target was also in range" if ticker == "SOFI" else "target was out of range", rendered)
            result = costs.simulate(row, rows, BASE)
            self.assertEqual(result["exit_minute"], minute)
            self.assertEqual(result["exit_reason"], "stop")
            self.assertEqual(result["gross_r"], -1)
            self.assertLess(result["net_r"], -1)
            self.assertEqual(row["target_reached"], ticker == "SOFI")

    def test_limit_checks(self):
        for x in (-1, 101, None, True, 1.2):
            with self.assertRaises(ValueError):
                costs.assumptions(2, x)
            with self.assertRaises(ValueError):
                costs.assumptions(x, 2)


class Options(unittest.TestCase):
    def setUp(self):
        self.fixture = fixtures.ImportReplay()
        self.addCleanup(self.fixture.doCleanups)
        self.fixture.setUp()
        self.cli = self.fixture.cli

    def test_flags_need_pinned_replay_and_explicit_pair(self):
        for cmd in (fixtures.REPORT+" --spread-bps 0", fixtures.REPORT+" --slippage-bps 2",
                    fixtures.REPORT+" --spread-bps -1 --slippage-bps 0",
                    "backtest --run 4 --spread-bps 1 --slippage-bps 1",
                    fixtures.REPORT+" --spread-bps 2 --slippage-bps 2 --cost-bps 5"):
            with self.assertRaises(SystemExit):
                self.cli(cmd)

    def test_round_trip_standalone_and_opt_in(self):
        rows = [bar(0, 5400), bar(1, 5400, 5300, 5320), bar(2, 5350, 5100)]
        data = fixtures.response({"AMD": list(map(fixtures.provider_bar, rows))})
        with patch("market.paper_credentials", return_value=True), patch("feeds.download", return_value=data):
            self.assertEqual(self.cli(fixtures.REFRESH)[0], 0)
        with patch("feeds.download", side_effect=AssertionError):
            cmd = fixtures.REPORT+" --spread-bps 4 --slippage-bps 3"
            for fmt in ("html", "text"):
                status, text = self.cli(cmd+" --format "+fmt)
                self.assertEqual(status, 0)
                self.assertIn("4 bps full spread", text)
                self.assertIn("09:31 ET entry 53.20", text)
                self.assertIn("09:32 ET invalidation 51.00", text)
                self.assertIn("No estimate", text)
            original = json.loads(self.cli(fixtures.REPORT+" --format json")[1])
            updated = json.loads(self.cli(cmd+" --format json")[1])
            review = updated["newsletter"]["day_review"]
            self.assertEqual(review.pop("execution_assumptions"), costs.assumptions(4, 3))
            model, skipped = [r.pop("execution") for r in review["rows"]]
            self.assertEqual(model["status"], "modelled")
            self.assertEqual(skipped["status"], "unresolved")
            self.assertEqual(updated, original)

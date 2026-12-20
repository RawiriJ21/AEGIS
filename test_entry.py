"""Offline entry review against synthetic data and boundary cases."""
from contextlib import redirect_stdout, redirect_stderr
from copy import deepcopy
from datetime import timedelta
from decimal import Decimal
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import market
import snapshots
from swing.entry import assess, minimum_rr
from swing.report import build_swing
from test_swing import DAY, NOW, sample


PREVIOUS = DAY - timedelta(days=1)


def next_session_sample():
    record = sample()
    series = record["bars"]["AAPL"]
    # The setup qualifies on the prior session. Today's volume need not qualify.
    series[-2][-1] = 4_000_000
    series[-2][4] = 5050
    series[-1] = [str(DAY), 5000, 5100, 4900, 5025, 1_000_000]
    return record


def replay(record):
    return build_swing(4, record, NOW, PREVIOUS, "AAPL", check_on=DAY)


class EntryRules(unittest.TestCase):
    def setUp(self):
        self.plan = dict(entry_low=9900, entry_high=10000, invalidation=9600,
                         close=10400, reward=600, risk=400, atr=300)

    def test_nearest_edge_and_atr_boundaries(self):
        for close, status, distance, side in [
            (10301, "monitoring", 301, "above"), (10300, "approaching_entry", 300, "above"),
            (10001, "approaching_entry", 1, "above"), (10000, "within_entry_zone", 0, "inside"),
            (9900, "within_entry_zone", 0, "inside"), (9899, "monitoring", 1, "below"),
            (9600, "invalidated", 300, "below")]:
            with self.subTest(close=close):
                entry = assess(self.plan, Decimal("1.5"), close=close)
                self.assertEqual(entry["status"], status)
                self.assertEqual(entry["side"], side)
                self.assertAlmostEqual(entry["distance_pct"], distance * 100 / close)
                self.assertEqual(entry["ready_for_review"], status == "within_entry_zone")

    def test_equal_threshold_passes_but_display_rounding_does_not(self):
        entry = assess(self.plan, minimum_rr("1.50"), close=9901)
        self.assertTrue(entry["ready_for_review"])
        self.plan.update(reward=14999999, risk=10000000)
        below = assess(self.plan, minimum_rr("1.5"), close=9901)
        self.assertFalse(below["passes_min_rr"])
        self.assertFalse(below["ready_for_review"])
        self.assertEqual(below["group"], "below_min_rr")

    def test_recovery_after_touching_stop_is_still_invalidated(self):
        entry = assess(self.plan, 0, close=9950, low=9600)
        self.assertEqual(entry["distance_pct"], 0)
        self.assertEqual(entry["group"], "invalidated")
        self.assertFalse(entry["ready_for_review"])

    def test_above_zone_pass_can_never_enter_review_list(self):
        entry = assess(self.plan, minimum_rr("1.5"), close=10001)
        self.assertTrue(entry["passes_min_rr"])
        self.assertFalse(entry["ready_for_review"])
        self.assertEqual(entry["group"], "watchlist")

    def test_reject_unsafe_values(self):
        for value in ("-1", "NaN", "Infinity", "1e8", " ", "0.0000001", "1,25", "1" * 5000):
            with self.subTest(value=value[:18]), self.assertRaises(ValueError):
                minimum_rr(value)


class EntryReplay(unittest.TestCase):
    def test_prior_plan_frozen_despite_different_next_close_and_volume(self):
        r = next_session_sample()
        saved = deepcopy(r)
        prior = build_swing(4, r, NOW, PREVIOUS, "AAPL")
        after = replay(r)
        self.assertEqual(after["entry_review"]["session"], str(DAY))
        self.assertEqual(after["entry_review"]["groups"]["in_zone"], ["AAPL"])
        self.assertEqual(after["session"], str(PREVIOUS))
        self.assertEqual(after["rows"][0]["entry"]["close"], 50.25)
        self.assertEqual(prior["rows"][0]["entry"]["status"], "within_entry_zone")
        for field in ("score", "components", "levels"):
            self.assertEqual(prior["rows"][0][field], after["rows"][0][field])
        self.assertEqual(saved, r)

    def test_breached_low_has_priority_over_recovered_close(self):
        r = next_session_sample()
        r["bars"]["AAPL"][-1][3] = 4700
        result = replay(r)
        self.assertEqual(result["entry_review"]["groups"]["invalidated"], ["AAPL"])
        self.assertEqual(result["entry_review"]["groups"]["in_zone"], [])
        self.assertEqual(result["rows"][0]["state"], "ranked")
        self.assertEqual(result["status"], "COMPLETE")

    def test_check_date_must_be_next_and_in_snapshot(self):
        for base, check in ((None, DAY), (DAY, DAY), (DAY - timedelta(days=2), DAY),
                            (DAY, DAY+timedelta(days=3))):
            with self.subTest(base=base), self.assertRaises(ValueError):
                build_swing(4, sample(), NOW, base, check_on=check)

    def test_friday_to_monday_uses_the_trading_calendar(self):
        r = sample()
        friday, monday = DAY - timedelta(days=7), DAY - timedelta(days=4)
        bar = next(b for b in r["bars"]["AAPL"] if b[0] == str(friday))
        bar[-1] = 4_000_000
        doc = build_swing(4, r, NOW, friday, "AAPL", check_on=monday)
        self.assertEqual(doc["entry_review"]["groups"]["in_zone"], ["AAPL"])
        self.assertEqual(doc["entry_review"]["session"], str(monday))

    def test_unavailable_or_large_gap_never_shows_ready(self):
        for missing in (True, False):
            r = next_session_sample()
            if missing:
                r["bars"]["AAPL"].pop()
            else:
                r["bars"]["AAPL"][-1][1:5] = [3750, 5150, 3700, 5025]
            result = replay(r)
            self.assertEqual(result["status"], "UNAVAILABLE")
            self.assertEqual(result["entry_review"]["groups"]["unavailable"], ["AAPL"])
            self.assertFalse(result["rows"][0]["entry"]["ready_for_review"])

    def test_threshold_does_not_change_research_score_or_unranked_state(self):
        r = sample()
        unfiltered = build_swing(4, r, NOW)
        filtered = build_swing(4, r, NOW, min_rr="1.5")
        self.assertEqual(filtered["counts"], unfiltered["counts"])
        self.assertEqual(filtered["rows"][0]["score"], unfiltered["rows"][0]["score"])
        self.assertEqual(filtered["entry_review"]["groups"]["below_min_rr"], ["AAPL"])
        self.assertEqual(filtered["entry_review"]["groups"]["watchlist"], [])
        self.assertIsNone(filtered["rows"][1]["entry"])
        self.assertEqual(unfiltered["entry_review"]["groups"]["watchlist"], ["AAPL"])


class EntryCLI(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name) / "private"
        snapshots.save(next_session_sample(), self.root)

    def cli(self, *args):
        out = io.StringIO()
        with redirect_stdout(out), redirect_stderr(out), patch("feeds.download", side_effect=AssertionError), \
             patch("snapshots.save", side_effect=AssertionError), patch("market.ask_budget", side_effect=AssertionError):
            code = market.main(list(args), root=self.root, now=NOW)
        return code, out.getvalue()

    def test_invalid_arguments_block_io(self):
        for args in (["refresh", "--min-rr", "1"], ["scan", "--check-on", str(DAY)],
                     ["swing", "--check-on", str(DAY)], ["swing", "--min-rr", "nan"],
                     ["swing", "--min-rr", "-1"]):
            with self.subTest(args=args), self.assertRaises(SystemExit):
                self.cli(*args)

    def test_filter_suppresses_budget_prompt_and_keeps_research_details(self):
        code, out = self.cli("swing", "--as-of", str(PREVIOUS), "--symbols", "AAPL", "--size",
                             "--min-rr", "2", "--details")
        self.assertEqual(code, 0)
        self.assertIn("Below minimum T1/R: AAPL", out)
        self.assertIn("Prior lows", out)
        self.assertNotIn("Hypothetical whole shares", out)

    def test_json_and_terminal_agree_on_followup(self):
        args = ["swing", "--as-of", str(PREVIOUS), "--check-on", str(DAY), "--symbols", "AAPL"]
        code, out = self.cli(*args, "--format", "json")
        self.assertEqual(code, 0)
        report = json.loads(out)
        self.assertTrue(report["entry_review"]["next_session"])
        self.assertTrue(report["rows"][0]["entry"]["ready_for_review"])
        self.assertIn("In zone and passes filter: AAPL", self.cli(*args)[1])


class ReplaySearch(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name) / "private"
        self.data = sample()
        bars = self.data["bars"]["AAPL"]
        # Wednesday qualifies with a distant resistance. Thursday has low
        # relative volume, Friday has no follow-up in the snapshot.
        bars[-10][2] = 6000
        bars[-3][-1] = 4_000_000
        self.run_id = snapshots.save(self.data, self.root)

    def call_cli(self, *args):
        stream = io.StringIO()
        with redirect_stdout(stream), redirect_stderr(stream), patch("feeds.download", side_effect=AssertionError), \
             patch("snapshots.save", side_effect=AssertionError), patch("market.ask_budget", side_effect=AssertionError):
            code = market.main(list(args), root=self.root, now=NOW)
        return code, stream.getvalue()

    def search(self, *args):
        code, raw = self.call_cli("swing", "--run", str(self.run_id), "--find-replay",
                                  "--format", "json", *args)
        return code, json.loads(raw)

    def test_empty_explicit_pair_stays_empty(self):
        code, out = self.call_cli("swing", "--run", "1", "--as-of", str(PREVIOUS),
                                  "--check-on", str(DAY), "--min-rr", "1.5")
        self.assertEqual(code, 0)
        self.assertIn(f"No ranked setups on {PREVIOUS}. Nothing to check on {DAY}", out)

    def test_latest_eligible_signal_agrees_with_explicit_replay(self):
        code, doc = self.search("--min-rr", "1.5", "--symbols", "AAPL")
        self.assertEqual(code, 0)
        self.assertEqual(doc.pop("replay_search"), dict(sessions_checked=2, signal_candidates=["AAPL"]))
        self.assertEqual(doc, build_swing(1, self.data, NOW, DAY-timedelta(days=2), "AAPL",
                                          check_on=PREVIOUS, min_rr="1.5"))

    def test_selection_ignores_followup_success(self):
        self.data["bars"]["AAPL"][-2][3] = 4100
        self.run_id = snapshots.save(self.data, self.root)
        _, doc = self.search("--min-rr", "1.5")
        self.assertEqual(doc["session"], str(DAY-timedelta(days=2)))
        self.assertEqual(doc["entry_review"]["groups"]["invalidated"], ["AAPL"])

    def test_no_search_for_better_outcome_if_missing(self):
        self.data["bars"]["AAPL"].pop(-2)
        self.run_id = snapshots.save(self.data, self.root)
        code, doc = self.search("--symbols", "AAPL")
        self.assertEqual(code, 2)
        self.assertEqual(doc["entry_review"]["groups"]["unavailable"], ["AAPL"])
        self.assertEqual(doc["entry_review"]["session"], str(PREVIOUS))

    def test_no_match_preserves_threshold(self):
        code, doc = self.search("--min-rr", "100")
        self.assertEqual((code, doc["status"], doc["minimum_rr"]), (2, "NO_MATCH", 100))
        _, out = self.call_cli("swing", "--run", "1", "--find-replay", "--min-rr", "100")
        self.assertIn("NO MATCH", out)

    def test_exclusive_flags_fail_before_io(self):
        for args in (["refresh", "--run", "1"], ["swing"], ["swing", "--run", "1", "--size"],
                     ["swing", "--run", "1", "--as-of", str(PREVIOUS)],
                     ["swing", "--run", "1", "--check-on", str(DAY)]):
            with self.subTest(args=args), self.assertRaises(SystemExit):
                self.call_cli(*args, "--find-replay")

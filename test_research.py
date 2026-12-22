"""Synthetic bars and offline evidence checks. No external requests or private runs."""
from contextlib import redirect_stdout, redirect_stderr
from copy import deepcopy
from datetime import date, datetime, timedelta
from fractions import Fraction
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import market
import research
import snapshots
from backtest.diagnostics import compare_gaps, diagnostics
from backtest.report import backtest
from sessions import close
from test_backtest import fixture
from test_short import bearish_snapshot
from test_swing import sample, NOW, DAY

EXAMPLE = Path(__file__).parent / "examples" / "research.json"


def gap_run():
    record = sample(("NVDA", "SPY"), 100)
    for row in record["bars"]["NVDA"]:
        if row[0] >= "2026-11-23":
            row[1:5] = [6700, 6800, 6600, 6700]
        if row[0] == "2026-11-20":
            row[1:6] = [5000, 5100, 4750, 4800, 6000000]
    return record


class ResearchChecks(unittest.TestCase):
    def setUp(self):
        self.events = research.load_research(EXAMPLE)
        self.event = self.events[0]
        self.source = self.event["sources"][0]
        self.start = datetime.fromisoformat(self.source["available_at"])

    def at(self, stamp):
        return research.evidence_at(self.events, "NVDA", stamp)

    def test_publication_and_expiry_boundaries(self):
        self.assertFalse(self.at(self.start - timedelta(seconds=1)))
        self.assertEqual(self.at(self.start)[0]["status"], "primary")
        self.assertFalse(self.at(datetime.fromisoformat(self.source["expires_at"])))

    def test_reprints_count_once_and_disputes_respect_time(self):
        copy = dict(self.source, url="https://syndication.example.com/a", kind="report")
        independent = dict(copy, origin="wire", url="https://news.example.com/b")
        self.event["sources"].append(copy)
        self.assertEqual(self.at(self.start)[0]["origins"], 1)
        self.event["sources"].append(independent)
        self.assertEqual(self.at(self.start)[0]["status"], "multiple_origins")
        other = dict(independent, stance="disputes", available_at="2026-11-23T16:01:00-05:00",
                     url="https://news.example.com/c")
        self.event["sources"].append(other)
        early = self.at(close(self.start.date()))[0]
        self.assertEqual(early["status"], "multiple_origins")
        self.assertNotIn(other, early["sources"])
        self.assertEqual(self.at(close(date(2026, 11, 24)))[0]["status"], "disputed")

    def test_gap_cutoff_and_prior_news(self):
        gap = dict(previous="2026-11-20", session="2026-11-23", symbol="NVDA")
        self.assertTrue(research.gap_context(gap, self.events))
        for stamp in ["2026-11-20T16:00:00-05:00", "2026-11-23T09:30:01-05:00"]:
            self.source["available_at"] = stamp
            self.assertFalse(research.gap_context(gap, self.events))

    def test_early_close_and_watchlist(self):
        self.source.update(available_at="2026-11-27T13:01:00-05:00", expires_at="2026-11-28T00:00:00-05:00")
        self.assertFalse(self.at(close(date(2026, 11, 27))))
        results = research.evidence_at(self.events, "SPY", close(DAY))
        self.assertEqual(len(results), 2)
        self.assertTrue(all(x["link"] == "thematic" and x["status"] == "single_report" for x in results))
        self.assertFalse(research.evidence_at(self.events, "AAPL", close(DAY)))

    def test_malformed_or_unsafe_input(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "input.json"
            for field, bad in (("available_at", "2026-11-23T10:00:00"), ("expires_at", "2026-11-20T10:00:00Z"),
                               ("url", "http://example.org"), ("url", "https://user:secret@example.org/"),
                               ("origin", "wire\x1b[31m"), ("stance", "confirmed"), ("kind", "fact")):
                data = deepcopy(self.events)
                data[0]["sources"][0][field] = bad
                path.write_text(json.dumps(data))
                with self.subTest(field=field), self.assertRaises(ValueError):
                    research.load_research(path)
            for bad in ("{}", "[]", '[{"id":1,"id":2}]', " " * (research.MAX_BYTES + 1),
                        json.dumps(self.events * 2), json.dumps([dict(self.event, claim="bad\ntext")])):
                path.write_text(bad)
                with self.assertRaises(ValueError):
                    research.load_research(path)

    def test_duplicate_url_with_tracking_suffix_rejected(self):
        self.event["sources"].append(dict(self.source, origin="other", url=self.source["url"] + "?tracking=a"))
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "events.json"
            path.write_text(json.dumps(self.events))
            with self.assertRaises(ValueError):
                research.load_research(path)

    def test_later_story_cannot_inform_earlier_trade(self):
        doc = backtest(1, gap_run(), NOW, "NVDA", direction="short")
        research.attach_research(doc, self.events)
        trade = next(r for r in doc["rows"] if r["signal_day"] == "2026-11-20")
        self.assertEqual(trade["research"], [])
        self.assertEqual(trade["reason"], "gap_review")
        self.assertEqual(doc["gap_events"][0]["research_at_open"][0]["link"], "direct")

    def test_groups_disputed_priority_and_no_changes_to_execution(self):
        doc = backtest(1, bearish_snapshot(), NOW, "AAPL", direction="short", compare=True, valid_days=3)
        baseline = deepcopy(doc)
        event = self.events[2]
        event["watch"].append("AAPL")
        event["sources"][0]["stance"] = "disputes"
        research.attach_research(doc, self.events)
        for r, original in zip(doc["reports"], baseline["reports"]):
            self.assertEqual(r["research_groups"]["disputed"]["closed"], 1)
            self.assertEqual(r["stats"], original["stats"])
            self.assertEqual([{k: v for k, v in row.items() if k != "research"} for row in r["rows"]],
                             original["rows"])


class DiagnosticChecks(unittest.TestCase):
    def test_grouped_best_day_and_unclosed(self):
        def row(day, r):
            return dict(symbol="TEST", regime="mixed", exit_day=day, net_r=None if r is None else Fraction(r))
        result = diagnostics([row("B", "2"), row("A", "-1"), row("B", "1"), row("C", "-1"),
                              row("D", "-2"), row(None, None)])
        self.assertEqual(result["by_symbol"]["TEST"]["closed"], 5)
        self.assertEqual(result["by_exit_day"]["B"]["total_net_r"], 3)
        self.assertEqual(result["best_exit_day"]["remaining_mean_r"], -1.333333)
        self.assertEqual(result["best_exit_day"]["winning_r_pct"], 100)
        self.assertEqual(result["longest_losing_exit_day_streak"], 2)
        self.assertEqual(result["mean_win_r"], 1.5)

    def test_empty_and_single_exit_day(self):
        self.assertIsNone(diagnostics([])["best_exit_day"])
        r = dict(symbol="TEST", regime="mixed", exit_day="X", net_r=1)
        self.assertIsNone(diagnostics([r])["best_exit_day"]["remaining_mean_r"])
        self.assertIsNone(diagnostics([dict(r, net_r=-2)])["best_exit_day"])
        same_day = diagnostics([r, dict(r, net_r=-0.5), dict(r, exit_day="Y")])
        self.assertEqual(same_day["best_exit_day"]["day"], "Y")
        self.assertEqual(same_day["best_exit_day"]["winning_r_pct"], 50)

    def test_independent_and_ordered_filter_counts(self):
        report = backtest(1, fixture(), NOW, "AAPL", min_rr=100, min_score=100, regime="bearish")
        f = report["filter_counts"]
        self.assertEqual(f["alone"], dict(min_rr=2, min_score=2, regime=2))
        self.assertEqual(f["sequential"], dict(min_rr=2, min_score=0, regime=0))
        self.assertEqual(sum(f["sequential"].values()) + f["passed"], f["ranked"])

    def test_one_gap_nineteen_windows_and_no_lookahead(self):
        r = gap_run()
        doc = backtest(4, r, NOW)
        self.assertEqual(len(doc["gap_events"]), 1)
        gap = doc["gap_events"][0]
        self.assertEqual((gap["previous"], gap["session"]), ("2026-11-20", "2026-11-23"))
        self.assertEqual(len(gap["affected_sessions"]), 19)
        self.assertEqual(doc["partial_sessions"], 19)
        self.assertEqual(backtest(4, r, NOW, as_of=date(2026, 11, 20))["gap_events"], [])

    def test_cross_feed_does_not_change_prices_or_clear_review(self):
        doc = backtest(4, gap_run(), NOW, "NVDA")
        baseline = deepcopy(doc)
        peer = gap_run()
        peer["source"] = "alpaca-iex"
        gap = doc["gap_events"][0]
        target = next(b for b in peer["bars"]["NVDA"] if b[0] == gap["session"])
        for price, status in [(6000, "same_direction_large_gap"), (5900, "below_review_threshold"),
                              (3500, "direction_mismatch")]:
            target[1:5] = [price] * 4
            compare_gaps(doc, 5, peer, NOW)
            self.assertEqual(gap["comparison"]["status"], status)
            self.assertEqual(doc["stats"], baseline["stats"])
            self.assertEqual(doc["rows"], baseline["rows"])
            self.assertEqual(doc["status"], "PARTIAL")
        peer["bars"]["NVDA"].remove(target)
        compare_gaps(doc, 5, peer, NOW)
        self.assertEqual(gap["comparison"]["status"], "missing_session")
        peer["symbols"].remove("NVDA")
        compare_gaps(doc, 5, peer, NOW)
        self.assertEqual(gap["comparison"]["status"], "missing_symbol")
        with self.assertRaises(ValueError):
            compare_gaps(doc, 4, gap_run(), NOW)

    def test_reference_date_limit(self):
        doc = backtest(4, gap_run(), NOW, "NVDA")
        peer = gap_run()
        peer.update(source="alpaca-iex", started="2026-11-20T23:00:00+00:00")
        compare_gaps(doc, 5, peer, NOW)
        self.assertEqual(doc["gap_events"][0]["comparison"]["status"], "missing_session")
        peer.update(started="2026-12-25T23:00:00+00:00")
        with self.assertRaises(ValueError):
            compare_gaps(doc, 5, peer, NOW)


class OfflineCLI(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "private"
        snapshots.save(gap_run(), self.root)
        snapshots.save(dict(gap_run(), source="alpaca-iex"), self.root)
        self.db = self.root / "daily.sqlite3"
        self.before = self.db.read_bytes()

    def run_cli(self, args):
        with patch("socket.socket", side_effect=AssertionError("network")), redirect_stdout(io.StringIO()) as output:
            code = market.main(args.split() + ["--research", str(EXAMPLE)], root=self.root, now=NOW)
        self.assertEqual(self.db.read_bytes(), self.before)
        return code, output.getvalue()

    def test_backtest_text_and_json(self):
        cmd = "backtest --run 1 --direction short --compare-entries --compare-gaps latest"
        code, out = self.run_cli(cmd)
        self.assertEqual(code, 2)
        for marker in ("19 affected session(s)", "same_direction_large_gap", "gap open", "nvidia supports"):
            self.assertIn(marker, out)
        _, raw = self.run_cli(cmd + " --format json")
        doc = json.loads(raw)
        self.assertEqual(doc["gap_reference"]["run"], 2)
        for report in doc["reports"]:
            self.assertEqual(report["gap_events"], doc["gap_events"])
            self.assertIn("diagnostics", report)
            self.assertIn("research_groups", report)

    def test_scans_and_swing_replay(self):
        for action in ("scan", "swing"):
            code, out = self.run_cli(action + " --run 1 --symbols NVDA --as-of 2026-12-18 --details")
            self.assertEqual(code, 2)
            self.assertIn("NVDA 2026-11-23 gap open", out)
            self.assertNotIn("NVDA 2026-12-18 close", out)
            _, raw = self.run_cli(action + " --run 1 --symbols NVDA --as-of 2026-11-20 --format json")
            self.assertNotIn("nvda-ceo-return", raw)

    def test_invalid_combinations(self):
        for cmd in ("refresh --research foo", "scan --compare-gaps latest", "swing --diagnostics",
                    "backtest --run 1 --compare-gaps 0", "doctor --research foo"):
            with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                market.main(cmd.split(), root=self.root, now=NOW)

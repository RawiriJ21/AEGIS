"""Synthetic bars and offline runs. The comparison never replaces a strict result."""
from copy import deepcopy
import json
import unittest

import intraday_study as study
from test_intraday import bar, REPORT
from test_intraday_study import COSTS, pages, REFRESH, RUN
import test_stock_validation as fixtures


def path(n=390):
    rows = [bar(i) for i in range(n)]
    rows[:3] = [bar(0, 5400, opening=5201), bar(1, 5500, opening=5350), bar(2, low=5100)]
    return rows


def replay(bars, *, short=False, count=390, **fields):
    row = dict(symbol="SIM", status="order_unknown", side="long", trigger=53, invalidation=51,
               target=55, high=55, low=51, open=52)
    row.update(fields)
    if short:
        bars = [[i, 10000-o, 10000-l, 10000-h, 10000-c, v] for i, o, h, l, c, v in bars]
        row.update(side="short", high=100-row["low"], low=100-row["high"])
        for key in ("open", "trigger", "invalidation", "target"):
            row[key] = 100-row[key]
    return study.compare(row, bars, count, COSTS, compare_opens=True)


class OpeningReview(unittest.TestCase):
    def test_same_initial_decision_preserves_bars_and_original_scores(self):
        bars = path()
        before = deepcopy(bars)
        for short in (False, True):
            result = replay(bars, short=short)
            for out in result["outcomes"].values():
                self.assertEqual(out["execution"], {"status": "unresolved"})
            check = result["open_check"]
            self.assertEqual(check["status"], "replayed")
            self.assertNotEqual(check["daily_open"], check["minute_open"])
            other = check["outcomes"]
            self.assertEqual(other["immediate"]["execution"]["entry_reference"], 46.5 if short else 53.5)
            self.assertEqual(other["immediate"]["execution"]["exit_reason"], "target")
            self.assertEqual(other["confirm_close"]["sequence"]["status"], "unconfirmed")
            self.assertEqual(other["wait_5"]["sequence"]["status"], "expired_while_waiting")
        self.assertEqual(before, bars)

    def test_straddling_trigger_even_by_a_cent_stays_unresolved(self):
        for short in (False, True):
            for daily, minute, why in ((53, 5301, "trigger"), (51, 5101, "invalidation"), (55, 5499, "target")):
                bars = path()
                bars[0] = bar(0, 5500, 5100, minute)
                check = replay(bars, short=short, open=daily)["open_check"]
                self.assertIn(why, check["reason"])
                self.assertNotIn("outcomes", check)

    def test_both_open_beyond_trigger_still_skips(self):
        for short in (False, True):
            bars = path()
            bars[0] = bar(0, 5400, opening=5351)
            other = replay(bars, short=short, open=53.5)["open_check"]["outcomes"]
            self.assertEqual(other["immediate"]["sequence"]["status"], "opened_beyond")
            self.assertEqual(other["immediate"]["execution"], {"status": "no_entry"})

    def test_first_minute_must_contain_both_opens(self):
        bars = path()
        bars[0] = bar(0, 5400, 5201, 5201)
        self.assertIn("contain both", replay(bars)["open_check"]["reason"])

    def test_early_close_and_missing_tail_after_target(self):
        self.assertEqual(replay(path(210), count=210)["open_check"]["status"], "replayed")
        self.assertIn("missing", replay(path(389))["open_check"]["reason"])
        bars = path()
        bars[50][0] += 1
        self.assertIn("missing", replay(bars)["open_check"]["reason"])

    def test_range_and_daily_only_crossings_block_the_alternate(self):
        for fields in (dict(high=54.99), dict(low=51.01), dict(high=55.01, target=55.01),
                       dict(low=50.99, invalidation=50.99)):
            check = replay(path(), **fields)["open_check"]
            self.assertEqual(check["status"], "withheld")
            self.assertNotIn("outcomes", check)

    def test_intrabar_order_stays_unknown(self):
        bars = path()
        bars[0] = bar(0, 5400, 5100, 5201)
        other = replay(bars)["open_check"]["outcomes"]["immediate"]
        self.assertEqual(other["sequence"]["status"], "order_unknown")
        self.assertEqual(other["execution"], {"status": "unresolved"})

    def test_no_extra_replay_for_matched_opens_withheld_data_or_existing_no_break(self):
        for result in (replay(path(), open=52.01), replay(path(), open=52.01, high=54),
                       replay(path(), status="withheld"), replay([]), replay(path()[1:]),
                       replay([bar(i, opening=5201) for i in range(390)], high=53, low=51.5,
                              status="no_break", invalidation_reached=False, beyond_trigger=False)):
            self.assertNotIn("open_check", result)


class SessionCounts(unittest.TestCase):
    def test_each_session_counted_once_per_rule(self):
        win = fixtures.idea("A", "long", 1)
        gap = fixtures.idea("B", "short", "unresolved")
        skip = fixtures.idea("C", "short", "no_entry")
        days = [fixtures.day("a"), fixtures.day("b", win), fixtures.day("c", skip),
                fixtures.day("d", gap, skip), fixtures.day("e", gap, win),
                dict(fixtures.day("f"), partial=True), dict(fixtures.day("g", skip), partial=True)]
        win["outcomes"]["wait_5"] = skip["outcomes"]["wait_5"]
        counts = study.period(days)["session_counts"]
        self.assertEqual(counts["immediate"], dict(empty=1, skipped=1, unresolved=1, modelled=1,
                                                   modelled_with_unknown=1, partial_no_entry=2))
        self.assertEqual(counts["wait_5"]["skipped"], 2)
        self.assertEqual(counts["wait_5"]["unresolved"], 2)
        for stats in counts.values():
            self.assertEqual(sum(stats.values()), len(days))


class OfflineComparison(unittest.TestCase):
    def setUp(self):
        self.cli = fixtures.Validation()
        self.addCleanup(self.cli.doCleanups)
        self.cli.setUp()

    def test_same_pins_strict_unchanged_and_periods_separate(self):
        self.cli.fetch(fixtures.TWO, pages(bars=path())+pages("2026-11-24"))
        cmd = fixtures.SPLIT+" --format json"
        original = json.loads(self.cli.offline(cmd, 2))
        result = json.loads(self.cli.offline(cmd+" --compare-opens", 2))
        self.assertEqual(result["status"], "PARTIAL")
        check = result["days"][0]["rows"][0].pop("open_check")
        self.assertEqual(check["status"], "replayed")
        early = result["periods"]["in_sample"].pop("open_comparison")
        late = result["periods"]["holdout"].pop("open_comparison")
        self.assertEqual((early["conflicts"], early["replayed"], late["conflicts"]), (1, 1, 0))
        self.assertEqual(early["summary"][0]["modelled"], 1)
        self.assertIsNone(late["summary"][0]["mean_net_r"])
        self.assertEqual(result, original)

    def test_no_holdout_and_one_conflict_message(self):
        self.cli.fetch(REFRESH, pages(bars=path()))
        cmd = RUN+" --compare-opens --details --format "
        data = json.loads(self.cli.offline(cmd+"json", 2))
        self.assertEqual(data["summary"][0]["unresolved"], 1)
        self.assertEqual(data["open_comparison"]["summary"][0]["unresolved"], 0)
        for fmt in ("text", "html"):
            out = self.cli.offline(cmd+fmt, 2)
            self.assertEqual(out.count("First minute opened at 52.01 vs daily 52.00."), 1)
            self.assertIn("Exploratory replay only", out)
            self.assertIn("When did the rules sit out?", out)

    def test_rejected_open_remains_in_denominator(self):
        bars = path()
        bars[0] = bar(0, 5400, opening=5301)
        self.cli.fetch(REFRESH, pages(bars=bars))
        cmd = RUN+" --compare-opens --details"
        data = json.loads(self.cli.offline(cmd+" --format json", 2))
        self.assertEqual(data["open_comparison"]["withheld"], 1)
        self.assertEqual(data["open_comparison"]["summary"], data["summary"])
        self.assertIn("disagree at the trigger", self.cli.offline(cmd, 2))

    def test_study_only(self):
        for command in (REFRESH, REPORT, "scan"):
            with self.assertRaises(SystemExit):
                self.cli.offline(command+" --compare-opens")

"""Exercise compact reports with local snapshots and synthetic bars."""
import json
import unittest

import study_output
import test_open_comparison as opening
import test_stock_validation as fx


class TerminalStudy(unittest.TestCase):
    def setUp(self):
        self.cli = fx.Validation()
        self.addCleanup(self.cli.doCleanups)
        self.cli.setUp()

    def test_summary_keeps_scores_and_omits_trade_log(self):
        self.cli.fetch(fx.REFRESH, fx.pages())
        summary = self.cli.offline(fx.RUN+" --summary-only")
        full = self.cli.offline(fx.RUN+" --details")
        self.assertIn("Minute replay", full)
        self.assertIn("COMPLETE", summary)
        self.assertIn("4 bps full spread", summary)
        self.assertIn("3 bps slippage per side", summary)
        self.assertIn("Strict sessions", summary)
        self.assertNotIn("Opening checks", summary)
        self.assertNotIn("Minute replay", summary)
        self.assertNotIn("Outside watch", summary)
        self.assertNotIn("Simulation ·", summary)
        self.assertNotIn("<html", summary)
        self.assertEqual(summary, self.cli.offline(fx.RUN+" --format text --summary-only"))

    def test_periods_match_saved_results_with_separate_exploratory_scores(self):
        self.cli.fetch(fx.TWO, fx.pages(bars=opening.path())+fx.pages("2026-11-24"))
        cmd = fx.SPLIT+" --compare-opens"
        doc = json.loads(self.cli.offline(cmd+" --format json", 2))
        summary = self.cli.offline(cmd+" --summary-only", 2)
        self.assertIn("PARTIAL", summary)
        self.assertIn("Partial coverage", summary)
        self.assertIn("Development", summary)
        self.assertIn("Holdout", summary)
        self.assertEqual(summary.count("Strict sessions"), 2)
        self.assertEqual(summary.count("Exploratory"), 1)
        self.assertNotIn("Minute replay", summary)
        expected = []
        for part in doc["periods"].values():
            tables = [study_output.table(part["summary"]), study_output.dependence(part),
                      study_output.groups(part), study_output.session_table(part)]
            if part["open_comparison"]["replayed"]:
                tables.append(study_output.table(part["open_comparison"]["summary"]))
            for rows in tables:
                next(rows)
                expected.extend(" ".join(map(str, row)).split() for row in rows)
        actual = [line.split() for line in summary.splitlines()
                  if line.startswith((*study_output.NAMES.values(), "Long ", "Short ", "SPY "))]
        self.assertEqual(expected, actual)

    def test_withheld_comparison_has_counts_without_duplicate_scores(self):
        bars = opening.path()
        bars[0] = opening.bar(0, 5400, opening=5301)
        self.cli.fetch(fx.REFRESH, fx.pages(bars=bars))
        summary = self.cli.offline(fx.RUN+" --compare-opens --summary-only", 2)
        self.assertIn("0 replayed · 1 withheld", summary)
        self.assertNotIn("Exploratory", summary)

    def test_only_text_studies_accept_summary(self):
        for cmd in (fx.REFRESH, "scan", opening.REPORT, fx.RUN+" --format html",
                    fx.RUN+" --format json", fx.RUN+" --details"):
            with self.subTest(cmd=cmd), self.assertRaises(SystemExit):
                self.cli.offline(cmd+" --summary-only")

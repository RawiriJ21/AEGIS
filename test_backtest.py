"""Generated prices only. No live feed, key or external service required."""
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from datetime import date
from fractions import Fraction
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from aegis import Bar
from backtest.execution import simulate
from backtest.report import backtest
from backtest.terminal import render_backtest
import market
from sessions import DAYS
import snapshots
from test_swing import sample, NOW, DAY


class DailyModel(unittest.TestCase):
    def setUp(self):
        idx = DAYS.index(DAY)
        self.days = DAYS[idx-2:idx+1]
        self.signal = Bar(DAYS[idx-3], 1000, 1200, 900, 1050, 5000)
        self.plan = dict(entry_low=980, entry_high=1000, invalidation=900, target1=1200)

    def play(self, *bars, hold=3, cost=0):
        prices = {d: Bar(d, *b, 5000) for d, b in zip(self.days, bars) if b}
        return simulate(self.plan, self.signal, self.days[:len(bars)], prices, hold, cost)[0]

    def test_no_intraday_fill_after_open_outside_zone(self):
        for opening in (979, 1001):
            row = self.play((opening, 1250, 950, 1150))
            self.assertEqual(row["outcome"], "no_entry")
            self.assertIsNone(row["net_r"])

    def test_inclusive_price_boundaries_and_fixed_r(self):
        for opening in (980, 1000):
            row = self.play((opening, 1200, 940, 1150))
            self.assertEqual(row["outcome"], "target")
            self.assertEqual(row["net_r"], Fraction(1200-opening, 100))

    def test_ambiguous_bar_counts_stop_first(self):
        row = self.play((1000, 1200, 900, 1150))
        self.assertTrue(row["ambiguous"])
        self.assertEqual((row["outcome"], row["net_r"]), ("stop", -1))

    def test_open_through_stop_can_lose_more_than_one_r(self):
        row = self.play((1000, 1100, 940, 1000), (850, 1300, 830, 910))
        self.assertEqual((row["outcome"], row["net_r"]), ("stop_gap", Fraction(-3, 2)))
        self.assertFalse(row["ambiguous"])

    def test_open_through_target_capped_before_intraday_stop(self):
        row = self.play((1000, 1150, 930, 1000), (1210, 1300, 850, 1060))
        self.assertEqual((row["outcome"], row["exit"], row["net_r"]), ("target", 12, 2))
        self.assertFalse(row["ambiguous"])

    def test_time_exit_costs_both_legs(self):
        row = self.play((1000, 1120, 980, 1100), hold=1, cost=10)
        self.assertEqual((row["outcome"], row["gross_r"], row["net_r"]),
                         ("timeout", 1, Fraction(979, 1000)))

    def test_never_force_close_at_snapshot_end(self):
        for row in (self.play(), self.play((1000, 1100, 950, 1080))):
            self.assertEqual(row["outcome"], "pending")
            self.assertIsNone(row["exit"])
            self.assertIsNone(row["net_r"])

    def test_missing_or_large_gap_quarantined(self):
        for second in (None, (750, 1200, 710, 1110)):
            row = self.play((1000, 1100, 940, 1000), second, (1000, 1220, 980, 1210))
            self.assertEqual(row["outcome"], "unavailable")
            self.assertIsNone(row["net_r"])


def fixture():
    record = sample()
    record["bars"]["AAPL"][-4][-1] *= 2
    return record


class SnapshotBacktest(unittest.TestCase):
    def test_report_uses_closed_results_only(self):
        doc = backtest(4, fixture(), NOW, "AAPL")
        self.assertEqual(doc["outcomes"], {"target": 1, "pending": 1})
        self.assertEqual(doc["stats"]["win_pct"], 100)
        self.assertEqual(doc["stats"]["mean_net_r"], 0.47475)
        self.assertEqual(doc["stats"]["worst_net_r"], 0.47475)
        self.assertEqual(doc["symbols"], ["AAPL"])
        self.assertEqual(sum(doc["screening"].values()), doc["sessions"])
        self.assertEqual(doc["rows"][0]["net_r"], 0.47475)
        json.dumps(doc, allow_nan=False)

    def test_threshold_includes_exact_match_and_excludes_lower_pending_setup(self):
        doc = backtest(4, fixture(), NOW, "AAPL", min_rr="0.5")
        self.assertEqual(doc["outcomes"], {"target": 1})
        self.assertEqual(doc["screening"]["below_min_rr"], 1)
        self.assertEqual(doc["rows"][0]["levels"]["reward_risk"], 0.5)

    def test_floor_and_empty_results(self):
        doc = backtest(4, fixture(), NOW, min_rr="100")
        self.assertEqual(doc["status"], "NO_MATCH")
        self.assertEqual(doc["screening"]["below_min_rr"], 2)
        self.assertIsNone(doc["stats"]["win_pct"])
        self.assertIsNone(doc["stats"]["mean_net_r"])
        with redirect_stdout(io.StringIO()) as out:
            render_backtest(doc, True)
        self.assertIn("No closed trades", out.getvalue())

    def test_as_of_is_a_hard_cutoff(self):
        record = fixture()
        cutoff = date.fromisoformat(record["bars"]["AAPL"][-4][0])
        doc = backtest(4, record, NOW, as_of=cutoff)
        self.assertEqual(doc["outcomes"], {"pending": 1})
        record["bars"]["AAPL"][-3][1:5] = [5000, 6000, 3000, 4900]
        self.assertEqual(doc, backtest(4, record, NOW, as_of=cutoff))
        later = backtest(4, record, NOW)
        self.assertEqual(later["rows"][0]["levels"], doc["rows"][0]["levels"])
        self.assertEqual(later["rows"][0]["outcome"], "stop")
        self.assertEqual(later["stats"]["ambiguous"], 1)

    def test_missing_follow_up_never_skipped(self):
        record = fixture()
        del record["bars"]["AAPL"][-3]
        doc = backtest(4, record, NOW)
        self.assertEqual(doc["status"], "PARTIAL")
        self.assertEqual(doc["outcomes"], {"unavailable": 1})
        self.assertEqual(doc["rows"][0]["reason"], "missing_bar")
        self.assertIsNone(doc["stats"]["win_pct"])

    def test_same_symbol_overlap_and_reentry_after_exit(self):
        record = fixture()
        for bar in record["bars"]["AAPL"][-3:]:
            bar[2:6] = [5050, 4950, 5000, 5_000_000]
        doc = backtest(4, record, NOW, hold=2, cost_bps=0)
        # The second trade is still open at the final close and owns that slot.
        self.assertEqual(doc["screening"]["overlap"], 2)
        self.assertEqual(doc["outcomes"], {"timeout": 1, "pending": 1})
        self.assertEqual(doc["stats"]["flat"], 1)
        self.assertEqual(doc["rows"][0]["exit_day"], doc["rows"][1]["signal_day"])

    def test_missing_spy_and_short_history(self):
        for record in (sample(("AAPL",)), sample(count=33)):
            with self.assertRaises(ValueError):
                backtest(1, record, NOW)

    def test_reject_invalid_parameters(self):
        for opts in (dict(cost_bps=-1), dict(cost_bps=101), dict(hold=0), dict(hold=21),
                     dict(min_rr="NaN"), dict(as_of=date(2026, 12, 21)),
                     dict(as_of=date(2026, 12, 13))):
            with self.subTest(opts=opts), self.assertRaises(ValueError):
                backtest(1, fixture(), NOW, **opts)

    def test_cli_offline_and_read_only(self):
        with TemporaryDirectory() as td:
            root = Path(td) / "private"
            record = fixture()
            original = deepcopy(record)
            snapshots.save(record, root)
            path = root / "daily.sqlite3"
            before = path.read_bytes()
            with patch("socket.socket", side_effect=AssertionError("network")), redirect_stdout(io.StringIO()) as out:
                code = market.main(["backtest", "--run", "1", "--format", "json", "--symbols", "AAPL",
                                    "--cost-bps", "0", "--hold", "3"], root=root, now=NOW)
            self.assertEqual(code, 0)
            doc = json.loads(out.getvalue())
            self.assertEqual(doc["schema"], "aegis.backtest.v1")
            self.assertEqual(doc["stats"]["mean_net_r"], 0.5)
            self.assertEqual(path.read_bytes(), before)
            self.assertEqual(snapshots.load("market-history", 1, root)[1], original)

    def test_cli_blocks_incompatible_options(self):
        for command in ("backtest", "backtest --run 1 --find-replay", "backtest --run 1 --interval 1w",
                        "backtest --run 1 --size --symbols AAPL", "refresh --hold 3", "swing --cost-bps 5"):
            with self.subTest(command=command), redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                market.main(command.split(), now=NOW)

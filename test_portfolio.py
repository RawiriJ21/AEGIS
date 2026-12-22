"""Whole-share book, settlement chronology and historical announcement cutoffs."""
from contextlib import redirect_stderr, redirect_stdout
from datetime import date
from fractions import Fraction
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import archive
from backtest.portfolio import allocate, Limits
from backtest.report import backtest
import market
from research import gap_context, load_research, evidence_at
from sessions import close, DAYS
import snapshots
from test_archive import record
from test_backtest import fixture
from test_short import bearish_snapshot
from test_swing import NOW


D = DAYS[50:56]


def signal(sym, i=0, score=60):
    return dict(signal_day=str(D[i]), symbol=sym, score=score, direction="long", outcome="pending",
                entry_day=None, levels=dict(entry_low=99, entry_high=100, invalidation=98, risk=2))


def book(pairs, limits=Limits(10000), fee=0):
    return allocate(limits, fee, D, [r for r, _ in pairs], [d for _, d in pairs])


class Allocation(unittest.TestCase):
    def test_bounds(self):
        for args in [(0,), (True,), (10**9+1,), (10000, 0), (10000, 101, 100),
                     (10000, 10, 10001), (10000, 10, 20, 0), (10000, 10, 20, 11)]:
            with self.assertRaises(ValueError):
                Limits(*args)

    def test_trade_risk_and_fees_included_before_fill(self):
        result = book([(signal("AAPL"), None)], fee=5)
        row, = result["decisions"]
        self.assertEqual(row["shares"], 23)
        self.assertEqual(row["reserved_usd"], 2301.15)
        self.assertEqual(row["planned_loss_usd"], 48.277)
        self.assertLessEqual(row["planned_loss_usd"], 50)

    def test_priority_uses_score_then_symbol_even_if_missed(self):
        missed = dict(signal("AAPL", score=80), outcome="no_entry")
        orders = [(signal("AMD", score=80), None), (signal("QQQ"), None), (missed, D[2])]
        result = book(orders, Limits(10000, max_positions=1))
        self.assertEqual(result["decisions"][0]["symbol"], "AAPL")
        self.assertEqual(result["counts"], {"missed": 1, "skipped": 2})
        self.assertEqual(result["skipped_by"], {"slots": 2})

    def test_total_risk_limits_partial_size(self):
        result = book([(signal(s), None) for s in ("AMD", "NVDA", "SPY")], Limits(10000, 50, 75))
        self.assertEqual([d["shares"] for d in result["decisions"]], [25, 12, 0])
        self.assertEqual(result["peak_planned_loss_usd"], 74)
        self.assertEqual(result["skipped_by"], {"total_risk": 1})

    def test_cash_cap_prevents_leverage(self):
        for direction in ("short", "long"):
            order = signal("NVDA")
            if direction == "short":
                order["direction"] = direction
                order["levels"]["invalidation"] = 101
            result = book([(order, None)], Limits(200, 10000, 10000), fee=5)
            self.assertEqual(result["decisions"][0]["shares"], 1)
            self.assertEqual(result["peak_reserved_usd"], 100.05)
            self.assertEqual(result["net_usd"], 0)

    def test_expired_reservation_releases_slot_for_same_close(self):
        first = dict(signal("AAPL"), outcome="no_entry")
        orders = [(first, D[2]), (signal("QQQ", 1), None), (signal("SPY", 2), None)]
        result = book(orders, Limits(10000, max_positions=1))
        self.assertEqual([d["status"] for d in result["decisions"]], ["missed", "skipped", "pending"])
        self.assertEqual(result["peak_slots"], 1)

    def test_nvda_gap_example_from_mac(self):
        # Synthetic levels reproduce the supplied entry, stop and exit.
        row = dict(signal("NVDA"), levels=dict(entry_low=140, entry_high=140.14, invalidation=133.17, risk=6.97),
                   entry=140.14, exit=129.99, outcome="stop_gap", entry_day=str(D[1]), exit_day=str(D[2]),
                   net_r=Fraction(-1015, 697)-Fraction(27013*5, 10000*697))
        result = book([(row, D[2])], fee=5)
        trade, = result["decisions"]
        self.assertEqual(trade["shares"], 7)
        self.assertAlmostEqual(trade["planned_loss_usd"], 49.7466, places=3)
        self.assertAlmostEqual(trade["net_usd"], -71.9955, places=3)
        self.assertEqual(result["losses_beyond_plan"], 1)
        self.assertAlmostEqual(trade["excess_loss_usd"], 22.2489, places=3)
        self.assertEqual(result["max_closed_drawdown_usd"], -trade["net_usd"])

    def test_future_price_changes_cannot_change_earlier_allocations(self):
        def run(diff):
            row = dict(signal("AAPL"), outcome="timeout", entry=100, exit=100+diff,
                       net_r=Fraction(diff, 2), entry_day=str(D[1]), exit_day=str(D[3]))
            return book([(row, D[3]), (signal("QQQ", 2), None), (signal("JPM", 3), None)])
        gain, loss = run(2), run(-2)
        self.assertEqual(gain["decisions"][1], loss["decisions"][1])
        self.assertGreater(gain["decisions"][2]["shares"], loss["decisions"][2]["shares"])

    def test_short_reservation_uses_low_for_loss_high_for_cash(self):
        row = dict(signal("AAPL"), direction="short",
                   levels=dict(entry_low=99, entry_high=100, invalidation=101, risk=2))
        result = book([(row, None)], fee=5)
        item, = result["decisions"]
        self.assertEqual(item["shares"], 23)
        self.assertEqual(item["planned_loss_usd"], 48.3)
        self.assertEqual(item["reserved_usd"], 2301.15)

    def test_exit_day_grouping_and_future_cash(self):
        pairs = []
        for s, diff in [("AAPL", -2), ("AMD", 2)]:
            row = dict(signal(s), outcome="timeout", entry=100, exit=100+diff, net_r=Fraction(diff, 2),
                       entry_day=str(D[1]), exit_day=str(D[3]))
            pairs.append((row, D[3]))
        pairs.extend([(signal("JPM", 2), None), (signal("LMT", 3), None)])
        result = book(pairs)
        self.assertEqual(result["max_closed_drawdown_usd"], 0)
        self.assertEqual(result["realized_equity_usd"], 10000)
        self.assertEqual([d["shares"] for d in result["decisions"]], [25, 25, 0, 25])

    def test_open_data_break_stops_cash_reuse(self):
        for reason, entry in [("missing_bar", None), ("gap_review", str(D[1]))]:
            row = dict(signal("AMD"), outcome="unavailable", entry_day=entry,
                       blocked_on=str(D[2]), reason=reason)
            result = book([(row, D[3]), (signal("QQQ", 2), None)])
            self.assertEqual(result["halted_on"], str(D[2]))
            self.assertEqual(result["unprocessed"], 1)
            self.assertEqual(result["counts"], {"unresolved": 1})

    def test_block_before_entry_is_separate_from_loss(self):
        row = dict(signal("AMD"), outcome="unavailable", blocked_on=str(D[1]), reason="gap_review")
        result = book([(row, D[4]), (signal("QQQ", 1), None)], Limits(10000, max_positions=1))
        self.assertEqual(result["counts"], {"blocked": 1, "pending": 1})
        self.assertEqual(result["realized_equity_usd"], 10000)

    def test_settlement_disagreement_blocks_output(self):
        row = dict(signal("AMD"), outcome="target", entry=100, exit=102, net_r=0,
                   entry_day=str(D[1]), exit_day=str(D[2]))
        with self.assertRaisesRegex(ValueError, "settlement"):
            book([(row, D[2])])


class Integration(unittest.TestCase):
    def test_both_sides_and_comparisons_preserve_baseline(self):
        for raw, side in [(fixture(), "long"), (bearish_snapshot(), "short")]:
            h = archive.History(record(raw))
            opts = dict(compare=True, valid_days=3, direction=side)
            baseline = backtest(1, h, NOW, **opts)
            with_book = backtest(1, h, NOW, portfolio=Limits(10000), **opts)
            for report in with_book["reports"]:
                ledger = report.pop("portfolio")
                self.assertEqual(len(ledger["decisions"]), len(report["rows"]))
                self.assertEqual(ledger["limits"]["capital_usd"], 10000)
            self.assertEqual(baseline, with_book)

    def test_independent_cash_and_pending_at_split(self):
        raw = record()
        split = date.fromisoformat(raw["bars"]["AAPL"][-3][0])
        def replay():
            return backtest(1, archive.History(raw), NOW, holdout=split, portfolio=Limits(10000))["periods"]
        first = replay()
        self.assertEqual(first["in_sample"]["portfolio"]["counts"], {"pending": 1})
        self.assertEqual(first["holdout"]["portfolio"]["realized_equity_usd"], 10000)
        raw["bars"]["AAPL"][-3][1:5] = [9000]*4
        self.assertEqual(first["in_sample"], replay()["in_sample"])

    def test_small_cash_and_empty_reports(self):
        for options in ({}, {"min_score": 100}):
            report = backtest(1, fixture(), NOW, portfolio=Limits(1), **options)
            self.assertEqual(report["portfolio"]["net_usd"], 0)
            self.assertEqual(report["portfolio"]["peak_slots"], 0)

    def test_cli_offline_and_guards(self):
        with TemporaryDirectory() as tmp, patch("feeds.download") as network:
            root = Path(tmp)
            snapshots.save(record(), root)
            cmd = "backtest --archive 1 --portfolio-usd 10000 --risk-bps 50 --audit"
            for suffix in ("", " --format json"):
                out = StringIO()
                with redirect_stdout(out):
                    self.assertEqual(market.main((cmd+suffix).split(), root=root, now=NOW), 0)
                if suffix:
                    doc = json.loads(out.getvalue())
                    self.assertEqual(doc["portfolio"]["net_usd"], 22.788)
                    self.assertEqual(doc["audit"]["ledgers"][0]["checked"], 1)
                else:
                    self.assertIn("Hypothetical portfolio", out.getvalue())
            for args in ("refresh --portfolio-usd 10", "backtest --run 1 --max-positions 2",
                         "backtest --run 1 --portfolio-usd 0", cmd+" --max-risk-bps 20"):
                with redirect_stderr(StringIO()), self.assertRaises(SystemExit):
                    market.main(args.split(), root=root, now=NOW)
            network.assert_not_called()

    def test_curated_announcements_visible_at_gap_only_after_prior_close(self):
        events = load_research(Path(__file__).parent / "examples" / "archive-gaps.json")
        for sym, prev, day in [("NVDA", "2023-05-24", "2023-05-25"), ("AMD", "2025-10-03", "2025-10-06")]:
            self.assertFalse(evidence_at(events, sym, close(date.fromisoformat(prev))))
            gap = dict(previous=prev, session=day, symbol=sym)
            self.assertEqual(gap_context(gap, events)[0]["status"], "primary")

"""Synthetic long/short paths and pinned offline entry comparisons."""
import json
import unittest

import intraday_study
import setup_study as study
import test_open_comparison as opening
import test_stock_validation as fx
from test_intraday import bar
from test_intraday_study import COSTS, RUN, REFRESH, pages


def candle(i, o=5200, h=5250, l=5150, c=5200, v=2000):
    return [i, o, h, l, c, v]


def broken(i=0, close=5350, volume=3000):
    return candle(i, 5200, 5400, 5190, close, volume)


def replay(bars, short=False, expected=None, daily_open=None):
    if short:
        bars = [[i, 10000-o, 10000-l, 10000-h, 10000-c, v] for i, o, h, l, c, v in bars]
    idea = dict(symbol="AMD", status="order_unknown", side="short" if short else "long",
                trigger=47 if short else 53, invalidation=49 if short else 51, target=45 if short else 55,
                open=daily_open or bars[0][1]/100, high=max(b[2] for b in bars)/100,
                low=min(b[3] for b in bars)/100)
    row = intraday_study.compare(idea, bars, expected or len(bars), COSTS, compare_opens=True)
    row["setups"] = study.evaluate(row, bars, COSTS)
    return row


def summary(rows):
    days = [dict(session=str(i), rows=[row], partial=False) for i, row in enumerate(rows)]
    return {r["rule"]: r for r in study.summarize(days)["summary"]}


class Signals(unittest.TestCase):
    def test_retest_requires_later_touch_close_and_next_open(self):
        bars = [broken(), candle(1, 5350, 5400, 5310, 5380), candle(2, 5380, 5400, 5290, 5300),
                candle(3, 5300, 5400, 5300, 5370), candle(4, 5340, 5500, 5300, 5400)]
        for short in (True, False):
            retest = replay(bars, short)["setups"]["retest"]
            self.assertEqual((retest["signal_minute"], retest["entry_minute"], retest["exit_minute"]), (3, 4, 4))
            self.assertEqual(retest["entry_reference"], 46.6 if short else 53.4)
            self.assertEqual(retest["exit_reason"], "target")

    def test_cannot_reenter_after_exit_during_retest(self):
        for prior in (bar(1, 5500), bar(1, low=5100), bar(1, 5500, 5100)):
            case = replay([broken(), prior, broken(2), bar(3, 5500)])["setups"]["retest"]
            self.assertEqual(case["status"], "no_entry")

    def test_reversal_uses_failed_bar_extreme_and_opposite_boundary(self):
        for short in (False, True):
            result = replay([broken(close=5299), bar(1, low=5100)], short)["setups"]["reversal"]
            self.assertEqual(result["side"], "long" if short else "short")
            self.assertEqual((result["stop"], result["target"]), (45.99, 49) if short else (54.01, 51))
            self.assertEqual(result["exit_reason"], "target")
            self.assertGreater(result["net_r"], 0)
            at_level = replay([broken(close=5300), bar(1, low=5100)], short)
            self.assertEqual(at_level["setups"]["reversal"]["status"], "no_entry")

    def test_no_reversal_after_break_bar_target(self):
        result = replay([bar(0, 5500), bar(1, low=5100)])
        self.assertTrue(all(m["status"] == "no_entry" for m in result["setups"].values()))

    def test_gaps_on_entry_and_after_entry(self):
        gap = candle(2, 5450, 5470, 5100, 5150)
        for short in (False, True):
            rev = replay([broken(close=5200), bar(1), gap], short)["setups"]["reversal"]
            self.assertEqual(rev["exit_reason"], "gap_stop")
            self.assertLess(rev["net_r"], -1)
            early = replay([broken(close=5200), [1, *gap[1:]]], short)["setups"]["reversal"]
            self.assertEqual(early["status"], "no_entry")
            self.assertNotIn("net_r", early)

    def test_reversal_both_exits_unresolved_even_if_original_stops(self):
        row = replay([broken(close=5200), bar(1, 5401, 5100)])
        self.assertEqual(row["outcomes"]["immediate"]["execution"]["exit_reason"], "stop")
        self.assertEqual(row["setups"]["reversal"]["status"], "unresolved")
        self.assertEqual(summary([row])["reversal"]["control_only"], 0)

    def test_volume_is_prior_median_and_first_break_only(self):
        prefix = [candle(i, v=v) for i, v in enumerate([8000, 15000, 1900, 2000, 1950, 2000])]
        for short in (False, True):
            for volume, close, eligible in [(3000, 5301, True), (2999, 5301, False), (4000, 5300, False)]:
                row = replay(prefix+[broken(6, close, volume), broken(7, volume=100000), bar(8, 5500)], short)
                result = row["setups"]["volume"]
                self.assertEqual(result["prior_median_shares"], 2000)
                self.assertEqual(result["status"] == "modelled", eligible)
                if eligible:
                    self.assertEqual(result["entry_minute"], 7)
                    self.assertEqual(result["net_r"], row["outcomes"]["confirm_close"]["execution"]["net_r"])

    def test_opening_volume_never_uses_future_bars(self):
        row = replay([broken(), bar(1, 5500)]+[bar(i) for i in range(2, 9)])
        self.assertIn("Fewer", row["setups"]["volume"]["reason"])
        self.assertEqual(summary([row])["volume"]["control_only"], 1)

    def test_exit_cap_and_final_bar_priority(self):
        bars = [broken()]+[bar(i) for i in range(1, 31)]+[bar(31, 5500)]
        for short in (True, False):
            row = replay(bars, short)
            result = row["setups"]["exit_30"]
            self.assertEqual((result["exit_minute"], result["exit_reason"]), (30, "hold_limit"))
            self.assertEqual(row["outcomes"]["immediate"]["execution"]["exit_reason"], "target")
            self.assertLess(summary([row])["exit_30"]["mean_paired_delta_r"], 0)
            last = replay(bars[:30]+[bar(30, low=5100), bars[31]], short)
            self.assertEqual(last["setups"]["exit_30"]["exit_reason"], "stop")

    def test_later_ambiguous_exit_does_not_cancel_earlier_time_exit(self):
        prefix = [broken()]+[bar(i) for i in range(1, 31)]
        earlier = replay(prefix+[bar(31, 5500)])
        later = replay(prefix+[bar(31, 5500, 5100)])
        self.assertEqual(later["outcomes"]["immediate"]["execution"]["status"], "unresolved")
        self.assertEqual(earlier["setups"]["exit_30"], later["setups"]["exit_30"])
        self.assertEqual(summary([later])["exit_30"]["matched"], 0)

    def test_opening_gap_cannot_be_recycled_into_a_signal(self):
        gap = candle(0, 5310, 5350, 5250, 5280)
        row = replay([gap, broken(1), bar(2, 5500)])
        self.assertTrue(all(m["reason"] == "opened_beyond" for m in row["setups"].values()))

    def test_short_session_does_not_extend_past_close(self):
        bars = [bar(i) for i in range(208)]+[broken(208), bar(209)]
        trade = replay(bars)["setups"]["exit_30"]
        self.assertEqual((trade["exit_reason"], trade["exit_minute"]), ("time_exit", 209))
        late = replay(bars[:209])["setups"]["exit_30"]
        self.assertEqual(late["status"], "no_entry")

    def test_strict_open_only_and_full_coverage_for_controls(self):
        row = replay([broken(), bar(1, 5500)], daily_open=52.01)
        self.assertEqual(row["open_check"]["status"], "replayed")
        partial = replay([broken(), bar(1, 5500)], expected=390)
        self.assertEqual(partial["outcomes"]["immediate"]["execution"]["status"], "modelled")
        self.assertTrue(all(r["unresolved"] == 2 for r in summary([row, partial]).values()))

    def test_ambiguous_break_and_missing_minutes_have_no_return(self):
        for bars in ([bar(0, 5400, 5100)], [bar(0), broken(2)], [broken(), bar(2, 5500)]):
            for m in replay(bars)["setups"].values():
                self.assertEqual(m["status"], "unresolved")
                self.assertNotIn("net_r", m)

    def test_payoff_includes_flat_in_mean_and_excludes_it_from_win_rate(self):
        result = study._payoff([dict(net_usd=net, risk_usd=2, costs_usd=.1) for net in (4, -2, 0)])
        self.assertEqual(result["nonflat_win_rate"], .5)
        self.assertEqual(result["breakeven_nonflat_win_rate"], .333333)
        self.assertEqual(result["mean_double_cost_r"], .283333)
        self.assertIsNone(study._payoff([])["mean_double_cost_r"])
        self.assertIsNone(study._payoff([dict(net_usd=4, risk_usd=1, costs_usd=.1)])["breakeven_nonflat_win_rate"])

    def test_best_trade_and_pairs_exclude_unknown_and_skips(self):
        win = replay([broken(), bar(1, 5500)])
        loss = replay([broken(), bar(1, low=5100)])
        no_break = replay([bar(0)])
        unknown = replay([bar(0, 5400, 5100)])
        result = summary([win, loss, no_break, unknown])["exit_30"]
        self.assertEqual((result["modelled"], result["skipped"], result["unresolved"]), (2, 1, 1))
        self.assertEqual((result["matched"], result["mean_paired_delta_r"]), (2, 0))
        self.assertEqual(result["mean_without_best"], loss["setups"]["exit_30"]["net_r"])


class OfflineSetupTests(unittest.TestCase):
    def setUp(self):
        self.cli = fx.Validation()
        self.addCleanup(self.cli.doCleanups)
        self.cli.setUp()

    def test_split_includes_empty_period_and_never_combines_alternate_opens(self):
        self.cli.fetch(fx.TWO, pages(bars=opening.path())+pages("2026-11-24"))
        cmd = fx.SPLIT+" --compare-opens --setups"
        doc = json.loads(self.cli.offline(cmd+" --format json", 2))
        parts = doc["periods"]
        self.assertEqual(parts["in_sample"]["open_comparison"]["replayed"], 1)
        self.assertTrue(all(r["unresolved"] == 1 for r in parts["in_sample"]["setups"]["summary"]))
        self.assertEqual(parts["holdout"]["setups"]["candidates"], 0)
        out = self.cli.offline(cmd+" --summary-only", 2)
        self.assertEqual(out.count("Setup tests"), 2)
        self.assertNotIn("Minute replay", out)

    def test_offline_output_and_original_results(self):
        self.cli.fetch(REFRESH, pages())
        old = json.loads(self.cli.offline(RUN+" --format json"))
        new = json.loads(self.cli.offline(RUN+" --setups --format json"))
        self.assertEqual(old["summary"], new["summary"])
        self.assertEqual(old["days"][0]["rows"][0]["outcomes"], new["days"][0]["rows"][0]["outcomes"])
        self.assertNotIn("setups", old)
        for fmt in ("text", "html"):
            out = self.cli.offline(RUN+" --setups --details --format "+fmt)
            for word in ("Setup tests", "Break-even", "Reversal", "09:30 ET signal bar", "stop 54.01", "2× cost R"):
                self.assertIn(word, out)
            self.assertNotIn("<script", out)

    def test_ambiguous_reversal_marks_setup_report_partial(self):
        bars = [bar(i) for i in range(390)]
        bars[:3] = [broken(close=5200), bar(1, 5401, 5100), bar(2, 5500)]
        self.cli.fetch(REFRESH, pages(bars=bars))
        original = json.loads(self.cli.offline(RUN+" --format json"))
        report = json.loads(self.cli.offline(RUN+" --setups --format json", 2))
        self.assertEqual(report["summary"], original["summary"])
        self.assertTrue(report["setups"]["partial"])
        rev = report["days"][0]["rows"][0]["setups"]["reversal"]
        self.assertEqual(rev["status"], "unresolved")
        self.assertNotIn("net_r", rev)

    def test_reject_other_commands_before_network(self):
        for cmd in (REFRESH, opening.REPORT, "scan", "backtest"):
            with self.assertRaises(SystemExit):
                self.cli.offline(cmd+" --setups")

"""Synthetic prices and temporary archives. No external calls."""
from contextlib import redirect_stdout, redirect_stderr
from io import StringIO
import json
import unittest
from unittest.mock import patch

import execution_costs
import feeds
import intraday_study as study
import market
import snapshots
import test_intraday as fx
import test_splits
from test_intraday import bar, provider_bar, response

COSTS = execution_costs.assumptions(4, 3)
BOUNDS = f" --archive 1 --start {fx.DAY} --end {fx.DAY} --symbols AMD"
REFRESH = "intraday-range-refresh" + BOUNDS
RUN = "intraday-backtest" + BOUNDS + " --spread-bps 4 --slippage-bps 3 --pairs 2:1"


def outcomes(rows, short=False, count=390):
    if short:
        rows = [[i, 10000-o, 10000-low, 10000-h, 10000-c, v] for i, o, h, low, c, v in rows]
    idea = dict(status="break_only", side="short" if short else "long", open=rows[0][1]/100,
                high=max(b[2] for b in rows)/100, low=min(b[3] for b in rows)/100,
                trigger=47 if short else 53, invalidation=49 if short else 51, target=45 if short else 55)
    return study.compare(idea, rows, count, COSTS)["outcomes"]


class Rules(unittest.TestCase):
    def test_wait_boundary_uses_next_open_for_both_sides(self):
        for delay in (5, 15, 30):
            rows = [bar(i) for i in range(delay-1)] + [bar(delay-1, 5310), bar(delay, 5400),
                                                    bar(delay+1, 5500, opening=5350)]
            for short in (False, True):
                cases = outcomes(rows, short)
                self.assertEqual(cases["immediate"]["execution"]["entry_minute"], delay)
                model = cases[f"wait_{delay}"]["execution"]
                self.assertEqual((model["entry_minute"], model["exit_reason"]), (delay+1, "target"))

    def test_confirm_checks_first_close_even_if_next_open_is_beyond(self):
        for short in (False, True):
            for close in (5299, 5300, 5301):
                rows = [bar(0, 5400), bar(1, 5500, opening=5350)]
                rows[0][4] = close
                cases = outcomes(rows, short)
                self.assertEqual(cases["immediate"]["execution"]["exit_reason"], "target")
                confirm = cases["confirm_close"]
                if close <= 5300:
                    self.assertEqual(confirm["sequence"]["status"], "unconfirmed")
                    self.assertNotIn("net_r", confirm["execution"])
                else:
                    self.assertEqual(confirm["execution"], cases["immediate"]["execution"])

    def test_confirm_can_still_enter_back_inside(self):
        rows = [bar(0, 5400), bar(1, low=5100)]
        rows[0][4] = 5301
        result = outcomes(rows)["confirm_close"]["execution"]
        self.assertFalse(result["beyond_trigger_at_entry"])
        self.assertEqual(result["exit_reason"], "stop")

    def test_earlier_exit_cancels_wait_even_if_later_break_wins(self):
        for early in (bar(4, 5500), bar(4, low=5100)):
            rows = [bar(i) for i in range(4)] + [early, bar(5, 5400), bar(6, 5500)]
            for short in (False, True):
                result = outcomes(rows, short)["wait_5"]
                self.assertEqual(result["sequence"]["status"], "expired_while_waiting")
                self.assertEqual(result["execution"], {"status": "no_entry"})

    def test_missing_minute_during_wait_cannot_be_skipped(self):
        cases = outcomes([bar(0), bar(5, 5400), bar(6, 5500)])
        for case in cases.values():
            self.assertEqual(case["execution"], {"status": "unresolved"})

    def test_open_beyond_after_wait_does_not_chase(self):
        rows = [bar(i) for i in range(5)] + [bar(5, 5400, opening=5375)]
        self.assertEqual(outcomes(rows)["wait_5"]["sequence"]["status"], "skipped_trigger")

    def test_early_break_does_not_count_as_a_late_break(self):
        rows = [bar(0, 5400)] + [bar(i) for i in range(1, 390)]
        cases = outcomes(rows)
        self.assertEqual(cases["immediate"]["execution"]["exit_reason"], "time_exit")
        self.assertEqual(cases["wait_5"]["sequence"]["status"], "no_break_after_wait")

    def test_short_session_final_minute(self):
        rows = [bar(i) for i in range(209)] + [bar(209, 5400)]
        for case in outcomes(rows, count=210).values():
            self.assertNotIn("net_r", case["execution"])
        self.assertEqual(outcomes(rows, count=210)["wait_30"]["execution"]["status"], "session_ended")

    def test_intrabar_order_is_unknown(self):
        for case in outcomes([bar(0, 5400, 5100)]).values():
            self.assertNotIn("net_r", case["execution"])
        self.assertEqual(outcomes([bar(0, 5400, 5100)])["confirm_close"]["execution"]["status"], "unresolved")

    def test_two_opening_breaks_baseline(self):
        # Invented intervening bars. The next open does not specify the break close.
        for trigger, stop, entry, minute, net in ((2589, 2536, 2579, 14, -.455575),
                                                 (1298, 1255, 1298, 31, -.442765)):
            rows = [bar(0, trigger+1, trigger-1, trigger-1)]
            rows += [bar(i, trigger, entry, entry) for i in range(1, minute)]
            rows.append(bar(minute, trigger, stop, entry))
            idea = dict(status="order_unknown", side="long", open=(trigger-1)/100, high=(trigger+1)/100,
                        low=stop/100, trigger=trigger/100, invalidation=stop/100, target=(2*trigger-stop)/100)
            cases = study.compare(idea, rows, 390, COSTS)["outcomes"]
            result = cases["immediate"]["execution"]
            self.assertAlmostEqual(result["net_usd"], net)
            self.assertFalse(result["beyond_trigger_at_entry"])


def pages(day=fx.DAY, bars=None, price=52):
    if bars is None:
        bars = [bar(i) for i in range(390)]
        bars[0], bars[1], bars[2] = bar(0, 5400), bar(1, 5500), bar(2, low=5100)
    return [response({"AMD": group}).replace(fx.DAY.encode(), day.encode())
            for group in (fx.minutes(price), [provider_bar(r) for r in bars])]


class Commands(unittest.TestCase):
    def setUp(self):
        self.fx = fx.ImportReplay()
        self.addCleanup(self.fx.doCleanups)
        self.fx.setUp()

    def fetch(self, data, cmd=REFRESH, expected=0):
        out, err = StringIO(), StringIO()
        with patch("market.paper_credentials", return_value=True) as ask, patch("feeds.download", side_effect=data):
            with redirect_stdout(out), redirect_stderr(err):
                code = market.main(cmd.split(), root=self.fx.root, now=fx.NOW)
        self.assertEqual(code, expected, err.getvalue())
        ask.assert_called_once()
        return out.getvalue().strip(), err.getvalue()

    def offline(self, cmd, expected=0):
        with patch("market.paper_credentials", side_effect=AssertionError), patch("feeds.download", side_effect=AssertionError):
            code, output = self.fx.cli(cmd)
        self.assertEqual(code, expected, output[:200])
        return output

    def test_two_sessions_empty_day_and_wrong_order(self):
        day = "2026-11-24"
        bounds = f"--end {day}"
        pins, err = self.fetch(pages()+pages(day, price=52), REFRESH.replace("--end "+fx.DAY, bounds))
        self.assertEqual(pins, "2:1,3:2")
        self.assertIn(day, err)
        cmd = RUN.replace("--end "+fx.DAY, bounds)
        self.offline(cmd, 1)
        self.assertIn(fx.DAY, self.offline(cmd.replace("2:1", "3:2,2:1"), 1))
        doc = json.loads(self.offline(cmd.replace("2:1", pins)+" --format json"))
        self.assertEqual([len(d["rows"]) for d in doc["days"]], [1, 0])
        for r in doc["summary"]:
            self.assertEqual(r["modelled"] + r["skipped"] + r["unresolved"], 1)
        self.assertEqual(doc["summary"][0]["retraced"], 1)
        self.assertIsNone(doc["summary"][1]["mean_net_r"])

    def test_baseline_matches_newsletter_and_html_text(self):
        self.fetch(pages())
        brief = json.loads(self.offline(fx.REPORT+" --symbols AMD --spread-bps 4 --slippage-bps 3 --format json"))
        item = brief["newsletter"]["day_review"]["rows"][0]
        doc = json.loads(self.offline(RUN+" --format json"))
        result = doc["days"][0]["rows"][0]["outcomes"]["immediate"]
        for key in ("sequence", "execution"):
            self.assertEqual(result[key], item[key])
        for fmt in ("html", "text"):
            output = self.offline(RUN+" --details --format "+fmt)
            for value in ("Break bar closed at 52.00", "Wait 30 min", "09:31 ET", "4 bps full spread"):
                self.assertIn(value, output)
            self.assertNotIn("<script", output)

    def test_unqueried_candidate_and_incomplete_are_unresolved(self):
        self.fetch(pages(bars=[bar(0)]))
        cmd = RUN.replace("2:1", "1:1").replace("AMD", "AMD,NVDA")
        doc = json.loads(self.offline(cmd+" --format json", 2))
        for r in doc["summary"]:
            self.assertEqual((r["unresolved"], r["skipped"], r["sum_net_r"]), (2, 0, None))

    def test_conflict_is_partial_even_when_all_minutes_present(self):
        self.fetch(pages(bars=[bar(i) for i in range(390)]))
        doc = json.loads(self.offline(RUN+" --format json", 2))
        self.assertTrue(all(r["unresolved"] == 1 for r in doc["summary"]))

    def test_split_pin_and_archive_binding(self):
        self.fetch(pages())
        snapshots.save(test_splits.collect(self.fx.h, test_splits.page([])), self.fx.root)
        self.assertIn("split run 1", self.offline(RUN+" --splits 1"))
        self.offline(RUN+" --splits 2", 1)
        self.offline(RUN.replace("2:1", "2:2"), 1)

    def test_large_premarket_move_held_out_across_rules(self):
        self.fetch(pages(price=70))
        doc = json.loads(self.offline(RUN+" --format json", 2))
        self.assertEqual(doc["days"][0]["reviewed"], ["AMD"])
        self.assertTrue(all(r["candidates"] == 0 for r in doc["summary"]))

    def test_thanksgiving_and_short_session(self):
        cmd = REFRESH.replace(fx.DAY, "2026-11-25", 1).replace("--end "+fx.DAY, "--end 2026-11-27")
        pins, progress = self.fetch(pages("2026-11-25")+pages("2026-11-27", bars=[]), cmd)
        self.assertEqual(pins, "2:1,3:2")
        self.assertNotIn("2026-11-26", progress)
        cmd = cmd.replace("range-refresh", "backtest")+" --spread-bps 0 --slippage-bps 0 --pairs "+pins
        doc = json.loads(self.offline(cmd+" --format json", 2))
        self.assertEqual([d["expected"] for d in doc["days"]], [390, 210])

    def test_missing_session_pins_or_bad_values(self):
        for value in ("latest:1", "1:0", "1:1,", "-1:2", "a:a", "1:1,1:1"):
            with self.assertRaises(ValueError):
                study.pins(value, [fx.MONDAY])

    def test_invalid_input_never_prompts(self):
        for cmd in (REFRESH.replace("AMD", "SPY"), REFRESH.replace("AMD", "CLF"),
                    REFRESH.replace("--start "+fx.DAY, "--start 2026-09-30"),
                    REFRESH.replace("--end "+fx.DAY, "--end 2026-11-22")):
            self.offline(cmd, 1)
        for cmd in (RUN+" --splits latest", RUN+" --hold 2", RUN.replace("--spread-bps 4", ""),
                    RUN.replace("--pairs 2:1", ""), RUN.replace("bps 3", "bps 101"),
                    REFRESH+" --format html", REFRESH+" --pairs 1:1", fx.REPORT+" --pairs 1:1"):
            with self.assertRaises(SystemExit):
                self.offline(cmd)

    def test_failure_retains_prior_pairs_without_printing_partial_list(self):
        data = pages()+[feeds.FeedError("Blocked")]
        out, err = self.fetch(data, REFRESH.replace("--end "+fx.DAY, "--end 2026-11-24"), 1)
        self.assertEqual(out, "")
        self.assertIn("2:1", err)
        self.offline(RUN)

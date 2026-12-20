"""Closed-session ranks, private portfolios and opt-in editorial selection."""
from copy import deepcopy
from datetime import date
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import brief
import holdings
import local_editor
from swing.report import build_swing
from test_brief import DAY, NOW, MONDAY, collect, gap_run, render, sample
from test_short import bearish_snapshot, signal_date


def evening(raw, day=DAY, **options):
    return brief.build(1, raw, NOW, day, "evening", newsletter=True, **options)


class Close(unittest.TestCase):
    def test_close_to_close_ranks_are_signed_and_ties_are_stable(self):
        raw = sample(("SPY", "NVDA", "AAPL", "AMD", "SOFI", "JPM", "LMT", "CLF"))
        for symbol, price in zip(raw["symbols"], [5000, 5100, 5100, 4900, 4850, 5050, 5200, 4800]):
            raw["bars"][symbol][-1][1:5] = [5200, 5300, 4700, price]
        board = evening(raw, holdings="NVDA")["newsletter"]["watch"]
        self.assertEqual([r["symbol"] for r in board["gainers"]], ["LMT", "AAPL", "NVDA"])
        self.assertEqual([r["symbol"] for r in board["decliners"]], ["CLF", "SOFI", "AMD"])
        self.assertLess(board["gainers"][1]["intraday_pct"], 0)

    def test_all_up_no_filler_and_no_targets_by_default(self):
        doc = evening(sample())
        board = doc["newsletter"]["watch"]
        self.assertEqual(board["decliners"], [])
        self.assertNotIn("long", board)
        self.assertNotIn("Swing watch", render(doc))

    def test_gap_withheld(self):
        doc = evening(gap_run(), MONDAY, speculate=True)
        board = doc["newsletter"]["watch"]
        self.assertIn("NVDA", board["withheld"])
        for key in ("gainers", "decliners", "long", "short", "long_term"):
            self.assertNotIn("NVDA", [r["symbol"] for r in board[key]])

    def test_long_and_short_reuse_standalone_levels(self):
        bear = bearish_snapshot()
        for raw, day, side, pos in [(sample(), DAY, "long", -1), (bear, signal_date(bear), "short", -4)]:
            self.assertFalse(evening(raw, day, speculate=True)["newsletter"]["watch"][side])
            raw["bars"]["AAPL"][pos-19][2] = 6500
            doc = evening(raw, day, speculate=True, selection="AAPL")
            pick, = doc["newsletter"]["watch"][side]
            reference = build_swing(1, raw, NOW, day, "AAPL", direction=side, min_rr=1.5)
            self.assertEqual(pick, reference["rows"][0])
            self.assertIn(f"{pick['levels']['target1']:.2f}", render(doc, True))

    def test_missing_benchmark_does_not_invent_swing(self):
        raw = sample(("AAPL",))
        raw["bars"]["AAPL"][-20][2] = 6500
        self.assertFalse(evening(raw, speculate=True)["newsletter"]["watch"]["long"])

    def test_sec_acceptance_date_growth_margin_and_revisions(self):
        raw = sample(("SPY", "NVDA"), count=95)
        sec = collect()
        def picks(day):
            return evening(raw, day, sec=sec)["newsletter"]["watch"]["long_term"]
        self.assertFalse(picks(date(2026, 10, 29)))
        entry, = picks(MONDAY)
        self.assertEqual((entry["sales_yoy_pct"], entry["margin_pct"], entry["change_pp"]), (20, 30, 10))
        self.assertIn("sec.gov", entry["url"])
        sec["issuers"]["NVDA"]["filings"][0]["metrics"]["operating_income"]["value"] = 10
        self.assertFalse(picks(MONDAY))

    def test_non_reliance_notice_replaces_growth_commentary(self):
        raw = sample(("SPY", "NVDA"), count=95)
        saved = collect()
        saved["issuers"]["NVDA"]["filings"][1]["items"] = ["4.02"]
        doc = evening(raw, MONDAY, sec=saved, holdings="NVDA")
        self.assertIn("An item 4.02 filing", render(doc))
        self.assertNotIn("revenue growth of", render(doc))

    def test_newer_earnings_and_short_coverage_block_stale_figures(self):
        raw = sample(("SPY", "NVDA"), count=95)
        sec = collect()
        for case in ("disclosure", "early", "nonreliance"):
            saved = deepcopy(sec)
            if case == "nonreliance":
                saved["issuers"]["NVDA"]["filings"][1]["items"] = ["4.02"]
            elif case == "disclosure":
                saved["issuers"]["NVDA"]["filings"][1]["items"] = ["2.02"]
            else:
                saved["captured"] = "2026-11-05T14:00:00Z"
            self.assertFalse(evening(raw, MONDAY, sec=saved)["newsletter"]["watch"]["long_term"])


class Private(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name)/"test.csv"
        self.header = ",".join(holdings.HEADER)+"\n"
        self.path.write_text(self.header + f"{DAY},AAPL,2.5,50\n{DAY},SPY,0.5,53\n")

    def test_fractional_value_cost_and_weights(self):
        doc = evening(sample(), positions_file=self.path)
        book = doc["newsletter"]["holdings"]
        self.assertEqual((book["value_usd"], book["unrealized_usd"]), ("153.00", "1.50"))
        self.assertEqual(book["rows"][0]["weight_pct"], 83.33)
        self.assertIn("83.3%", render(doc, True))
        self.assertNotIn(str(self.path), json.dumps(doc))

    def test_incomplete_withholds_total(self):
        raw = sample()
        raw["bars"]["SPY"].pop()
        book = evening(raw, positions_file=self.path)["newsletter"]["holdings"]
        self.assertNotIn("value_usd", book)
        self.assertNotIn("weight_pct", book["rows"][0])

    def test_csv_invalid_values_duplicates_and_dates(self):
        for line in ("AAPL,1,-1", "AAPL,NaN,12", "AAPL,1,1e3", "AAPL,1,100,secret",
                     "AAPL,0,1", "AAPL,1,1\n2026-12-18,AAPL,1,1", "AAPL,1,1\n2026-12-17,AMD,1,1"):
            self.path.write_text(self.header+f"{DAY},{line}\n")
            with self.assertRaises(ValueError) as err:
                evening(sample(), positions_file=self.path)
            self.assertNotIn(line, str(err.exception))

    def test_positions_must_be_selected(self):
        with self.assertRaises(ValueError):
            evening(sample(), positions_file=self.path, selection="SPY")

    def test_morning_requires_previous_close(self):
        with self.assertRaisesRegex(ValueError, "2026-11-20"):
            brief.build(1, sample(), NOW, MONDAY, "morning", newsletter=True, positions_file=self.path)

    def test_existing_holdings_flag_does_not_need_quantities(self):
        doc = evening(sample(), holdings="AAPL")
        book = doc["newsletter"]["holdings"]
        self.assertFalse(book["valued"])
        self.assertIn("vs SPY", render(doc))
        self.assertNotIn("unrealized", render(doc))

    def test_editor_allowlist_and_minimal_payload(self):
        info = {"model_info": {"general.architecture": "sample"}}
        reply = dict(done=True, response='{"angle":"history"}')
        with patch("local_editor._post", side_effect=[info, reply]) as send:
            doc = evening(sample(), editor="model:1b", positions_file=self.path, speculate=True)
        payload = json.dumps(send.call_args.args[1])
        for field in ("positions", "shares", "held", "153.00", "unrealized", str(self.path)):
            self.assertNotIn(field, payload)
        self.assertIn("Follow-up selected by local AI", render(doc))
        self.assertEqual(doc["newsletter"]["watch"], evening(sample(), speculate=True)["newsletter"]["watch"])

    def test_no_external_model_or_untrusted_prose(self):
        for model in ("other-cloud", "https://example.org", "../file"):
            with patch("local_editor._post", side_effect=AssertionError), self.assertRaises(ValueError):
                evening(sample(), editor=model)
        for result in ({"remote_model": "x"}, {"remote_host": "host"}, {}):
            with patch("local_editor._post", return_value=result) as post:
                self.assertIn("Local editor unavailable", render(evening(sample(), editor="test")))
                post.assert_called_once()
        replies = [{"model_info": {"general.architecture": "model"}},
                   {"done": True, "response": '{"angle":"<script>malicious</script>"}'}]
        with patch("local_editor._post", side_effect=replies):
            doc = evening(sample(), editor="test")
        self.assertNotIn("malicious", json.dumps(doc))
        self.assertEqual(doc["newsletter"]["editor"]["status"], "unavailable")

    def test_loopback_only_and_no_redirects(self):
        with patch("local_editor.HTTPConnection") as connect:
            connect.return_value.getresponse.return_value.status = 302
            evening(sample())
            connect.assert_not_called()
            doc = evening(sample(), editor="test")
            connect.assert_called_once_with("127.0.0.1", 11434, timeout=30)
            self.assertEqual(doc["newsletter"]["editor"]["status"], "unavailable")

    def test_timeout_fallback(self):
        with patch("local_editor._post", side_effect=TimeoutError):
            doc = evening(sample(), editor="test")
        self.assertEqual(doc["newsletter"]["editor"]["status"], "unavailable")
        self.assertTrue(doc["newsletter"]["stories"])

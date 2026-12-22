"""Replay newsletter edge cases with synthetic prices and captured minute summaries."""
from contextlib import redirect_stderr, redirect_stdout
from datetime import date, datetime, timedelta
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from aegis import NY
from archive import History
import brief
import day_review
import market
import premarket
import research
from sessions import DAYS
import snapshots
from test_archive import record, response
from test_brief import MONDAY, NOW, render, sample
from test_premarket import history, collect, minutes, edition
from test_sec import collect as filings
from test_short import bearish_snapshot, signal_date


def amd_fixture():
    """Approximate the supplied rounded +35.78% with dummy bars surrounding the snapshot."""
    day = date(2025, 10, 6)
    end = DAYS.index(day)+1
    symbols = ["AMD", "SPY", "QQQ"]
    bars = {s: [[str(d), 16972, 17106, 16000, 16972, 1_000_000]
                for d in DAYS[end-76:end]] for s in symbols}
    bars["AMD"][-2][4] = 16467
    bars["AMD"][-1][1:5] = [22645, 23000, 20000, 20371]
    raw = History(record(dict(schema=1, started=NOW.isoformat(), errors={}, bars=bars, symbols=symbols)))
    stamp = datetime(2025, 10, 6, 8, 59, tzinfo=NY)
    items = [dict(t=(stamp-timedelta(minutes=i)).isoformat(), h=224, l=222, o=223, c=223.59, v=1200)
             for i in reversed(range(215))]
    with patch("feeds.download", return_value=response({"AMD": items})):
        snapshot = dict(premarket.collect(1, raw, day, NOW, symbols, True), run=1)
    return day, raw, snapshot


class Editorial(unittest.TestCase):
    def test_monday_premarket_leads_and_friday_is_background(self):
        day, raw, snapshot = amd_fixture()
        events = research.load_research(Path(__file__).parent/"examples"/"archive-gaps.json")
        doc = brief.build(1, raw, NOW, day, "morning", newsletter=True, pre_open=snapshot,
                          events=events, speculate=True)
        lead = doc["newsletter"]["stories"][0]
        self.assertIn("+35.78%", lead["headline"])
        self.assertNotIn("2.98%", lead["headline"])
        self.assertIsNone(lead["history"])
        self.assertFalse(doc["newsletter"]["watch"]["long"])
        self.assertIsNone(next(r for r in doc["rows"] if r["symbol"] == "AMD")["scenario"])
        for html in (False, True):
            text = render(doc, html, details=True).split("Watchlist appendix")[0]
            for phrase in ("OpenAI", "08:59 ET", "215/300", "previous regular close of $164.67", "under review"):
                self.assertIn(phrase, text)
            for phrase in ("$226.45", "$203.71", "range-bound reading", "2.98% drop", "next close was higher"):
                self.assertNotIn(phrase, text)

    def test_earlier_extreme_counts_even_when_reversed(self):
        bars = minutes(50)
        bars[0]["h"] = 64
        doc = edition({"AMD": bars})
        story = doc["newsletter"]["stories"][0]
        self.assertEqual(story["symbol"], "AMD")
        self.assertIn("under review", story["headline"])
        self.assertIn("$64.00", render(doc))
        self.assertIsNone(story["history"])

    def test_no_generic_breakout_on_split(self):
        split = dict(run=1, requested=NOW.isoformat(),
                     events=[dict(symbol="AAPL", ex_date=str(MONDAY), process_date=str(MONDAY))])
        doc = edition({"AAPL": minutes(25)}, split_run=split)
        self.assertNotIn("-50.00%", render(doc))
        self.assertIn("split on file", render(doc))
        self.assertFalse(doc["newsletter"]["watch"]["short"])

    def test_stale_and_low_coverage_visible(self):
        doc = edition({"AAPL": minutes(51, count=28), "AMD": minutes(49, stop=54, count=6)})
        text = render(doc)
        self.assertIn("28/300", text)
        self.assertIn("less than 10%", text)
        self.assertIn("08:53 ET · 6/300", text)
        self.assertEqual(doc["newsletter"]["watch"]["short"], [])

    def test_held_issuer_outside_sec_run(self):
        doc = brief.build(1, sample(("SPY", "SOFI"), 80), NOW, MONDAY, "evening", holdings="SOFI",
                          newsletter=True, sec=filings())
        self.assertIn("absent from this SEC run", render(doc))
        self.assertEqual(doc["newsletter"]["holdings"]["rows"][0]["sec_coverage"], "outside_run")

    def test_premarket_watch_uses_separate_periods(self):
        doc = edition({"AMD": minutes(52)})
        story = doc["newsletter"]["stories"][0]
        self.assertIn("previous regular session only", story["tendency"])
        self.assertIn("premarket range", story["conclusion"])
        self.assertNotIn("range-bound", render(doc))


class SwingContext(unittest.TestCase):
    def test_short_needs_a_rise_and_must_retest(self):
        raw = bearish_snapshot()
        raw["bars"]["AAPL"][-23][2] = 6500
        raw["bars"]["AAPL"][-4][1:5] = [4900, 4950, 3950, 4025]
        doc = brief.build(1, raw, NOW, signal_date(raw), "evening", speculate=True, newsletter=True)
        text = render(doc)
        self.assertIn("19.95% rise from 40.25", text)
        self.assertIn("return to the entry zone first", text)
        self.assertEqual(text.count("Borrow availability"), 1)

    def test_dual_horizon_and_coverage(self):
        raw = bearish_snapshot()
        raw["bars"]["AAPL"][-23][2] = 6500
        raw["symbols"].append("NVDA")
        raw["bars"]["NVDA"] = raw["bars"]["AAPL"]
        saved = filings()
        saved["issuers"]["NVDA"]["filings"] = saved["issuers"]["NVDA"]["filings"][:1]
        doc = brief.build(1, raw, NOW, signal_date(raw), "evening",
                          speculate=True, newsletter=True, sec=saved)
        text = render(doc)
        self.assertIn("NVDA also appears on short watch", text)
        self.assertIn("1 of 2 selected stocks", text)
        self.assertEqual(text.count("Borrow availability"), 1)

    def test_closer_setup_ranks_before_distant_one(self):
        raw = bearish_snapshot()
        raw["bars"]["AAPL"][-23][2] = 6500
        raw["symbols"].append("NVDA")
        raw["bars"]["NVDA"] = [b.copy() for b in raw["bars"]["AAPL"]]
        raw["bars"]["AAPL"][-4][1:5] = [4900, 4950, 3950, 4025]
        doc = brief.build(1, raw, NOW, signal_date(raw), "evening", speculate=True, newsletter=True)
        first, second = doc["newsletter"]["watch"]["short"]
        self.assertEqual(first["symbol"], "NVDA")
        self.assertEqual(second["entry"]["status"], "monitoring")


class DailyRange(unittest.TestCase):
    def check(self, opening, high, low, close):
        idea = dict(symbol="AMD", trigger=53, target=55, invalidation=51)
        for side in ("long", "short"):
            prices = opening, high, low, close
            if side == "short":
                idea.update(trigger=47, target=45, invalidation=49)
                prices = 100-opening, 100-low, 100-high, 100-close
            bar = dict(zip(("open", "high", "low", "close"), prices))
            yield day_review._result(idea, side, dict(bars=[bar], state="filtered"))

    def assert_status(self, prices, status):
        for result in self.check(*prices):
            self.assertEqual(result["status"], status)
            self.assertNotIn("profit", result)

    def test_strict_break_and_target_equality(self):
        self.assert_status((52, 53, 51.5, 52), "no_break")
        self.assert_status((52, 53.01, 51.5, 52), "break_only")
        self.assert_status((52, 55, 51.5, 54), "target_reached")

    def test_skipped_level_at_open(self):
        self.assert_status((56, 57, 54, 56), "opened_beyond")
        self.assert_status((51, 55, 50, 55), "opened_invalid")

    def test_daily_bar_collision_unresolved(self):
        self.assert_status((52, 56, 51, 53), "order_unknown")
        self.assert_status((52, 54, 50, 51), "order_unknown")

    def test_prices_held_for_review(self):
        idea = dict(symbol="NVDA", trigger=47, target=45, invalidation=49)
        for state in ("manual_review", "excluded"):
            value = day_review._result(idea, "short", dict(state=state))
            self.assertEqual(value["status"], "withheld")
            self.assertNotIn("target_reached", value)

    def test_changing_evening_cannot_change_morning_selection(self):
        raw = history()
        snap = collect({"AMD": minutes(52), "NVDA": minutes(48), "AAPL": minutes(65)})
        morning = brief.build(1, raw, NOW, MONDAY, "morning", newsletter=True, pre_open=snap, speculate=True)
        board = morning["newsletter"]["watch"]
        for prices in ((5200, 5500, 5150, 5200), (8100, 8500, 7800, 8000)):
            for b in raw["bars"]["AMD"]:
                if b[0] == str(MONDAY):
                    b[1:5] = prices
            doc = brief.build(1, History(raw), NOW, MONDAY, "evening", newsletter=True, review_open=snap)
            review = doc["newsletter"]["day_review"]
            self.assertEqual(review["reviewed"], ["AAPL"])
            self.assertEqual(len(review["rows"]), 2)
            for check in review["rows"]:
                original = board[check["side"]][0]
                for field in ("symbol", "trigger", "target", "invalidation"):
                    self.assertEqual(check[field], original[field])
            self.assertEqual(review["rows"][0]["status"], "withheld" if prices[0] == 8100 else "target_reached")

    def test_no_lookahead_from_evening_or_later_bars(self):
        raw = history()
        snap = collect({"AMD": minutes(52)})
        def report():
            return brief.build(1, History(raw), NOW, MONDAY, "evening", newsletter=True, review_open=snap)
        original = report()
        for b in raw["bars"]["AMD"]:
            if b[0] > str(MONDAY):
                b[1:5] = [8000, 8600, 7900, 8250]
        self.assertEqual(original, report())

    def test_cli_round_trip_offline(self):
        cmd = "brief --archive 1 --as-of 2026-11-23 --newsletter --edition evening --review-premarket 1"
        with TemporaryDirectory() as folder, patch("feeds.download", side_effect=AssertionError):
            root = Path(folder)
            snapshots.save(history(), root)
            snap = collect({"AMD": minutes(52)})
            snapshots.save(snap, root)
            for fmt in ("html", "text", "json"):
                output = StringIO()
                with redirect_stdout(output):
                    code = market.main((cmd+" --format "+fmt).split(), root=root, now=NOW)
                self.assertEqual(code, 0)
                text = output.getvalue()
                if fmt == "json":
                    self.assertEqual(json.loads(text)["newsletter"]["day_review"]["run"], 1)
                else:
                    self.assertIn("Morning levels at the close", text)
                    self.assertIn("Closing edition", text)
                    self.assertNotIn("Separate premarket observations", text)

    def test_wrong_options_rejected(self):
        base = "brief --archive 1 --as-of 2026-11-23 --newsletter --edition evening --review-premarket 1"
        for cmd in (base.replace("evening", "morning"), base.replace("--archive", "--run"),
                    base.replace("--newsletter", ""), base[:-1]+"latest", base[:-1]+"0"):
            with redirect_stderr(StringIO()), self.assertRaises(SystemExit):
                market.main(cmd.split(), now=NOW)

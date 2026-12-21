"""Synthetic regular sessions only. All import and replay tests run offline."""
from contextlib import redirect_stderr, redirect_stdout
from datetime import date, datetime, timedelta
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from archive import History
import brief
import intraday
import market
import minute_review
import snapshots
from test_archive import response
from test_premarket import collect, DAY, history, minutes, MONDAY, NOW

REFRESH = f"intraday-refresh --archive 1 --as-of {DAY} --symbols AMD"
REPORT = f"brief --archive 1 --as-of {DAY} --edition evening --newsletter --review-premarket 1 --intraday 1"


def bar(offset, high=5300, low=5150, opening=5200):
    return [offset, opening, high, low, opening, 2000]


def provider_bar(row):
    offset, opening, high, low, close, volume = row
    stamp = datetime.fromisoformat(DAY+"T14:30:00Z") + timedelta(minutes=offset)
    return dict(t=stamp.isoformat(), o=opening/100, h=high/100, l=low/100, c=close/100, v=volume)


class Sequencing(unittest.TestCase):
    def check(self, bars, status, count=390):
        for side in ("long", "short"):
            with self.subTest(side=side):
                idea = dict(status="order_unknown", side=side, open=bars[0][1]/100, low=min(r[3] for r in bars)/100,
                            high=max(r[2] for r in bars)/100,
                            trigger=53, invalidation=51, target=55)
                rows = bars
                if side == "short":
                    rows = [[i, 10000-o, 10000-l, 10000-h, 10000-c, v] for i, o, h, l, c, v in bars]
                    idea.update(open=rows[0][1]/100, trigger=47, invalidation=49, target=45,
                                low=100-idea["high"], high=100-idea["low"])
                result = minute_review.sequence(idea, rows, count)
                self.assertEqual(result["status"], status)
                self.assertNotIn("profit", result)
        return result["events"]

    def test_same_daily_range_three_distinct_orders(self):
        first = bar(0, 5301)
        a = self.check([first, bar(1, 5500), bar(2, low=5100)], "target_reached")
        b = self.check([first, bar(1, low=5100), bar(2, 5500)], "invalid_after_break")
        c = self.check([bar(0, low=5100), bar(1, 5500)], "invalid_before_break")
        self.assertEqual([len(a), len(b), len(c)], [2, 2, 1])
        self.assertEqual([e["minute"] for e in a], [0, 1])

    def test_strict_break_equality_and_closed_session(self):
        rows = [bar(i) for i in range(390)]
        self.check(rows, "no_break")
        self.check(rows[:-1]+[bar(389, 5301)], "break_only")
        self.check(rows[:209]+[bar(209, 5500)], "target_reached", count=210)

    def test_open_first(self):
        self.check([bar(0, 5500, 5100, 5100)], "opened_invalid")
        self.check([bar(0, 5500, 5100, 5400)], "opened_beyond")
        self.check([bar(0), bar(1, 5500, 5100, 5400)], "skipped_trigger")
        self.check([bar(0, 5400), bar(1, 5500, 5100, 5500)], "target_reached")
        self.check([bar(0, 5400), bar(1, 5500, 5100, 5100)], "invalid_after_break")

    def test_ambiguous_extrema(self):
        self.check([bar(0, 5400, 5100)], "order_unknown")
        self.check([bar(0, 5500, 5100)], "order_unknown")
        self.check([bar(0, 5400), bar(1, 5500, 5100)], "order_unknown")
        self.check([bar(0, 5500)], "target_reached")

    def test_no_interpolation_or_overwriting_earlier_decisions(self):
        self.check([bar(1, 5500)], "incomplete")
        events = self.check([bar(0, 5400), bar(2, 5500)], "incomplete")
        self.assertEqual(events[-1]["minute"], 1)
        self.check([bar(0)], "incomplete")
        self.check([bar(0, 5500), bar(20, low=5100)], "target_reached")

    def test_unavailable_and_conflicting_prices(self):
        idea = dict(status="no_break", open=52, high=53, low=51)
        for rows, status in ((None, "outside_query"), ([], "no_bars"), ([bar(0, 5400)], "price_conflict"),
                             ([bar(0, opening=5210)], "price_conflict"), ([bar(0, low=5099)], "price_conflict")):
            self.assertEqual(minute_review.sequence(idea, rows, 390)["status"], status)
        self.assertEqual(minute_review.sequence(dict(status="withheld"), [bar(0)], 390)["status"], "withheld")

    def test_cent_precision_on_example_levels_with_simulated_bars(self):
        idea = dict(side="long", trigger=25.89, target=26.42, invalidation=25.36,
                    open=25.72, high=26.42, low=25.36, status="order_unknown")
        rows = [bar(0, 2589, 2570, 2572), bar(1, 2590, 2570, 2589), bar(2, 2642, 2590, 2590)]
        result = minute_review.sequence(idea, rows, 390)
        self.assertEqual([(e["kind"], e["minute"]) for e in result["events"]], [("break", 1), ("target_reached", 2)])
        self.assertEqual(result["events"][1]["high"], 26.42)

    def test_complete_minutes_missing_a_daily_crossing(self):
        idea = dict(side="long", trigger=53, target=55, invalidation=51, open=52, high=55, low=51.5,
                    status="target_reached")
        rows = [bar(i, 5400) for i in range(390)]
        self.assertEqual(minute_review.sequence(idea, rows, 390)["status"], "price_conflict")
        idea.update(high=54.01, status="break_only")
        self.assertEqual(minute_review.sequence(idea, rows, 390)["status"], "break_only")


class ImportReplay(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        raw = history()
        for row in raw["bars"]["AMD"]:
            if row[0] == DAY:
                row[1:5] = [5200, 5500, 5100, 5200]
        self.h = History(raw)
        self.pre = collect({"AMD": minutes(52), "NVDA": minutes(48)})
        snapshots.save(self.h, self.root)
        snapshots.save(self.pre, self.root)

    def cli(self, cmd):
        output = StringIO()
        with redirect_stdout(output), redirect_stderr(output):
            status = market.main(cmd.split(), root=self.root, now=NOW)
        return status, output.getvalue()

    def test_pagination_and_offline_replay(self):
        data = [response({"AMD": [provider_bar(bar(0, 5400))]}, "next"),
                response({"AMD": [provider_bar(bar(1, 5500)), provider_bar(bar(389, low=5100))]})]
        with patch("market.paper_credentials", return_value=True), patch("feeds.download", side_effect=data) as fetch:
            code, out = self.cli(REFRESH+" --format json")
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["minutes"], {"AMD": 3})
        query = parse_qs(urlsplit(fetch.call_args.args[1]).query)
        self.assertEqual(query["page_token"], ["next"])
        self.assertEqual(query["start"], [DAY+"T14:30:00+00:00"])
        self.assertEqual(query["end"], [DAY+"T20:59:00+00:00"])
        self.assertEqual(query["feed"], ["sip"])
        self.assertEqual(query["adjustment"], ["raw"])
        self.assertEqual((self.root/"intraday.sqlite3").stat().st_mode & 0o077, 0)
        with patch("feeds.download", side_effect=AssertionError), patch("market.paper_credentials", side_effect=AssertionError):
            for fmt in ("html", "text", "json"):
                code, out = self.cli(REPORT+" --format "+fmt)
                self.assertEqual(code, 0, out[:200])
                if fmt == "json":
                    doc = json.loads(out)
                    self.assertEqual(doc["sources"]["intraday"]["run"], 1)
                    long, short = doc["newsletter"]["day_review"]["rows"]
                    self.assertEqual(long["status"], "order_unknown")
                    self.assertEqual(long["sequence"]["status"], "target_reached")
                    self.assertEqual(short["sequence"]["status"], "outside_query")
                else:
                    self.assertIn("09:30 ET Trigger broken", out)
                    self.assertIn("09:31 ET Target reached", out)
                    self.assertIn("3/390 bars", out)
                    self.assertIn("Outside this minute query", out)

    def test_short_day_and_summer_bounds(self):
        for day, length, offset in ((date(2026, 11, 27), 210, -5), (date(2026, 9, 8), 390, -4)):
            start, end = intraday.window(self.h, day, NOW, ["AMD"])
            self.assertEqual((end-start)//intraday.MINUTE, length)
            self.assertEqual(start.utcoffset(), timedelta(hours=offset))

    def test_session_bounds_before_prompt(self):
        with patch("market.paper_credentials", side_effect=AssertionError):
            for cmd in (REFRESH.replace("AMD", "CLF"), REFRESH.replace(DAY, "2026-11-26"),
                        REFRESH.replace(DAY, "2026-12-21"), REFRESH.replace(DAY, self.h["start"])):
                self.assertEqual(self.cli(cmd)[0], 1)
        self.h["started"] = DAY+"T20:00:00Z"
        with self.assertRaises(ValueError):
            intraday.window(self.h, MONDAY, datetime.fromisoformat(DAY+"T21:59:59Z"), ["AMD"])

    def test_reject_bad_pages_without_snapshot(self):
        for rows in ([bar(-1)], [bar(390)], [bar(3), bar(3)], [bar(2), bar(1)], [bar(1, 5100)]):
            payload = response({"AMD": list(map(provider_bar, rows))})
            with patch("market.paper_credentials", return_value=True), patch("feeds.download", return_value=payload):
                self.assertEqual(self.cli(REFRESH)[0], 1)
        self.assertFalse((self.root/"intraday.sqlite3").exists())

    def test_missing_bars_are_distinct_from_unrequested_symbols(self):
        with patch("market.paper_credentials", return_value=True), patch("feeds.download", return_value=response({})):
            self.assertEqual(self.cli(REFRESH)[0], 2)
        rows = json.loads(self.cli(REPORT+" --format json")[1])["newsletter"]["day_review"]["rows"]
        self.assertEqual([r["sequence"]["status"] for r in rows], ["no_bars", "outside_query"])

    def test_partial_daily_review_keeps_exclusions(self):
        from test_day_review import amd_fixture
        day, h, pre = amd_fixture()
        with patch("feeds.download", return_value=response({})):
            saved = dict(intraday.collect(1, h, day, NOW, ["AMD"], True), run=1)
        doc = brief.build(1, h, NOW, day, "evening", newsletter=True, review_open=pre, regular=saved)
        self.assertEqual(doc["status"], "PARTIAL")
        review = doc["newsletter"]["day_review"]
        self.assertEqual(review["rows"], [])
        self.assertEqual(review["reviewed"], ["AMD"])

    def test_invalid_uses(self):
        for cmd in (REPORT.replace("evening", "morning"), REPORT.replace("--review-premarket 1", ""),
                    REPORT[:-1]+"latest", REPORT[:-1]+"0", REFRESH+" --feed iex", "scan --intraday 1"):
            with self.assertRaises(SystemExit):
                self.cli(cmd)

    def test_invalid_saved_session(self):
        with patch("feeds.download", return_value=response({})):
            doc = dict(intraday.collect(1, self.h, MONDAY, NOW, ["AMD"], True), run=1)
        for rows in ([bar(1), bar(1)], [bar(True)], [bar(-1)], [bar(390)], [bar(0)[:-1]],
                     [bar(0, low=5250)], [bar(0)[:-1]+[False]]):
            with self.assertRaises(ValueError):
                intraday.validate(dict(doc, bars={"AMD": rows}), 1, self.h, MONDAY, NOW)
        for change in (dict(captured=(NOW+timedelta(seconds=1)).isoformat()), dict(cutoff=doc["start"]),
                       dict(archive=dict(doc["archive"], feed="iex")), dict(source=intraday.source(2, MONDAY))):
            with self.assertRaises(ValueError):
                brief.build(1, self.h, NOW, MONDAY, "evening", newsletter=True, review_open=self.pre,
                            regular=dict(doc, **change))

    def test_pinned_runs_do_not_reorder_or_replace_morning_levels(self):
        for high in (5500, 5300):
            with patch("market.paper_credentials", return_value=True), patch(
                    "feeds.download", return_value=response({"AMD": [provider_bar(bar(0, high))]})):
                self.assertEqual(self.cli(REFRESH)[0], 0)
        def review(cmd):
            return json.loads(self.cli(cmd+" --format json")[1])["newsletter"]["day_review"]["rows"]
        original = review(REPORT.split(" --intraday")[0])
        for cmd, status in ((REPORT, "target_reached"), (REPORT[:-1]+"2", "incomplete")):
            rows = review(cmd)
            self.assertEqual([r.pop("sequence")["status"] for r in rows], [status, "outside_query"])
            self.assertEqual(original, rows)

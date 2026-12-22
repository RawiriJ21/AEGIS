"""Generated minute bars only. No credentials or provider requests."""
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timedelta
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

import archive
import brief
import feeds
import market
import premarket
import snapshots
from test_archive import record, response
from test_brief import render, MONDAY, NOW, sample

DAY = str(MONDAY)
REFRESH = f"premarket-refresh --archive 1 --as-of {DAY}"
BRIEF = f"brief --archive 1 --as-of {DAY} --edition morning --newsletter --speculate"


def minutes(price, stop=60, count=5):
    return [dict(t=f"{DAY}T13:{i:02d}:00Z", o=price, h=price+1, l=price-1, c=price, v=1000)
            for i in range(stop-count, stop)]


def history():
    return archive.History(record(sample(("SPY", "AAPL", "AMD", "NVDA"), count=80)))


def collect(rows):
    h = history()
    with patch("feeds.download", return_value=response(rows)):
        return dict(premarket.collect(1, h, MONDAY, NOW, h["symbols"], True), run=1)


def edition(rows, speculate=True, **kwargs):
    return brief.build(1, history(), NOW, MONDAY, "morning", newsletter=True,
                       pre_open=collect(rows), speculate=speculate, **kwargs)


class Import(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        snapshots.save(history(), self.root)

    def cli(self, cmd):
        out = StringIO()
        with redirect_stdout(out), redirect_stderr(out):
            status = market.main(cmd.split(), root=self.root, now=NOW)
        return status, out.getvalue()

    def test_round_trip_boundary_and_pagination(self):
        bars = minutes(52)
        data = [response({"AAPL": bars[:3]}, "next"), response({"AAPL": bars[3:]})]
        with patch("market.paper_credentials", return_value=True), patch("feeds.download", side_effect=data) as fetch:
            code, stdout = self.cli(REFRESH + " --symbols AAPL --format json")
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(stdout)["minutes"], {"AAPL": 5})
        host, path = fetch.call_args.args
        query = parse_qs(urlsplit(path).query)
        self.assertEqual(host, feeds.ALPACA_HOST)
        self.assertEqual(query["start"], [DAY+"T09:00:00+00:00"])
        self.assertEqual(query["end"], [DAY+"T13:59:00+00:00"])
        self.assertEqual(query["feed"], ["sip"])
        self.assertEqual(query["page_token"], ["next"])
        self.assertFalse((self.root/"daily.sqlite3").exists())
        with patch("feeds.download", side_effect=AssertionError):
            code, out = self.cli(BRIEF+" --premarket latest --format json")
            self.assertEqual(code, 0)
            doc = json.loads(out)
            self.assertEqual(doc["sources"]["premarket"]["run"], 1)
            self.assertEqual(doc["newsletter"]["watch"]["long"][0]["shares"], 5000)
            html = self.cli(BRIEF+" --premarket 1 --format html")[1]
            self.assertNotIn("No current-session prices", html)
            self.assertIn("08:59 ET", html)
            self.assertIn("outside query", html)

    def test_no_prompt_before_validation(self):
        with patch("market.paper_credentials", side_effect=AssertionError):
            for extra in (" --symbols JPM", " --as-of 2026-11-22", " --as-of 2026-01-05"):
                self.assertNotEqual(self.cli(REFRESH+extra)[0], 0)

    def test_reject_wrong_cli_scope(self):
        for cmd in (REFRESH+" --run 1", BRIEF+" --premarket 0", BRIEF+" --premarket latest --edition evening",
                    BRIEF.replace("--archive", "--run")+" --premarket 1", "scan --local-editor x",
                    "scan --positions x", "brief --premarket latest", "premarket-refresh --archive 1"):
            with self.subTest(cmd=cmd), self.assertRaises(SystemExit):
                self.cli(cmd)

    def test_snapshot_rejects_mismatch_and_invalid_counts(self):
        doc = collect({"AAPL": minutes(51)})
        snapshots.save(doc, self.root)
        for number, h, day in [(2, history(), MONDAY), (1, history(), MONDAY+timedelta(days=1)),
                               (1, archive.History(record(sample())), MONDAY)]:
            with self.assertRaises(ValueError):
                premarket.load(self.root, "latest", number, h, day, NOW)
        doc["observations"]["AAPL"]["count"] = 301
        snapshots.save(doc, self.root)
        with self.assertRaises(ValueError):
            premarket.load(self.root, "latest", 1, history(), MONDAY, NOW)
        self.assertEqual(premarket.load(self.root, "1", 1, history(), MONDAY, NOW)["run"], 1)

    def test_delay_buffer(self):
        h = history()
        h["started"] = "2026-11-21T02:00:00+00:00"
        with self.assertRaises(ValueError):
            premarket.window(h, MONDAY, datetime.fromisoformat(DAY+"T14:15:59Z"), ["AAPL"])
        premarket.window(h, MONDAY, datetime.fromisoformat(DAY+"T14:16:00Z"), ["AAPL"])

    def test_reject_unfinished_overnight_or_unaligned_bars(self):
        for clock in ("14:00:00Z", "08:59:00Z", "13:59:00.0000001Z", "13:59:10Z", "13:59:00"):
            with self.subTest(clock=clock), self.assertRaises(feeds.FeedError):
                collect({"AMD": [dict(minutes(50)[0], t=DAY+"T"+clock)]})

    def test_bad_shape_duplicate_and_order(self):
        bars = minutes(50)
        for payload in ({"AMD": bars+bars}, {"AAPL": list(reversed(bars))}, {"FAKE": bars},
                        {"AMD": [dict(bars[0], h=10)]}, {"AMD": "oops"}, None):
            with self.assertRaises(feeds.FeedError):
                collect(payload)

    def test_loop_aborts_without_write(self):
        with patch("market.paper_credentials", return_value=True), patch("feeds.download", return_value=response({}, "a")):
            self.assertNotEqual(self.cli(REFRESH)[0], 0)
        self.assertFalse((self.root/"premarket.sqlite3").exists())

    def test_absent_symbols_visible(self):
        with patch("market.paper_credentials", return_value=True), patch("feeds.download", return_value=response({})):
            self.assertEqual(self.cli(REFRESH)[0], 2)
        self.assertIn("AMD · no bars", self.cli(BRIEF+" --premarket latest")[1])


class DayWatch(unittest.TestCase):
    def test_mirrored_levels_and_threshold(self):
        doc = edition({"SPY": minutes(55), "AMD": minutes(50.5), "AAPL": minutes(49.5), "NVDA": minutes(50.49)})
        board = doc["newsletter"]["watch"]
        self.assertEqual(len(board["observations"]), 3)
        for side, levels in [("long", (51.5, 49.5, 53.5)), ("short", (48.5, 50.5, 46.5))]:
            idea, = board[side]
            self.assertEqual((idea["trigger"], idea["invalidation"], idea["target"]), levels)

    def test_speculation_off_keeps_observation_only(self):
        doc = edition({"AMD": minutes(52)}, False)
        self.assertNotIn("target", doc["newsletter"]["watch"]["long"][0])
        self.assertNotIn("Invalidate at", render(doc))

    def test_stale_sparse_and_large_moves_not_ranked(self):
        doc = edition({"AMD": minutes(54, 55), "AAPL": minutes(48, count=4), "NVDA": minutes(61.5)})
        board = doc["newsletter"]["watch"]
        self.assertFalse(board["long"] or board["short"])
        self.assertIn("stale or sparse", render(doc))
        self.assertIn("large move under review", render(doc))

    def test_thin_volume_is_visible_but_unranked(self):
        doc = edition({"AMD": [dict(b, v=10) for b in minutes(52)]})
        self.assertFalse(doc["newsletter"]["watch"]["long"])
        self.assertIn("thin premarket volume", render(doc))

    def test_known_split_blocks_scenario(self):
        split = dict(run=1, requested=NOW.isoformat(), events=[dict(symbol="AMD", ex_date=DAY, process_date=DAY)])
        doc = edition({"AMD": minutes(52)}, split_run=split)
        self.assertEqual(doc["newsletter"]["watch"]["long"], [])

    def test_no_regular_session_leak(self):
        h = history()
        snapshot = collect({"AMD": minutes(52)})
        def issue():
            return brief.build(1, h, NOW, MONDAY, "morning", newsletter=True, pre_open=snapshot, speculate=True)
        original = issue()
        for bar in h["bars"]["AMD"]:
            if bar[0] >= DAY:
                bar[1:5] = [11000, 12000, 10000, 11500]
        h = archive.History(h)
        self.assertEqual(original, issue())

    def test_fallback_prior_close_only(self):
        doc = brief.build(1, history(), NOW, MONDAY, "morning", newsletter=True, speculate=True)
        board = doc["newsletter"]["watch"]
        self.assertEqual(board["basis"], "previous close")
        self.assertNotIn("short", board)
        self.assertIn("No premarket data", render(doc))

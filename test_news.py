"""Offline checks for the news adapter, timeline and optional hypotheses."""
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from datetime import date, datetime, timedelta
import io
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

import feeds
import market
import news
import news_context
import scenarios
import snapshots
from backtest.report import backtest
from screening import build_report
from sessions import close
from test_iex import DUMMY
from test_market import NOW, DAY
from test_research import gap_run, EXAMPLE
from test_short import bearish_snapshot, signal_date
from test_swing import sample


def story(key=1, at="2026-11-23T14:25:00Z", **changes):
    row = dict(id=key, source="wire", symbols=["NVDA"], headline=f"NVIDIA leadership transition, CEO update {key}",
               url=f"https://example.org/story/{key}", created_at=at, updated_at=at,
               content="never store HTML", summary="not used")
    return dict(row, **changes)


def page(*rows, token=None):
    return json.dumps(dict(news=rows, next_page_token=token)).encode()


QUERY = "news-refresh --symbols NVDA --start 2026-11-19 --end 2026-11-30"
SCAN = "scan --run 1 --as-of 2026-12-18 --symbols NVDA"


class NewsTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name) / "aegis"
        env = patch.dict(os.environ, SSLKEYLOGFILE="")
        env.start()
        self.addCleanup(env.stop)

    def cli(self, cmd, now=NOW, tty=True):
        out = io.StringIO()
        with patch("market.sys.stdin.isatty", return_value=tty), patch(
                "market.getpass.getpass", side_effect=DUMMY), redirect_stderr(out), redirect_stdout(out):
            code = market.main(cmd.split(), root=self.root, now=now)
        for secret in DUMMY:
            self.assertNotIn(secret, out.getvalue())
        return code, out.getvalue()

    def ingest(self, *rows, cmd=QUERY, now=NOW):
        with patch("feeds.download", return_value=page(*rows)):
            status, output = self.cli(cmd, now)
        self.assertEqual(status, 0, output)
        return news.load(self.root, "latest", NOW)

    @patch("feeds.http.client.HTTPSConnection")
    def test_fixed_host_paging_and_storage(self, https):
        conn = https.return_value
        resp = conn.getresponse.return_value
        resp.status, resp.length = 200, 0
        resp.getheader.return_value = "identity"
        resp.read.side_effect = [page(story(), token="more+&next"), page(story(), story(2))]
        code, output = self.cli(QUERY + " --format json")
        self.assertEqual(code, 0, output)
        self.assertEqual(json.loads(output)["versions"], 2)
        self.assertEqual(https.call_count, 2)
        self.assertEqual(https.call_args.args, (feeds.ALPACA_HOST,))
        method, path = conn.request.call_args.args
        self.assertEqual((method, urlsplit(path).path), ("GET", "/v1beta1/news"))
        args = parse_qs(urlsplit(path).query)
        self.assertEqual(args["page_token"], ["more+&next"])
        self.assertEqual(args["start"], ["2026-11-19T05:00:00+00:00"])
        self.assertEqual(args["include_content"], ["false"])
        self.assertEqual(conn.request.call_args.kwargs["headers"]["APCA-API-KEY-ID"], DUMMY[0])
        cache = self.root / "news.sqlite3"
        self.assertFalse((self.root / "daily.sqlite3").exists())
        self.assertFalse(cache.stat().st_mode & 0o077)
        for key in (*DUMMY, "never store HTML", "not used", "more+&next"):
            self.assertNotIn(key.encode(), cache.read_bytes())
            self.assertNotIn(key, path)

    @patch("feeds.download")
    def test_before_network_guards(self, download):
        for cmd in [QUERY.replace("NVDA", "ANY"), QUERY.replace("11-19", "10-19"),
                    QUERY.replace("11-30", "11-18"), QUERY.replace("11-30", "12-21")]:
            self.assertEqual(self.cli(cmd)[0], 1)
        for cmd in [QUERY + " --run 1", QUERY + " --news latest", QUERY + " --source alpaca-iex",
                    "refresh --news latest", "scan --news 0", "swing --speculate", "scan --start 2026-11-20"]:
            with self.assertRaises(SystemExit):
                self.cli(cmd)
        self.assertEqual(self.cli(QUERY, tty=False)[0], 1)
        with patch.dict(os.environ, SSLKEYLOGFILE="unsafe"):
            self.assertEqual(self.cli(QUERY)[0], 1)
        download.assert_not_called()

    @patch("feeds.http.client.HTTPSConnection")
    def test_do_not_follow_redirects_or_disclose_response(self, https):
        resp = https.return_value.getresponse.return_value
        for status in (401, 403, 429, 302):
            resp.status = status
            self.assertEqual(self.cli(QUERY)[0], 1)
        resp.read.assert_not_called()
        self.assertEqual(https.call_count, 4)
        self.assertFalse(self.root.exists())

    def test_partial_download_never_replaces_last_run(self):
        first = self.ingest(story())
        for final in [feeds.RateLimit("rate limited"), b'{"news":{}}', b'{"news":[],"news":[]}',
                      page(story(2), token="loop"), page(story(2, headline="conflicting revision"))]:
            with patch("feeds.download", side_effect=[page(story(2), token="loop"), final]):
                self.assertEqual(self.cli(QUERY)[0], 1)
            self.assertEqual(news.load(self.root, "latest", NOW), first)

    def test_page_limit_fails_without_snapshot(self):
        with patch("news.MAX_PAGES", 1), patch("feeds.download", return_value=page(story(), token="next")):
            code, output = self.cli(QUERY)
        self.assertEqual(code, 1)
        self.assertIn("page limit", output)
        self.assertFalse(self.root.exists())

    def test_dst_weekend_uses_new_york_boundaries(self):
        first = date(2026, 11, 1)
        start, end = news.interval(first, first, NOW)
        self.assertEqual(end - start, timedelta(hours=25) - timedelta(microseconds=1))

    def test_bad_records_cannot_create_clean_coverage(self):
        bad = [story(2, headline="attack\x1b[2J"), story(3, url="http://example.org"),
               story(4, url="https://user:secret@example.org"), story(5, created_at=None),
               story(6, symbols=["SPY"]), story(7, updated_at="2026-11-23T08:30:00"),
               story(8, at="2026-12-01T12:00:00Z"), story(9, id=True)]
        with patch("feeds.download", return_value=page(*bad)):
            self.assertEqual(self.cli(QUERY)[0], 1)
        with patch("feeds.download", return_value=page(story(), *bad)):
            self.assertEqual(self.cli(QUERY)[0], 2)
        saved = news.load(self.root, "latest", NOW)
        self.assertEqual(saved["skipped"], len(bad))
        self.assertEqual(len(saved["articles"]), 1)
        self.assertEqual(self.overnight(saved)["coverage"], "partial")

    def test_duplicate_urls_and_syndicated_headlines(self):
        result = self.ingest(story(), story(2, url=story()["url"]+"?tracking=1"),
                             story(3, headline=story(2)["headline"].upper()), story(4))
        # One headline and its copy. Exact URL reprints also count once.
        self.assertEqual(self.overnight(result)["count"], 2)
        result = self.ingest(story(), story(2, url=story()["url"]+"?tracking=1"))
        self.assertEqual(self.overnight(result)["count"], 1)

    def test_empty_and_absent_are_distinct(self):
        saved = self.ingest()
        self.assertEqual(self.overnight(saved), dict(count=0, coverage="queried", stories=[]))
        self.assertEqual(self.overnight(saved, "SPY")["coverage"], "outside_query")
        self.assertEqual(news_context.lookup(saved, "NVDA", close(date(2026, 12, 17)),
                                             close(DAY))["coverage"], "outside_query")

    def test_reimports_and_revisions_preserve_first_receipt(self):
        old = NOW - timedelta(days=3)
        first = self.ingest(story(), now=old)
        new = story(updated_at="2026-11-23T14:32:00Z", headline="NVIDIA correction")
        last = self.ingest(story(), new)
        self.assertEqual(last["articles"][0]["first_seen"], old.isoformat())
        self.assertEqual(last["articles"][1]["first_seen"], NOW.isoformat())
        self.assertEqual(news.load(self.root, "1", NOW), first)
        self.assertEqual(self.overnight(last)["stories"][0]["headline"], story()["headline"])
        day = news_context.lookup(last, "NVDA", close(date(2026, 11, 20)), close(date(2026, 11, 23)))
        self.assertEqual(day["stories"][0]["headline"], "NVIDIA correction")
        self.assertEqual(day["count"], 1)

    def overnight(self, saved, symbol="NVDA"):
        return news_context.lookup(saved, symbol, close(date(2026, 11, 20)),
                                   datetime.fromisoformat("2026-11-23T14:30:00+00:00"))

    def test_gap_cutoff_and_retrospective_labels(self):
        saved = self.ingest(story(1, "2026-11-20T21:00:00Z"), story(2, "2026-11-23T14:30:00Z"),
                            story(3, "2026-11-23T14:30:00.000000001Z"))
        window = self.overnight(saved)
        self.assertEqual([s["id"] for s in window["stories"]], [2])
        self.assertEqual(window["stories"][0]["timing"], "retrospective")

    def test_early_close_and_on_time_observation(self):
        before_close = datetime.fromisoformat("2026-11-27T17:59:00+00:00")
        first = self.ingest(story(1, "2026-11-27T16:00:00Z"), now=before_close,
                            cmd=QUERY.replace("11-30", "11-27"))
        self.assertEqual(news.stamp(first["end"]), before_close - timedelta(minutes=16))
        saved = self.ingest(story(1, "2026-11-27T16:00:00Z"), story(2, "2026-11-27T18:01:00Z"))
        result = news_context.lookup(saved, "NVDA", close(date(2026, 11, 25)), close(date(2026, 11, 27)))
        self.assertEqual([s["timing"] for s in result["stories"]], ["observed"])

    def test_news_file_integrity(self):
        self.ingest(story())
        with snapshots.database(self.root, True, news=True) as db, db:
            db.execute("UPDATE runs SET digest='changed'")
        with self.assertRaises(ValueError):
            news.load(self.root, "1", NOW)

    def test_scan_offline_toggles_and_curated_coexistence(self):
        snapshots.save(gap_run(), self.root)
        self.ingest(story())
        with patch("feeds.download", side_effect=AssertionError("offline")):
            cmd = SCAN + " --research " + str(EXAMPLE)
            baseline = json.loads(self.cli(cmd + " --format json")[1])
            report = json.loads(self.cli(cmd + " --news latest --speculate --format json")[1])
            self.assertEqual(report["scenarios"][0]["symbol"], "NVDA")
            self.assertIn("leadership", report["scenarios"][0]["evidence_check"])
            self.assertIn("retrospective", report["scenarios"][0]["evidence_check"])
            self.assertEqual(report["counts"]["manual_review"], 1)
            self.assertEqual({k: report[k] for k in baseline}, baseline)
            self.assertNotIn("scenarios", baseline)
            self.assertNotIn("news", baseline)
            self.assertNotIn("scenarios", json.loads(self.cli(SCAN + " --news 1 --format json")[1]))
            status, output = self.cli(cmd + " --news latest --speculate --details")
            self.assertEqual(status, 2)
            for phrase in ("Gap watch", "gap open", "retrospective", "CEO update", "example.org", "D5"):
                self.assertIn(phrase, output)
            self.assertIn("CEO update", self.cli(cmd.replace("scan", "swing")+" --news 1")[1])

    def test_backtest_context_is_separate(self):
        record = gap_run()
        snapshots.save(record, self.root)
        self.ingest(story())
        cmd = "backtest --run 1 --direction short --compare-entries --format json"
        original = json.loads(self.cli(cmd)[1])
        report = json.loads(self.cli(cmd+" --news 1")[1])
        windows = report.pop("news")["windows"]
        report.pop("gap_watch")
        self.assertEqual(original, report)
        self.assertEqual(sum(w["kind"] == "gap open" for w in windows), 1)
        self.assertFalse(any(w["count"] for w in windows if w["day"] <= "2026-11-20"))

    def test_later_news_only_in_exit_review(self):
        record = bearish_snapshot()
        doc = backtest(1, record, NOW, "AAPL", direction="short")
        before = deepcopy(doc)
        day = signal_date(record)
        after = close(day) + timedelta(minutes=5)
        saved = self.ingest(story(1, after.isoformat(), symbols=["AAPL"], headline="Apple reports results"),
                            cmd="news-refresh --symbols AAPL --start 2026-12-01 --end 2026-12-18")
        news_context.attach_news(doc, saved)
        windows = doc.pop("news")["windows"]
        self.assertEqual(doc, before)
        self.assertEqual([w["count"] for w in windows], [0, 1])


class ScenarioTests(unittest.TestCase):
    def test_gap_day_one_and_five_respect_calendar_and_cutoff(self):
        record = gap_run()
        for day, expected in [("2026-11-23", ["D1"]), ("2026-11-27", ["D1"]), ("2026-11-30", ["D1", "D5"])]:
            doc = build_report(1, record, NOW, date.fromisoformat(day))
            scenarios.attach_watch(doc, record)
            drift = doc["gap_watch"][0]["drift"]
            self.assertEqual(list(drift), expected)
            self.assertEqual(drift["D1"]["gap_retained_pct"], 100)
            self.assertAlmostEqual(drift["D1"]["change_pct"], 39.5833)

    def test_downward_gap_and_retracement(self):
        record = gap_run()
        for row in record["bars"]["NVDA"]:
            if row[0] >= "2026-11-23":
                row[1:5] = [3000, 4100, 2900, 3900]
        doc = build_report(1, record, NOW, date(2026, 11, 23))
        scenarios.attach_watch(doc, record)
        drift = doc["gap_watch"][0]["drift"]
        self.assertEqual(drift["D1"]["gap_retained_pct"], 50)
        self.assertEqual(drift["D1"]["change_pct"], -18.75)

    def test_breakout_volume_and_no_benchmark(self):
        record = sample(("AAPL",))
        record["bars"]["AAPL"][-1][2:5] = [5300, 4900, 5200]
        doc = build_report(1, record, NOW)
        scenarios.speculate(doc, record)
        scenario = doc["scenarios"][0]
        self.assertIn("breakout", scenario["hypothesis"])
        self.assertIn("$51.00", scenario["hypothesis"])
        self.assertIsNone(scenario["moves"]["1d"]["vs_spy_pp"])

    def test_spy_relative_move_uses_same_run(self):
        record = sample()
        record["bars"]["AAPL"][-1][4] = 4900
        doc = build_report(1, record, NOW, selection="AAPL")
        scenarios.speculate(doc, record)
        self.assertEqual(doc["scenarios"][0]["moves"]["1d"]["vs_spy_pp"], -4)

    def test_disputed_evidence_overrides_keyword_prompt(self):
        row = dict(symbol="NVDA", gaps=[], research=[dict(status="disputed")])
        doc = dict(session=str(DAY))
        self.assertIn("disagree", scenarios._evidence(row, doc))

    def test_breakdown_and_weak_volume(self):
        record = sample()
        record["bars"]["AAPL"][-1][3:] = [4700, 4800, 2_000_000]
        doc = build_report(1, record, NOW, selection="AAPL")
        scenarios.speculate(doc, record)
        self.assertEqual(doc["rows"][0]["state"], "filtered")
        self.assertIn("breakdown", doc["scenarios"][0]["hypothesis"])
        self.assertIn("$49.00", doc["scenarios"][0]["hypothesis"])

    def test_second_gap_suppresses_five_session_change(self):
        record = gap_run()
        for row in record["bars"]["NVDA"]:
            if row[0] >= "2026-11-25":
                row[1:5] = [3900, 4000, 3800, 3900]
        doc = build_report(1, record, NOW, date(2026, 11, 30))
        scenarios.attach_watch(doc, record)
        self.assertEqual(len(doc["gap_watch"]), 2)
        self.assertIsNone(doc["gap_watch"][0]["drift"]["D5"]["change_pct"])

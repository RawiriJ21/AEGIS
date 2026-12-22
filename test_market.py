"""Isolated 0.2 coverage. Only generated bars, fake HTTPS and temporary storage."""
from contextlib import closing, redirect_stdout, redirect_stderr
from datetime import date, datetime, timedelta, timezone
import errno
import io
import json
from pathlib import Path
import socket
import sqlite3
import ssl
import tempfile
import unittest
from unittest.mock import patch

import aegis
import feeds
import market
import sessions
import snapshots

NOW = datetime.fromisoformat("2026-12-19T05:00:00+00:00")
DAY = date(2026, 12, 18)


def row(d, sym="AAPL", **changes):
    local = datetime.combine(d, datetime.min.time(), aegis.NY)
    stamp = local.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")
    obj = dict(symbol=sym, timestamp=stamp, is_gap=False, gap_fill_method=0,
               open=50, high=55, low=48.1, close=50.25, volume=1_000_000.0)
    return dict(obj, **changes)


def ndjson(rows):
    return b"\n".join(json.dumps(item).encode() for item in rows)


def preview(sym="AAPL", day=DAY):
    rows = [row(d, sym) for d in sessions.window(day)]
    rows[-1].update(volume=2_000_000, close=55.5, high=56)
    return rows


def ibm():
    raw = {"Meta Data": {"2. Symbol": "IBM", "3. Last Refreshed": str(DAY),
                         "5. Time Zone": "US/Eastern"},
           "Time Series (Daily)": {
               str(d): {"1. open": "50.0000", "2. high": "53.0100", "3. low": "49.3000",
                        "4. close": "52.2550", "5. volume": "1000000"}
               for d in reversed(sessions.window(DAY))}}
    return json.dumps(raw).encode()


class Calendar(unittest.TestCase):
    def test_new_zealand_weekend(self):
        self.assertEqual(sessions.window(sessions.expected(NOW)), aegis.SESSIONS)
        self.assertEqual(sessions.close(DAY).astimezone(aegis.NZ).date(), DAY+timedelta(days=1))

    def test_pending_during_buffer(self):
        ct = sessions.close(DAY)
        self.assertEqual(sessions.expected(ct+timedelta(minutes=59)), date(2026, 12, 17))
        self.assertEqual(sessions.expected(ct+timedelta(hours=1)), DAY)

    def test_short_session_holiday_and_dst(self):
        self.assertEqual(sessions.close(date(2026, 11, 27)).hour, 18)
        self.assertEqual(sessions.close(date(2027, 7, 6)).hour, 20)
        self.assertEqual(sessions.close(date(2028, 7, 3)).hour, 17)
        self.assertEqual(sessions.expected(datetime(2027, 12, 24, 23, tzinfo=timezone.utc)),
                         date(2027, 12, 23))

    def test_calendar_bounds(self):
        for d in (date(2026, 11, 26), date(2016, 1, 6), date(2029, 1, 10)):
            with self.assertRaises(ValueError):
                sessions.window(d)
        with self.assertRaises(ValueError):
            sessions.expected(NOW.replace(year=2029))


class Provider(unittest.TestCase):
    def test_both_formats(self):
        bars = feeds.MarketHistory.parse("AAPL", ndjson(preview()))
        self.assertEqual(bars[-1], aegis.Bar(DAY, 5000, 5600, 4810, 5550, 2000000))
        demo = feeds.IBMExample.parse("IBM", ibm())
        self.assertEqual(demo[-1].close, 5226)
        self.assertEqual(tuple(b.session for b in demo), aegis.SESSIONS)

    def test_invalid_provider_fields(self):
        for changes in (dict(symbol="AMD"), dict(is_gap=True), dict(gap_fill_method=4),
                        dict(high=1), dict(volume=0.5), dict(open=True), dict(close=float("nan")),
                        dict(timestamp="2026-12-18T00:00:00Z"), dict(volume=10**14)):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                feeds.MarketHistory.parse("AAPL", ndjson([row(DAY, **changes)]))
        with self.assertRaises(ValueError):
            feeds.decode(b'{"symbol":"AAPL","symbol":"JPM"}')
        with self.assertRaises(ValueError):
            feeds.IBMExample.parse("IBM", b'{"Note":"quota reached"}')

    def test_no_duplicate_or_reordered_bars(self):
        for data in (preview()[::-1], [row(DAY)] * 2, [], [row(DAY)] * 101):
            with self.assertRaises(ValueError):
                feeds.MarketHistory.parse("AAPL", ndjson(data))

    def test_selection(self):
        p = feeds.MarketHistory()
        self.assertEqual(market.select(p, "spy,AAPL"), ["SPY","AAPL"])
        self.assertEqual(len(market.select(p, None)), 10)
        self.assertEqual(p.universe["IWM"], "ETF")
        with patch("feeds.download") as fetch:
            for bad in ("AAPL,AAPL", "AAPL,", "", "OTHER", "../", "https://invalid"):
                with self.assertRaises(ValueError):
                    market.select(p, bad)
                with self.assertRaises(ValueError):
                    p.fetch(bad)
            fetch.assert_not_called()

    @patch("feeds.http.client.HTTPSConnection")
    def test_transport(self, https):
        response = https.return_value.getresponse.return_value
        response.status, response.length = 200, 0
        response.getheader.return_value = "identity"
        response.read.return_value = ndjson(preview())
        self.assertEqual(feeds.MarketHistory().fetch("AAPL")[-1].session, DAY)
        self.assertEqual(https.call_args.args[0], "getmarkethistory.com")
        self.assertTrue(https.call_args.kwargs["context"].check_hostname)
        self.assertEqual(https.return_value.request.call_args.args,
                         ("GET", "/api/v1/bars/stocks/us/AAPL/1d"))
        for code in (301, 302, 429, 503):
            response.status = code
            with self.assertRaises(feeds.FeedError):
                feeds.MarketHistory().fetch("AAPL")
        response.status = 200
        response.read.return_value = b"x" * (feeds.MAX_BYTES + 1)
        with self.assertRaises(feeds.FeedError):
            feeds.MarketHistory().fetch("AAPL")
        response.read.side_effect = TimeoutError()
        with self.assertRaises(feeds.FeedError):
            feeds.MarketHistory().fetch("AAPL")

    @patch("feeds.http.client.HTTPSConnection")
    def test_host_failure_stops_requests_and_omits_private_text(self, https):
        cert = ssl.SSLCertVerificationError("private")
        cert.verify_code = 20
        for failure, reason in (
            (cert, "TLS certificate verification failed (code 20)"),
            (socket.gaierror("private"), "DNS lookup failed"),
            (ConnectionRefusedError("private"), "connection refused"),
            (PermissionError("private"), "network access denied"),
            (OSError(errno.ENETUNREACH, "private"), "network or host unreachable"),
        ):
            with self.subTest(reason=reason):
                https.reset_mock()
                https.return_value.request.side_effect = failure
                obj = market.collect(feeds.MarketHistory(), ["AAPL", "SPY"], NOW, self.fail)
                self.assertEqual(obj["errors"], {"AAPL": reason,
                                                 "SPY": "skipped after provider connection failure"})
                self.assertEqual(obj["bars"], {})
                https.assert_called_once()
                https.return_value.close.assert_called_once()
                self.assertEqual(https.call_args.kwargs["context"].verify_mode, ssl.CERT_REQUIRED)

    @patch("feeds.http.client.HTTPSConnection")
    def test_transient_errors_preserve_stage_without_raw_details(self, https):
        conn = https.return_value
        response = conn.getresponse.return_value
        response.status = 200
        response.getheader.return_value = "identity"
        for method, failure, text in (
            (conn.request, TimeoutError("private"), "timeout while connecting or sending request"),
            (conn.request, ssl.SSLError("private"), "TLS error while connecting or sending request"),
            (conn.getresponse, TimeoutError("private"), "timeout while waiting for headers"),
            (response.read, TimeoutError("private"), "timeout while reading response"),
            (response.read, ConnectionResetError("private"), "connection interrupted while reading response"),
        ):
            with self.subTest(reason=text):
                method.side_effect = failure
                with self.assertRaises(feeds.FeedError) as caught:
                    feeds.MarketHistory().fetch("AAPL")
                self.assertEqual(str(caught.exception), text)
                self.assertNotIsInstance(caught.exception, feeds.ProviderUnavailable)
                method.side_effect = None

    def test_rate_limit_stops_later_requests(self):
        with patch("feeds.download", side_effect=feeds.RateLimit("rate limited")) as download:
            obj = market.collect(feeds.MarketHistory(), ["NVDA", "SOFI"], NOW, lambda _: None)
            self.assertEqual(len(obj["errors"]), 2)
            download.assert_called_once()

    def test_ten_symbol_scan_with_one_missing(self):
        def get(host, path):
            symbol = path.split("/")[-2]
            return ndjson(preview(symbol)) if symbol != "CLF" else b"<html>"
        with patch("feeds.download", side_effect=get):
            record = market.collect(feeds.MarketHistory(), list(feeds.UNIVERSE), NOW, lambda _: None)
            passed, _, issues, _ = market.analyse(record, DAY, list(feeds.UNIVERSE))
            self.assertEqual(len(passed), 9)
            self.assertEqual(set(issues), {"CLF"})


class CacheAndCLI(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name) / "private"
        fake = patch("feeds.download", return_value=ndjson(preview()))
        self.download = fake.start()
        self.addCleanup(fake.stop)

    def call(self, *args, now=NOW):
        stream = io.StringIO()
        with redirect_stdout(stream), redirect_stderr(stream):
            code = market.main(list(args), root=self.root, now=now)
        return code, stream.getvalue()

    def refresh(self, now=NOW):
        return self.call("refresh", "--symbols", "AAPL", now=now)

    def test_doctor_probes_only_public_examples_without_storage(self):
        self.download.side_effect = [ndjson(preview()), ibm()]
        code, out = self.call("doctor")
        self.assertEqual(code, 0)
        self.assertIn("CA certificates preloaded", out)
        self.assertIn("market-history (AAPL): OK | 21 daily bars through 2026-12-18", out)
        self.assertIn("ibm-demo (IBM): OK", out)
        self.assertEqual([c.args[0] for c in self.download.call_args_list],
                         ["getmarkethistory.com", "www.alphavantage.co"])
        self.assertFalse(self.root.exists())

    def test_doctor_checks_second_source_after_first_failure(self):
        self.download.side_effect = [feeds.ProviderUnavailable("DNS lookup failed"), ibm()]
        code, out = self.call("doctor")
        self.assertEqual(code, 2)
        self.assertIn("market-history (AAPL): DNS lookup failed", out)
        self.assertIn("ibm-demo (IBM): OK", out)
        self.assertFalse(self.root.exists())

    def test_doctor_malformed_data(self):
        self.download.side_effect = [b'private', b'private']
        code, out = self.call("doctor")
        self.assertEqual(code, 2)
        self.assertEqual(out.count("malformed provider response"), 2)
        self.assertNotIn("private", out)
        self.assertFalse(self.root.exists())

    def test_doctor_rejects_extra_options_before_connecting(self):
        with self.assertRaises(SystemExit):
            self.call("doctor", "--symbols", "SOFI")
        self.download.assert_not_called()

    @patch("ssl.create_default_context", side_effect=OSError("private"))
    def test_doctor_trust_setup_failure(self, context):
        self.assertEqual(self.call("doctor"), (1, "TLS trust setup failed before any requests\n"))
        self.download.assert_not_called()
        self.assertFalse(self.root.exists())

    def test_never_fetch_on_scan(self):
        self.assertEqual(self.call("scan")[0], 1)
        self.download.assert_not_called()
        code, out = self.refresh()
        self.assertEqual(code, 0)
        self.assertIn("1/1 valid | 1 passed", out)
        self.assertEqual(self.call("scan")[1], out.split("\n", 1)[1])
        self.download.assert_called_once()
        self.assertEqual(self.root.stat().st_mode & 0o777, 0o700)
        self.assertEqual((self.root/"daily.sqlite3").stat().st_mode & 0o777, 0o600)

    def test_independent_sources(self):
        self.assertIn("last regular-session minute", self.refresh()[1])
        self.assertEqual(self.call("scan", "--source", "ibm-demo")[0], 1)
        self.download.return_value = ibm()
        code, out = self.call("refresh", "--source", "ibm-demo")
        self.assertEqual(code, 0)
        self.assertIn("IBM", out)
        self.assertNotIn("last regular-session minute", out)
        self.assertIn("AAPL", self.call("scan")[1])

    def test_stale_rejected_explicit_replay_allowed(self):
        self.refresh()
        later = NOW+timedelta(days=3)
        code, out = self.call("scan", now=later)
        self.assertEqual(code, 2)
        self.assertIn("stale", out)
        code, out = self.call("scan", "--as-of", str(DAY), now=later)
        self.assertEqual(code, 0)
        self.assertIn("HISTORICAL REPLAY", out)
        self.assertEqual(self.call("scan", "--as-of", "2026-12-21")[0], 1)

    def test_as_of_ignores_later_volume(self):
        rows = [row(date(2026, 11, 18))] + preview()
        self.download.return_value = ndjson(rows)
        self.refresh()
        code, out = self.call("scan", "--as-of", "2026-12-17")
        self.assertEqual(code, 0)
        self.assertIn("1/1 valid | 0 passed", out)

    def test_partial_bar_never_becomes_final(self):
        self.download.return_value = ndjson([row(date(2026, 11, 18))] + preview())
        self.assertEqual(self.refresh(sessions.close(DAY)-timedelta(hours=2))[0], 0)
        self.assertIn("stale", self.call("scan")[1])

    def test_failed_refresh_cannot_fall_back_silently(self):
        self.refresh()
        self.download.return_value = b"invalid"
        self.assertEqual(self.refresh()[0], 2)
        self.assertEqual(self.call("scan")[0], 2)
        self.assertEqual(self.call("scan", "--run", "1")[0], 0)

    def test_detail_uses_only_selected_symbols(self):
        self.refresh()
        code, out = self.call("scan", "--details", "--symbols", "AAPL")
        self.assertEqual(code, 0)
        self.assertIn("2,000,000", out)
        self.assertEqual(len([v for v in out.splitlines() if v.startswith("      2026-")]), 21)
        self.assertEqual(self.call("scan", "--symbols", "NVDA")[0], 2)
        self.download.assert_called_once()

    def test_corrupt_cache(self):
        self.refresh()
        with closing(sqlite3.connect(self.root/"daily.sqlite3")) as db, db:
            db.execute("UPDATE runs SET payload=?", (b"{}",))
        self.assertIn("integrity check failed", self.call("scan")[1])

    def test_unsafe_folder(self):
        self.root.mkdir()
        self.root.chmod(0o755)
        self.assertEqual(self.refresh()[0], 1)
        self.assertFalse((self.root/"daily.sqlite3").exists())

    def test_offline_gap_review_shows_all_pairs_and_preserves_exclusion(self):
        rows = preview("NVDA")
        rows[0].update(close=50)
        rows[1].update(open=62.50, high=63, close=50)
        rows[2].update(open=37.50, low=37)
        self.download.return_value = ndjson(rows)
        code, out = self.call("refresh", "--symbols", "NVDA")
        self.assertEqual(code, 2)
        self.assertIn("Excluded NVDA: opening gap >=25%", out)
        code, replay = self.call("scan", "--run", "1", "--as-of", str(DAY), "--symbols", "NVDA",
                                 now=NOW+timedelta(days=4))
        self.assertEqual(code, 2)
        self.assertIn("UNAVAILABLE | 0/1 valid | 0 passed", replay)
        self.assertIn("2026-11-19 close $50.00 -> 2026-11-20 open $62.50 (+25.00%)", replay)
        self.assertIn("2026-11-20 close $50.00 -> 2026-11-23 open $37.50 (-25.00%)", replay)
        self.download.assert_called_once()

    def test_near_threshold_gaps_still_eligible(self):
        rows = preview()
        rows[0].update(close=50)
        rows[1].update(open=62.49, high=63, close=50)
        rows[2].update(open=37.51, low=37)
        self.download.return_value = ndjson(rows)
        code, out = self.refresh()
        self.assertEqual(code, 0)
        self.assertIn("1/1 valid | 1 passed", out)
        self.assertNotIn("opening gap", out)

    def test_gap_outside_replay_window_is_ignored(self):
        rows = [row(date(2026, 11, 18))] + preview()
        rows[-1].update(open=25, low=24)
        self.download.return_value = ndjson(rows)
        self.assertIn("opening gap", self.refresh()[1])
        code, replay = self.call("scan", "--run", "1", "--as-of", "2026-12-17")
        self.assertEqual(code, 0)
        self.assertNotIn("opening gap", replay)
        self.download.assert_called_once()

    def test_suspect_gap_or_missing_session(self):
        rows = preview()
        rows[-1].update(open=25, low=24)
        self.download.return_value = ndjson(rows)
        self.assertIn("corporate actions", self.refresh()[1])
        self.download.return_value = ndjson(preview()[1:])
        self.assertIn("missing or unexpected session", self.refresh()[1])

    def test_bad_timestamps(self):
        for d in (date(2026, 12, 21),date(2026, 11, 26)):
            self.download.return_value = ndjson([row(d)])
            self.assertEqual(self.refresh()[0], 2)


if __name__ == "__main__":
    unittest.main()

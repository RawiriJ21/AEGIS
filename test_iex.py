"""Alpaca test doubles only. No credentials or real network."""
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime
import getpass
import io
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from aegis import NY
import feeds
import market
import snapshots
from test_market import DAY, NOW
from test_swing import sample

DUMMY = ("PK" + "X" * 18, "fake" * 10)


def payload():
    bars = sample(("SPY",))["bars"]["SPY"]
    return dict(bars={"SPY": [dict(t=datetime.fromisoformat(d).replace(tzinfo=NY).isoformat(),
                                   o=o/100, h=h/100, l=l/100, c=c/100, v=v)
                              for d, o, h, l, c, v in bars]}, next_page_token=None)


class AlpacaTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name) / "cache"
        env = patch.dict(os.environ, SSLKEYLOGFILE="")
        env.start()
        self.addCleanup(env.stop)

    def run_cli(self, args, inputs=DUMMY, tty=True):
        capture = io.StringIO()
        with patch("market.sys.stdin.isatty", return_value=tty), patch(
                "market.getpass.getpass", side_effect=inputs), redirect_stderr(capture), redirect_stdout(capture):
            status = market.main(args.split() + ["--source", "alpaca-iex"], root=self.root, now=NOW)
        for credential in DUMMY:
            self.assertNotIn(credential, capture.getvalue())
        return status, capture.getvalue()

    @patch("feeds.http.client.HTTPSConnection")
    def test_authenticated_get_only_and_local_replay(self, https):
        conn = https.return_value
        resp = conn.getresponse.return_value
        resp.status, resp.length = 200, 0
        resp.getheader.return_value = "identity"
        resp.read.return_value = json.dumps(payload()).encode()
        status, text = self.run_cli("refresh --symbols SPY --format json")
        self.assertEqual(status, 0, text)
        self.assertEqual(json.loads(text)["coverage"], "IEX only")
        self.assertEqual(https.call_args.args, ("data.alpaca.markets",))
        method, path = conn.request.call_args.args
        headers = conn.request.call_args.kwargs["headers"]
        self.assertEqual(method, "GET")
        self.assertTrue(path.startswith("/v2/stocks/bars?symbols=SPY&"))
        self.assertIn("adjustment=raw", path)
        self.assertIn("feed=iex", path)
        self.assertEqual(headers["APCA-API-KEY-ID"], DUMMY[0])
        self.assertEqual(headers["APCA-API-SECRET-KEY"], DUMMY[1])
        for credential in DUMMY:
            self.assertNotIn(credential, path)
            self.assertNotIn(credential.encode(), (self.root / "daily.sqlite3").read_bytes())
        self.assertEqual(self.run_cli("scan --run 1", inputs=(), tty=False)[0], 0)
        self.assertIn("IEX only", self.run_cli("backtest --run 1 --compare-entries", inputs=(), tty=False)[1])
        https.assert_called_once()
        with self.assertRaises(ValueError):
            snapshots.load("market-history", 1, self.root)

    @patch("feeds.http.client.HTTPSConnection")
    def test_denial_and_redirect_do_not_disclose_or_follow(self, https):
        resp = https.return_value.getresponse.return_value
        for status in [401, 403, 302]:
            resp.status = status
            code, text = self.run_cli("refresh --symbols SPY")
            self.assertEqual(code, 1)
            self.assertIn("No snapshot saved", text)
        self.assertEqual(https.call_count, 3)
        resp.read.assert_not_called()
        self.assertFalse(self.root.exists())

    @patch("feeds.download")
    def test_hidden_prompt_guards(self, download):
        for answers in (["AK" + "X"*18], [getpass.GetPassWarning()], [EOFError()],
                        [KeyboardInterrupt()], [DUMMY[0], "bad\nvalue"]):
            self.assertEqual(self.run_cli("refresh --symbols SPY", answers)[0], 1)
        self.assertEqual(self.run_cli("refresh --symbols SPY", (), False)[0], 1)
        with patch.dict(os.environ, SSLKEYLOGFILE="test"):
            self.assertEqual(self.run_cli("refresh --symbols SPY", ())[0], 1)
        self.assertEqual(self.run_cli("refresh --symbols BAD", ())[0], 1)
        download.assert_not_called()

    def test_no_credential_forwarding(self):
        with patch("feeds.http.client.HTTPSConnection") as https:
            for host, path in [("example.org", "/v2/stocks/bars?"), (feeds.ALPACA_HOST, "/v2/orders")]:
                with self.assertRaises(feeds.ProviderUnavailable):
                    feeds.download(host, path, paper=DUMMY)
            https.assert_not_called()

    @patch("feeds.download")
    def test_bad_bars_fail_closed(self, download):
        provider = feeds.AlpacaIEX(DUMMY, DAY)
        for change in ("symbol", "duplicate", "time", "paged", "bad_low"):
            obj = payload()
            rows = obj["bars"]["SPY"]
            if change == "symbol":
                obj["bars"] = {"QQQ": rows}
            elif change == "duplicate":
                rows.append(rows[-1])
            elif change == "time":
                rows[-1]["t"] = "2026-12-18T12:00:00Z"
            elif change == "paged":
                obj["next_page_token"] = "other"
            else:
                rows[0]["l"] = 99
            download.return_value = json.dumps(obj).encode()
            with self.subTest(change=change), self.assertRaises(feeds.FeedError):
                provider.fetch("SPY")

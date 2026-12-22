"""Fake Alpaca responses only. No keys, network or snapshot folder."""
from contextlib import redirect_stderr, redirect_stdout
from datetime import date, datetime, time
from io import StringIO
import json
import os
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from aegis import NY
import feeds
import sessions
import wide_history as wide
from test_iex import DUMMY


def rows(days, volume=1000):
    return [dict(t=datetime.combine(d, time(), NY).isoformat(), o=10, h=11, l=9, c=10, v=volume) for d in days]


def asset(symbol, name="Example", exchange="NYSE"):
    return {"symbol": symbol, "name": name, "exchange": exchange, "status": "inactive", "class": "us_equity"}


ASSETS = [asset(s, company) for s, (company, _) in wide.NAMES.items()]


class Provider:
    """Serve pages of 1,000 bars, with optional replacements per symbol or symbol and asof."""
    def __init__(self, changes=None, assets=ASSETS):
        self.changes, self.assets, self.calls = changes or {}, assets, []

    def __call__(self, host, path, *, paper):
        self.calls.append((host, path))
        if host == feeds.ASSETS_HOST:
            if isinstance(self.assets, Exception):
                raise self.assets
            return json.dumps(self.assets).encode()
        query = {k: v[0] for k, v in parse_qs(urlsplit(path).query).items()}
        symbol = query["symbols"]
        last = wide.NAMES[symbol][1] if symbol in wide.NAMES else wide.END
        data = self.changes.get((symbol, query["asof"]), self.changes.get(symbol))
        if isinstance(data, Exception):
            raise data
        if data is None:
            data = rows(d for d in wide.CALENDAR if d <= last)
        at = int(query.get("page_token", 0))
        token = str(at+1000) if at+1000 < len(data) else None
        return json.dumps(dict(bars={symbol: data[at:at+1000]} if data else {}, next_page_token=token)).encode()


class Probe(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch("wide_history.time.sleep"))
        self.enterContext(patch.dict(os.environ, SSLKEYLOGFILE=""))

    def probe(self, provider, code=0):
        out, err = StringIO(), StringIO()
        with patch("market.sys.stdin.isatty", return_value=True), patch("market.getpass.getpass", side_effect=DUMMY), \
                patch("feeds.download", side_effect=provider), patch("snapshots.save") as save, \
                redirect_stdout(out), redirect_stderr(err):
            self.assertEqual(wide.main(["--probe"]), code, err.getvalue())
        save.assert_not_called()
        for secret in DUMMY:
            self.assertNotIn(secret, out.getvalue()+err.getvalue())
        return out.getvalue(), err.getvalue()

    def test_complete_history_passes_without_2026_requests(self):
        provider = Provider()
        text, _ = self.probe(provider)
        self.assertEqual(text.count("PASS ·"), 3)
        self.assertNotIn("STOP ·", text)
        self.assertIn("1. SPY calendar · 2016-01-04 to 2025-12-31 · MATCH", text)
        self.assertEqual(provider.calls[-1], (feeds.ASSETS_HOST, feeds.ASSETS_PATH))
        asof = set()
        for host, path in provider.calls[:-1]:
            query = parse_qs(urlsplit(path).query)
            self.assertEqual(host, feeds.ALPACA_HOST)
            self.assertEqual((query["start"], query["end"]), (["2016-01-04T00:00:00Z"], ["2025-12-31T21:00:00Z"]))
            self.assertEqual((query["feed"], query["adjustment"]), (["sip"], ["raw"]))
            asof.update(query["asof"])
        self.assertEqual(asof, set(wide.ASOF))
        self.assertNotIn("2026", " ".join(path for _, path in provider.calls))

    def test_calendar_reports_missing_and_unscheduled_dates(self):
        days = [d for d in wide.CALENDAR if d != date(2019, 7, 3)] + [date(2018, 12, 5)]
        text, _ = self.probe(Provider({"SPY": rows(sorted(days))}))
        self.assertIn("MISMATCH", text)
        self.assertIn("without a bar (1) · 2019-07-03", text)
        self.assertIn("unscheduled date (1) · 2018-12-05", text)
        self.assertIn("STOP · SPY matches", text)

    def test_asof_choice_can_be_the_only_working_setting(self):
        changes = {("TWTR", a): [] for a in ("-", "2025-12-31")}
        text, _ = self.probe(Provider(changes))
        self.assertIn("Full history for all six with asof · 2016-12-30", text)
        text, _ = self.probe(Provider({"TWTR": []}))
        self.assertIn("with asof · none", text)
        self.assertIn("STOP · Delisted names", text)

    def test_judge_separates_gaps_truncation_and_ticker_reuse(self):
        days = [d for d in wide.CALENDAR if d <= wide.NAMES["WFM"][1]]
        def status(chosen, bad=0):
            return wide.judge("WFM", dict.fromkeys(chosen), bad)["status"]
        self.assertEqual(status(days), "full")
        self.assertEqual(status(days[:-5]), "full")
        self.assertEqual(status(days[:-6]), "partial")
        self.assertEqual(status(days[1:]), "partial")
        self.assertEqual(status(days[:50]+days[51:]), "partial")
        self.assertEqual(status(days, bad=1), "partial")
        self.assertEqual(status(days + [date(2024, 5, 1)]), "runs on")
        self.assertEqual(status([]), "none")

    def test_one_failed_name_is_reported_but_access_errors_stop(self):
        text, _ = self.probe(Provider({"FRC": feeds.FeedError("HTTP 400")}))
        self.assertIn("FRC asof - · HTTP 400", text)
        for error in (feeds.RateLimit("rate limited; try later"), feeds.ProviderUnavailable("Alpaca denied access.")):
            out, err = self.probe(Provider({"FRC": error}), code=1)
            self.assertEqual(out, "")
            self.assertIn("Nothing was saved", err)

    def test_bad_pages_fail_closed_and_zero_volume_is_counted(self):
        day = wide.CALENDAR[0]
        late = rows([date(2026, 1, 2)])
        for data in (late, rows([day, day]), [dict(rows([day])[0], t="2016-01-04T12:00:00Z")]):
            with patch("feeds.download", side_effect=Provider({"SPY": data})), self.assertRaises(feeds.FeedError):
                wide.bars("SPY", "-", DUMMY)
        other = json.dumps(dict(bars={"QQQ": []}, next_page_token=None)).encode()
        loop = json.dumps(dict(bars={}, next_page_token="again")).encode()
        for raw in (other, loop):
            with patch("feeds.download", return_value=raw), self.assertRaises(feeds.FeedError):
                wide.bars("SPY", "-", DUMMY)
        with patch("feeds.download", side_effect=Provider({"SPY": rows([day], volume=0)})):
            self.assertEqual(wide.bars("SPY", "-", DUMMY), ({day: None}, 1))

    def test_inactive_list_gaps_renames_and_denial(self):
        assets = [a for a in ASSETS if a["symbol"] != "SIVB"] + [asset("SIVBQ", "SVB Financial Group", "OTC"),
                                                                 asset("WFM", None)]
        text, _ = self.probe(Provider(assets=assets))
        self.assertIn("SIVB · not found · same company name under SIVBQ", text)
        self.assertIn("listed more than once · 1", text)
        self.assertIn("No listing or delisting dates", text)
        self.assertIn("STOP · All six", text)
        text, _ = self.probe(Provider(assets=feeds.ProviderUnavailable("Alpaca denied access.")))
        self.assertIn("Not available · Alpaca denied access.", text)
        text, _ = self.probe(Provider(assets=[dict(ASSETS[0], status="active")]))
        self.assertIn("Not available · invalid asset list", text)

    def test_probe_flag_and_terminal_are_required(self):
        with patch("feeds.download") as get, redirect_stderr(StringIO()) as err:
            with self.assertRaises(SystemExit):
                wide.main([])
            with patch("market.sys.stdin.isatty", return_value=False):
                self.assertEqual(wide.main(["--probe"]), 1)
        get.assert_not_called()
        self.assertIn("interactive terminal", err.getvalue())

    def test_keys_reach_only_the_exact_asset_path(self):
        with patch("feeds.http.client.HTTPSConnection") as https:
            for host, path in ((feeds.ASSETS_HOST, "/v2/orders"), (feeds.ASSETS_HOST, "/v2/account"),
                               (feeds.ASSETS_HOST, feeds.ASSETS_PATH + "&x=1"), (feeds.ASSETS_HOST, "/v2/stocks/bars?"),
                               (feeds.ALPACA_HOST, feeds.ASSETS_PATH), ("api.alpaca.markets", feeds.ASSETS_PATH)):
                with self.subTest(host=host, path=path), self.assertRaises(feeds.ProviderUnavailable):
                    feeds.download(host, path, paper=DUMMY)
            https.assert_not_called()
            response = https.return_value.getresponse.return_value
            response.status, response.length = 200, 0
            response.getheader.return_value = "identity"
            response.read.return_value = b"x" * (feeds.MAX_BYTES+1)
            self.assertEqual(len(feeds.download(feeds.ASSETS_HOST, feeds.ASSETS_PATH, paper=DUMMY)), feeds.MAX_BYTES+1)
            self.assertEqual(https.return_value.request.call_args.args[0], "GET")
            response.status = 403
            with self.assertRaisesRegex(feeds.ProviderUnavailable, "asset list access"):
                feeds.download(feeds.ASSETS_HOST, feeds.ASSETS_PATH, paper=DUMMY)

    def test_dates_in_the_probe_are_scheduled_sessions(self):
        for day in (wide.START, wide.END, *(d for _, d in wide.NAMES.values()), *map(date.fromisoformat, wide.ASOF[1:])):
            self.assertIn(day, sessions.DAY_SET)


if __name__ == "__main__":
    unittest.main()

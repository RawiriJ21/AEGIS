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


ASSETS = [asset(s, company) for s, company in ((s, n.company) for s, n in wide.NAMES.items())]


def history(symbol, changed=(), extra=()):
    """Valid bars through the final date, with some days replaced and later days added."""
    data = {d: rows([d])[0] for d in wide.CALENDAR if d <= wide.NAMES[symbol].final}
    data.update({d: rows([d])[0] for d in extra})
    for day, fields in dict(changed).items():
        data[day] = rows([day])[0] | fields
    return [data[d] for d in sorted(data)]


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
        last = wide.NAMES[symbol].final if symbol in wide.NAMES else wide.END
        data = self.changes.get((symbol, query["asof"]), self.changes.get(symbol))
        if isinstance(data, BaseException):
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
        self.assertEqual(text.count("PASS ·"), 4)
        self.assertIn("Exit code 0", text)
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
        text, _ = self.probe(Provider({"SPY": rows(sorted(days))}), code=2)
        self.assertIn("MISMATCH", text)
        self.assertIn("without a bar (1) · 2019-07-03", text)
        self.assertIn("unscheduled date (1) · 2018-12-05", text)
        self.assertIn("STOP · SPY matches", text)

    def test_asof_compares_unrounded_prices_and_optional_fields_independently(self):
        days = wide.CALENDAR[:5]
        base = history("CELG", {days[1]: dict(n=11), days[2]: dict(vw=10.012),
                                days[4]: dict(n=1)})
        other = history("CELG", {days[0]: dict(c=10.001), days[1]: dict(n=12),
                                 days[2]: dict(vw=10.013), days[3]: dict(vw=None),
                                 days[4]: dict(n=True)})
        equivalent = [bar | dict(c=10.0) for bar in base]
        text, _ = self.probe(Provider({"CELG": base, ("CELG", "2016-12-30"): other,
                                      ("CELG", "2025-12-31"): equivalent}))
        self.assertIn("Dates differing from - (5) · " + wide.spans(days), text)
        self.assertNotIn("differs with asof 2025-12-31", text)
        self.assertEqual(text.count("PASS ·"), 4)

    def test_asof_reports_rejected_rows_and_missing_dates_without_echoing_text(self):
        first, second = wide.CALENDAR[:2]
        base = history("WFM", {first: dict(o="unsafe-one")})
        other = history("WFM", {first: dict(o="unsafe-two")})
        del other[1]
        text, _ = self.probe(Provider({"WFM": base, ("WFM", "2016-12-30"): other}), code=2)
        self.assertIn(f"Dates differing from - (2) · {first}, {second}", text)
        self.assertNotIn("unsafe", text)

    def test_asof_choice_can_be_the_only_working_setting(self):
        changes = {("TWTR", a): [] for a in ("-", "2025-12-31")}
        text, _ = self.probe(Provider(changes))
        self.assertIn("valid for all six with asof · 2016-12-30\n", text)
        text, _ = self.probe(Provider({"TWTR": []}), code=2)
        self.assertIn("valid for all six with asof · none", text)
        self.assertIn("STOP · Every session to the final date", text)
        self.assertIn("No bars returned", text)

    def test_every_gap_is_reported_without_tolerance(self):
        name = wide.NAMES["WFM"]
        days = [d for d in wide.CALENDAR if d <= name.final]
        def check(chosen, invalid=()):
            r = wide.examine(dict.fromkeys(chosen, "bar") | dict.fromkeys(invalid, wide.Invalid((), ())), name.final)
            return wide.status(r), [len(r[k]) for k in ("missing", "terminal", "unscheduled", "invalid", "after", "invalid_after")]
        self.assertEqual(check(days), ("complete", [0, 0, 0, 0, 0, 0]))
        self.assertEqual(check(days[:-1]), ("incomplete", [0, 1, 0, 0, 0, 0]))
        self.assertEqual(check(days[:-6]), ("incomplete", [0, 6, 0, 0, 0, 0]))
        self.assertEqual(check(days[1:]), ("incomplete", [1, 0, 0, 0, 0, 0]))
        self.assertEqual(check(days[:50]+days[51:]), ("incomplete", [1, 0, 0, 0, 0, 0]))
        self.assertEqual(check(days+[date(2016, 7, 4)]), ("incomplete", [0, 0, 1, 0, 0, 0]))
        self.assertEqual(check(days, [days[9]]), ("incomplete", [0, 0, 0, 1, 0, 0]))
        self.assertEqual(check(days+[date(2024, 5, 1)]), ("bars after", [0, 0, 0, 0, 1, 0]))
        self.assertEqual(check(days, [date(2017, 8, 28)]), ("bars after", [0, 0, 0, 0, 1, 1]))
        self.assertEqual(check([]), ("none", [0, len(days), 0, 0, 0, 0]))

    def test_invalid_atvi_bar_before_and_after_the_final_date_differ(self):
        # Thena's case. These two histories used to print the same summary.
        halted, inside = date(2023, 10, 13), date(2023, 10, 11)
        texts = {}
        for bad in (inside, halted):
            data = history("ATVI", {bad: dict(v=0, n=0)}, extra=[halted])
            texts[bad], _ = self.probe(Provider({"ATVI": data}), code=2)
            self.assertIn(f"{bad} · O 10 H 11 L 9 C 10 V 0 · trades 0 · volume is zero", texts[bad])
            self.assertEqual(texts[bad].count("volume is zero"), 1)
        self.assertNotEqual(*texts.values())
        self.assertIn("Invalid during the trading period (1)", texts[inside])
        self.assertNotIn("Invalid after trading ceased", texts[inside])
        self.assertIn("STOP · Every session to the final date", texts[inside])
        self.assertIn("Invalid after trading ceased (1)", texts[halted])
        self.assertNotIn("Invalid during the trading period", texts[halted])
        self.assertIn("PASS · Every session to the final date", texts[halted])
        for text in texts.values():
            self.assertIn("STOP · No bars after the final trading date", text)
            self.assertIn("1 before the listing was suspended on 2023-10-16", text)

    def test_late_bars_never_claim_an_identity(self):
        text, _ = self.probe(Provider({"TWTR": history("TWTR", extra=[date(2024, 5, 1), date(2024, 5, 2)])}), code=2)
        self.assertIn("2 on or after suspension on 2022-10-28", text)
        self.assertIn("Identity unresolved", text)
        self.assertEqual(text.count("no ticker reuse appears"), 5)
        self.assertIn("Ticker changed to SIVBQ (OTC)", text)

    def test_completeness_and_clean_ending_need_the_same_asof(self):
        changes = {("FRC", "-"): history("FRC", extra=[date(2023, 5, 1)]),
                   ("FRC", "2016-12-30"): history("FRC")[1:], ("FRC", "2025-12-31"): history("FRC")[1:]}
        text, _ = self.probe(Provider(changes), code=2)
        self.assertIn("PASS · Every session to the final date", text)
        self.assertIn("STOP · No bars after", text)
        self.assertIn("differs with asof 2016-12-30", text)

    def test_faults_name_each_problem_and_agree_with_the_bar_check(self):
        good = dict(o=10, h=11, l=9, c=10, v=5)
        cases = ((dict(h=9.5), "high is below open; high is below close"), (dict(l=10.5), "low is above open; low is above close"),
                 (dict(o=0), "open is zero or below one cent; low is above open"), (dict(v=0), "volume is zero"),
                 (dict(v=1.5), "volume is not a whole number"), (dict(v=10**12+1), "volume is too large"),
                 (dict(c=-1), "close is not a plain non-negative number"), (dict(c=None), "close is not a plain non-negative number"),
                 (dict(h=10**11), "high is too large"))
        for change, expected in cases:
            item = feeds.decode(json.dumps(good | change).encode())
            with self.subTest(change=change):
                self.assertEqual("; ".join(wide.faults(item)), expected)
                with self.assertRaises(feeds.FeedError):
                    feeds.make_bar(date(2020, 1, 2), [item[k] for k in wide.FIELDS])
        self.assertEqual(wide.faults({k: v for k, v in good.items() if k != "v"}), ("volume is missing",))
        # A named fault must exist exactly when the shared bar check rejects the row.
        values = [json.loads(v, parse_float=feeds.Decimal) for v in ("0", "0.004", "0.005", "1", "2.5", "10000000001")]
        for o in values:
            for h in values:
                for low in values:
                    for c in values:
                        item = dict(o=o, h=h, l=low, c=c, v=1)
                        try:
                            feeds.make_bar(date(2020, 1, 2), [item[k] for k in wide.FIELDS])
                        except feeds.FeedError:
                            self.assertNotEqual(wide.faults(item), ("fails the ordinary bar check",), item)
                        else:
                            self.assertEqual(wide.faults(item), ("fails the ordinary bar check",), item)

    def test_provider_text_in_a_bad_bar_is_never_echoed(self):
        day = date(2020, 1, 2)
        odd = dict(o="\x1b[31mhostile", h=True, l=[1], c=feeds.Decimal("1"), v=1)
        self.assertEqual([wide.shown(odd, k) for k in ("o", "h", "l", "n")], ["not a number"]*3 + ["missing"])
        self.assertEqual(wide.shown(dict(o=10**30), "o"), "too long to show")
        text, _ = self.probe(Provider({"CELG": history("CELG", {day: dict(o="\x1b[31mhostile")}, extra=[day])}), code=2)
        self.assertNotIn("hostile", text)
        self.assertIn("O not a number", text)
        many = {d: dict(v=0) for d in wide.CALENDAR[:30]}
        text, _ = self.probe(Provider({"CELG": history("CELG", many)}), code=2)
        self.assertIn("Invalid during the trading period (30)", text)
        self.assertIn("and 10 more", text)

    def test_failed_requests_leave_the_probe_unfinished(self):
        text, _ = self.probe(Provider({"FRC": feeds.FeedError("HTTP 400")}), code=1)
        self.assertIn("FRC asof - · request failed · HTTP 400", text)
        self.assertIn("UNKNOWN · Every session", text)
        self.assertIn("Exit code 1", text)
        # One failed setting is still unfinished, even when a criterion already failed or another setting works.
        for changes in ({("FRC", "-"): feeds.FeedError("HTTP 400")}, {("FRC", "-"): feeds.FeedError("HTTP 400"), "SPY": []}):
            text, _ = self.probe(Provider(changes), code=1)
            self.assertIn("asof 2016-12-30 · baseline unavailable", text)
            self.assertNotIn("differs with asof", text)
        for error in (feeds.RateLimit("rate limited; try later"), feeds.ProviderUnavailable("Alpaca denied access.")):
            out, err = self.probe(Provider({"FRC": error}), code=1)
            self.assertEqual(out, "")
            self.assertIn("Nothing was saved", err)
        out, err = self.probe(Provider({"SPY": KeyboardInterrupt()}), code=1)
        self.assertIn("Interrupted", err)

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
            self.assertEqual(wide.bars("SPY", "-", DUMMY),
                             {day: wide.Invalid(("10", "11", "9", "10", "0", "missing"), ("volume is zero",))})

    def test_inactive_list_gaps_renames_and_denial(self):
        assets = [a for a in ASSETS if a["symbol"] != "SIVB"] + [asset("SIVBQ", "SVB Financial Group", "OTC"),
                                                                 asset("WFM", None)]
        text, _ = self.probe(Provider(assets=assets), code=2)
        self.assertIn("SIVB · not found · same company name under SIVBQ", text)
        self.assertIn("listed more than once · 1", text)
        self.assertIn("No listing or delisting dates", text)
        self.assertIn("STOP · All six", text)
        text, _ = self.probe(Provider(assets=feeds.ProviderUnavailable("Alpaca denied access.")), code=1)
        self.assertIn("UNKNOWN · All six", text)
        self.assertIn("Not available · Alpaca denied access.", text)
        text, _ = self.probe(Provider(assets=[dict(ASSETS[0], status="active")]), code=1)
        self.assertIn("Not available · invalid asset list", text)

    def test_probe_flag_and_terminal_are_required(self):
        with patch("feeds.download") as get, redirect_stderr(StringIO()) as err:
            for wrong in ([], ["--probe", "--extra"]):
                with self.assertRaises(SystemExit) as stop:
                    wide.main(wrong)
                self.assertEqual(stop.exception.code, 1)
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
        for day in (wide.START, wide.END, *(d for n in wide.NAMES.values() for d in (n.final, n.suspended)), *map(date.fromisoformat, wide.ASOF[1:])):
            self.assertIn(day, sessions.DAY_SET)


if __name__ == "__main__":
    unittest.main()

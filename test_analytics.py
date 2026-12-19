"""All inputs are synthetic. No live data or user database access."""
from contextlib import redirect_stderr, redirect_stdout
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal as D
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import aegis
import feeds
import history
import indicators as ta
import market
import sessions
import snapshots
from test_market import NOW, DAY, ndjson, preview, row


def series(prices):
    return [ta.Candle(NOW + timedelta(minutes=i), D(p), D(p), D(p))
            for i, p in enumerate(prices)]


class IndicatorTests(unittest.TestCase):
    def test_decimal_minute_prices(self):
        prices = ["0.00000001", "0.00000002", "0.00000003"]
        self.assertEqual(ta.atr(series(prices), 2), D("0.0000000075"))
        self.assertEqual(ta.smooth(list(map(D, prices)), 2), [D("0.000000015"), D("0.000000025")])

    def test_invalid_input(self):
        for bad in ("NaN", "Infinity", "0", "-1"):
            with self.assertRaises(ValueError):
                series([bad])
        with self.assertRaises(ValueError):
            ta.Candle(datetime(2026, 1, 1), D(1), D(1), D(1))
        with self.assertRaises(ValueError):
            ta.Candle(NOW, D(3), D(1), D(4))
        with self.assertRaises(ValueError):
            ta.latest(series([1, 2])[::-1])
        with self.assertRaises(ValueError):
            ta.smooth([D(1)], 0)

    def test_rsi_wilder(self):
        self.assertEqual(ta.rsi([D(5), D(7), D(6), D(4)], 2), D(100) * 2 / 7)
        for seq, result in ((range(1, 16), 100), (range(15, 0, -1), 0), ([2] * 15, 50)):
            self.assertEqual(ta.latest(series(seq))["rsi14"], result)

    def test_atr_includes_prior_close_and_wilder_update(self):
        bars = [ta.Candle(NOW, D(11), D(9), D(10)),
                ta.Candle(NOW+timedelta(days=1), D(16), D(13), D(15)),
                ta.Candle(NOW+timedelta(days=2), D(14), D(12), D(13))]
        self.assertEqual(ta.atr(bars, 2), D("3.5"))

    def test_sma_ema_and_population_bands(self):
        m = ta.latest(series([1, 3] * 10))
        self.assertEqual((m["sma20"], m["band_lower"], m["band_upper"]), (2, 0, 4))
        self.assertEqual(ta.smooth(list(map(D, [2, 4, 6, 10])), 3), [4, 7])

    def test_macd_alignment(self):
        m = ta.latest(series(range(1, 35)))
        self.assertAlmostEqual(m["macd"], D(7))
        self.assertAlmostEqual(m["macd_signal"], D(7))
        self.assertAlmostEqual(m["macd_histogram"], D(0))

    def test_warmup_is_null(self):
        self.assertTrue(all(v is None for v in ta.latest([]).values()))
        for key, needed in (("rsi14", 15), ("atr14", 14), ("sma20", 20),
                            ("ema20", 20), ("macd", 26), ("macd_signal", 34)):
            with self.subTest(key=key):
                self.assertIsNone(ta.latest(series([10] * (needed-1)))[key])
                self.assertIsNotNone(ta.latest(series([10] * needed))[key])


def bars(dates):
    return tuple(aegis.Bar(d, 5000, 5200, 4900, 5000, 2_000_000) for d in dates)


class Histories(unittest.TestCase):
    def test_complete_weeks_include_short_holiday_week(self):
        data = bars(aegis.SESSIONS)
        groups = list(history.complete_weeks(data, history.US))
        self.assertEqual([len(g) for g in groups], [4, 5, 5, 5])
        self.assertEqual(history.summarize(data[:-1], "1w")["periods"], 3)
        self.assertEqual(history.summarize(data[:-1], "1w")["through"], "2026-12-11T21:00:00+00:00")

    def test_alternate_calendar_weekends(self):
        days = tuple(date(2026, 12, 7) + timedelta(days=i) for i in range(14))
        calendar = history.Calendar("synthetic", days,
            lambda d: datetime.combine(d, datetime.min.time(), timezone.utc) + timedelta(days=1))
        info = history.summarize(bars(days), "1w", calendar=calendar)
        self.assertEqual(info["periods"], 2)
        self.assertEqual(info["through"], "2026-12-21T00:00:00+00:00")

    def test_older_missing_day_resets_smoothing(self):
        data = bars((date(2026, 11, 17),) + aegis.SESSIONS)
        info = history.summarize(data)
        self.assertEqual((info["periods"], info["history_reset"]), (21, "missing_session"))

    def test_older_gap_resets_smoothing(self):
        old = aegis.Bar(date(2026, 11, 18), 2000, 2500, 1900, 2000, 50000)
        info = history.summarize((old,) + bars(aegis.SESSIONS))
        self.assertEqual((info["periods"], info["history_reset"]), (21, "opening_gap"))


class Reports(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name) / "private"
        mock = patch("feeds.download", return_value=ndjson(preview()))
        self.fetch = mock.start()
        self.addCleanup(mock.stop)
        self.args = ["--run", "1", "--as-of", str(DAY), "--symbols", "AAPL"]

    def cli(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = market.main(list(args), root=self.root, now=NOW)
        return code, out.getvalue(), err.getvalue()

    def save(self):
        code, out, err = self.cli("refresh", "--symbols", "AAPL", "--format", "json")
        self.assertEqual((code, err), (0, ""))
        self.fetch.reset_mock()
        return json.loads(out)

    def test_json_contract_replay_and_text(self):
        report = self.save()
        self.assertEqual(report["schema"], "aegis.scan.v1")
        self.assertEqual(report["counts"]["qualified"], 1)
        result = report["rows"][0]
        self.assertEqual(result["state"], "qualified")
        self.assertEqual(result["metrics"]["rvol"], 2)
        self.assertEqual(result["bars"], [])
        self.assertIsNone(result["indicators"]["values"]["macd"])
        self.assertEqual(self.cli("scan", "--format", "json")[1].count("\n"), 1)
        self.assertEqual(report, json.loads(self.cli("scan", "--format", "json")[1]))
        self.assertIn("RSI14", self.cli("scan")[1])
        _, out, _ = self.cli("scan", *self.args, "--format", "json", "--details")
        replay = json.loads(out)
        self.assertTrue(replay["replay"])
        self.assertEqual(len(replay["rows"][0]["bars"]), 21)
        self.assertEqual(replay["rows"][0]["bars"][-1]["close"], result["metrics"]["close"])
        self.fetch.assert_not_called()

    def test_history_and_interval_do_not_alter_filter(self):
        i = sessions.DAYS.index(DAY)
        self.fetch.return_value = ndjson([row(d) for d in sessions.DAYS[i-99:i+1]])
        daily = self.save()["rows"][0]
        self.assertEqual(daily["state"], "filtered")
        self.assertIsNotNone(daily["indicators"]["values"]["macd_signal"])
        for flags, n in ((["--history", "21"], 21), (["--interval", "1w", "--history", "21"], 4)):
            r = json.loads(self.cli("scan", "--format", "json", *flags)[1])["rows"][0]
            self.assertEqual(r["metrics"], daily["metrics"])
            self.assertEqual(r["indicators"]["periods"], n)
            self.assertIsNone(r["indicators"]["values"]["macd_signal"])
        self.fetch.assert_not_called()

    def test_historical_indicators_ignore_later_bars(self):
        data = [row(date(2026, 11, 18))] + preview()
        data[-1].update(open=10, low=9, close=10)
        self.fetch.return_value = ndjson(data)
        self.assertEqual(self.cli("refresh", "--symbols", "AAPL")[0], 2)
        code, out, _ = self.cli("scan", "--as-of", "2026-12-17", "--format", "json")
        self.assertEqual(code, 0)
        r = json.loads(out)["rows"][0]
        self.assertEqual(r["indicators"]["values"]["ema20"], 50.25)
        self.assertEqual(r["indicators"]["periods"], 21)

    def test_gap_is_manual_review_never_ranked(self):
        data = preview()
        data[-1].update(open=25, low=24)
        self.fetch.return_value = ndjson(data)
        code, out, _ = self.cli("refresh", "--symbols", "AAPL", "--format", "json")
        self.assertEqual(code, 2)
        report = json.loads(out)
        self.assertEqual(report["counts"]["manual_review"], 1)
        r = report["rows"][0]
        self.assertEqual((r["state"], r["metrics"], r["indicators"]), ("manual_review", None, None))
        self.assertEqual(r["gaps"][0]["session"], str(DAY))
        self.assertEqual(r["gaps"][0]["open"], 25)

    def test_failure_is_structured_and_private(self):
        self.fetch.return_value = b"private"
        code, out, _ = self.cli("refresh", "--symbols", "AAPL", "--format", "json")
        self.assertEqual(code, 2)
        self.assertNotIn("private", out)
        self.assertEqual(json.loads(out)["rows"][0]["issue"], "feed_error")

    def test_mixed_dashboard_rows_have_stable_fields_and_totals(self):
        symbols = ["SPY", "NVDA", "AAPL", "AMD"]
        def payload(host, path):
            symbol = path.split("/")[-2]
            data = preview(symbol)
            if symbol == "SPY":
                data[-1]["volume"] = 900000
            if symbol == "NVDA":
                data[-1].update(open=25, low=24)
            return b"unavailable" if symbol == "AMD" else ndjson(data)
        self.fetch.side_effect = payload
        record = market.collect(feeds.MarketHistory(), symbols, NOW, lambda _: None)
        snapshots.save(record, self.root)
        self.fetch.reset_mock()
        code, out, err = self.cli("scan", "--format", "json", "--details")
        self.assertEqual((code, err), (2, ""))
        doc = json.loads(out)
        self.assertEqual(doc["status"], "PARTIAL")
        self.assertEqual(doc["counts"], dict(requested=4, valid=2, qualified=1,
                                             filtered=1, manual_review=1, excluded=1))
        self.assertEqual({r["symbol"]: r["state"] for r in doc["rows"]},
                         {"AAPL": "qualified", "SPY": "filtered",
                          "NVDA": "manual_review", "AMD": "excluded"})
        for r in doc["rows"]:
            self.assertEqual(set(r), {"symbol", "kind", "state", "metrics", "indicators",
                                      "issue", "gaps", "reasons", "bars"})
            self.assertEqual(len(r["bars"]), 21 if r["metrics"] else 0)
        self.fetch.assert_not_called()

    def test_verify_and_compare_never_write(self):
        self.save()
        with patch("snapshots.save", side_effect=AssertionError):
            self.assertEqual(self.cli("verify", *self.args)[0], 0)
            self.fetch.assert_called_once()
            self.fetch.reset_mock()
            self.assertEqual(self.cli("compare", *self.args, "--close", "55.5", "--volume", "2000000")[0], 0)
            code, out, _ = self.cli("compare", *self.args, "--close", "55", "--volume", "2500000")
            self.assertEqual(code, 2)
            self.assertIn("-20.00%", out)
            self.fetch.assert_not_called()

    def test_unavailable_or_revised_feed(self):
        self.save()
        self.fetch.return_value = ndjson(preview()[:-1])
        self.assertIn("absent", self.cli("verify", *self.args)[2])
        self.fetch.return_value = ndjson([row(DAY)])
        code, out, _ = self.cli("verify", *self.args)
        self.assertEqual(code, 2)
        self.assertIn("DIFFERENCE", out)
        self.fetch.side_effect = feeds.FeedError("DNS lookup failed")
        self.assertIn("DNS", self.cli("verify", *self.args)[2])
        self.assertEqual(snapshots.load("market-history", root=self.root)[0], 1)

    def test_invalid_arguments_fail_before_io(self):
        for args in (["refresh", "--history", "101"], ["refresh", "--history", "20"],
                     ["refresh", "--interval", "5m"], ["doctor", "--format", "json"],
                     ["verify"], ["verify", *self.args, "--symbols", "AAPL,SPY"],
                     ["compare", *self.args], ["verify", *self.args, "--volume", "50"]):
            with self.subTest(args=args), self.assertRaises(SystemExit):
                self.cli(*args)
        self.assertFalse(self.root.exists())
        self.fetch.assert_not_called()

    def test_missing_saved_data_prevents_request(self):
        self.save()
        self.assertEqual(self.cli("verify", *self.args, "--symbols", "SPY")[0], 1)
        self.assertEqual(self.cli("verify", *self.args, "--as-of", "2026-12-21")[0], 1)
        self.fetch.assert_not_called()


if __name__ == "__main__":
    unittest.main()

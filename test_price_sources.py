"""Prices from saved answers. Invented data, and no connection to anyone."""
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timedelta
from fractions import Fraction
import io
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from aegis import NY
import price_sources as ps

NOW = datetime(2025, 3, 10, 14, 30, tzinfo=NY)


def ms(minutes, now=NOW):
    return int((now-timedelta(minutes=minutes)).timestamp()*1000)


def alpaca(value, minutes=16, share="AAA", now=NOW, **more):
    return ps.read("Alpaca", {share: dict(latestTrade=dict(dict(t=(now-timedelta(minutes=minutes)).isoformat(), p=value), **more))}, now, feed="delayed_sip")


def tiger(value, minutes=17, share="AAA", halted=0, now=NOW):
    return ps.read("Tiger", [dict(symbol=share, close=value, time=ms(minutes, now), halted=halted)], now)


def ibkr(value, kind="DPB", minutes=1, share="AAA", now=NOW):
    return ps.read("IBKR", [{"55": share, "31": value, "6509": kind, "_updated": ms(minutes, now)}], now)


class Prices(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch("socket.socket", side_effect=AssertionError("offline only")))

    def one(self, *quotes, now=NOW):
        return ps.compare([q for group in quotes for q in group], now)["AAA"]

    def test_each_form_is_read_exactly(self):
        a, = ps.read("Alpaca", {"BRK.B": dict(latestTrade=dict(t="2025-03-10T18:14:00.123456789Z", p=101.25))}, NOW, feed="delayed_sip")
        self.assertEqual((a["share"], a["price"], a["at"].isoformat()), ("BRK.B", Fraction(405, 4), "2025-03-10T18:14:00.123456+00:00"))
        self.assertEqual(ibkr("1,234.50")[0]["price"], Fraction(2469, 2))
        self.assertEqual((ibkr("C99.10"), ibkr("H99.10")[0]["halted"], tiger("5.10", halted=3)[0]["halted"], tiger("5.10")[0]["halted"]), ([], True, True, False))

    def test_two_that_agree_and_two_that_do_not(self):
        r = self.one(alpaca(100), tiger(100.5))                             # Exactly 0.5% apart.
        self.assertEqual((r["state"], r["price"], r["source"], r["says"]), ("agreed", 100, "Alpaca", "Alpaca and Tiger"))
        r = self.one(tiger(100.51), alpaca(100))
        self.assertEqual((r["state"], r["price"]), ("disagree", None))
        self.assertIn("differ by 0.5%", r["says"])
        self.assertEqual(self.one(alpaca(100), tiger(100), ibkr("104"))["state"], "disagree")
        self.assertEqual(self.one(alpaca(100, 10), tiger(103, 16))["state"], "one source")          # Six minutes apart cannot be compared.
        self.assertEqual(self.one(alpaca(100, 10), tiger(103, 15))["state"], "disagree")
        self.assertEqual(self.one(tiger(100))["says"], "Tiger only")

    def test_old_and_halted_give_no_price(self):
        self.assertEqual((self.one(alpaca(100, 30))["price"], self.one(alpaca(100, 31))["state"]), (100, "old"))
        r = self.one(alpaca(100), tiger(100, halted=3))
        self.assertEqual((r["state"], r["price"], r["says"]), ("halted", None, "Halted, says Tiger"))
        early = datetime(2025, 3, 10, 9, 40, tzinfo=NY)
        self.assertEqual(self.one(alpaca(100, 11, now=early), now=early)["state"], "old")           # Before the opening is not today's price.

    def test_after_the_close_the_last_price_stays_good(self):
        night = datetime(2025, 3, 10, 22, tzinfo=NY)
        r = self.one(alpaca(100, 6*60+2, now=night), now=night)
        self.assertEqual((r["state"], r["after_hours"], ps.age(r, night)), ("one source", False, "from 10 Mar 15:58 New York"))
        self.assertEqual(self.one(alpaca(100, 6*60+31, now=night), now=night)["state"], "old")
        self.assertTrue(self.one(alpaca(100, 5*60, now=night), now=night)["after_hours"])
        sunday = datetime(2025, 3, 9, 12, tzinfo=NY)
        self.assertEqual([x.astimezone(NY).day for x in ps.session(sunday)], [7, 7])
        self.assertEqual([x.astimezone(NY).day for x in ps.session(datetime(2025, 3, 10, 9, 29, tzinfo=NY))], [7, 7])

    def test_ages_in_words(self):
        r = dict(at=NOW)
        self.assertEqual([ps.age(r, NOW+timedelta(minutes=m)) for m in (0, 1, 89, 90)], ["just now", "1 min old", "89 min old", "from 10 Mar 14:30 New York"])

    def test_what_may_not_be_used_says_why(self):
        for source, word in (("TradingView", "person to look at"), ("CMC", "contracts for difference"), ("Yahoo", "Unknown source")):
            with self.subTest(source), self.assertRaisesRegex(ValueError, word):
                ps.read(source, {}, NOW)
        with self.assertRaisesRegex(ValueError, "one small exchange"):
            ps.read("Alpaca", {}, NOW, feed="iex")

    def test_a_strange_answer_stops_everything(self):
        cases = [lambda: ps.read("Alpaca", {"AAA": {}}, NOW, feed="sip"), lambda: ps.read("Alpaca", [1], NOW, feed="sip"), lambda: alpaca(0), lambda: alpaca("nan"), lambda: alpaca(-1), lambda: alpaca(1, share="aaa"), lambda: alpaca(1, t="2025-03-10T14:00:00"), lambda: alpaca(1, -1),
                 lambda: ps.read("Tiger", [dict(symbol="AAA", close=1, time=1741629600, halted=0)], NOW), lambda: tiger(1, halted="x"), lambda: ps.read("Tiger", [dict(symbol="AAA", close=1, time=ms(1))], NOW),
                 lambda: ibkr("5", "NPB"), lambda: ibkr("5", "ZPB"), lambda: ibkr("5", "YPB"), lambda: ibkr("5", ""), lambda: ibkr(""), lambda: tiger(1, now=NOW.replace(tzinfo=None))]
        for n, case in enumerate(cases):
            with self.subTest(n), self.assertRaises(ValueError):
                case()
        with self.assertRaisesRegex(ValueError, "twice"):
            self.one(alpaca(1), alpaca(1))

    def test_a_typed_price_comes_first_and_is_named(self):
        r = self.one([ps.typed("aaa", "100", NOW)], alpaca(100.2, 3))
        self.assertEqual((r["source"], r["price"], r["says"]), ("Typed by you", 100, "Typed by you and Alpaca"))

    def test_what_tiger_says_about_a_share(self):
        for code, says in ((3, "Halted, says Tiger"), (4, "Delisted, says Tiger"), (7, "New share, says Tiger"), (8.0, "Changed share, says Tiger")):
            with self.subTest(code):
                r = self.one(alpaca(100), tiger(100, halted=code))
                self.assertEqual((r["state"], r["price"], r["says"]), ("halted", None, says))
        self.assertEqual(self.one(tiger(100, halted=0.0))["price"], 100)
        for code in (1, 2, 5, 9, -1, 0.5, "0", "NORMAL", None, True, False, float("nan")):
            with self.subTest(code), self.assertRaisesRegex(ValueError, "unknown state"):
                tiger(100, halted=code)

    def saved(self, **change):
        row = dict(symbol="AAA", pre_close=98.76, time=ms(17), volume=1, open=98.76, high=98.76, low=98.76, close=98.76, halted=0.0)
        return dict(source="Tiger", got=NOW.isoformat(), answer=[{k: v for k, v in dict(row, **change).items() if v != "gone"}])

    def test_the_form_of_one_real_answer_can_be_checked_without_showing_a_price(self):
        self.assertEqual(ps.form(self.saved()), dict(source="Tiger", shares=1, missing=[], extra=[], not_normal=[], behind=[17, 17], after_hours=0, before_opening=0))
        d = ps.form(self.saved(volume="gone", lot=1, halted=3))
        self.assertEqual((d["missing"], d["extra"], d["not_normal"]), (["volume"], ["lot"], ["AAA"]))
        self.assertEqual(ps.form(self.saved(time=ms(8*60)))["before_opening"], 1)
        with TemporaryDirectory() as folder:
            path = Path(folder)/"answer.json"
            for saved, code, words in ((self.saved(), 0, "17 to 17 minutes"), (self.saved(volume="gone"), 1, "missing   volume"), (self.saved(close="gone"), 1, "another form"), (dict(self.saved(), source="CMC"), 1, "Expected source"),
                                       (dict(self.saved(), answer=[]), 1, "one row"), (dict(self.saved(), got="2025-03-10T12:00:00"), 1, "zone")):
                path.write_text(json.dumps(saved))
                out = io.StringIO()
                with self.subTest(words), redirect_stdout(out), redirect_stderr(out):
                    self.assertEqual(ps.main(["--check", str(path)]), code)
                self.assertIn(words, out.getvalue())
                self.assertNotIn("98.7", out.getvalue())

    def test_there_is_no_way_out(self):
        text = Path(ps.__file__).read_text()
        self.assertFalse(re.search(r"urllib|http\.client|requests|socket|subprocess|getpass|environ|https?://", text))


if __name__ == "__main__":
    unittest.main()

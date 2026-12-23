"""R1 diagnostics, checked by hand. Invented holdings only."""
from contextlib import redirect_stdout
from dataclasses import replace
from fractions import Fraction as F
from io import StringIO
import random
import unittest
from unittest.mock import patch

import book_ledger as bl
import book_risk as r
from test_book_ledger import Case, DAYS

LIMITS = r.Limits(loss=F(1, 200), position=F(1), gross=F(2), volume=F(1), distance=F(1, 100))


def held(*rows):
    return [r.Position(s, F(v), *more) for s, v, *more in rows]


class Exposure(unittest.TestCase):
    def test_gross_net_and_groups(self):
        doc = r.exposure(held(("A", 3000, "One", "Tech", "x"), ("B", -1000, "One", "Tech", "y"), ("C", 1000, None, None, "y")), F(10_000))
        self.assertEqual((doc["gross"], doc["net"]), (F(1, 2), F(3, 10)))
        self.assertEqual(doc["issuer"], {"One": F(4, 10), "Unknown": F(1, 10)})           # The short does not hide the long.
        self.assertEqual((doc["sector"], doc["strategy"]), ({"Tech": F(4, 10), "Unknown": F(1, 10)}, {"x": F(3, 10), "y": F(2, 10)}))
        for field in ("issuer", "sector", "strategy"):
            self.assertEqual(sum(doc[field].values()), doc["gross"])
        self.assertEqual(r.exposure([], F(1))["gross"], 0)

    def test_bad_books_are_refused(self):
        for rows, equity in ((held(("A", 1)), 0), (held(("A", 1)), -1), (held(("A", 1), ("A", 2)), 10), (held(("A", 0)), 10)):
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                r.exposure(rows, equity)

    def test_effective_holdings(self):
        four = held(*((s, 1000, s) for s in "ABCD"))
        self.assertEqual(r.effective(four), (4, False))
        self.assertEqual(r.effective(held(("A", 5, "One"), ("B", 5, "One"), ("C", 10, "Two"))), (2, False))    # Two classes are one company.
        self.assertEqual(r.effective(held(("A", 3, "One"), ("B", 1, "Two"))), (F(8, 5), False))                 # 1/(9/16 + 1/16).
        self.assertEqual(r.effective(held(("A", 5, "One"), ("B", -5, "One"), ("C", 10, "Two")))[0], 2)          # Hedging is not spreading.
        self.assertEqual(r.effective([]), (None, False))
        count, most = r.effective(held(("A", 5), ("B", 5)))
        self.assertEqual((count, most), (2, True))
        self.assertEqual(r.effective(held(("One", 5), ("B", 5, "One")))[0], 2)                                  # A ticker is never a company name.


class Stress(unittest.TestCase):
    BOOK = held(*((s, 1000, s) for s in "ABCD"))

    def test_the_loss_is_not_capped_at_the_stop(self):
        got = r.gap(self.BOOK, F(10_000), dict.fromkeys("ABCD", F(-1, 5)), dict.fromkeys("ABCD", F(1, 200)))
        self.assertEqual((got["loss"], got["planned"]), (F(8, 100), F(2, 100)))
        self.assertIsNone(r.gap(self.BOOK, F(10_000), dict.fromkeys("ABCD", F(0)))["planned"])
        self.assertEqual(r.gap(held(("A", -1000)), F(10_000), {"A": F(1, 2)})["loss"], F(5, 100))               # A short loses when it rises.
        self.assertEqual(r.gap(held(("A", -1000)), F(10_000), {"A": F(3)})["loss"], F(3, 10))                   # By more than its value.

    def test_a_forgotten_holding_stops_it(self):
        for moves, planned in ((dict.fromkeys("ABC", F(0)), None), (dict.fromkeys("ABCDE", F(0)), None), (dict.fromkeys("ABCD", F(-11, 10)), None),
                               (dict.fromkeys("ABCD", F(0)), {"A": F(0)}), (dict.fromkeys("ABCD", F(0)), dict.fromkeys("ABCD", F(-1)))):
            with self.subTest(moves=moves, planned=planned), self.assertRaises(ValueError):
                r.gap(self.BOOK, F(10_000), moves, planned)

    def test_liquidity(self):
        book = held(("A", 1000, "A", None, "x"), ("A", 1000, "A", None, "y"), ("B", 500), ("C", -1000))
        got = r.liquidity(book, dict(A=F(5000), B=F(0), C=F(100_000)), F(1, 10), 3, F(1, 5))
        self.assertEqual(got["rows"]["A"], dict(days=4, left=F(1, 4), loss=100))                                # Both strategies sell the same stock.
        self.assertEqual(got["rows"]["B"], dict(days=None, left=1, loss=100))
        self.assertEqual((got["rows"]["C"]["left"], got["loss"], got["unknown"]), (0, 200, []))
        got = r.liquidity(book, dict(A=F(5000), C=F(1)), F(1, 10), 3, F(1, 5))
        self.assertEqual((got["unknown"], got["loss"], "B" in got["rows"]), (["B"], None, False))               # Unknown is not zero.
        self.assertLess(got["rows"]["C"]["loss"], 0)
        self.assertIsNone(r.liquidity(book, dict(A=F(1), B=F(1), C=F(1)), F(1), 1)["loss"])
        for share, days in ((0, 1), (F(3, 2), 1), (F(1, 10), 0), (F(1, 10), 1.5)):
            with self.subTest(share=share, days=days), self.assertRaises(ValueError):
                r.liquidity(book, {}, share, days)


class Sizing(unittest.TestCase):
    BASE = dict(equity=F(10_000), cash=F(10_000), exposed=F(0), entry=F(50), exit=F(48), costs=F(1, 2), volume=F(10**9))

    def size(self, limits=LIMITS, **change):
        return r.size(limits, **dict(self.BASE, **change))

    def test_costs_are_inside_the_brackets(self):
        got = self.size()                                                                  # 50 / (2 + 0.5) = 20, not 50/2 + 0.5.
        self.assertEqual((got["shares"], got["by"], got["planned"], got["approved"]), (20, "loss", 50, False))
        self.assertEqual(self.size(exit=F(52), side="short")["shares"], 20)

    def test_each_limit_alone(self):
        for by, limits, change, shares in (("cash", LIMITS, dict(cash=F(505)), 10), ("cash", LIMITS, dict(cash=F(504)), 9),
                                           ("position", replace(LIMITS, position=F(1, 20)), {}, 10), ("gross", LIMITS, dict(exposed=F(19_750)), 5),
                                           ("volume", replace(LIMITS, volume=F(1, 100)), dict(volume=F(15_000)), 3)):
            with self.subTest(by=by, change=change):
                got = self.size(limits, **change)
                self.assertEqual((got["by"], got["shares"]), (by, shares))
        got = self.size(exposed=F(30_000))
        self.assertEqual((got["shares"], got["by"]), (0, "gross"))
        self.assertIn("no room", got["reason"])

    def test_a_zero_wrong_or_tiny_distance_has_no_size(self):
        for change, text in ((dict(exit=F(50)), "losing side"), (dict(exit=F(51)), "losing side"), (dict(exit=F(49), side="short"), "losing side"),
                             (dict(exit=F("49.51")), "too close"), (dict(volume=None), "volume is unknown")):
            with self.subTest(change=change):
                got = self.size(**change)
                self.assertIsNone(got["shares"])
                self.assertIn(text, got["reason"])
        self.assertIsNotNone(self.size(exit=F("49.50"))["shares"])                         # Exactly at the smallest distance.

    def test_limits_have_no_defaults_and_bad_numbers_stop(self):
        with self.assertRaises(TypeError):
            r.Limits()
        self.assertFalse(LIMITS.approved)
        for change in (dict(side="flat"), dict(equity=F(0)), dict(entry=F(0)), dict(exit=F(0)), dict(costs=F(-1)), dict(cash=F(-1)), dict(exposed=F(-1))):
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.size(**change)
        for name in ("loss", "position", "gross", "volume", "distance"):
            for bad in (F(0), F(-1), float("nan"), .1, None, True):
                with self.subTest(name=name, bad=bad), self.assertRaises(ValueError):
                    self.size(replace(LIMITS, **{name: bad}))
        for name, bad in (("loss", F(101, 100)), ("volume", F(101, 100)), ("distance", F(1)), ("approved", "yes")):
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, "parts of a whole"):
                self.size(replace(LIMITS, **{name: bad}))

    def test_a_negative_volume_or_an_inexact_amount_stops(self):
        """Thena's check of 23 December. A volume below zero gave a size of -20 shares."""
        for bad in (F(-1000), F(-1, 10**9), -1):
            with self.subTest(bad=bad), self.assertRaisesRegex(ValueError, "Volume cannot be negative"):
                self.size(volume=bad)
            with self.subTest(bad=bad), self.assertRaisesRegex(ValueError, "Volume cannot be negative"):
                r.liquidity(held(("A", 10)), {"A": bad}, F(1, 10), 5)
        self.assertEqual((self.size(volume=F(0))["shares"], self.size(volume=F(0))["by"]), (0, "volume"))      # A stock that did not trade.
        for name in ("equity", "cash", "exposed", "entry", "exit", "costs", "volume"):
            for bad in (float("nan"), float("inf"), 1.5, True, "5"):
                with self.subTest(name=name, bad=bad), self.assertRaisesRegex(ValueError, "exact number"):
                    self.size(**{name: bad})
        nan = float("nan")
        for call in (lambda: r.exposure(held(("A", 1)), nan), lambda: r.exposure([r.Position("A", nan)], F(1)), lambda: r.gap(held(("A", 1)), F(1), {"A": nan}),
                     lambda: r.gap(held(("A", 1)), F(1), {"A": F(0)}, {"A": nan}), lambda: r.liquidity(held(("A", 1)), {"A": nan}, F(1, 10), 5),
                     lambda: r.allocate([("A", nan)], F(5)), lambda: r.allocate([("A", F(1))], nan)):
            with self.assertRaisesRegex(ValueError, "exact number"):
                call()

    def test_no_random_size_breaks_a_limit_and_one_more_share_always_would(self):
        rng = random.Random(6)
        for _ in range(500):
            limits = r.Limits(*(F(rng.randint(1, 100), 100) for _ in range(4)), F(1, 1000))
            n = dict(equity=F(rng.randint(1000, 10**6)), cash=F(rng.randint(0, 10**6)), exposed=F(rng.randint(0, 10**5)), entry=F(rng.randint(500, 50_000), 100),
                     costs=F(rng.randint(0, 200), 100), volume=F(rng.randint(1000, 10**7)))
            n["exit"] = n["entry"]*F(rng.randint(50, 99), 100)
            got = r.size(limits, **n)
            def fits(k):
                return (k*(n["entry"]-n["exit"]+n["costs"]) <= limits.loss*n["equity"] and k*(n["entry"]+n["costs"]) <= n["cash"] and k*n["entry"] <= limits.position*n["equity"]
                        and n["exposed"]+k*n["entry"] <= limits.gross*n["equity"] and k*n["entry"] <= limits.volume*n["volume"])
            self.assertTrue(got["shares"] == 0 or fits(got["shares"]))
            self.assertFalse(fits(got["shares"]+1))


class Signals(unittest.TestCase):
    def test_no_room_is_its_own_outcome(self):
        self.assertEqual(r.allocate([("A", F(800)), ("B", F(800)), ("C", F(200))], F(1000)), [("A", "filled"), ("B", "CAPACITY"), ("C", "filled")])
        for signals, cash in (([("A", F(1)), ("A", F(1))], 5), ([("A", F(0))], 5), ([], -1)):
            with self.subTest(signals=signals), self.assertRaises(ValueError):
                r.allocate(signals, cash)


class FromTheLedger(Case):
    def test_two_books_one_company(self):
        for name in "ab":
            self.start(name, 500_000)
            self.order(0, "buy", "FIRM."+name.upper(), 50, 10, strategy=name)
        self.close(0, **{"FIRM.A": 10, "FIRM.B": 10})
        books = bl.Calculation(self.log).days[DAYS[0]]
        found, equity = r.positions(books, {"FIRM.A": "Firm", "FIRM.B": "Firm"}, {}), bl.account(books)["equity"]
        doc = r.exposure(found, equity)
        self.assertEqual((doc["issuer"], doc["sector"], doc["strategy"]), ({"Firm": F(1, 10)}, {"Unknown": F(1, 10)}, {"a": F(1, 20), "b": F(1, 20)}))
        self.assertEqual(doc["issuer"], bl.exposure(books, {"FIRM.A": "Firm", "FIRM.B": "Firm"})["of_account"])
        self.assertEqual(r.effective(found), (1, False))

    def test_demo(self):
        out = StringIO()
        with redirect_stdout(out), patch("socket.socket", side_effect=AssertionError("offline only")):
            self.assertEqual(r.main(["--demo"]), 0)
        for part in ("INVENTED", "loses 8.0%", "allow 2.0%", "at most 2.7", "not approved", "total loss is withheld"):
            self.assertIn(part, out.getvalue())


if __name__ == "__main__":
    unittest.main()

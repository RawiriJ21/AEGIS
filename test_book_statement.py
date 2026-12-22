"""Statements in whole cents and the check against outside figures. Invented data only."""
from contextlib import redirect_stdout
from fractions import Fraction as F
from io import StringIO
import unittest
from unittest import mock

import book_ledger as bl
import book_statement as bs
from test_book_ledger import Case, invented, DAYS, M


class Lines(Case):
    def test_rounding_has_its_own_line(self):
        self.start(cents=100_000)
        self.put("order", 0, strategy="s", security="AAA", side="buy", shares=[1, 3], price=100*M, fee=0, decided=f"{DAYS[0]}T09:00-05:00", settles=DAYS[0])
        self.close(0, AAA=101)
        doc = bs.lines(self.book(0))                                          # 966.666… cash and 33.666… shares.
        owned = dict(doc["owned"])
        self.assertEqual((owned["cash"], owned["market"], owned["rounding"], doc["equity"]), (96667, 3367, -1, 100033))
        self.assertEqual(dict(doc["earned"])["rounding"], 0)

    def test_every_statement_adds_up_and_rounding_stays_small(self):
        for seed in range(25):
            for books in bl.Calculation(invented(seed)).days.values():
                for b in books.values():
                    doc = bs.lines(b)
                    for side in ("owned", "earned"):
                        self.assertEqual(sum(v for _, v in doc[side]), doc["equity"])
                        self.assertLessEqual(abs(dict(doc[side])["rounding"]), 3)

    def test_a_statement_that_does_not_add_up_is_not_hidden_in_rounding(self):
        self.start()
        with self.assertRaisesRegex(ArithmeticError, "does not add up"):
            bs.lines(dict(self.book(0), cash=F(1)))


class Reconcile(Case):
    def setUp(self):
        super().setUp()
        self.start()
        self.order(0, "buy", "AAA", 10, 100, fee=100)
        self.close(0, AAA=100)
        self.close(1, AAA=100)
        self.paid = self.put("dividend", 2, security="AAA", each=M)
        self.close(2, AAA=99)

    def check(self, day, **change):
        good = dict(cash=899_900, owed=1000, shares={"AAA": [10, 1]})
        return bs.reconcile(bl.Calculation(self.log).days[DAYS[day]], dict(s=dict(good, **change)))

    def test_each_difference_is_shown_and_blocks(self):
        self.assertEqual(self.check(2), ("reconciled", []))
        for text, change in (("cash · ledger 8,999.00, statement 8,999.01, difference -0.01", dict(cash=899_901)),
                             ("cash · ledger 8,999.00, statement 9,019.00, difference -20.00", dict(cash=901_900)),       # Paid twice.
                             ("owed · ledger 10.00, statement 0.00", dict(owed=0)),                                       # Entitlement missing.
                             ("AAA · ledger 10 shares, statement 20", dict(shares={"AAA": [20, 1]})),                     # A split nobody recorded.
                             ("AAA · ledger 10 shares, statement 0", dict(shares={})),
                             ("NEW · ledger 0 shares, statement 1", dict(shares={"AAA": [10, 1], "NEW": [1, 1]}))):
            with self.subTest(text=text):
                state, found = self.check(2, **change)
                self.assertEqual((state, len(found)), ("blocked", 1))
                self.assertIn(text, found[0])

    def test_an_old_price_is_never_a_clean_result(self):
        self.put("payment", 3, of=self.paid, each=M)
        state, found = self.check(3, cash=900_900, owed=0)
        self.assertEqual((state, found), ("provisional", [f"s · AAA · last real price {DAYS[2]}"]))
        self.assertEqual(self.check(3, cash=900_901, owed=0)[0], "blocked")

    def test_an_unexplained_move_is_never_a_clean_result(self):
        self.close(3, AAA=9)
        state, found = self.check(3)
        self.assertEqual((state, found[-1]), ("provisional", f"s · AAA · unexplained price move on {DAYS[3]}"))

    def test_books_must_be_on_both_sides(self):
        books = bl.Calculation(self.log).days[DAYS[2]]
        self.assertEqual(bs.reconcile(books, {}), ("blocked", ["s · no outside statement"]))
        self.assertIn("t · not in the ledger", bs.reconcile(books, dict(t={}))[1])
        for bad in (dict(cash=1.0, owed=0, shares={}), dict(cash=1, owed=None, shares={}), dict(cash=1, shares={}), dict(cash=1, owed=0, shares={}, more=1)):
            with self.subTest(bad=bad), self.assertRaisesRegex(ValueError, "whole cents"):
                bs.reconcile(books, dict(s=bad))

    def test_demo(self):
        out = StringIO()
        with redirect_stdout(out), mock.patch("socket.socket", side_effect=AssertionError("offline only")):
            self.assertEqual(bs.main(["--demo"]), 0)
        for part in ("INVENTED", "Rounding", "RECONCILED", "BLOCKED", "difference +0.01"):
            self.assertIn(part, out.getvalue())


if __name__ == "__main__":
    unittest.main()

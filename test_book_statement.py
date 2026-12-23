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
        for key, side in ((k, side) for side in (bs.OWNED, bs.EARNED) for k, _ in side):
            title = "What it holds" if side is bs.OWNED else "Where it came from"
            for off in (F(1), F(1, 10**9)):                                    # Far below a cent is still a real gap.
                with self.subTest(key=key, off=off), self.assertRaisesRegex(ArithmeticError, title+" does not add up"):
                    bs.lines(dict(self.book(0), **{key: self.book(0)[key]+off}))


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
        good = dict(cash=899_900, incoming=0, owed=1000, liabilities=0, equity=999_900, shares={"AAA": [10, 1]})   # 8,999 + 10 + 990.
        return bs.reconcile(bl.Calculation(self.log).days[DAYS[day]], dict(s=dict(good, **change)))

    def test_each_difference_is_shown_and_blocks(self):
        self.assertEqual(self.check(2), ("reconciled", []))
        for text, change in (("cash · ledger 8,999.00, statement 8,999.01, difference -0.01", dict(cash=899_901)),
                             ("cash · ledger 8,999.00, statement 9,019.00, difference -20.00", dict(cash=901_900)),       # Paid twice.
                             ("incoming · ledger 0.00, statement 5.00", dict(incoming=500)),
                             ("liabilities · ledger 0.00, statement 0.01", dict(liabilities=1)),
                             ("equity · ledger 9,999.00, statement 9,998.99, difference +0.01", dict(equity=999_899)),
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
        self.assertEqual((state, found), ("provisional", [f"s · AAA · last real price {DAYS[2]}",
                                                          "s · equity not compared, because a price is old · ledger 9,999.00, statement 9,999.00"]))
        self.assertEqual(self.check(3, cash=900_901, owed=0)[0], "blocked")

    def test_an_unexplained_move_is_never_a_clean_result(self):
        self.close(3, AAA=9.9)
        state, found = self.check(3, equity=910_800)                          # 8,999 + 10 + 99.
        self.assertEqual((state, found[-1]), ("provisional", f"s · unexplained · AAA went from 99.00 to 9.90 on {DAYS[3]} (-90.0%). That is close to a 10-for-1 split"))
        self.assertEqual(self.check(3)[0], "blocked")                         # This price is new, so equity is still compared.
        with redirect_stdout(StringIO()) as out:
            bs.terminal(self.book(3))
        self.assertIn("UNEXPLAINED · AAA went from 99.00", out.getvalue())

    def test_a_purchase_and_a_sale_that_have_not_settled(self):
        self.order(3, "buy", "BBB", 5, 40)                                    # 200 to pay tomorrow.
        self.order(3, "sell", "AAA", 4, 99, at="09:30")                       # 396 to come tomorrow.
        self.close(3, AAA=99, BBB=40)
        good = dict(cash=899_900, incoming=39_600, owed=1000, liabilities=20_000, equity=999_900, shares={"AAA": [6, 1], "BBB": [5, 1]})
        self.assertEqual(self.check(3, **good), ("reconciled", []))
        for key in ("incoming", "liabilities"):                               # Leaving either one out is caught twice over.
            state, found = self.check(3, **dict(good, **{key: 0, "equity": good["equity"]+(good[key] if key == "liabilities" else -good[key])}))
            self.assertEqual((state, len(found)), ("blocked", 2))

    def test_an_overdraft_is_a_liability_and_not_negative_cash(self):
        self.put("fee", 3, strategy="s", amount=900_000)
        self.close(3, AAA=99)
        self.assertEqual(self.check(3, cash=0, liabilities=100, equity=99_900), ("reconciled", []))

    def test_books_must_be_on_both_sides(self):
        books = bl.Calculation(self.log).days[DAYS[2]]
        self.assertEqual(bs.reconcile(books, {}), ("blocked", ["s · no outside statement"]))
        self.assertIn("t · not in the ledger", bs.reconcile(books, dict(t={}))[1])
        with self.assertRaisesRegex(ValueError, "Nothing was compared"):
            bs.reconcile({}, {})
        for shares in (None, [], {"AAA": [float("nan"), 1]}, {"AAA": [10.0, 1]}, {"AAA": [10, 0]}, {"AAA": [10]}, {"AAA": 10}, {"AAA": [-1, 1]}, {"AAA": [True, 1]}):
            with self.subTest(shares=shares), self.assertRaisesRegex(ValueError, "two whole numbers"):
                self.check(2, shares=shares)
        with self.assertRaisesRegex(ValueError, "whole cents"):
            self.check(2, equity=float("nan"))
        full = dict(cash=1, incoming=0, owed=0, liabilities=0, equity=1, shares={})
        for bad in (dict(full, cash=1.0), dict(full, owed=None), dict(full, equity=True), dict(cash=1, owed=0, shares={}), dict(full, more=1)):
            with self.subTest(bad=bad), self.assertRaisesRegex(ValueError, "whole cents"):
                bs.reconcile(books, dict(s=bad))
        with self.assertRaisesRegex(ValueError, "overdraft as a liability"):
            bs.reconcile(books, dict(s=dict(full, cash=-5)))

    def test_demo(self):
        out = StringIO()
        with redirect_stdout(out), mock.patch("socket.socket", side_effect=AssertionError("offline only")):
            self.assertEqual(bs.main(["--demo"]), 0)
        for part in ("INVENTED", "Rounding", "RECONCILED", "BLOCKED", "difference +0.01"):
            self.assertIn(part, out.getvalue())


if __name__ == "__main__":
    unittest.main()

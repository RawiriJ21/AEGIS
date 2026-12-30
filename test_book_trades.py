"""Own trades joined to the ledger. Invented trades only."""
from datetime import timedelta
from fractions import Fraction as F
import unittest

import book_ledger as bl
import book_trades as bt
import trade_journal as j
from test_trade_journal import Case as JournalCase

MONEY = {True: [("2025-03-03", 1_000_000)], False: [("2025-03-03", 1_000_000)]}


class Own(JournalCase):
    def book(self, money=MONEY):
        log, left = bt.events(self.journal.records(), money)
        return bt.check(log), left

    def test_a_closed_trade_gives_the_same_result_as_the_journal(self):
        self.begin()
        self.finish(self.add(), "100", "104", days=1, shares="50", fees_usd="2.01")
        calc, left = self.book()
        self.assertEqual(bt.result(calc), {"own": 200-F("2.01"), "own · logged late": 0})
        self.assertEqual(sum(left.values()), 0)
        row = self.journal.ledger(self.journal.records()).rows()[0]
        (_, net), = j._nets([(row["decision"], row["outcome"])], j.FILLED)
        self.assertAlmostEqual(float(net/10_000*5000), 197.99, 3)            # The journal rounds its fee per share up.
        books = calc.days["2025-03-04"]["own"]
        self.assertEqual((books["equity"], books["settled"], books["holdings"]), (10_000+F("197.99"), 10_000-5000-1, {}))
        self.assertEqual(calc.days["2025-03-03"]["own"]["complete"], False)  # No closing price for the night it was held.

    def test_late_entries_have_their_own_book(self):
        self.begin()
        late = self.add(decided=self.now-timedelta(minutes=5))
        self.finish(late, "10", "11", shares="100")
        calc, _ = self.book()
        self.assertEqual(bt.result(calc), {"own": 0, "own · logged late": 100})

    def test_everything_else_is_counted_and_never_booked(self):
        self.begin()
        self.finish(self.add(symbol="AAA"), "10", "11")                      # No shares.
        self.finish(self.add(symbol="BBB", side="short"), "10", "9", shares="5")
        self.add(symbol="CCC")
        skipped = self.add("abstain", symbol="DDD")
        self.finish(skipped, "10", "20")                                     # What a skip would have done is not money.
        self.journal.result(self.add(symbol="EEE"), dict(result="no_entry", reason="Never filled"))
        self.add("capacity", symbol="FFF")
        calc, left = self.book()
        self.assertEqual(left, dict(open=1, no_shares=1, short=1, unknown=0, skipped=1, no_entry=1, capacity=1))
        self.assertEqual({e["kind"] for _, e in calc.events}, {"open", "deposit"})

    def test_old_costs_that_contradict_each_other_stop_no_other_trade(self):
        """Records that an earlier version accepted. Fees of 0 beside a real cost would have made this trade look free."""
        self.begin()
        self.finish(self.add(symbol="AAA"), "100", "104", shares="50", fees_usd="2")
        self.finish(self.add(symbol="BBB"), "100", "104", shares="50", fees_usd="2")
        for change in (dict(shares=""), dict(shares=0), dict(shares=50), dict(fees_usd="0"), dict(fees_usd=None)):
            with self.subTest(change=change):
                records = self.journal.records()
                records[-1]["details"].update(change)
                log, left = bt.events(records, MONEY)
                self.assertEqual((left["costs"], bt.result(bt.check(log))["own"]), (1, 198))

    def test_a_real_fill_that_does_not_fit_means_a_missing_deposit(self):
        self.begin()
        self.finish(self.add(), "100", "104", shares="50")
        with self.assertRaisesRegex(ValueError, "deposit may be missing"):
            self.book({True: [("2025-03-03", 400_000)]})
        self.assertEqual(self.book({True: [("2025-03-03", 500_000)]})[0].days["2025-03-03"]["own"]["equity"], 5200)

    def test_sale_money_is_not_spent_before_it_settles(self):
        self.begin()
        self.finish(self.add(), "100", "100", shares="60")
        self.now += timedelta(minutes=5)
        self.finish(self.add(symbol="MSFT"), "100", "100", shares="60")
        with self.assertRaisesRegex(ValueError, "2,000.00 more"):
            self.book()

    def test_an_evening_fill_keeps_its_new_york_day(self):
        self.begin()
        self.now += timedelta(hours=9, minutes=30)                           # 7.30 pm in New York, already tomorrow in UTC.
        self.finish(self.add(), "100", "101", shares="10")
        self.assertEqual({e["day"] for _, e in self.book()[0].events if e["kind"] == "order"}, {"2025-03-03"})

    def test_a_split_during_a_trade_withholds_the_result(self):
        self.begin()
        older = self.add(symbol="ZZZ")                                       # Still open for now.
        self.finish(self.add(), "100", "10", days=1, shares="50")
        log, _ = bt.events(self.journal.records(), MONEY)
        calc = bt.check(log)
        self.assertEqual(bt.result(calc), {"own": None, "own · logged late": 0})
        asked, = bt.questions(calc)
        sale, = (e["id"] for e in log if e.get("side") == "sell")
        self.assertIn("went from 100.00 to 10.00", asked)
        self.assertIn(sale, asked)
        self.finish(older, "20", "21", days=2, shares="5")                   # Closing an older trade does not change the ID.
        log, _ = bt.events(self.journal.records(), MONEY)
        security = next(e["security"] for e in log if e["id"] == sale)
        day = max(e["day"] for e in log)
        log.append(dict(id="checked", kind="confirm", day=day, recorded=day, evidence="invented", security=security, of=sale))
        calc = bt.check(log)
        self.assertEqual((bt.result(calc)["own"], bt.questions(calc)), (-4495, []))

    def test_awkward_amounts_stop(self):
        self.begin()
        self.finish(self.add(), "100", "101", shares="10", fees_usd="1.005")
        with self.assertRaisesRegex(ValueError, "whole cents"):
            self.book()

    def test_withdrawals_and_an_empty_journal(self):
        self.begin()
        calc, _ = self.book({True: [("2025-03-03", 100_000), ("2025-03-05", -40_000)]})
        self.assertEqual(calc.days["2025-03-05"]["own"]["equity"], 600)
        self.assertEqual(bt.events(self.journal.records(), {})[0], [])
        self.assertEqual(bt.result(bl.Calculation([])), {})


del JournalCase

if __name__ == "__main__":
    unittest.main()

"""P4 acceptance tests from BOOK_DESIGN.md, checked by hand and by a second calculation. Invented data only."""
from contextlib import redirect_stdout
from collections import Counter
import copy
from fractions import Fraction as F
from io import StringIO
import os
import random
import unittest
from unittest import mock

import book_ledger as bl

DAYS = [f"2025-03-{d:02}" for d in (3, 4, 5, 6, 7, 10, 11, 12, 13, 14, 17, 18, 19, 20, 21, 24, 25, 26, 27, 28)]
M = 1_000_000


class Case(unittest.TestCase):
    def setUp(self):
        self.log, self.n = [], 0

    def event(self, kind, day=0, recorded=None, **more):
        self.n += 1
        last = day if recorded is None else recorded
        return dict(dict(id=f"E{self.n:03}", kind=kind, day=DAYS[day], recorded=DAYS[last], evidence="invented"), **more)

    def put(self, kind, day=0, recorded=None, **more):
        e = self.event(kind, day, recorded, **more)
        self.log = bl.add(self.log, e)
        return e["id"]

    def start(self, name="s", cents=1_000_000, reuse=False, day=0):
        self.put("open", day, strategy=name, reuse_proceeds=reuse)
        self.put("deposit", day, strategy=name, amount=cents)

    def order(self, day, side, security, shares, price, strategy="s", fee=0, at="09:00", **more):
        return self.put("order", day, strategy=strategy, security=security, side=side, shares=[shares, 1], price=price*M, fee=fee,
                        decided=f"{DAYS[day]}T{at}-05:00", settles=DAYS[day+1], **more)

    def close(self, day, recorded=None, **prices):
        for s, p in prices.items():
            self.put("price", day, recorded, security=s, price=round(p*M))

    def book(self, day, name="s", **more):
        return bl.Calculation(self.log, **more).days[DAYS[day]][name]

    def same(self, b, **want):
        self.assertEqual({k: b[k] for k in want}, want)


class Acceptance(Case):
    def test_1_to_4_cash_sale_dividend_and_split(self):
        days = bl.Calculation(bl.example()).days
        b = [days[d]["demo"] for d in DAYS[:6]]
        self.same(b[0], equity=9999, spendable=4999)
        self.same(b[1], settled=4999, equity=10199, unrealised=200, fees=1)
        self.same(b[2], settled=4999, unsettled=2079, equity=10198, realised=80, unrealised=120, fees=2)
        self.same(b[3], settled=7078, owed=30, equity=10198, dividends=30)
        self.same(b[4], owed=30, equity=10198)
        self.assertEqual((b[4]["holdings"]["X"]["shares"], b[4]["holdings"]["X"]["cost"]/60), (60, 50))
        self.same(b[5], settled=7108, owed=0, equity=10198)

    def merger(self, close=None, each=3*M):
        self.start()
        self.order(0, "buy", "OLD", 40, 20)
        self.close(0, OLD=20)
        deal = self.put("merger", 1, security="OLD", ratio=[1, 2], into="NEW", each=each)
        if close:
            self.close(1, NEW=close)
        return deal

    def test_5_merger_for_shares_and_cash(self):
        deal = self.merger(36)
        b = self.book(1)
        self.same(b, market=720, owed=120, equity=10000-800+840, complete=True)
        self.assertEqual(b["realised"], 120-800*F(120, 800))                 # Cash over the old value takes that share of the cost.
        self.assertEqual(b["holdings"]["NEW"]["cost"], 680)
        self.assertEqual(b["spendable"], 9200)                               # Not cash until it is paid.
        self.put("payment", 3, of=deal, each=3*M)
        self.same(self.book(3), owed=0, spendable=9320)

    def test_6_merger_partner_without_a_price(self):
        self.merger()
        b = self.book(1)
        h = b["holdings"]["NEW"]
        self.assertEqual((h["price"], h["dated"], h["provisional"]), (34, DAYS[0], True))
        self.same(b, provisional=680, market=0, owed=120, equity=10000, if_worthless=9320, complete=False)

    def test_14_a_trade_that_does_not_fit_is_capacity(self):
        self.start(cents=100_000)
        self.order(0, "buy", "AAA", 80, 10)
        late = self.order(0, "buy", "BBB", 80, 10)                           # Same time, so the lower ID went first.
        b = self.book(0)
        self.assertEqual((list(b["holdings"]), b["capacity"], b["spendable"]), (["AAA"], (late,), 200))
        self.put("deposit", 0, 5, strategy="s", amount=1_000_000)            # Found out later. The old outcome does not change.
        self.assertEqual(self.book(0)["capacity"], (late,))
        with self.assertRaisesRegex(ValueError, "in the order they were decided"):
            self.order(0, "buy", "CCC", 1, 10, at="08:00")

    def test_14_an_exact_fit_is_filled(self):
        self.start(cents=80_100)
        self.order(0, "buy", "AAA", 80, 10, fee=100)
        self.assertEqual((self.book(0)["capacity"], self.book(0)["spendable"]), ((), 0))
        self.setUp()
        self.start(cents=80_099)
        late = self.order(0, "buy", "AAA", 80, 10, fee=100)
        self.assertEqual(self.book(0)["capacity"], (late,))

    def test_15_exposure_names_its_denominator(self):
        for sizes, held, account in (((10_000, 10_000), (1, 1), F(1, 10)), ((10_000, 30_000), (1, 1), F(1, 10)), ((10_000, 30_000), (1, 0), F(1, 40))):
            with self.subTest(sizes=sizes, held=held):
                self.setUp()
                for name, size, on in zip("ab", sizes, held):
                    self.start(name, size*100)
                    if on:
                        self.order(0, "buy", "FIRM."+name.upper(), size//100, 10, strategy=name)
                self.close(0, **{"FIRM."+n.upper(): 10 for n in "ab"})
                got = bl.exposure(bl.Calculation(self.log).days[DAYS[0]], {"FIRM.A": "Firm", "FIRM.B": "Firm"})
                self.assertEqual(got["of_account"], {"Firm": account})
                self.assertEqual(got["of_strategy"], {n: {"Firm": F(1, 10)} for n, on in zip("ab", held) if on})
        for sizes, account in (((5_000, 5_000), F(1, 10)), ((5_000, 15_000), F(1, 20))):                      # USD 500 of one company in each book.
            self.setUp()
            for name, size in zip("ab", sizes):
                self.start(name, size*100)
                self.order(0, "buy", "FIRM."+name.upper(), 50, 10, strategy=name)
            self.close(0, **{"FIRM.A": 10, "FIRM.B": 10})
            got = bl.exposure(bl.Calculation(self.log).days[DAYS[0]], {"FIRM.A": "Firm", "FIRM.B": "Firm"})
            self.assertEqual((got["of_account"]["Firm"], got["of_strategy"]["b"]["Firm"]), (account, F(500, sizes[1])))
        self.setUp()
        self.start("a")
        self.order(0, "buy", "FIRM.A", 100, 10, strategy="a")
        got = bl.exposure(bl.Calculation(self.log).days[DAYS[0]], {})
        self.assertEqual(list(got["of_account"]), ["Unknown · FIRM.A"])      # Never shared out among the others.

    def test_16_stale_prices_are_marked_and_dated(self):
        self.start()
        self.order(0, "buy", "AAA", 10, 100)
        self.close(0, AAA=100, OTHER=5)
        for day in (1, 2, 3):
            self.close(day, OTHER=5)
            b = self.book(day)
            self.same(b, provisional=1000, market=0, equity=10000, if_worthless=9000, complete=False)
            self.assertEqual(b["holdings"]["AAA"]["dated"], DAYS[0])
        self.close(4, AAA=90)
        self.same(self.book(4), provisional=0, market=900, complete=True)

    def test_19_any_change_repeat_or_disorder_is_refused(self):
        log = bl.example()
        doc = bl.seal(log)
        self.assertEqual(bl.unseal(copy.deepcopy(doc)), log)
        for n, e in enumerate(log):
            for key in {"amount", "price", "each", "fee"} & set(e):
                bad = copy.deepcopy(doc)
                bad["log"][n][key] += 1
                with self.subTest(n=n, key=key), self.assertRaisesRegex(ValueError, "damaged"):
                    bl.unseal(bad)
        with self.assertRaisesRegex(ValueError, "twice"):
            bl.Calculation([*log, log[-1]])
        with self.assertRaisesRegex(ValueError, "out of order"):
            bl.Calculation([*log[:-2], log[-1], log[-2] | dict(recorded="2025-03-07", day="2025-03-07")])
        blank = copy.deepcopy(log)
        blank[2]["outcome"] = None
        with self.assertRaisesRegex(ValueError, "no outcome"):
            bl.unseal(bl.seal(blank))


class SpinOffs(Case):
    def spin(self):
        self.start()
        self.order(0, "buy", "OLD", 10, 100)
        self.close(0, OLD=100)
        self.put("spin", 1, security="OLD", ratio=[1, 2], into="NEW")

    def test_no_cash_appears_without_a_payment_or_a_sale(self):
        self.spin()
        self.close(1, OLD=80)
        b = self.book(1)
        self.same(b, spendable=9000, owed=0, realised=0, equity=10000, provisional=1000, complete=False)       # 800 and an implied 200.
        with self.assertRaisesRegex(ValueError, "spin-off"):
            self.order(2, "sell", "OLD", 1, 80)
        with self.assertRaisesRegex(ValueError, "spin-off"):
            self.order(2, "sell", "NEW", 5, 40)
        self.close(2, OLD=80, NEW=48)
        b = self.book(2)
        self.same(b, equity=9000+800+240, realised=0, complete=True, spendable=9000)
        self.assertEqual((b["holdings"]["OLD"]["cost"], b["holdings"]["NEW"]["cost"]), (1000*F(800, 1040), 1000*F(240, 1040)))
        self.order(3, "sell", "NEW", 5, 48)
        self.close(3, OLD=80)
        self.same(self.book(3), unsettled=240, realised=240-1000*F(240, 1040), equity=10040)

    def test_a_halted_parent_is_not_counted_twice(self):
        self.spin()
        self.close(1, NEW=40)                                                # Only the new share trades.
        self.same(self.book(1), equity=10000, complete=False)
        self.close(2, OLD=80)
        self.same(self.book(2), equity=10000, complete=False)                # Both have traded, but not both today.
        self.close(3, OLD=80, NEW=40)
        self.same(self.book(3), equity=10000, complete=True)

    def test_splits_while_waiting_change_nothing(self):
        self.spin()
        self.close(1, OLD=80)
        self.put("split", 2, security="OLD", ratio=[2, 1])
        self.put("split", 2, security="NEW", ratio=[5, 1])
        b = self.book(2)
        self.same(b, equity=10000)
        self.assertEqual((b["holdings"]["OLD"]["shares"], b["holdings"]["NEW"]["shares"]), (20, 25))
        self.close(3, OLD=40, NEW=8)
        self.same(self.book(3), equity=10000, complete=True)
        self.assertEqual(self.book(3)["holdings"]["NEW"]["cost"], 200)

    def test_shares_of_a_company_that_already_trades_are_refused(self):
        self.start()
        self.order(0, "buy", "OLD", 10, 100)
        self.close(0, OLD=100, NEW=40)
        with self.assertRaisesRegex(ValueError, "already has a price"):
            self.put("spin", 1, security="OLD", ratio=[1, 2], into="NEW")

    def test_later_events_wait_for_real_prices(self):
        self.spin()
        for kind, more in (("takeover", dict(each=90*M)), ("spin", dict(ratio=[1, 1], into="NEW2")), ("merger", dict(ratio=[1, 1], into="BUYER", each=0))):
            for security in ("OLD", "NEW"):
                with self.subTest(kind=kind, security=security), self.assertRaisesRegex(ValueError, "spin-off"):
                    self.put(kind, 2, security=security, **more)


class Cash(Case):
    def test_owed_money_cannot_be_spent_and_payments_must_match(self):
        self.start(cents=100_000)
        self.order(0, "buy", "AAA", 100, 10)
        self.close(0, AAA=10)
        paid = self.put("dividend", 1, security="AAA", each=M)
        missed = self.order(1, "buy", "BBB", 1, 10)
        self.same(self.book(1), owed=100, spendable=0, capacity=(missed,))
        for bad in (dict(of=paid, each=2*M), dict(of="E001", each=M), dict(of="nothing", each=M)):
            with self.subTest(bad=bad), self.assertRaisesRegex(ValueError, "does not match"):
                self.put("payment", 2, **bad)
        self.put("payment", 2, of=paid, each=M)
        with self.assertRaisesRegex(ValueError, "does not match"):
            self.put("payment", 3, of=paid, each=M)                          # Paid once only.
        self.same(self.book(2), owed=0, spendable=100)

    def test_a_buyer_on_the_ex_date_gets_nothing_and_a_seller_is_still_paid(self):
        self.start("a")
        self.start("b")
        self.order(0, "buy", "AAA", 10, 10, strategy="a")
        self.close(0, AAA=10)
        paid = self.put("dividend", 1, security="AAA", each=M)
        self.order(1, "sell", "AAA", 10, 10, strategy="a")
        self.order(1, "buy", "AAA", 10, 10, strategy="b")
        self.put("payment", 5, of=paid, each=M)
        self.assertEqual([self.book(5, n)["dividends"] for n in "ab"], [10, 0])

    def test_sale_money_settles_first_unless_the_strategy_says_otherwise(self):
        for reuse in (False, True):
            with self.subTest(reuse=reuse):
                self.setUp()
                self.start(cents=100_000, reuse=reuse)
                self.order(0, "buy", "AAA", 100, 10)
                self.order(1, "sell", "AAA", 100, 10)
                self.order(1, "buy", "BBB", 100, 10, at="09:01")
                self.assertEqual(len(self.book(1)["capacity"]), 0 if reuse else 1)
                self.order(2, "buy", "BBB", 1, 1)
                self.assertEqual(self.book(2)["settled"]-self.book(1)["settled"], 0 if reuse else 1000)

    def test_average_cost_and_separate_strategy_books(self):
        self.start("a")
        self.start("b")
        self.order(0, "buy", "AAA", 10, 10, strategy="a")
        self.order(1, "buy", "AAA", 30, 20, strategy="a")
        self.order(1, "buy", "AAA", 10, 30, strategy="b")
        self.order(2, "sell", "AAA", 20, 25, strategy="a")
        a, b = self.book(2, "a"), self.book(2, "b")
        self.assertEqual((a["realised"], a["holdings"]["AAA"]["cost"], b["realised"], b["holdings"]["AAA"]["cost"]), (500-350, 350, 0, 300))
        with self.assertRaisesRegex(ValueError, "more than the strategy holds"):
            self.order(3, "sell", "AAA", 11, 25, strategy="b")               # The account has 30, this strategy has 10.
        total = bl.account(bl.Calculation(self.log).days[DAYS[2]])
        self.assertEqual(total["equity"], a["equity"]+b["equity"])

    def test_takeover_withdrawal_fee_and_funding(self):
        self.start()
        self.order(0, "buy", "AAA", 10, 100)
        self.put("takeover", 1, security="AAA", each=130*M)
        self.put("fee", 1, strategy="s", amount=250)
        self.put("funding", 1, strategy="s", amount=150)
        self.put("missed", 1, strategy="s", reason="deadline passed")
        self.same(self.book(1), owed=1300, realised=300, fees=F(5, 2), funding=F(3, 2), equity=10296, holdings={}, missed=(DAYS[1],))
        with self.assertRaisesRegex(ValueError, "more than the cash"):
            self.put("withdrawal", 2, strategy="s", amount=1_000_000)
        self.put("withdrawal", 2, strategy="s", amount=899_600)
        self.same(self.book(2), settled=0, deposits=10000-8996, equity=1300)


class Records(Case):
    def test_a_correction_replaces_and_history_is_kept(self):
        self.start()
        self.order(0, "buy", "AAA", 10, 100)
        self.close(0, AAA=100)
        wrong = self.put("dividend", 1, security="AAA", each=M)
        fixed = self.put("dividend", 1, 3, security="AAA", each=2*M, replaces=wrong)
        self.same(self.book(1), owed=20)
        self.same(self.book(1, known_by=DAYS[2]), owed=10)                   # What we knew at the time.
        for bad in (wrong, "nothing", "E002"):                               # Already replaced, missing, or another kind.
            with self.subTest(bad=bad), self.assertRaisesRegex(ValueError, "latest version"):
                self.put("dividend", 1, 4, security="AAA", each=3*M, replaces=bad)
        self.put("payment", 4, of=wrong, each=2*M)                           # Either ID finds the same dividend.
        self.same(self.book(4), owed=0, dividends=20)
        self.assertEqual(len([e for e in self.log if e["kind"] == "dividend"]), 2)
        self.assertNotEqual(wrong, fixed)

    def test_a_correction_that_overdraws_is_shown(self):
        self.start(cents=100_000)
        self.order(0, "buy", "AAA", 90, 10)
        self.assertFalse(self.book(0)["overdrawn"])
        self.put("deposit", 0, 2, strategy="s", amount=50_000, replaces="E002")
        self.same(self.book(0), overdrawn=True, spendable=-400)

    def test_bad_events_are_refused(self):
        self.start()
        self.order(0, "buy", "AAA", 10, 100)
        good = dict(strategy="s", security="AAA", side="buy", shares=[1, 1], price=M, fee=0, decided=DAYS[1]+"T09:00-05:00", settles=DAYS[2])
        for kind, more in (("deposit", dict(strategy="s", amount=1.5)), ("deposit", dict(strategy="s", amount=0)), ("deposit", dict(strategy="s", amount=True)),
                           ("deposit", dict(strategy="z", amount=1)), ("open", dict(strategy="s", reuse_proceeds=False)), ("open", dict(strategy="q", reuse_proceeds=1)),
                           ("gift", {}), ("deposit", dict(strategy="s", amount=1, extra=1)), ("deposit", dict(strategy="s", amount=1, evidence=" ")),
                           ("deposit", dict(strategy="s", amount=1, id=" ")),
                           ("split", dict(security="AAA", ratio=[0, 1])), ("split", dict(security="AAA", ratio=[1.5, 1])), ("spin", dict(security="AAA", ratio=[1, 1], into="AAA")),
                           ("dividend", dict(security="AAA", each=0)), ("order", dict(good, side="short")), ("order", dict(good, settles=DAYS[0])),
                           ("order", dict(good, decided=DAYS[2]+"T09:00-05:00")), ("order", dict(good, decided=DAYS[1]+"T09:00")), ("order", dict(good, outcome="filled")),
                           ("order", dict(good, fee=-1)), ("order", dict(good, shares=[1, 0]))):
            before = len(self.log)
            with self.subTest(kind=kind, more=more), self.assertRaises(ValueError):
                self.put(kind, 1, **more)
            self.assertEqual(len(self.log), before)
        for dates in (dict(day="2025-03-08", recorded="2025-03-09"), dict(day=DAYS[1], recorded=DAYS[0]), dict(day="20250304", recorded=DAYS[1])):
            with self.subTest(dates=dates), self.assertRaises(ValueError):
                bl.add(self.log, self.event("deposit", strategy="s", amount=1) | dates)

    def test_an_evening_trade_belongs_to_its_new_york_day(self):
        self.start()
        self.order(0, "buy", "AAA", 1, 10, at="19:59")
        self.assertEqual(list(self.book(0)["holdings"]), ["AAA"])

    def test_a_share_that_is_gone_stays_gone(self):
        self.start()
        self.order(0, "buy", "AAA", 10, 100)
        self.put("takeover", 1, security="AAA", each=M)
        for kind, more in (("price", dict(security="AAA", price=M)), ("dividend", dict(security="AAA", each=M)),
                           ("merger", dict(security="BBB", ratio=[1, 1], into="AAA", each=0)), ("takeover", dict(security="AAA", each=M))):
            with self.subTest(kind=kind), self.assertRaisesRegex(ValueError, "stopped existing"):
                self.put(kind, 2, **more)
        with self.assertRaisesRegex(ValueError, "stopped existing"):
            self.order(2, "buy", "AAA", 1, 1)

    def test_two_company_events_for_one_share_on_one_day_are_refused(self):
        """Their order would decide who is paid, and nothing in the record says what it was."""
        self.start()
        self.order(0, "buy", "BBB", 10, 100)
        self.close(0, AAA=50, BBB=100, CCC=50)
        self.put("merger", 1, security="BBB", ratio=[1, 1], into="CCC", each=0)
        for kind, more in (("dividend", dict(security="CCC", each=M)), ("split", dict(security="CCC", ratio=[2, 1])),
                           ("spin", dict(security="AAA", ratio=[1, 1], into="CCC")), ("merger", dict(security="AAA", ratio=[1, 1], into="CCC", each=0))):
            with self.subTest(kind=kind), self.assertRaisesRegex(ValueError, "second company event"):
                self.put(kind, 1, **more)
        self.put("dividend", 2, security="CCC", each=M)
        self.same(self.book(2), owed=10)

    def test_two_real_dividends_on_one_day_are_both_owed(self):
        for order in ((0, 1), (1, 0)):
            with self.subTest(order=order):
                self.setUp()
                self.start()
                self.order(0, "buy", "AAA", 10, 100)
                self.close(0, AAA=100)
                pair = [dict(each=M, ref="D-1"), dict(each=2*M, ref="D-2")]
                ids = []
                for n in order:
                    e = dict(self.event("dividend", 1, security="AAA", **pair[n]), evidence=f"notice {n}")
                    self.log = bl.add(self.log, e)
                    ids.append((e["id"], pair[n]["each"]))
                self.same(self.book(1), owed=30, dividends=30)
                self.put("payment", 2, of=ids[0][0], each=ids[0][1])
                self.same(self.book(2), owed=30-10*ids[0][1]//M, dividends=30)                        # Paying is not income again.
                with self.assertRaisesRegex(ValueError, "second company event"):
                    self.put("split", 1, 2, security="AAA", ratio=[2, 1])

    def test_a_dividend_that_may_be_recorded_twice_is_refused(self):
        self.start()
        self.order(0, "buy", "AAA", 10, 100)
        self.close(0, AAA=100)
        first = dict(self.event("dividend", 1, security="AAA", each=M, ref="D-1"), evidence="notice")
        self.log = bl.add(self.log, first)
        def try_(day, evidence="other", **more):
            return bl.add(self.log, dict(self.event("dividend", day, security="AAA", **more), evidence=evidence))
        for day, more in ((1, dict(each=M)), (1, dict(each=2*M)), (1, dict(each=M, ref="D-2", evidence="notice")), (5, dict(each=M)), (10, dict(each=M))):
            with self.subTest(day=day, more=more), self.assertRaisesRegex(ValueError, "recorded twice"):
                try_(day, **more)
        for day in (1, 15):
            with self.subTest(day=day), self.assertRaisesRegex(ValueError, "repeats the reference"):
                try_(day, each=3*M, ref="D-1")
        for day, more in ((11, dict(each=M)), (5, dict(each=2*M)), (5, dict(each=M, ref="D-2"))):            # Ten sessions on, another amount, or proof.
            self.assertTrue(try_(day, **more))
        fixed = dict(self.event("dividend", 1, 3, security="AAA", each=2*M, ref="D-1", replaces=first["id"]), evidence="notice")
        self.assertTrue(bl.add(self.log, fixed))                                                             # A correction keeps its reference.
        with self.assertRaisesRegex(ValueError, "Unexpected event fields"):
            self.put("split", 2, security="AAA", ratio=[2, 1], ref="S-1")

    def test_money_owed_is_shown_as_a_liability(self):
        self.start(cents=100_000)
        self.order(0, "buy", "AAA", 9, 100)
        self.close(0, AAA=100)
        self.same(self.book(0), cash=1000, liabilities=900, incoming=0, settled=1000, unsettled=-900, equity=1000)
        self.put("fee", 1, strategy="s", amount=15_000)                                                      # Settled cash is now 100 - 150.
        self.order(1, "sell", "AAA", 1, 100)
        self.close(1, AAA=100)
        self.same(self.book(1), cash=0, liabilities=50, incoming=100, settled=-50, unsettled=100, equity=850)

    def hold(self, *closes):
        self.start()
        self.order(0, "buy", "AAA", 50, 100)
        for day, price in enumerate(closes):
            self.close(day, AAA=price)

    def test_a_split_nobody_recorded_is_questioned_not_reported_as_a_loss(self):
        """From the check of 23 December: the book balanced and showed a 90% loss with no warning."""
        for after in (10, 1000):
            with self.subTest(after=after):
                self.setUp()
                self.hold(100, after, after)
                for day in (1, 2):
                    b = self.book(day)
                    self.assertFalse(b["complete"])
                    self.assertEqual([(d["security"], d["day"], d["before"], d["after"]) for d in b["doubts"]], [("AAA", DAYS[1], 100, after)])
                    self.same(b, market=0, provisional=50*after)
                self.put("split", 1, 3, security="AAA", ratio=[100, after] if after < 100 else [1, 10])       # Found and added later.
                self.same(self.book(2), doubts=(), complete=True, equity=10_000)
                self.assertFalse(self.book(2, known_by=DAYS[2])["complete"])                                   # What was known then stays as it was.

    def test_a_real_crash_counts_once_a_person_confirms_it(self):
        self.hold(100, 10, 11)
        event, = (e["id"] for e in self.log if e["kind"] == "price" and e["day"] == DAYS[1])
        self.put("confirm", 1, 2, security="AAA", of=event)
        self.same(self.book(1), complete=True, doubts=(), equity=5500, unrealised=-4500)
        self.close(3, AAA=1)                                                                                   # One check does not cover the next fall.
        self.assertFalse(self.book(3)["complete"])
        self.put("price", 1, 4, security="AAA", price=20*M, replaces=event)                                    # Nor a corrected price.
        self.assertEqual(self.book(1)["doubts"][0]["after"], 20)
        for bad in (dict(security="AAA", of="E999"), dict(security="BBB", of=event)):
            with self.subTest(bad=bad), self.assertRaisesRegex(ValueError, "not in the record"):
                self.put("confirm", 4, **bad)

    def test_only_moves_at_the_limits_need_an_explanation(self):
        for after, asked in ((F(6001, 100), False), (60, True), (F(16999, 100), False), (170, True)):
            with self.subTest(after=after):
                self.setUp()
                self.hold(100, after)
                self.assertEqual(bool(self.book(1)["doubts"]), asked)

    def test_recorded_events_explain_their_own_move_and_no_more(self):
        for kind, more, after, asked in (("split", dict(ratio=[10, 1]), 10, False), ("split", dict(ratio=[1, 10]), 1000, False), ("split", dict(ratio=[1, 10]), 10, True),
                                         ("dividend", dict(each=50*M), 50, False), ("dividend", dict(each=M), 50, True), ("split", dict(ratio=[2, 1]), 5, True)):
            with self.subTest(kind=kind, more=more, after=after):
                self.setUp()
                self.hold(100)
                self.put(kind, 1, security="AAA", **more)
                self.close(1, AAA=after)
                self.assertEqual(bool(self.book(1)["doubts"]), asked)
        self.setUp()
        self.hold(100)
        self.put("spin", 1, security="AAA", ratio=[1, 1], into="NEW")
        self.close(1, AAA=20, NEW=80)
        self.same(self.book(1), doubts=(), complete=True, equity=10_000)

    def test_split_names_go_both_ways_and_are_only_words(self):
        for after, name in ((10, "10-for-1 split"), (F("33.33"), "3-for-1 split"), (F("10.3"), "10-for-1 split"), (1000, "1-for-10 reverse split"), (200, "1-for-2 reverse split"),
                            (F("0.4"), None), (F("44.8"), None), (F("223.2"), None)):
            with self.subTest(after=after):
                self.setUp()
                self.hold(100, after)
                b = self.book(1)
                self.assertEqual([d["hint"] for d in b["doubts"]], [name])
                self.assertEqual((b["checks"], b["holdings"]["AAA"]["shares"]), ((), 50))                        # Still fifty shares, whatever the name says.
                self.assertEqual({e["kind"] for e in self.log}, {"open", "deposit", "order", "price"})

    def test_smaller_moves_near_a_split_are_pointed_out_and_still_count(self):
        for after, name in ((F("66.67"), "3-for-2 split"), (75, "4-for-3 split"), (80, "5-for-4 split"), (150, "2-for-3 reverse split"), (F("133.33"), "3-for-4 reverse split"),
                            (125, "4-for-5 reverse split"), (F("61"), "5-for-3 split"), (70, None), (F("77.4"), None), (90, None), (100, None), (110, None), (140, None), (163, None)):
            with self.subTest(after=after):
                self.setUp()
                self.hold(100, after, after)
                b = self.book(1)
                self.assertEqual([c["hint"] for c in b["checks"]], [name] if name else [])
                self.same(b, complete=True, doubts=(), equity=5000+50*F(after))
                self.assertEqual(self.book(2)["checks"], ())                                                   # Said once, on its own day.
        self.setUp()
        self.hold(100, 75)
        self.put("confirm", 1, security="AAA", of=self.log[-1]["id"])
        self.assertEqual(self.book(1)["checks"], ())

    def test_a_merged_share_is_compared_with_what_the_old_one_was_worth(self):
        for after, asked in ((160, False), (16, True)):
            with self.subTest(after=after):
                self.setUp()
                self.hold(100)
                self.put("merger", 1, security="AAA", ratio=[1, 2], into="BBB", each=20*M)                     # USD 20 and half a share.
                self.close(1, BBB=after)
                self.assertEqual([(d["security"], d["into"], d["before"], d["after"]) for d in self.book(1)["doubts"]], [("AAA", "BBB", 100, 28)] if asked else [])

    def test_the_first_price_of_a_new_share_is_judged_with_the_cash(self):
        """Thena's second check of 23 December. USD 99 and a share worth USD 10 was compared as USD 10 against USD 1."""
        for each, ratio, price, worth, asked, noted in ((99, [1, 1], 10, 109, False, False), (100, [1, 1], 90, 190, True, False), (99, [1, 1], 1, 100, False, False), (0, [1, 1], 100, 100, False, False),
                                                        (50, [1, 1], 10, 60, True, False), (50, [1, 1], 11, 61, False, True), (0, [2, 1], 85, 170, True, False), (0, [13, 10], 130, 169, False, True),
                                                        (150, [1, 1], 19, 169, False, True), (150, [1, 1], 20, 170, True, False), (25, [1, 2], 100, 75, False, True), (0, [1, 10], 100, 10, True, False)):
            with self.subTest(each=each, ratio=ratio, price=price):
                self.setUp()
                self.hold(100)
                self.put("merger", 1, security="AAA", into="BBB", ratio=ratio, each=each*M)
                self.close(1, BBB=price)
                b = self.book(1)
                self.assertEqual((bool(b["doubts"]), bool(b["checks"]), b["complete"]), (asked, noted, not asked))
                self.assertEqual([(d["security"], d["into"], d["before"], d["after"]) for d in (*b["doubts"], *b["checks"])], [("AAA", "BBB", 100, worth)] if asked or noted else [])
                self.close(2, BBB=price)                                                                       # From now on the new share has its own past.
                self.assertEqual(self.book(2)["checks"], ())

    def test_a_confirmation_covers_only_what_was_known(self):
        self.hold(100)
        old = self.log[-1]["id"]
        deal = self.put("merger", 1, security="AAA", into="BBB", ratio=[1, 1], each=100*M)
        self.close(1, BBB=90)
        d, = self.book(1)["doubts"]
        price = self.log[-1]["id"]
        self.assertEqual((d["id"], d["security"], d["move"], d["now"]), (deal, "AAA", F(9, 10), ("BBB",)))
        self.assertIn("AAA became BBB and went from 100.00 to 190.00", bl.question(d))
        with self.assertRaisesRegex(ValueError, "not in the record"):
            self.put("confirm", 1, 2, security="BBB", of=deal)
        confirm = lambda n: (self.put("confirm", 1, n, security="AAA", of=deal), self.same(self.book(1), complete=True, doubts=()))
        confirm(2)
        price = self.put("price", 1, 3, security="BBB", price=95*M, replaces=price)                            # Any corrected fact needs a new check.
        self.assertEqual(self.book(1)["doubts"][0]["after"], 195)
        confirm(3)
        self.put("price", 0, 3, security="AAA", price=90*M, replaces=old)
        self.assertEqual(self.book(1)["doubts"][0]["before"], 90)
        confirm(3)
        self.close(3, BBB=94)                                                                                  # A later price is a different question.
        self.same(self.book(3), complete=True, doubts=())
        self.put("merger", 1, 4, security="AAA", into="BBB", ratio=[1, 1], each=99*M, replaces=deal)
        self.assertEqual(self.book(1)["doubts"][0]["after"], 194)

    def test_terms_wait_through_every_event_until_there_is_a_price(self):
        """One AAA worth 100 is followed through payouts, splits and more mergers of shares that never traded."""
        merge = lambda day, old, new, ratio, each=0: self.put("merger", day, security=old, into=new, ratio=ratio, each=each*M)
        def after(*steps, **price):
            self.setUp()
            self.hold(100)
            for n, step in enumerate(steps, 1):
                step(n)
            self.close(len(steps)+1, **(price or dict(ZZZ=1)))
            return [(d["security"], *d["now"], d["before"], d["after"]) for d in self.book(len(steps)+1)["doubts"]]
        first = lambda d: merge(d, "AAA", "BBB", [2, 1], 20)                                                   # 20 and two shares worth 40 each.
        split, pay = lambda d: self.put("split", d, security="BBB", ratio=[4, 1]), lambda d: self.put("dividend", d, security="BBB", each=5*M)
        again = lambda d: merge(d, "BBB", "CCC", [1, 2], 15)
        for steps, price, worth in (((first,), dict(BBB=40), 100), ((first, split), dict(BBB=10), 100), ((first, pay), dict(BBB=35), 100), ((first, split, pay), dict(BBB=5), 100), ((first, again), dict(CCC=50), 100)):
            s, p = next(iter(price.items()))
            with self.subTest(steps=len(steps), price=price):
                self.assertEqual(after(*steps, **price), [])
                shares = (worth-dict(BBB=20, CCC=50)[s]-(10 if pay in steps and split not in steps else 40 if pay in steps else 0))/p
                self.assertEqual(after(*steps, **{s: p*20}), [("AAA", s, 100, worth+shares*p*19)])             # Twenty times too much is noticed.
        # A buyer that already trades gives an answer at once, and so does cash.
        def known(d):
            self.start("other", day=d)
            self.order(d, "buy", "CCC", 1, 1, "other")
        self.assertEqual(after(known, first, lambda d: merge(d, "BBB", "CCC", [1, 1]), CCC=1), [("AAA", "CCC", 100, 22)])
        self.assertEqual(after(first, lambda d: self.put("takeover", d, security="BBB", each=40*M)), [])
        self.assertEqual(after(first, lambda d: self.put("takeover", d, security="BBB", each=4*M)), [("AAA", 100, 28)])

    def test_a_corrected_event_behind_the_sum_is_asked_again(self):
        """A split after the merger is part of the sum too. So is the latest confirmation, whatever day it is for."""
        self.hold(100)
        deal = self.put("merger", 1, security="AAA", into="BBB", ratio=[1, 1], each=0)
        split = self.put("split", 2, security="BBB", ratio=[2, 1])
        self.close(3, BBB=10)
        self.assertEqual(self.book(3)["doubts"][0]["after"], 20)
        self.put("confirm", 3, 4, security="AAA", of=deal)
        self.same(self.book(3), complete=True, doubts=())
        self.put("split", 2, 5, security="BBB", ratio=[3, 1], replaces=split)
        self.assertEqual(self.book(3)["doubts"][0]["after"], 30)
        self.put("confirm", 2, 6, security="AAA", of=deal)                                                     # An earlier day, but the newest word on it.
        self.same(self.book(3), complete=True, doubts=())

    def test_a_corrected_split_or_dividend_is_asked_again(self):
        """Thena's fourth check of 23 December. A price stayed confirmed after the split or dividend behind the comparison was corrected."""
        for kind, first, then, price, before, after in (("split", dict(ratio=[2, 1]), dict(ratio=[4, 1]), 90, 50, 25), ("dividend", dict(each=1*M), dict(each=75*M), 45, 99, 25)):
            with self.subTest(kind=kind):
                self.setUp()
                self.hold(100)
                event = self.put(kind, 1, security="AAA", **first)
                self.close(1, AAA=price)
                quote = self.log[-1]["id"]
                self.assertEqual(self.book(1)["doubts"][0]["before"], before)
                self.put("confirm", 1, 2, security="AAA", of=quote)
                self.same(self.book(1), complete=True, doubts=())
                self.put(kind, 1, 3, security="AAA", replaces=event, **then)
                self.assertEqual([(d["id"], d["before"]) for d in self.book(1)["doubts"]], [(quote, after)])
                self.same(self.book(1, known_by=DAYS[2]), complete=True, doubts=())                            # What was known then is unchanged.
                self.put("confirm", 1, 4, security="AAA", of=quote)
                self.same(self.book(1), complete=True, doubts=())

    def test_an_event_that_leaves_the_sum_is_asked_again(self):
        """A split moved to another day or share is no longer part of the comparison, so nothing in it looks new."""
        for moved in (dict(day=DAYS[2], security="AAA"), dict(day=DAYS[1], security="ZZZ")):
            for deal in (False, True):                                                                         # Behind a plain price, and behind a merger.
                with self.subTest(moved=moved, deal=deal):
                    self.setUp()
                    self.hold(100)
                    split = self.put("split", 1, security="AAA", ratio=[2, 1])
                    if deal:
                        about = self.put("merger", 3, security="AAA", into="BBB", ratio=[1, 1], each=0)
                        self.close(3, BBB=10)
                    else:
                        self.close(1, AAA=10)
                        about = self.log[-1]["id"]
                    end = 3 if deal else 1
                    self.put("confirm", end, 3, security="AAA", of=about)
                    self.same(self.book(end), complete=True, doubts=())
                    self.log = bl.add(self.log, dict(self.event("split", 1, 4, ratio=[2, 1], replaces=split), **moved))
                    self.assertEqual([d["before"] for d in self.book(end)["doubts"]], [50 if deal and moved["security"] == "AAA" else 100])
                    self.put("confirm", end, 5, security="AAA", of=about)
                    self.same(self.book(end), complete=True, doubts=())

    def test_an_event_recorded_late_is_asked_again(self):
        self.hold(100)
        self.close(1, AAA=20)
        quote = self.log[-1]["id"]
        self.put("confirm", 1, 2, security="AAA", of=quote)
        self.put("split", 1, 3, security="AAA", ratio=[2, 1])
        self.assertEqual([(d["id"], d["before"]) for d in self.book(1)["doubts"]], [(quote, 50)])
        self.put("confirm", 1, 4, security="AAA", of=quote)
        self.same(self.book(1), complete=True, doubts=())

    def test_a_split_of_the_buyer_before_the_merger_counts_too(self):
        """The buyer already trades, so its last price is used, adjusted for its own split since."""
        self.hold(100)
        self.start("other")
        self.order(0, "buy", "BBB", 1, 60, "other")
        self.close(0, BBB=60)
        split = self.put("split", 1, security="BBB", ratio=[2, 1])
        deal = self.put("merger", 2, security="AAA", into="BBB", ratio=[1, 1], each=0)
        self.assertEqual([(d["id"], d["after"]) for d in self.book(2)["doubts"]], [(deal, 30)])
        self.put("confirm", 2, 3, security="AAA", of=deal)
        self.same(self.book(2), doubts=())
        self.put("split", 1, 4, security="BBB", ratio=[3, 1], replaces=split)
        self.assertEqual([(d["id"], d["after"]) for d in self.book(2)["doubts"]], [(deal, 20)])

    def test_an_unrelated_event_does_not_ask_again(self):
        self.hold(100)
        self.close(1, AAA=20)
        self.put("confirm", 1, 2, security="AAA", of=self.log[-1]["id"])
        other = self.put("split", 1, 3, security="ZZZ", ratio=[2, 1])
        self.put("split", 1, 4, security="ZZZ", ratio=[3, 1], replaces=other)
        self.put("dividend", 3, 4, security="AAA", each=1*M)
        self.same(self.book(1), complete=True, doubts=())

    def test_a_new_share_that_is_split_up_before_it_trades(self):
        """U38, from Thena's third check of 23 December. USD 100 and two shares worth 90 passed without a word."""
        for each, b, c, worth, asked in ((100, 50, 40, 190, True), (10, 50, 40, 100, False), (0, 10, 40, 50, True), (100, 1, 1, 102, False), (0, 90, 80, 170, True)):
            for first in ("BBB", "CCC", None):                                                                 # The one that trades a day earlier.
                with self.subTest(each=each, b=b, c=c, first=first):
                    self.setUp()
                    self.hold(100)
                    deal = self.put("merger", 1, security="AAA", into="BBB", ratio=[1, 1], each=each*M)
                    self.put("spin", 2, security="BBB", into="CCC", ratio=[1, 1])
                    if first:
                        self.close(2, **{first: dict(BBB=b, CCC=c)[first]})
                    self.same(self.book(2), doubts=(), complete=False)                                         # Still waiting for a real price.
                    self.close(3, BBB=b, CCC=c)
                    got = self.book(3)
                    self.same(got, equity=5000+50*worth, complete=not asked)
                    self.assertEqual([(d["id"], d["before"], d["after"], d["now"]) for d in got["doubts"]], [(deal, 100, worth, ("BBB", "CCC"))] if asked else [])
                    if asked:
                        self.assertIn("AAA became BBB and CCC and went from 100.00", bl.question(got["doubts"][0]))

    def test_each_strategy_is_asked_about_its_own_old_share_only(self):
        """From Thena's third check of 23 December. Two companies became one. A question about one of them held back everyone."""
        def after(a, d, first=None):
            self.setUp()
            self.start()
            self.start("other")
            self.start("late")
            self.order(0, "buy", "AAA", 10, 100)
            self.order(0, "buy", "DDD", 10, 200, "other")
            self.close(0, AAA=100, DDD=200)
            self.put("merger", 1, security="AAA", into="BBB", ratio=[a, 1], each=0)
            self.put("merger", 2, security="DDD", into="BBB", ratio=[d, 1], each=0)
            if first:
                self.close(2, BBB=first)
            self.order(3, "buy", "BBB", 1, 100, "late")
            self.close(3, BBB=100)
            books = {n: self.book(3, n) for n in ("s", "other", "late")}
            for b in books.values():
                self.assertEqual(b["complete"], not b["doubts"])
            return {n: [d["security"] for d in b["doubts"]] for n, b in books.items()}
        none = dict(s=[], other=[], late=[])
        for a, d, want in ((1, 2, none), (1, 1, dict(none, other=["DDD"])), (2, 2, dict(none, s=["AAA"])), (2, 1, dict(none, s=["AAA"], other=["DDD"]))):
            with self.subTest(a=a, d=d):
                self.assertEqual(after(a, d), want)
                self.assertEqual(after(a, d, 100), want)

    def test_terms_match_a_separate_calculation_over_random_events(self):
        """Follow one AAA through chains of events in plain arithmetic, then compare the value and who is asked."""
        r, seen = random.Random(23), Counter()
        for n in range(400):
            self.setUp()
            self.hold(100)
            bag, cash, fresh, quiet = {"AAA": F(1)}, F(0), 0, True
            for day in range(1, 5):
                s = r.choice(sorted(bag))
                kind = r.choice(("merger", "spin", "split", "dividend")) if day > 1 else r.choice(("merger", "spin"))
                if kind in ("merger", "spin") and s in {w for new, (p, *_) in bl.Calculation(self.log).waiting.items() for w in (new, p)}:
                    kind = "split"                                                                             # Shares of an open spin-off cannot merge or split up again.
                up, down = r.choice(((1, 1), (2, 1), (1, 2), (3, 2)))
                if kind == "dividend":
                    each = r.randint(1, 5)
                    self.put(kind, day, security=s, each=each*M, ref=f"D-{n}-{day}", evidence=f"invented notice {day}")
                    cash += bag[s]*each
                elif kind == "split":
                    self.put(kind, day, security=s, ratio=[up, down])
                    bag[s] *= F(up, down)
                else:
                    fresh, each = fresh+1, r.choice((0, 30)) if kind == "merger" else 0
                    self.put(kind, day, security=s, into=f"N{fresh}", ratio=[up, down], **({"each": each*M} if kind == "merger" else {}))
                    cash += bag[s]*each
                    bag[f"N{fresh}"] = bag[s]*F(up, down)
                    if kind == "merger":
                        del bag[s]
                seen[kind] += 1
            prices = {s: r.randint(1, 90) for s in bag}
            self.close(5, **prices)
            worth = cash+sum(x*prices[s] for s, x in bag.items())
            asked = worth <= 60 or worth >= 170
            b = self.book(5)
            with self.subTest(n=n):
                self.assertEqual([(d["after"], d["now"]) for d in b["doubts"]], [(worth, tuple(sorted(bag)))] if asked else [])
                self.assertEqual((b["equity"], b["complete"]), (5000+50*worth, not asked))
            seen[asked] += 1
        self.assertTrue(min(seen.values()) > 40, seen)

    def test_two_shares_that_became_one_are_both_checked(self):
        for first, second, asked in ((0, 0, []), (0, 200, ["CCC"]), (200, 0, ["AAA"])):
            with self.subTest(first=first, second=second):
                self.setUp()
                self.start()
                self.order(0, "buy", "AAA", 10, 100)
                self.order(0, "buy", "CCC", 10, 100, at="09:01")
                self.put("merger", 1, security="AAA", into="BBB", ratio=[1, 1], each=first*M)
                self.put("merger", 2, security="CCC", into="BBB", ratio=[1, 1], each=second*M)
                self.close(3, BBB=100)
                self.assertEqual([d["security"] for d in self.book(3)["doubts"]], asked)

    def test_cash_takeovers_use_the_same_limits(self):
        """Thena's second check of 23 December. A takeover far below the last price was never questioned."""
        for each, asked, noted in ((0, True, False), (1, True, False), (60, True, False), (61, False, True), (100, False, False), (130, False, False), (169, False, True), (170, True, False), (300, True, False)):
            with self.subTest(each=each):
                self.setUp()
                self.hold(100)
                deal = self.put("takeover", 1, security="AAA", each=each*M)
                b = self.book(1)
                self.assertEqual((bool(b["doubts"]), bool(b["checks"]), b["complete"], b["holdings"]), (asked, noted, not asked, {}))
                self.same(b, equity=5000+50*each)                                                              # Shown, never changed.
                if asked:
                    d, = b["doubts"]
                    self.assertEqual((d["id"], d["security"], d["before"], d["after"], d["now"]), (deal, "AAA", 100, each, ()))
                    self.assertIn(f"AAA was bought for cash and went from 100.00 to {each:.2f}", bl.question(d))
                    self.put("confirm", 1, 2, security="AAA", of=deal)
                    self.same(self.book(1), complete=True, doubts=())
                    self.put("takeover", 1, 3, security="AAA", each=59*M, replaces=deal)
                    self.assertFalse(self.book(1)["complete"])                                                 # New terms, new check.

    def test_the_same_money_in_new_share_units_is_not_paid_again(self):
        """Thena's second check of 23 December. USD 1 on 10 shares came back as USD 0.50 on 20 shares."""
        def held(*steps, each=M, **more):
            self.setUp()
            self.start()
            self.order(0, "buy", "AAA", 10, 100)
            self.close(0, AAA=100)
            self.log = bl.add(self.log, dict(self.event("dividend", 1, security="AAA", each=each, **more), evidence="first notice"))
            for n, (kind, terms) in enumerate(steps, 2):
                self.put(kind, n, **terms)
        split = lambda s, *r: ("split", dict(security=s, ratio=list(r)))
        merge = lambda a, b, *r: ("merger", dict(security=a, into=b, ratio=list(r), each=0))
        for steps, name, same, other in (((split("AAA", 2, 1),), "AAA", (M//2, M), (M//4, 2*M)), ((split("AAA", 1, 5),), "AAA", (5*M, M), (4_990_000,)), ((merge("AAA", "BBB", 2, 1), merge("BBB", "CCC", 1, 1)), "CCC", (M//2, M), (M//4,)),
                                         ((merge("AAA", "BBB", 2, 1), split("BBB", 3, 1), merge("BBB", "CCC", 1, 4)), "CCC", (M, M//2, 166_667, 170_000, 666_667, 666_700, 670_000), (660_000, 666_000, 680_000)),
                                         ((merge("AAA", "BBB", 3, 1),), "BBB", (333_333, 333_300, 333_000, 330_000), (333_334, 334_000, 340_000, 332_000))):
            for each in (*same, *other):
                with self.subTest(steps=len(steps), name=name, each=each):
                    held(*steps)
                    again = lambda **more: self.put("dividend", 6, security=name, each=each, **more)
                    if each in same:
                        with self.assertRaisesRegex(ValueError, "recorded twice"):
                            again()
                        with self.assertRaisesRegex(ValueError, "recorded twice"):
                            again(ref="TWO")                                                                   # The first one has no reference.
                        held(*steps, ref="ONE")
                        with self.assertRaisesRegex(ValueError, "recorded twice"):
                            again()
                        again(ref="TWO")                                                                       # Two references and two notices are two payouts.
                    else:
                        again()
                    shares = self.book(6)["holdings"][name]["shares"]
                    self.assertEqual(self.book(6)["dividends"], 10+shares*F(each, M))

    def test_rounding_goes_to_whole_cents_and_no_further(self):
        for each, amount, same in ((333_333, F(M, 3), True), (330_000, F(M, 3), True), (300_000, F(M, 3), False), (M, F(4*M, 3), False), (M, F(M), True), (1_005_000, F(1_005_400), True), (1_010_000, F(1_005_000), True), (1_010_000, F(1_004_999), False)):
            with self.subTest(each=each, amount=amount):
                self.assertEqual(bl.restated(each, amount), same)

    def test_the_buyers_own_payouts_are_kept_through_a_merger(self):
        self.merged([10, 1])                                                                                   # Day 1. Both books hold BBB now.
        self.put("dividend", 2, security="BBB", each=M)
        self.order(2, "buy", "OLD", 1, 100)
        self.put("merger", 3, security="OLD", into="BBB", ratio=[10, 1], each=0)
        with self.assertRaisesRegex(ValueError, "recorded twice"):
            self.put("dividend", 4, security="BBB", each=M)

    def test_restating_a_payout_never_changes_the_window_or_the_share(self):
        self.start()
        self.order(0, "buy", "AAA", 10, 100)
        self.order(0, "buy", "ZZZ", 10, 50, at="09:01")
        self.close(0, AAA=100, ZZZ=50)
        self.put("dividend", 1, security="AAA", each=M)
        self.put("split", 2, security="AAA", ratio=[2, 1])
        self.put("dividend", 3, security="ZZZ", each=M//2)                                                     # Another company.
        with self.assertRaisesRegex(ValueError, "recorded twice"):
            self.put("dividend", 10, security="AAA", each=M//2)
        self.put("dividend", 11, security="AAA", each=M//2)                                                    # Ten sessions on.
        self.assertEqual(self.book(11)["dividends"], 25)

    def merged(self, ratio, each=0, into=10):
        """One AAA worth 100 becomes `ratio` BBB, which already trades at `into`."""
        self.setUp()
        self.start("other")
        self.start()
        self.order(0, "buy", "AAA", 10, 100)
        self.order(0, "buy", "BBB", 10, into, "other")
        self.close(0, AAA=100, BBB=into)
        deal = self.put("merger", 1, security="AAA", into="BBB", ratio=ratio, each=each)
        self.close(1, BBB=into)
        return deal

    def test_merger_terms_are_checked_when_the_new_share_already_has_a_price(self):
        """Thena's check of 23 December. One for one into a share worth a tenth showed a clean 90% loss."""
        deal = self.merged([1, 1])
        b = self.book(1)
        d, = b["doubts"]
        self.assertEqual((d["id"], d["security"], d["into"], d["before"], d["after"], d["hint"]), (deal, "AAA", "BBB", 100, 10, "10-for-1 split"))
        self.same(b, complete=False, market=0, provisional=100, equity=9100)
        self.assertIn("AAA became BBB and went from 100.00 to 10.00", bl.question(d))
        self.assertTrue(self.book(1, "other")["complete"])                                                     # It held BBB all along.
        self.put("confirm", 1, 2, security="AAA", of=deal)
        self.same(self.book(1), complete=True, doubts=(), equity=9100)
        self.put("merger", 1, 3, security="AAA", into="BBB", ratio=[2, 1], each=0, replaces=deal)              # New terms need their own check.
        self.assertEqual(self.book(1)["doubts"][0]["after"], 20)

    def test_fair_merger_terms_pass_and_the_limits_are_the_same(self):
        for ratio, each, worth, asked, noted in (([10, 1], 0, 100, False, False), ([5, 1], 50*M, 100, False, False), ([1, 1], 90*M, 100, False, False), ([13, 1], 0, 130, False, False),
                                                 ([6, 1], 0, 60, True, False), ([1, 1], 50*M, 60, True, False), ([17, 1], 0, 170, True, False),
                                                 ([6, 1], M, 61, False, True), ([169, 10], 0, 169, False, True)):       # Just inside, and near a split, so only pointed out.
            with self.subTest(ratio=ratio, each=each):
                self.merged(ratio, each)
                b = self.book(1)
                self.assertEqual((bool(b["doubts"]), bool(b["checks"]), b["complete"]), (asked, noted, not asked))
                self.assertEqual([d["after"] for d in (*b["doubts"], *b["checks"])], [worth] if asked or noted else [])

    def test_a_payout_reference_counts_once_for_every_share_and_spelling(self):
        self.merged([10, 1])
        paid = self.put("dividend", 2, security="BBB", each=M, ref="PAY-1")
        for security, ref, text in (("BBB", "PAY-1", "repeats the reference"), ("CCC", "PAY-1", "repeats the reference"), ("BBB", "pay-1", "repeats the reference"),
                                    ("BBB", "PAY-1 ", "missing a name"), ("BBB", "PAY 1", "no spaces"), ("BBB", "PAY-1\u200b", "no spaces"), ("BBB", "", "missing a name")):
            with self.subTest(security=security, ref=ref), self.assertRaisesRegex(ValueError, text):
                self.put("dividend", 3, security=security, each=2*M, ref=ref)
        self.put("dividend", 3, security="CCC", each=M, ref="PAY-2")                                           # Another share's own payout.
        self.log = bl.add(self.log, dict(self.event("dividend", 3, security="BBB", each=M, ref="PAY-3"), evidence="its own notice"))
        self.assertEqual(self.book(3)["dividends"], 200)
        self.put("dividend", 2, 4, security="BBB", each=3*M, ref="PAY-1", replaces=paid)                       # A correction keeps its reference.
        self.assertEqual(self.book(3)["dividends"], 400)

    def test_a_payout_is_not_paid_again_under_the_new_name(self):
        def held(**more):
            self.setUp()
            self.start()
            self.order(0, "buy", "AAA", 10, 100)
            self.close(0, AAA=100)
            self.log = bl.add(self.log, dict(self.event("dividend", 1, security="AAA", each=M, **more), evidence="first notice"))
            self.put("merger", 2, security="AAA", into="BBB", ratio=[1, 1], each=0)
            self.put("merger", 3, security="BBB", into="CCC", ratio=[1, 1], each=0)
        again = lambda day=4, **more: self.put("dividend", day, security="CCC", **dict(dict(each=M), **more))
        held(ref="ONE")
        with self.assertRaisesRegex(ValueError, "already used for AAA"):
            again(ref="one")
        with self.assertRaisesRegex(ValueError, "recorded twice"):                                             # No reference, so it may be the same one.
            again()
        again(ref="TWO")
        self.assertEqual(self.book(4)["dividends"], 20)                                                        # A real second payout still counts.
        held()
        with self.assertRaisesRegex(ValueError, "recorded twice"):
            again(ref="TWO")                                                                                   # The first one has no reference to compare.
        again(each=2*M)
        held()
        again(day=11)                                                                                          # Ten sessions on.

    def test_a_spin_off_is_judged_by_what_both_shares_are_worth(self):
        """How the old value divides is not on record, but the total is. A 72% loss used to pass here without a word."""
        for ratio, old, new, worth, asked, noted in (([1, 1], 20, 8, 28, True, False), ([1, 1], 60, 40, 100, False, False), ([1, 4], 80, 80, 100, False, False), ([1, 1], 50, 10, 60, True, False), ([1, 1], 50, 11, 61, False, True), ([3, 1], 50, 40, 170, True, False), ([3, 1], 10, 53, 169, False, True)):
            with self.subTest(ratio=ratio, old=old, new=new):
                self.setUp()
                self.hold(100)
                spin = self.put("spin", 1, security="AAA", ratio=ratio, into="NEW")
                self.close(1, AAA=old)
                self.assertEqual((self.book(1)["doubts"], self.book(1)["checks"]), ((), ()))                    # Not before both have traded.
                self.close(2, NEW=new, AAA=old)
                b = self.book(2)
                self.assertEqual((bool(b["doubts"]), bool(b["checks"]), b["complete"]), (asked, noted, not asked))
                self.same(b, equity=5000+50*worth)
                if asked:
                    d, = b["doubts"]
                    self.assertEqual((d["id"], d["security"], d["day"], d["before"], d["after"]), (spin, "AAA", DAYS[2], 100, worth))
                    self.assertIn(f"AAA with its spin-off went from 100.00 to {worth:.2f}", bl.question(d))
                    self.put("confirm", 2, security="AAA", of=spin)
                    self.same(self.book(2), complete=True, doubts=())
        self.setUp()
        self.hold(100)
        self.put("spin", 1, security="AAA", ratio=[1, 1], into="NEW")
        self.put("split", 2, security="AAA", ratio=[2, 1])                                                     # 100 was one old share, now two of 30 and a new one of 40.
        self.close(3, AAA=30, NEW=40)
        self.same(self.book(3), complete=True, doubts=(), equity=10_000)

    def test_selling_at_the_odd_price_does_not_clear_the_doubt(self):
        self.start("other")
        self.start()
        self.order(0, "buy", "AAA", 50, 100)
        self.close(0, AAA=100)
        self.order(1, "sell", "AAA", 50, 10)
        self.close(1, AAA=10)
        self.assertEqual(self.book(1)["holdings"], {})
        self.assertFalse(self.book(1)["complete"])                                                             # The realised loss is still in doubt.
        self.assertTrue(self.book(1, "other")["complete"])                                                     # A strategy that never held it is not.
        event = self.log[-2]["id"]
        self.put("confirm", 1, security="AAA", of=event)
        self.same(self.book(1), complete=True, realised=-4500)

    def test_a_book_that_does_not_balance_is_never_shown(self):
        real = bl.Book.add
        with mock.patch.object(bl.Book, "add", lambda b, s, n, cost: real(b, s, n, cost+F(1, 100))), self.assertRaisesRegex(ArithmeticError, "does not balance"):
            bl.Calculation(bl.example())

    def test_demo(self):
        with redirect_stdout(StringIO()) as out:
            self.assertEqual(bl.main(["--demo"]), 0)
        self.assertIn("10,198.00", out.getvalue())


def second(log):
    """Equity worked out another way: money in and out, plus final shares at final prices. No costs or results are used."""
    cash, shares, owed, last = {}, {}, {}, {}
    def move(s, f):
        for k in [k for k in shares if k[1] == s]:
            f(k)
    for e in sorted(log, key=bl._place):
        s, each = e.get("security"), F(e.get("each", 0), M)
        n, a = e.get("strategy"), F(e.get("amount", 0), 100)
        if e["kind"] in ("deposit", "withdrawal", "fee", "funding"):
            cash[n] = cash.get(n, 0)+(a if e["kind"] == "deposit" else -a)
        elif e["kind"] == "order" and e["outcome"] == "filled":
            sign = 1 if e["side"] == "buy" else -1
            shares[n, s] = shares.get((n, s), 0)+sign*F(*e["shares"])
            cash[n] -= sign*F(*e["shares"])*F(e["price"], M)+F(e["fee"], 100)
        elif e["kind"] == "price":
            last[s] = F(e["price"], M)
        elif e["kind"] == "split":
            move(s, lambda k: shares.update({k: shares[k]*F(*e["ratio"])}))
        elif e["kind"] == "spin":
            move(s, lambda k: shares.update({(k[0], e["into"]): shares.get((k[0], e["into"]), 0)+shares[k]*F(*e["ratio"])}))
        elif e["kind"] in ("dividend", "merger", "takeover"):
            for k in [k for k in shares if k[1] == s]:
                owed[k[0]] = owed.get(k[0], 0)+shares[k]*each          # Paid or not, it belongs to the strategy.
                if e["kind"] == "merger":
                    shares[k[0], e["into"]] = shares.get((k[0], e["into"]), 0)+shares[k]*F(*e["ratio"])
                if e["kind"] != "dividend":
                    del shares[k]
    return {n: cash[n]+owed.get(n, 0)+sum(q*last[s] for (m, s), q in shares.items() if m == n and q) for n in cash}


def invented(seed):
    """A random but valid history for two strategies, ending with a real price for everything."""
    r, log, n = random.Random(seed), [], 0
    prices, dead, owed, fresh = {s: r.randint(5, 200)*M for s in "ABCD"}, set(), [], 0
    def put(kind, day, **more):
        nonlocal log, n
        n += 1
        e = dict(id=f"E{n:04}", kind=kind, day=DAYS[day], recorded=DAYS[day], evidence="invented", **more)
        log = bl.add(log, e)
        return e["id"]
    for name in "xy":
        put("open", 0, strategy=name, reuse_proceeds=r.random() < .5)
        put("deposit", 0, strategy=name, amount=r.randint(100_000, 5_000_000))
    for day in range(6):
        live = sorted(set(prices)-dead)
        if day:
            tied = {s for w, (p, *_) in bl.Calculation(log).waiting.items() for s in (w, p)}
            used = set()
            for s in r.sample([x for x in live if x not in tied], min(len(live)-len(tied)-1, r.randint(0, 2))) if len(live)-len(tied) > 3 else ():
                if s in used:                                                # One company event per share per day.
                    continue
                used.add(s)
                kind, ratio = r.choice(("dividend", "split", "spin", "merger", "takeover")), [r.randint(1, 5), r.randint(1, 5)]
                held = any(s in b.shares for b in bl.Calculation(log).books.values())
                if kind == "dividend":
                    each = r.randint(1, 2*M)
                    key = put(kind, day, security=s, each=each)
                    prices[s] = max(1, prices[s]-each)
                elif kind == "split":
                    put(kind, day, security=s, ratio=ratio)
                    prices[s] = max(1, prices[s]*ratio[1]//ratio[0])                  # The market price moves with the split.
                    continue
                elif kind == "spin":
                    fresh += 1
                    prices[f"N{fresh}"] = r.randint(1, 50)*M
                    put(kind, day, security=s, ratio=ratio, into=f"N{fresh}")
                    continue
                elif kind == "merger":
                    into, each = r.choice([x for x in live if x != s and x not in dead | tied | used]), r.choice((0, r.randint(1, 20*M)))
                    key = put(kind, day, security=s, ratio=ratio, into=into, each=each)
                    dead.add(s)
                    used.add(into)
                else:
                    each = r.randint(1, 100*M)
                    key = put(kind, day, security=s, each=each)
                    dead.add(s)
                if held and each and r.random() < .7:
                    owed.append((key, each))
        if owed and r.random() < .5:
            key, each = owed.pop(0)
            put("payment", day, of=key, each=each)
        for minute in range(r.randint(0, 4)):
            name, state = r.choice("xy"), bl.Calculation(log)
            tied = {s for w, (p, *_) in state.waiting.items() for s in (w, p)}
            held = [s for s in state.books[name].shares if s not in tied]
            side = r.choice(("buy", "sell")) if held else "buy"
            pool = held if side == "sell" else [s for s in sorted(set(prices)-dead) if s not in tied]
            if not pool:
                continue
            s = r.choice(pool)
            q = state.books[name].shares[s]*F(r.randint(1, 4), 4) if side == "sell" else F(r.randint(1, 200), r.randint(1, 3))
            put("order", day, strategy=name, security=s, side=side, shares=[q.numerator, q.denominator], price=prices[s], fee=r.randint(0, 500),
                decided=f"{DAYS[day]}T10:{minute:02}-05:00", settles=DAYS[day+1])
        if r.random() < .3:
            put(r.choice(("fee", "funding")), day, strategy=r.choice("xy"), amount=r.randint(1, 900))
        for s in sorted(set(prices)-dead):
            prices[s] = max(1, prices[s]*r.randint(90, 110)//100)
            if day == 5 or r.random() < .8:
                put("price", day, security=s, price=prices[s])
    return log


class RandomBooks(unittest.TestCase):
    def test_20_random_histories_balance_in_two_calculations(self):
        """The full 10,000 run with BOOK_RUNS=10000. A fixed sample runs every time."""
        kinds = set()
        for seed in range(int(os.environ.get("BOOK_FIRST", 0)), int(os.environ.get("BOOK_FIRST", 0))+int(os.environ.get("BOOK_RUNS", 150))):
            with self.subTest(seed=seed):
                log = invented(seed)
                kinds |= {e["kind"] for e in log} | {e.get("outcome") for e in log}
                books = bl.Calculation(log).days[DAYS[5]]
                # The generator does not make merger terms fair, so any of them can be questioned. Nothing else is.
                for d in {d["id"]: d for b in books.values() for d in b["doubts"]}.values():
                    self.assertIn(d["security"], {e["security"] for e in log if e["kind"] in ("merger", "takeover", "spin")})
                    log = bl.add(log, dict(id="C-"+d["id"], kind="confirm", day=d["day"], recorded=DAYS[5], evidence="invented check", security=d["security"], of=d["id"]))
                books = bl.Calculation(log).days[DAYS[5]]
                self.assertTrue(all(b["complete"] for b in books.values()))
                self.assertEqual({n: b["equity"] for n, b in books.items()}, second(log))
        self.assertLessEqual({"spin", "merger", "takeover", "split", "dividend", "payment", "CAPACITY", "filled"}, kinds)


if __name__ == "__main__":
    unittest.main()

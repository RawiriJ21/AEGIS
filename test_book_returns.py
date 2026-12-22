"""M4 acceptance tests from BOOK_DESIGN.md. Invented data only."""
from contextlib import redirect_stdout
from fractions import Fraction as F
from io import StringIO
import random
import unittest

import book_ledger as bl
import book_returns as br
from test_book_ledger import Case, DAYS, M


def path(*equity, flows=None):
    """One session after another, funded with 100 on the first unless told otherwise."""
    flows = flows or {}
    return [(DAYS[n], None if e is None else F(e), F(flows.get(n, 100 if n == 0 else 0))) for n, e in enumerate(equity)]


def units(rows):
    """The same growth by a different method: money buys or sells units at the last unit value, as a fund does."""
    held, unit = F(0), F(1)
    for _, value, flow in rows:
        held += flow/unit
        unit = value/held
    return unit-1


class Returns(Case):
    def test_7_money_added_does_not_count_as_return(self):
        self.start()
        self.order(0, "buy", "AAA", 100, 100)
        self.close(0, AAA=100)
        self.close(1, AAA=110)
        self.put("deposit", 2, strategy="s", amount=1_100_000)
        self.order(2, "buy", "AAA", 100, 110)
        self.close(2, AAA=99)
        calc = bl.Calculation(self.log)
        got, b = br.chain(br.series(calc, "s")), calc.days[DAYS[2]]["s"]
        self.assertEqual((got["total"], b["equity"]-b["deposits"]), (F(-1, 100), -1200))

    def test_the_same_growth_from_fund_units(self):
        r = random.Random(7)
        for _ in range(300):
            value, rows = F(0), []
            for n in range(12):
                flow = F(r.randint(100, 900)) if n == 0 else r.choice((F(0), F(r.randint(1, 500)), -value*F(r.randint(1, 90), 100)))
                value = (value+flow)*F(r.randint(90, 112), 100)
                rows.append((DAYS[n], value, flow))
            self.assertEqual(br.chain(rows)["total"], units(rows))

    def test_16_stale_days_never_become_zero_returns(self):
        self.start()
        self.order(0, "buy", "AAA", 50, 100)
        for day in range(8):
            self.close(day, OTHER=5, **({} if day in (2, 3, 4) else dict(AAA=(100, 104, 0, 0, 0, 80, 84, 80)[day])))
        got = br.chain(br.series(bl.Calculation(self.log), "s"))
        self.assertEqual([d for d, _ in got["single"]], [DAYS[n] for n in (0, 1, 6, 7)])             # Not the first day back.
        self.assertEqual(got["spans"], [(DAYS[2], DAYS[5], F(9000, 10200)-1)])
        self.assertEqual((got["total"], got["left_out"]), (F(-1, 10), 4))                            # Still in the total.
        self.assertNotIn(0, [r for d, r in got["single"] if d != DAYS[0]])

    def test_a_session_with_no_records_is_missing_unless_only_cash_is_held(self):
        self.start()
        self.close(3, OTHER=5)
        self.order(4, "buy", "AAA", 10, 100)
        self.close(4, AAA=100)
        self.close(6, AAA=101)
        rows = br.series(bl.Calculation(self.log), "s")
        self.assertEqual([e for _, e, _ in rows], [10000]*5+[None, 10010])
        self.assertEqual([d for d, *_ in rows], DAYS[:7])

    def test_money_moving_while_the_value_is_unknown_withholds_the_total(self):
        got = br.chain(path(100, None, None, 210, 231, flows={0: 100, 2: 100}))
        self.assertIsNone(got["total"])
        self.assertIn(DAYS[2], got["reason"])
        self.assertEqual(got["through"], DAYS[0])
        self.assertEqual(got["single"][-1], (DAYS[4], F(1, 10)))                                      # Later days are still real.
        first = br.chain(path(100, None, 220, flows={0: 100, 1: 100}))                               # Arrived when the last value was real.
        self.assertEqual(first["total"], F(1, 10))

    def test_losing_everything_and_an_unfinished_gap(self):
        self.assertEqual(br.chain(path(100, 0, 0))["total"], -1)
        self.assertEqual(br.fall(br.chain(path(100, 0, 0))["points"])["worst"], -1)
        got = br.chain(path(100, 110, None))
        self.assertEqual((got["total"], got["through"]), (F(1, 10), DAYS[1]))
        self.assertIsNone(br.chain(path(None, None))["total"])
        debt = br.chain(path(0, -5, flows={0: 0}))
        self.assertIsNone(debt["total"])
        self.assertIn("nothing invested", debt["reason"])

    def test_a_strategy_taken_out_and_funded_again(self):
        got = br.chain(path(110, 0, 50, 55, flows={0: 100, 1: -110, 2: 50}))
        self.assertEqual(got["total"], F(21, 100))


class Falls(unittest.TestCase):
    def fall(self, *equity):
        return br.fall(br.chain(path(*equity))["points"])

    def test_8_worst_fall_and_recovery(self):
        got = self.fall(100, 110, 99, F("104.5"), 110, 121)
        self.assertEqual((got["worst"], got["underwater"], got["recovery"], got["open"]), (F(-1, 10), 3, 2, False))
        self.assertEqual((got["peak"], got["low"], got["back"]), (DAYS[1], DAYS[2], DAYS[4]))
        got = self.fall(95, 90, 99)
        self.assertEqual((got["peak"], got["low"], got["back"]), (None, DAYS[1], None))                 # The start was the high.

    def test_9_first_and_last_values_only(self):
        got = self.fall(100, None, None, None, None, 121)
        self.assertEqual((got["worst"], got["at_least"], got["missing"], got["underwater"]), (None, 0, 4, None))

    def test_still_open_no_fall_and_a_fall_on_the_first_day(self):
        got = self.fall(100, 120, 90, 100)
        self.assertEqual((got["worst"], got["underwater"], got["recovery"], got["open"]), (F(-1, 4), 2, None, True))
        got = self.fall(100, 110)
        self.assertEqual((got["worst"], got["underwater"], got["open"]), (0, None, False))
        self.assertEqual(self.fall(95, 100)["worst"], F(-1, 20))                                      # The starting value counts.

    def test_the_time_starts_at_the_last_high_before_the_fall(self):
        got = self.fall(100, 110, 110, 88, 110)
        self.assertEqual((got["worst"], got["underwater"], got["recovery"]), (F(-1, 5), 2, 1))

    def test_a_brute_force_check(self):
        r = random.Random(3)
        for _ in range(200):
            values = [100, *(r.randint(50, 150) for _ in range(10))]
            want = min(F(b, a)-1 for i, a in enumerate(values) for b in values[i:])
            self.assertEqual(self.fall(*values)["worst"], want)


class Comparison(unittest.TestCase):
    def test_10_paired_gap(self):
        a, b = path(100, 110, F("104.5")), path(100, 106, F("97.52"))
        got = br.paired(a, b, DAYS[:3])
        self.assertEqual((got["first"], got["second"], got["gap"]), (F("0.045"), F("-0.0248"), F("0.035")))
        self.assertEqual(round(float(got["ratio"])*100, 2), 7.16)
        with self.assertRaisesRegex(ValueError, "same dates"):
            br.paired(a, b[:2], DAYS[:3])
        with self.assertRaisesRegex(ValueError, "in order"):
            br.paired(a, b, [DAYS[1], DAYS[0]])

    def test_an_unknown_date_joins_two_periods(self):
        got = br.paired(path(100, None, 121), path(100, 105, 110), DAYS[:3])
        self.assertEqual((got["periods"], got["joined"]), ([(DAYS[0], DAYS[2], F(21, 100), F(1, 10))], 1))
        self.assertEqual(br.paired(path(100, 105, 110), path(100, None, 121), DAYS[:3])["joined"], 1)
        self.assertIsNone(br.paired(path(100, None), path(100, 105), DAYS[:2]))

    def test_a_total_loss_is_not_unknown(self):
        got = br.paired(path(100, 0, 0), path(100, 110, 121), DAYS[:3])
        self.assertEqual([p[2] for p in got["periods"]], [-1, 0])
        self.assertEqual((got["first"], got["ratio"], got["joined"]), (-1, -1, 0))
        self.assertIsNone(br.paired(path(100, 110), path(100, 0), DAYS[:2])["ratio"])


class Trading(Case):
    def test_11_turnover_and_fees(self):
        self.start()
        self.order(0, "buy", "AAA", 30, 100)                                                         # Another strategy's trades do not count.
        self.start("t")
        self.order(0, "buy", "AAA", 20, 100, strategy="t", fee=100)
        self.order(0, "buy", "BBB", 1000, 100, strategy="t", fee=100, at="09:02")                                 # CAPACITY, so not traded.
        self.order(0, "sell", "AAA", 20, 150, strategy="t", fee=150, at="09:03")
        self.close(0, AAA=100)
        got = br.turnover(bl.Calculation(self.log), "t")
        average = 10000+1000-F(5, 2)
        self.assertEqual((got["traded"], got["turnover"], got["cost"]), (5000/average, 2500/average, F(5, 2)))
        self.assertIsNone(br.turnover(bl.Calculation(self.log[:1]), "s"))

    def result(self, name="s"):
        calc = bl.Calculation(self.log)
        rows = br.series(calc, name)
        return br.chain(rows)["total"], br.chain(rows, br.paid(calc, name))["total"]

    def test_flat_prices_with_fees_lose_exactly_the_fees(self):
        self.start()
        self.order(0, "buy", "AAA", 50, 100, fee=1000)
        self.close(0, AAA=100)
        self.put("fee", 1, strategy="s", amount=999)
        self.close(1, AAA=100)
        self.put("funding", 2, strategy="s", amount=1)
        self.close(2, AAA=100)
        self.assertEqual(self.result(), (F(-20, 10_000), 0))
        self.assertIn("costs took 0.20 points · USD 20.00", dict(br.terminal(bl.Calculation(self.log), "s"))["Before costs"])

    def test_costs_across_missing_prices_are_added_back_once(self):
        self.start()
        self.order(0, "buy", "AAA", 50, 100)
        self.close(0, AAA=100)
        self.put("fee", 1, strategy="s", amount=10_000)                                              # No real price that day.
        self.put("fee", 2, strategy="s", amount=10_000)
        self.close(2, AAA=110)
        self.assertEqual(self.result(), (F(300, 10_000), F(500, 10_000)))
        self.close(3, AAA=110)
        self.assertEqual(self.result(), (F(300, 10_000), F(500, 10_000)))

    def test_deposits_and_splits_earn_nothing(self):
        self.start()
        self.order(0, "buy", "AAA", 50, 100)
        self.close(0, AAA=100)
        self.put("deposit", 1, strategy="s", amount=333_300)
        self.put("split", 1, security="AAA", ratio=[3, 1])
        self.put("price", 1, security="AAA", price=100*M//3)
        net, gross = self.result()
        self.assertEqual(net, gross)
        self.assertLess(abs(net), F(1, 10**8))                                                       # A third of USD 100 is not a whole price.
        self.close(2, AAA=40)
        self.assertGreater(self.result()[0], 0)

    def test_an_unexplained_move_is_left_out_and_named(self):
        self.start()
        self.order(0, "buy", "AAA", 100, 100)
        self.close(0, AAA=100)
        self.close(1, AAA=10)
        text = dict(br.terminal(bl.Calculation(self.log), "s"))
        self.assertIn("AAA went from 100.00 to 10.00", text["Check this price"])
        self.assertEqual((text["Return"], text["Days left out"]), (f"+0.00% · through {DAYS[0]}", "1"))
        self.assertIn("provisional", text["Money result"])

    def test_volatility_needs_sixty_real_days(self):
        rows = [(str(n), F(1 if n % 2 else -1, 100)) for n in range(60)]
        self.assertEqual(br.volatility(rows[:59]), (None, "Withheld · 59 of 60"))
        self.assertAlmostEqual(br.volatility(rows)[0], (60*.0001/59*252)**.5, 12)

    def test_the_report_withholds_what_it_cannot_know(self):
        self.start()
        self.order(0, "buy", "AAA", 50, 100)
        self.close(0, AAA=100)
        self.close(1, AAA=90)
        self.close(2, OTHER=1)
        text = dict(br.terminal(bl.Calculation(self.log), "s"))
        self.assertEqual(text["Return"], f"-5.00% · through {DAYS[1]}")
        self.assertIn("provisional", text["Money result"])
        self.assertIn("At least -5.00%", text["Worst fall"])
        self.assertIn("Withheld", text["Volatility"])
        self.assertIn("not approved", text["Sharpe, Sortino"])
        with self.assertRaisesRegex(ValueError, "no days"):
            br.series(bl.Calculation(self.log), "z")

    def test_demo(self):
        with redirect_stdout(StringIO()) as out:
            self.assertEqual(br.main(["--demo"]), 0)
        self.assertIn("+1.98%", out.getvalue())


if __name__ == "__main__":
    unittest.main()

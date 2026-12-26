"""A fictional portfolio, checked by calculations that share nothing with the module. Generated histories only."""
import contextlib
from dataclasses import replace
from datetime import date
from fractions import Fraction as F
import io
from math import prod
import random
import re
from statistics import correlation, covariance, linear_regression, stdev
import unittest

import portfolio_lab as lab
import sessions

BOOK, PAST, NEW = lab.example()


def valued(book):
    """{name: NZD}, by hand."""
    rate = lambda c: book.rate if c == "USD" else 1
    return {h.security: h.quantity*h.price*rate(h.currency) for h in book.holdings}, {c: a*rate(c) for c, a in book.cash}


def path(book, past):
    """The portfolio by day, by valuing every position again instead of adding up weights."""
    shares, cash = valued(book)
    total = sum(shares.values())+sum(cash.values())
    out = []
    for t in range(len(past.market)):
        end = cash.get("NZD", 0)+float(cash.get("USD", 0))*(1+past.dollar[t])
        for h in book.holdings:
            end += float(h.quantity*h.price)*(1+past.shares[h.security][t])*(float(book.rate)*(1+past.dollar[t]) if h.currency == "USD" else 1)
        out.append(float(end)/float(total)-1)
    return out


class Money(unittest.TestCase):
    def test_shares_of_the_whole(self):
        s, (shares, cash) = lab.spread(BOOK), valued(BOOK)
        total = sum(shares.values())+sum(cash.values())
        self.assertEqual((s["total"], total), (total, F(87775)))
        self.assertEqual(s["sector"]["Technology"], (60*150+40*210)*F("1.7")/total)
        self.assertEqual((s["all_cash"], s["abroad"]), ((18000+6000*F("1.7"))/total, F("1.7")*(9000+8400+5600+4750+6000)/total))
        self.assertEqual(sum(s["sector"].values())+s["all_cash"], 1)
        self.assertEqual(s["equal"], sum(shares.values())**2/sum(v*v for v in shares.values()))

    def test_two_classes_of_one_company_count_together(self):
        twin = replace(BOOK.holdings[0], security="CHIP.B")
        s = lab.spread(replace(BOOK, holdings=(*BOOK.holdings, twin)))
        self.assertEqual(s["issuer"]["Chip Works"], 2*9000*F("1.7")/(87775+9000*F("1.7")))
        self.assertTrue(lab.spread(replace(BOOK, holdings=(replace(BOOK.holdings[0], issuer=None),)))["at_most"])

    def test_what_cannot_be_a_portfolio(self):
        h = BOOK.holdings[0]
        for more in (dict(holdings=(h, h)), dict(holdings=(replace(h, currency="EUR"),)), dict(cash=(("EUR", F(1)),)), dict(cash=(("NZD", F(-1)),)), dict(cash=(("NZD", F(1)), ("NZD", F(1)))), dict(holdings=(replace(h, quantity=F(-1)),)), dict(holdings=(replace(h, price=1.5),)), dict(rate=F(0)), dict(holdings=(), cash=())):
            with self.subTest(more), self.assertRaises(ValueError):
                replace(BOOK, **more)

    def test_over_and_under_a_chosen_allocation(self):
        odd = replace(BOOK, holdings=(*BOOK.holdings[:-1], replace(BOOK.holdings[-1], sector=None)))
        got = lab.against(odd, {"Technology": F(1, 4), "Energy": F(1, 4), "Cash": F(1, 2)})
        self.assertEqual(got["Energy"], (0, F(1, 4), F(-1, 4), F(-87775, 4)))
        self.assertEqual(got["Technology"][3], 17400*F("1.7")-F(87775, 4))
        self.assertEqual(got["Unknown"][3], 12400)
        self.assertEqual((sum(x[2] for x in got.values()), sum(x[3] for x in got.values())), (0, 0))
        for bad in ({"Cash": F(1, 2)}, {"Cash": 1.0}, {"Cash": F(3, 2), "Energy": F(-1, 2)}):
            with self.assertRaises(ValueError):
                lab.against(BOOK, bad)


class Moves(unittest.TestCase):
    def test_the_swing_and_its_parts(self):
        r, days = lab.risk(BOOK, PAST), path(BOOK, PAST)
        self.assertAlmostEqual(r["swing"], stdev(days), 12)
        self.assertAlmostEqual(sum(r["parts"].values()), r["swing"], 12)
        self.assertAlmostEqual(sum(r["share"].values()), 1, 10)
        self.assertAlmostEqual(r["halves"][1], stdev(days[250:]), 12)
        self.assertGreater(r["all_together"], r["swing"])
        for got, want in zip(r["whole"], days):
            self.assertAlmostEqual(got, want, 12)

    def test_one_more_percent(self):
        """Move a tenth of a percent of the portfolio from NZD cash into the share, and value everything again."""
        r, step = lab.risk(BOOK, PAST), F(1, 1000)
        for h in BOOK.holdings:
            with self.subTest(h.security):
                rate = BOOK.rate if h.currency == "USD" else 1
                more = replace(BOOK, holdings=tuple(replace(x, quantity=x.quantity+step*87775/rate/x.price) if x is h else x for x in BOOK.holdings), cash=(("NZD", 18000-step*87775), BOOK.cash[1]))
                self.assertAlmostEqual((stdev(path(more, PAST))-stdev(path(BOOK, PAST)))*10, r["next"][h.security], 6)

    def test_beta_and_the_market(self):
        r = lab.risk(BOOK, PAST)
        for k in PAST.shares:
            if k in r["beta"]:
                self.assertAlmostEqual(r["beta"][k], linear_regression(PAST.market, PAST.shares[k]).slope, 10)
        shares, _ = valued(BOOK)
        local = [sum(float(v)/87775*PAST.shares[k][t] for k, v in shares.items()) for t in range(500)]
        self.assertAlmostEqual(r["portfolio_beta"], linear_regression(PAST.market, local).slope, 10)
        self.assertAlmostEqual(r["market_share"], correlation(PAST.market, local)**2, 10)
        top, a, b = r["pairs"][0]
        nzd = lambda k: [(1+x)*(1+d)-1 for x, d in zip(PAST.shares[k], PAST.dollar)]
        self.assertAlmostEqual(top, correlation(nzd(a), nzd(b)), 10)
        self.assertEqual({a, b}, {"CHIP", "CLOUD"})

    def test_a_share_that_moves_against_the_rest_lowers_the_risk(self):
        against = tuple(-x for x in PAST.shares["CHIP"])
        past = replace(PAST, shares=dict(PAST.shares, HEDGE=against))
        r = lab.risk(lab.change(BOOK, "HEDGE", 10, 0, lab.Holding("HEDGE", F(1), F(100), "USD", "Hedge", "Other")), past)
        self.assertLess(r["parts"]["HEDGE"], 0)

    def test_no_figure_without_enough_history(self):
        short = lab.History({k: v[:119] for k, v in PAST.shares.items()}, PAST.market[:119], PAST.dollar[:119])
        for past, words in ((short, "120 days"), (replace(PAST, shares={k: v for k, v in PAST.shares.items() if k != "BANK"}), "No history for BANK")):
            r = lab.risk(BOOK, past)
            self.assertEqual(list(r), ["withheld"])
            self.assertIn(words, r["withheld"])
            self.assertIsNone(dict((k, a) for k, a, _ in lab.compare(BOOK, BOOK, past))["Daily swing"])
        self.assertIn("No holdings", lab.risk(replace(BOOK, holdings=()), PAST)["withheld"])
        for bad in (dict(dollar=PAST.dollar[1:]), dict(market=(None, *PAST.market[1:])), dict(market=(float("nan"), *PAST.market[1:]))):
            with self.assertRaises(ValueError):
                replace(PAST, **bad)

    def test_the_worst_stretch(self):
        days = path(BOOK, PAST)
        got = lab.windows(days)
        for n in (1, 5, 20):
            runs = [prod(1+x for x in days[i:i+n])-1 for i in range(501-n)]
            self.assertAlmostEqual(got["stretch"][n][0], min(runs), 12)
            self.assertAlmostEqual(got["stretch"][n][1], max(runs), 12)
        self.assertEqual(lab.windows([0.0]*30+[-0.5])["stretch"][1], (-0.5, 0.0))           # The last day counts.
        self.assertAlmostEqual(got["tail"][0], sum(sorted(days)[:25])/25, 12)


    def test_only_a_figure_without_meaning_is_left_out(self):
        """Found by Thena on 26 December 2026: both of these divided by zero."""
        book = lab.Portfolio((lab.Holding("X", F(10), F(10), "USD", "X", "S"),), (("NZD", F(100)), ("USD", F(50))), F(2))
        move, still = tuple((-1)**i*0.01 for i in range(120)), (0.0,)*120
        flat = lab.risk(book, lab.History({"X": move}, still, still))
        self.assertEqual((flat["withheld"], flat["beta"], flat["portfolio_beta"], flat["market_share"]), (None, {"X": None}, None, None))
        self.assertAlmostEqual(flat["swing"], stdev(move)/2)
        self.assertEqual(len(flat["undefined"]), 1)
        dollar = lab.risk(book, lab.History({"X": still}, move, move))
        self.assertEqual((dollar["withheld"], dollar["portfolio_beta"], dollar["market_share"]), (None, 0, None))
        self.assertAlmostEqual(dollar["swing"], stdev(move)*0.75)                     # 300 of 400 NZD are in US dollars.
        self.assertAlmostEqual(sum(dollar["share"].values()), 1)
        self.assertIn("does not move", lab.risk(book, lab.History({"X": still}, still, still))["withheld"])
        both = lab.risk(book, lab.History({"X": move}, move, still))
        self.assertAlmostEqual(both["portfolio_beta"], 0.5)
        self.assertEqual(both["undefined"], [])
        table = {k: a for k, a, _ in lab.compare(book, book, lab.History({"X": move}, still, still))}
        self.assertIsNone(table["Market reaction"])
        self.assertIsNotNone(table["Daily swing"])
        self.assertEqual(book.total()-lab.change(book, "X", 1, 10).total(), F(2, 100))

    def test_an_nz_day_knows_only_us_sessions_that_have_ended(self):
        d = date
        us = {x: 0.01 for x in sessions.DAYS if d(2025, 2, 1) < x < d(2025, 3, 20)}
        us[d(2025, 3, 10)] = -0.5                                                      # A Monday in New York ends on Tuesday morning in Auckland.
        got = lab.on_nz_days([d(2025, 3, 7), d(2025, 3, 10), d(2025, 3, 11), d(2025, 3, 12)], us)
        for a, b in zip(got, (0.01, -0.5, 0.01), strict=True):                        # Monday in Auckland knows Friday in New York.
            self.assertAlmostEqual(a, b)
        self.assertAlmostEqual(lab.on_nz_days([d(2025, 3, 3), d(2025, 3, 6)], us)[0], 1.01**3-1)     # An NZ holiday brings three sessions together.
        self.assertEqual(lab.on_nz_days([d(2025, 2, 17), d(2025, 2, 18)], us), [0.0])                # Presidents' Day.
        for bad in ([d(2025, 3, 10)], [d(2025, 3, 11), d(2025, 3, 10)], [d(2025, 4, 10), d(2025, 4, 14)]):
            with self.assertRaises(ValueError):
                lab.on_nz_days(bad, us)

    def test_the_wrong_day_hides_the_reaction_of_an_nz_share(self):
        rng, days = random.Random(5), [x for x in sessions.DAYS if date(2023, 1, 1) < x < date(2025, 1, 1)]
        us = {x: rng.gauss(0, 0.01) for x in days}
        nz = [x for x in days if x.weekday() < 5][30:-30]
        known = lab.on_nz_days(nz, us)
        share = [0.8*m+rng.gauss(0, 0.004) for m in known]
        self.assertAlmostEqual(linear_regression(known, share).slope, 0.8, 1)
        same_date = [us[x] for x in nz[1:]]
        self.assertLess(abs(linear_regression(same_date, share).slope), 0.15)          # Matching by calendar date finds almost nothing.
        self.assertAlmostEqual(linear_regression(lab.by_week(nz[1:], known), lab.by_week(nz[1:], share)).slope, 0.8, 1)
        self.assertGreater(linear_regression(lab.by_week(nz[1:], same_date), lab.by_week(nz[1:], share)).slope, 0.4)
        self.assertEqual(lab.by_week([date(2024, 12, 30), date(2025, 1, 2), date(2025, 1, 6)], [0.1, 0.1, 0.5]), [1.1*1.1-1, 0.5])


class WhatIf(unittest.TestCase):
    def after(self, book, moves, dollar):
        shares, cash = valued(book)
        end = sum(v*(1+moves.get(h.security, 0))*(1+(dollar if h.currency == "USD" else 0)) for h, v in zip(book.holdings, shares.values()))+cash["NZD"]+cash["USD"]*(1+dollar)
        return end/(sum(shares.values())+sum(cash.values()))-1

    def test_each_case_against_a_new_valuation(self):
        every = {h.security: F(-1, 5) for h in BOOK.holdings}
        self.assertEqual(lab.scenario(BOOK, market=F(-1, 5), dollar=F(1, 10)), (self.after(BOOK, every, F(1, 10)),)*2)
        self.assertEqual(lab.scenario(BOOK, market=0, dollar=F(-1, 10)), (self.after(BOOK, {}, F(-1, 10)),)*2)
        two = {"CHIP": F(-3, 10), "CLOUD": F(-3, 10), "BANK": F(-1, 2)}
        self.assertEqual(lab.scenario(BOOK, sectors={"Technology": F(-3, 10), "Finance": F(-1, 2)}), (self.after(BOOK, two, 0),)*2)
        beta = dict.fromkeys(every, F(2))
        self.assertEqual(lab.scenario(BOOK, market=F(-1, 5), beta=beta), (self.after(BOOK, dict.fromkeys(every, F(-2, 5)), 0),)*2)
        self.assertEqual(lab.scenario(BOOK, market=F(-3, 5), beta=beta), (self.after(BOOK, dict.fromkeys(every, F(-1)), 0),)*2)      # Never below zero.

    def test_an_unknown_sector_gives_a_range(self):
        odd = replace(BOOK, holdings=(replace(BOOK.holdings[0], sector=None), *BOOK.holdings[1:]))
        low, high = lab.scenario(odd, sectors={"Finance": F(-1, 2), "Energy": F(1, 10)})
        bank = {"BANK": F(-1, 2)}
        self.assertEqual((low, high), (self.after(BOOK, dict(bank, CHIP=F(-1, 2)), 0), self.after(BOOK, dict(bank, CHIP=F(1, 10)), 0)))
        for bad in (dict(), dict(market=F(1), sectors={}), dict(market=-0.2), dict(sectors={"Finance": F(-2)}), dict(market=F(-1, 5), beta={}), dict(market=0, dollar=F(-3, 2))):
            with self.assertRaises(ValueError):
                lab.scenario(BOOK, **bad)

    def test_buying_and_selling_move_cash_and_cost(self):
        more = lab.change(BOOK, "POWER", 60, 10, NEW)
        self.assertEqual((dict(more.cash)["USD"], dict(more.cash)["NZD"]), (6000-3300-F("3.3"), 18000))
        self.assertEqual(more.total(), 87775-F("3.3")*F("1.7"))
        less = lab.change(BOOK, "CHIP", -60, 10)
        self.assertEqual((dict(less.cash)["USD"], "CHIP" in less.weights()), (6000+9000-9, False))
        self.assertEqual(lab.change(BOOK, "KIWI", -1000, 0).holdings[-1].quantity, 3000)
        for bad in (("CHIP", -61, 0), ("CHIP", 41, 0), ("CHIP", 0, 0), ("CHIP", 1.5, 0), ("CHIP", 1, -1), ("POWER", 1, 0), ("CHIP", 1, 0, BOOK.holdings[0]), ("OTHER", 1, 0, NEW)):
            with self.subTest(bad), self.assertRaises(ValueError):
                lab.change(BOOK, *bad)

        with self.assertRaisesRegex(ValueError, "hold only 60"):
            lab.change(BOOK, "CHIP", -61, 0)
        with self.assertRaisesRegex(ValueError, "Not enough USD. Short by 150.00"):
            lab.change(BOOK, "CHIP", 41, 0)

    def test_a_lower_loss_is_shown_with_the_lower_gain(self):
        rows = {k: (a, b) for k, a, b in lab.compare(BOOK, lab.change(BOOK, "CHIP", -30, 10), PAST)}
        self.assertGreater(rows["All shares fall 20%"][1], rows["All shares fall 20%"][0])
        self.assertLess(rows["All shares rise 20%"][1], rows["All shares rise 20%"][0])
        self.assertLess(rows["Best 20 days in this history"][1], rows["Best 20 days in this history"][0])
        self.assertLess(rows["Daily swing"][1], rows["Daily swing"][0])

    def test_it_never_advises(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            lab.main(["--demo"])
        self.assertIn("INVENTED PORTFOLIO", out.getvalue())
        self.assertIsNone(re.search(r"\b(should|recommend|you must|too much|reduce your|consider)\b", out.getvalue(), re.I))
        self.assertIn("trade-offs, not advice", out.getvalue())


if __name__ == "__main__":
    unittest.main()

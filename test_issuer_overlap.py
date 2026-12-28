"""Two share classes must draw on one company limit across the simulated account."""
from dataclasses import replace
from fractions import Fraction as F
import unittest

import one_account as oa
from test_core_overlap import fixture, POLICY, books


class Issuer(unittest.TestCase):
    def run_book(self, *, earlier=False, reverse=False, folded=False, doubled=False):
        tape, core, market, dates, i = fixture()
        if not earlier:
            core["AMD"][oa.WARM-1-252][1:5] = [11000, 11100, 10900, 11000]
        assets = tuple(replace(a, issuer="Issuer A" if a.security == "AAPL" or not folded else "ISSUER   A",
                               sector="Tech") if a.security in ("AAPL", "AMD") else a for a in tape.assets)
        days = list(tape.days)
        if earlier:
            old = next(d.signals[0] for d in days if d.signals)
            days = [replace(d, signals=(replace(old, decided=oa.sessions.close(d.day)),) if j == 61 else ())
                    for j, d in enumerate(days)]
        tape = replace(tape, assets=assets[::-1] if reverse else assets, days=tuple(days))
        x = oa.run(tape, core, market, dates, POLICY, oa.Plan(70, costs=2 if doubled else 1))
        self.assertEqual(books(x, tape, core, dates)[:2], (x["navs"][1:], x["cash"]))
        j = 2 if earlier else i
        shares = x["units"][j]
        q = x["trades"]["held"][0]
        exposure = 100*(q+sum(F(shares.get(k, 0), oa.UNIT) for k in ("AAPL", "AMD")))
        self.assertGreater(q, 0)
        self.assertLessEqual(exposure, x["navs"][j]/10)
        return x, shares, q

    def test_swing_first(self):
        _, shares, q = self.run_book()
        self.assertEqual(q, 9)
        self.assertGreater(shares["AMD"], 0)
        self.assertEqual(shares["AAPL"], shares["AMD"])

    def test_core_first(self):
        _, shares, q = self.run_book(earlier=True)
        self.assertEqual(q, 6)
        self.assertNotIn("AAPL", shares)
        self.assertGreater(shares["AMD"], 0)

    def test_issuer_spelling_order_and_double_costs(self):
        a = self.run_book(doubled=True)
        b = self.run_book(reverse=True, folded=True, doubled=True)
        self.assertEqual(a, b)

"""T108. Claude's review of #178. The program was right in these cases, but no test would have noticed if somebody broke them."""
from dataclasses import replace
from fractions import Fraction as F
import unittest

import one_account as oa
from test_core_overlap import POLICY, books, fixture

CAP = F(POLICY.caps[2], 10000)
CLASSES = ("AAPL", "AMD")


def merged(tape, names, issuer=lambda k: "Issuer A", sector=lambda k: "Tech"):
    return replace(tape, assets=tuple(replace(a, issuer=issuer(a.security), sector=sector(a.security)) if a.security in names else a for a in tape.assets))


def priced(tape, core, dates, name, first, cents):
    """`name` costs `cents` from session `first` of the tape on, for both parts of the account."""
    at = {d: i for i, d in enumerate(dates)}
    for d in tape.days[first:]:
        core[name][at[d.day]][1:5] = [cents, cents+1, cents-1, cents]
    v = F(cents, 100)
    return replace(tape, days=tuple(d if j < first else replace(d, bars=tuple(replace(b, opening=v, high=v+F(1, 100), low=v-F(1, 100), close=v) if b.security == name else b for b in d.bars))
                                    for j, d in enumerate(tape.days)))


class Classes(unittest.TestCase):
    def test_two_classes_without_any_swing_trade(self):
        """Prices of 3 and 4,000 USD. Each class alone fits. Together they may only have what one company may have, in equal money."""
        tape, core, market, dates, _ = fixture()
        names = ("AAPL", "AMD", "SOFI")
        for k in names:
            core[k][oa.WARM-1-252][1:5] = [5000, 5100, 4900, 5000]
        for k, cents in zip(names, (300, 10000, 400000)):
            tape = priced(tape, core, dates, k, 60, cents)
            core[k][oa.WARM-1-21][1:5] = [20000, 20100, 19900, 20000]
        at = {d: i for i, d in enumerate(dates)}
        tape = replace(merged(tape, names), days=tuple(replace(d, signals=(), bars=tuple(replace(b, **dict(zip(("opening", "high", "low", "close"), (F(v, 100) for v in core[b.security][at[d.day]][1:5]))))
                                                                          if b.security in names else b for b in d.bars)) for d in tape.days))
        for costs in (1, 2):
            x = oa.run(tape, core, market, dates, POLICY, oa.Plan(100, costs=costs))
            worth = [F(x["units"][0][k], oa.UNIT)*core[k][at[x["days"][0]]][1]/100 for k in names]
            self.assertLessEqual(sum(worth), 10000*CAP)
            self.assertGreater(sum(worth), 10000*CAP-F(1, 10))
            self.assertLess(max(worth)-min(worth), F(1, 10))
            self.assertEqual(books(x, tape, core, dates)[0], x["navs"][1:])

    def order(self, cents):
        """An AAPL order of one evening, when the core holds AMD, which opens at `cents` the next day."""
        tape, core, market, dates, _ = fixture()
        old = next(s for d in tape.days for s in d.signals)
        tape = replace(tape, days=tuple(replace(d, signals=(replace(old, decided=oa.sessions.close(d.day)),) if j == 61 else ()) for j, d in enumerate(tape.days)))
        tape = priced(merged(tape, CLASSES), core, dates, "AMD", 62, cents)
        x = oa.run(tape, core, market, dates, POLICY, oa.Plan(70))
        return x["trades"]["held"][0], F(x["units"][1]["AMD"], oa.UNIT), x["navs"][2]

    def test_the_other_class_jumps_before_the_opening(self):
        """What the evening allowed can be too much in the morning."""
        plain, *_ = self.order(10000)
        q, amd, equity = self.order(20000)
        self.assertGreater(plain, q)
        self.assertGreater(q, 0)
        self.assertLessEqual(100*q+200*amd, equity*CAP)

    def test_the_other_class_falls_before_the_opening(self):
        """The order was sized in the evening, and room that appears overnight does not enlarge it."""
        self.assertEqual(self.order(5000)[0], self.order(10000)[0])

    def test_one_company_in_two_sectors_is_refused(self):
        tape, core, market, dates, _ = fixture()
        spelled = dict(AAPL="Issuer A", AMD="ISSUER   A").get
        with self.assertRaisesRegex(ValueError, "sector"):
            oa.run(merged(tape, CLASSES, spelled, dict(AAPL="Tech", AMD="Energy").get), core, market, dates, POLICY, oa.Plan(70))
        oa.run(merged(tape, CLASSES, spelled, dict(AAPL="Tech", AMD="TECH").get), core, market, dates, POLICY, oa.Plan(70))


if __name__ == "__main__":
    unittest.main()

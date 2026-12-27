"""A spin-off that waits for its price, while another book wants to buy the same share. Invented prices only."""
from functools import lru_cache
import unittest

import forward_paper as v1
import paper_rules as pr

MONTHS = pr._months()
TEN, FIVE = 10_000_000, 5_000_000


@lru_cache(None)
def frozen(n, key):
    """Invented inputs of month n. From the second month on, `key` has risen so much that the momentum book wants it."""
    out, end = pr.fixtures(MONTHS[n]), str(v1.schedule(MONTHS[n])["end"])
    for row in out:
        if row["id"] == key and row["adjusted"]:
            row["adjusted"] = {**row["adjusted"], end: row["adjusted"][end]*50}
    return out


class SpinPick(unittest.TestCase):
    def setUp(self):
        self.h, self.n = [], 0
        names = self.month(None)
        self.key = names[300]                                # Held by the comparison with all 500, and not by the momentum book.
        self.trade({k: TEN for k in names})
        self.assertIn(self.key, self.book("benchmark")["holdings"])
        self.assertNotIn(self.key, self.book("momentum")["holdings"])
        self.act = {self.key: dict(into=self.key, ratio=[1, 1], cash=0, evidence="invented spin-off", spun={"NEWCO": [1, 1]})}

    def month(self, key):
        day, w = MONTHS[self.n], v1.schedule(MONTHS[self.n])
        self.h.append(pr.decide(self.h, day, frozen(self.n, key), source="invented", captured=w["ready"], now=w["ready"]))
        return [k for k, _ in self.h[-1]["ranking"]]

    def trade(self, opens, actions={}):
        day = MONTHS[self.n]
        self.h.append(pr.execute(self.h, day, opens, actions, observed=pr.marks_window(v1.schedule(day))[0], source="invented"))
        self.n += 1
        return self.h[-1]

    def book(self, name, case="original"):
        return self.h[-1]["books"][f"{name}.{case}"]

    def waits(self, **change):
        """The share opens at half its price, because the other half is in NEWCO, which has no price yet."""
        names = self.month(self.key)
        self.assertIn(self.key, names[:pr.PICKS])
        return self.trade({**{k: TEN for k in names}, self.key: FIVE, **change}, self.act)

    def test_no_book_buys_a_share_that_another_book_is_waiting_for(self):
        """Before the correction it was bought at 5.00 and saved at 10.00. A month later half of it was gone, with no change in price."""
        e = self.waits()
        self.assertEqual((e["marks"][self.key], e["marked"][self.key]), (TEN, "2027-01-04"))
        self.assertEqual(e["carried"], [self.key])
        mom = self.book("momentum")
        self.assertNotIn(self.key, mom["holdings"])
        self.assertAlmostEqual(mom["cash"], mom["value"]/pr.PICKS, 12)       # Its place stays in cash for a month.
        self.assertIn(self.key, self.book("benchmark")["stuck"])

    def test_only_the_book_that_had_the_spin_off_gains_from_it(self):
        """NEWCO opens at 8.00 and nothing else moves. Before the correction the momentum book was paid for it too."""
        self.waits()
        before = {n: self.book(n)["value"] for n in ("momentum", "benchmark")}
        held = self.book("benchmark")["holdings"][self.key]
        names = self.month(self.key)
        e = self.trade({**{k: TEN for k in names}, self.key: FIVE, "NEWCO": 8_000_000}, self.act)
        paid = 1-0.05*28/365                                 # One month of funding.
        self.assertAlmostEqual(self.book("momentum")["before"], before["momentum"]*paid, 12)
        self.assertAlmostEqual(self.book("benchmark")["before"], before["benchmark"]*paid+held*0.3, 12)
        self.assertEqual(e["carried"], [])
        self.assertIn(self.key, self.book("momentum")["holdings"])

    def test_with_all_prices_it_is_bought_as_before(self):
        self.waits(NEWCO=FIVE)
        self.assertIn(self.key, self.book("momentum")["holdings"])
        self.assertEqual(self.h[-1]["marks"][self.key], FIVE)

    def test_the_missing_place_counts_towards_the_limit(self):
        """Three picks without a price and this one stay below 5% of the momentum book. With a fourth it is 5.4%, because all others fell by a tenth."""
        held, names = self.book("momentum")["holdings"], self.month(self.key)
        gone = [k for k in names[:pr.PICKS] if k in held]
        day, when = MONTHS[self.n], pr.marks_window(v1.schedule(MONTHS[self.n]))[0]
        run = lambda missing: pr.execute(self.h, day, {**{k: 9_000_000 for k in names if k not in gone[:missing]}, self.key: FIVE}, self.act, observed=when, source="invented")
        self.assertEqual(run(3)["carried"], sorted([self.key, *gone[:3]]))
        with self.assertRaises(pr.Withheld) as caught:
            run(4)
        self.assertIn([1/pr.PICKS, ["NEWCO"]], caught.exception.parts)      # The price that is missing is the one of NEWCO, not of this share.


if __name__ == "__main__":
    unittest.main()

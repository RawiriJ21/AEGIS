"""NZD account and stress cases, tests 12 and 13 in BOOK_DESIGN.md. Invented data only."""
from contextlib import redirect_stdout
from fractions import Fraction as F
from io import StringIO
import random
import unittest

import book_account as ba
import book_ledger as bl
from test_book_ledger import Case, DAYS, M

try:
    import account_costs
except ImportError:
    account_costs = None


class Nzd(Case):
    def held(self, rates, end=110):
        """USD 1,000 in one share for one day."""
        self.start(cents=100_000)
        self.order(0, "buy", "AAA", 10, 100)
        self.close(0, AAA=100)
        self.close(1, AAA=end)
        return ba.in_nzd(bl.Calculation(self.log), dict(zip(DAYS, rates)), {"E002": round(F(100_000*M, rates[0]))})

    def test_12_currency_and_price_split(self):
        got = self.held((625_000, 550_000))                                  # 0.625 converts to whole cents.
        self.assertEqual((got["trading"], got["currency"], got["conversion"]), (160, 2000-1760, 0))
        self.assertEqual(got["profit"], 400)
        self.setUp()
        got = self.held((600_000, 550_000))
        self.assertAlmostEqual(float(got["profit"]), 333.33, 2)
        self.assertAlmostEqual(float(got["trading"]), 166.67, 2)
        self.assertAlmostEqual(float(got["currency"]), 166.67, 2)

    @unittest.skipIf(account_costs is None, "The cost branch is not in this checkout")
    def test_12_agrees_with_the_cost_model(self):
        free = dict(per_order_usd=F(0), per_share_usd=F(0), of_value_bps=F(0), minimum_usd=F(0), conversion_bps=F(0), converts_each_trade=True)
        for a, b, end in ((600_000, 550_000, 110), (580_000, 640_000, 93)):
            self.setUp()
            got, want = self.held((a, b), end), account_costs.round_trip(free, F(10), F(100), F(end), F(a, M), F(b, M), 0)
            self.assertEqual((got["trading"], got["currency"]), (want["price_move"], want["currency"]))

    def test_conversion_is_what_really_changed_hands(self):
        self.start(cents=60_000)
        self.put("withdrawal", 2, strategy="s", amount=30_000)
        rates = {d: 600_000 for d in DAYS[:3]}
        got = ba.in_nzd(bl.Calculation(self.log), rates, {"E002": 100_500, "E003": 49_700})
        self.assertEqual((got["conversion"], got["profit"], got["trading"], got["currency"], got["value"]), (-8, -8, 0, 0, 500))
        for bad in ({"E002": 100_500}, {"E002": 1, "E003": 1, "E009": 1}, {"E002": 100_500, "E003": 0}, {"E002": 100_500, "E003": 1.5}):
            with self.subTest(bad=bad), self.assertRaisesRegex(ValueError, "changed hands"):
                ba.in_nzd(bl.Calculation(self.log), rates, bad)

    def test_a_missing_rate_or_price_leaves_the_day_out(self):
        self.start(cents=100_000)
        self.order(0, "buy", "AAA", 10, 100)
        for day, price in enumerate((100, 105, None, 120)):
            self.close(day, OTHER=1, **({"AAA": price} if price else {}))
        rates = {DAYS[0]: 500_000, DAYS[2]: 500_000, DAYS[3]: 480_000}
        got = ba.in_nzd(bl.Calculation(self.log), rates, {"E002": 200_000})
        self.assertEqual((got["value"], got["trading"], got["currency"], got["through"], got["left_out"]), (2500, 400, 100, DAYS[3], 3))
        self.assertEqual((got["fall"]["worst"], got["growth"]), (None, F(1, 4)))
        del rates[DAYS[3]]
        got = ba.in_nzd(bl.Calculation(self.log), rates, {"E002": 200_000})
        self.assertEqual((got["through"], got["last"], got["value"]), (DAYS[0], DAYS[3], 2000))
        self.assertIsNone(ba.in_nzd(bl.Calculation(self.log), {}, {"E002": 200_000})["through"])

    def test_the_wrong_way_round_is_refused(self):
        for bad in (1_666_667, 0, 0.6, True, 299_999):
            with self.subTest(bad=bad), self.assertRaisesRegex(ValueError, "US dollars for one"):
                self.setUp()
                self.start()
                ba.in_nzd(bl.Calculation(self.log), {DAYS[0]: bad}, {"E002": 1})

    def test_two_strategies_and_random_money_add_up(self):
        r = random.Random(12)
        for _ in range(60):
            self.setUp()
            self.start("a", 1_000_000)
            self.start("b", 500_000, day=0)
            for name in "ab":
                self.order(0, "buy", "AAA", r.randint(1, 40), 100, strategy=name)
            given = {"E002": r.randint(1, 3_000_000), "E004": r.randint(1, 3_000_000)}
            for day in range(5):
                if day and r.random() < .5:
                    kind = r.choice(("deposit", "withdrawal"))
                    given[self.put(kind, day, strategy=r.choice("ab"), amount=r.randint(1, 20_000))] = r.randint(1, 50_000)
                self.close(day, AAA=r.randint(80, 130))
            calc = bl.Calculation(self.log)
            rates = {d: r.randint(500_000, 700_000) for n, d in enumerate(DAYS[:5]) if n in (0, 4) or r.random() < .7}
            got = ba.in_nzd(calc, rates, given)
            kinds = {f: e["kind"] for f, e in calc.events}
            paid = sum(F(n, 100)*(1 if kinds[f] == "deposit" else -1) for f, n in given.items())
            equity = bl.account(calc.days[DAYS[4]])["equity"]
            self.assertEqual(got["profit"], equity/F(rates[DAYS[4]], M)-paid)


class Stress(Case):
    def test_13_a_gap_beats_every_stop(self):
        self.start()
        for n, s in enumerate(("AAA", "BBB", "CCC", "DDD")):
            self.order(0, "buy", s, 10, 100, at=f"09:0{n}")
        self.close(0, AAA=100, BBB=100, CCC=100, DDD=100)
        books = bl.Calculation(self.log).days[DAYS[0]]
        planned = dict.fromkeys(("AAA", "BBB", "CCC", "DDD"), F(5, 1000))
        rows = dict(ba.stress(books, {"AAA": "One", "BBB": "One"}, {}, planned))
        self.assertEqual((rows["Every holding opens 20% lower"], rows["Planned loss if every stop had worked"]), (F(8, 100), F(2, 100)))
        self.assertEqual(rows["Largest company falls 20% · One"], F(4, 100))
        self.assertEqual(rows["Largest sector falls 20% · Unknown · AAA"], F(2, 100))
        for bad in ({"AAA": F(1, 100)}, dict(planned, ZZZ=0), dict(planned, AAA=-1)):
            with self.subTest(bad=bad), self.assertRaisesRegex(ValueError, "exactly the shares held"):
                ba.stress(books, {}, {}, bad)

    def test_each_strategy_old_prices_and_fees(self):
        self.start("a")
        self.start("b", 3_000_000)
        self.order(0, "buy", "AAA", 20, 100, strategy="a", fee=5_000)
        self.order(0, "buy", "BBB", 80, 100, strategy="b", at="09:01")
        self.close(0, AAA=100)
        rows = dict(ba.stress(bl.Calculation(self.log).days[DAYS[0]], {}, {}))
        self.assertEqual((rows["Strategy a falls 20%"], rows["Strategy b falls 20%"]), (F(400, 39_950), F(1600, 39_950)))   # Both over the whole account.
        self.assertEqual(rows["Every holding opens 5% lower"], F(500, 39_950))                                              # The old price falls too.
        self.assertEqual((rows["Every old price is worth nothing"], rows["All fees so far had been double"]), (F(8000, 39_950), F(50, 39_950)))

    def test_cash_only_and_nothing_left(self):
        self.start()
        self.assertEqual(max(v for _, v in ba.stress(bl.Calculation(self.log).days[DAYS[0]], {}, {})), 0)
        self.put("fee", 0, strategy="s", amount=1_000_000)
        with self.assertRaisesRegex(ValueError, "positive"):
            ba.stress(bl.Calculation(self.log).days[DAYS[0]], {}, {})

    def test_currency_direction(self):
        up, down = (v for _, v in ba.currency_stress(F(1100)))
        self.assertEqual((up, down), (-100, F(1100, 9)))

    def test_demo(self):
        with redirect_stdout(StringIO()) as out:
            self.assertEqual(ba.main(["--demo"]), 0)
        self.assertIn("Currency", out.getvalue())


if __name__ == "__main__":
    unittest.main()

"""The measures of MOMENTUM_PARTS.md. Expected numbers were worked out by hand. Invented prices only."""
from contextlib import redirect_stdout
from datetime import date
from fractions import Fraction as F
from functools import lru_cache
from io import StringIO
from random import Random
import unittest
from unittest.mock import patch

import account_limits as al
import adaptive_risk as risk
import momentum_parts as mp
import one_account as oa


@lru_cache
def market():
    return mp.one(("crash", 401, 147, 1))[1]


class Measures(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch("socket.socket", side_effect=AssertionError("offline only")))

    def test_a_fall_that_is_made_good(self):
        got = mp.falls([100, 120, 108, 90, 100, 120, 130])
        self.assertAlmostEqual(got.pop("worst"), 0.25)
        self.assertEqual(got, dict(down=2, up=2, longest=3, open=False))

    def test_a_fall_that_is_never_made_good(self):
        got = mp.falls([100, 110, 99, 105])
        self.assertAlmostEqual(got.pop("worst"), 0.1)
        self.assertEqual(got, dict(down=1, up=None, longest=2, open=True))

    def test_the_worst_fall_and_the_longest_wait_can_be_two_different_ones(self):
        got = mp.falls([100, 80, 100, 95, 96, 97, 98, 101])
        self.assertAlmostEqual(got.pop("worst"), 0.2)
        self.assertEqual(got, dict(down=1, up=1, longest=4, open=False))
        self.assertEqual(mp.falls([1, 2, 3]), dict(worst=0.0, down=0, up=0, longest=0, open=False))

    def test_a_fall_that_was_never_made_good_is_the_longest_wait(self):
        self.assertEqual(mp.usual([None, 104, None, None]), "not in time")
        self.assertEqual(mp.usual([50, None, 10]), "50 days")
        self.assertEqual(mp.usual([0, 7, 3]), "3 days")

    def test_measured_again_the_slow_way(self):
        """Every pair of days, and every part from the sums of the months, on 300 random paths."""
        r = Random(1)
        for _ in range(300):
            v, w = ([100.0] for _ in range(2))
            for path in (v, w):
                for _ in range(r.randrange(1, 25)):
                    path.append(path[-1]*r.choice((1, r.uniform(.8, 1.25))))
            got, deep = mp.falls(v), max(1-b/a for i, a in enumerate(v) for b in v[i:])
            self.assertAlmostEqual(got["worst"], deep, 12)
            below = [any(x > y for x in v[:i]) for i, y in enumerate(v)]
            self.assertEqual(got["longest"], max(len(s) for s in "".join("x" if b else " " for b in below).split(" ")))
            self.assertEqual(got["open"], below[-1])
            if deep:
                low = next(i for i, b in enumerate(v) if abs(1-b/max(v[:i+1])-deep) < 1e-12)
                back = [i-low for i in range(low, len(v)) if v[i] >= max(v[:low+1])]
                self.assertEqual(got["up"], back[0] if back else None)
            n = min(len(v), len(w))
            mine, other = ([100*(b-a)/a for a, b in zip(p[:n], p[1:n])] for p in (v, w))
            s = mp.split(v[:n], w[:n])
            self.assertAlmostEqual(s["losses_avoided"]-s["extra_losses"], sum(-min(b, 0) for b in other)-sum(-min(a, 0) for a in mine), 9)
            self.assertAlmostEqual(s["extra_profits"]-s["profits_missed"], sum(max(a, 0) for a in mine)-sum(max(b, 0) for b in other), 9)
            self.assertTrue(all(s[k] >= 0 for k in mp.SIDES))

    def test_the_last_close_of_each_month(self):
        days = [date(2027, 1, 28), date(2027, 1, 29), date(2027, 2, 1), date(2028, 2, 1), date(2028, 2, 2)]
        self.assertEqual(mp.month_ends([10, 11, 12, 13, 14, 15], days), [10, 12, 13, 15])
        with self.assertRaises(ValueError):
            mp.month_ends([10, 11], days)

    def test_the_four_parts(self):
        """Months of −10, +20, −5 and +4 against −20, +30, +5 and −6."""
        got = mp.split([100, 90, 108, 102.6, 106.704], [100, 80, 104, 109.2, 102.648])
        for key, want in dict(losses_avoided=10+6, extra_losses=5, extra_profits=4, profits_missed=10+5, difference=0).items():
            self.assertAlmostEqual(got[key], want, 9, key)

    def test_the_line_never_goes_beyond_its_ends(self):
        points = [(.7, 7.0), (.4, 1.0), (1.0, 10.0)]
        self.assertAlmostEqual(mp.between(points, .55), 4.0)
        self.assertAlmostEqual(mp.between(points, .85), 8.5)
        self.assertEqual((mp.between(points, .4), mp.between(points, 1.0)), (1.0, 10.0))
        self.assertEqual((mp.between(points, .39), mp.between(points, 1.01)), (None, None))

    def test_a_fixed_account_of_another_size(self):
        accounts = {f"{n}%": dict(use=n/100, months=[2.0, 2*(1+n/1000), 2*(1+n/1000)*(1-n/2000)]) for n in mp.FIXED}
        got = mp.like(accounts, .925)                        # A quarter of the 70% account and three quarters of the 100% account.
        self.assertAlmostEqual(got[1], 1.0925)
        self.assertAlmostEqual(got[2], 1.0925*(1-.04625))
        self.assertIsNone(mp.like(accounts, .39))

    def test_months_needed(self):
        """Two and a half standard errors, more exactly 1.6449 + 0.8416. A spread of 2 and an effect of 0.5: (2.4865 × 4)² = 98.9."""
        self.assertEqual(mp.months_needed([-2, 0, 2], 0.5), 99)
        self.assertEqual(mp.months_needed([-2, 0, 2], 1.0), 25)


class Verdict(unittest.TestCase):
    def verdict(self, **means):
        """Eight markets for each world with a spread of about one point."""
        spread = (-1.5, -1, -.5, 0, 0, .5, 1, 1.5)
        return mp._illustrate({(w, c): [m+s for s in spread] for w, m in means.items() for c in mp.COSTS})[0]

    def test_all_three(self):
        self.assertEqual(self.verdict(up=0, down=5), "USEFUL")
        self.assertEqual(self.verdict(up=0, down=0), "UNCLEAR")
        self.assertEqual(self.verdict(up=-2.5, down=5), "UNCLEAR")
        self.assertEqual(self.verdict(up=-20, down=50), "NOT WORTH IT EVERYWHERE")

    def test_a_gain_at_one_cost_is_not_enough(self):
        found = {("down", 1): [4, 5, 6], ("down", 2): [-1, 0, 1], ("up", 1): [-1, 0, 1], ("up", 2): [-1, 0, 1]}
        self.assertEqual(mp._illustrate(found)[0], "UNCLEAR")

    def test_no_worse_has_to_be_shown(self):
        """A wide spread is no proof that nothing is lost."""
        self.assertEqual(mp._illustrate({("up", 1): [-30, 0, 30], ("down", 1): [9, 10, 11]})[0], "UNCLEAR")

    def test_the_border_by_hand(self):
        low, high = mp._illustrate({("up", 1): [1, 2, 3], ("up", 2): [1, 2, 3]})[1]["up", 1]      # 1 − 0.05/4 gives 2.2414, times 1/√3.
        self.assertAlmostEqual(low, 2-2.2414/3**.5, 4)
        self.assertAlmostEqual(high, 2+2.2414/3**.5, 4)


class Accounts(unittest.TestCase):
    def test_the_registered_seeds_are_closed(self):
        self.assertFalse(set(mp.PRACTICE) & set(mp.CLOSED))
        for seed in (mp.CLOSED[0], mp.CLOSED[-1]):
            with patch.object(al, "prepare", side_effect=AssertionError("opened")), self.assertRaisesRegex(ValueError, "registered run"):
                mp.one(("rising", seed, 147, 1))

    def test_no_swing_trades_and_the_right_parts(self):
        self.assertEqual({k: (p.core, p.swing, p.budget, p.brake is not None) for k, p in mp.PLANS.items()},
                         {"40%": (40, False, None, False), "55%": (55, False, None, False), "70%": (70, False, None, False), "76%": (76, False, None, False), "100%": (100, False, None, False), "Dynamic": (100, False, None, True)})

    def test_more_in_shares_means_more_of_everything(self):
        got = market()
        for f in ("use", "worst", "costs"):
            self.assertEqual([got[f"{n}%"][f] for n in mp.FIXED], sorted(got[f"{n}%"][f] for n in mp.FIXED), f)
        for n in mp.FIXED:
            self.assertAlmostEqual(got[f"{n}%"]["use"], n/100, 1)

    def test_every_comparison_adds_up(self):
        for k, m in market().items():
            for a in (m["against"], m.get("same_size"), m.get("chosen_before")):
                if a:
                    self.assertAlmostEqual(a["losses_avoided"]+a["extra_profits"]-a["extra_losses"]-a["profits_missed"], a["difference"], 9)
        self.assertEqual({s: market()["100%"]["against"][s] for s in mp.SIDES}, dict.fromkeys(mp.SIDES, 0))
        self.assertIn("chosen_before", market()["Dynamic"])

    def test_the_line_stands_in_for_a_real_account(self):
        """A real account of 90% against the mix of 70% and 100%."""
        real = mp.measure(oa.run(*al.prepare("crash", 401, 147), risk.revised("balanced", carry_close=True), oa.Plan(90, swing=False)))
        made = mp.like(market(), real["use"])
        for a, b in zip(real["months"], made):
            self.assertAlmostEqual(a/real["months"][0], b, 3)

    def test_doubled_costs_reach_every_account(self):
        with patch.object(oa, "run", wraps=oa.run) as ran:
            mp.one(("crash", 401, 63, 2))
        self.assertEqual([c.args[5].costs for c in ran.call_args_list], [2]*7)

    def test_measured_from_the_account_itself(self):
        x = dict(navs=[F(100), F(90), F(99)], days=[date(2027, 1, 29), date(2027, 2, 1)], use=[F(1, 2), F(3, 10)], fees=F(1))
        got = mp.measure(x)
        self.assertEqual((got["use"], got["costs"], got["months"]), (.4, .01, [100, 90, 99]))
        self.assertAlmostEqual(got["day"], -.1)
        self.assertAlmostEqual(got["year"], .99**126-1)

    def test_the_command(self):
        with patch.object(mp, "practice", return_value={"crash": [market(), market()]}) as ran, redirect_stdout(StringIO()) as said:
            self.assertEqual(mp.main(["--practice", "2", "--sessions", "147", "--costs", "2"]), 0)
        ran.assert_called_once_with(2, 147, 2)
        for words in ("DESIGN. Practice only", "Invented prices, doubled costs", "Dynamic against a fixed 76%, chosen before", "Months of paper trading"):
            self.assertIn(words, said.getvalue())
        self.assertNotIn("nan", said.getvalue())


if __name__ == "__main__":
    unittest.main()

from copy import deepcopy
from datetime import timedelta
from fractions import Fraction as F
from functools import lru_cache
from random import Random
import unittest

import adaptive_risk as risk
import one_account as oa
from steady_brake import votes

POLICY = risk.revised("balanced", carry_close=True)
E = oa.Event


@lru_cache(None)
def data(world="rising", seed=2, count=84):
    return oa.prepare(world, seed, count)


def go(prices, events, plan=oa.Plan(80, swing=False), world="rising", seed=2):
    tape, _, market, dates = data(world, seed)
    return oa.run(tape, prices, market, dates, POLICY, plan, events=tuple(events))


def fresh(world="rising", seed=2):
    _, core, _, dates = data(world, seed)
    x = go(core, (), world=world, seed=seed)
    return deepcopy(core), dates, x


def later(prices, name, j, factor):
    """Prices of one share from session j on, times `factor`."""
    for row in prices[name][j:]:
        row[1:5] = [round(v*factor) for v in row[1:5]]


def gone(prices, name, j):
    for i in range(j, len(prices[name])):
        prices[name][i] = None


def books(x, prices, dates, events, start=10000):
    """Cash, money owed, shares and value of each close from the monthly movements and the events alone."""
    at, cash, owed, own, out = {d: j for j, d in enumerate(dates)}, F(start), [], {}, []
    for day in x["days"]:
        j = at[day]
        cash += sum(v for d, v in owed if d <= day)
        owed, tomorrow = [(d, v) for d, v in owed if d > day], F(0)
        before = dict(own)
        for e in events:
            if e.day == day and before.get(e.name):
                q = before[e.name]
                if e.money and e.pays <= day:
                    cash += q*e.money
                elif e.money:
                    owed.append((e.pays, q*e.money))
                if e.kind != "dividend":
                    own[e.name] -= q
                if e.ratio:
                    k, new = e.into or e.name, q*e.ratio
                    whole = F(int(new*10**6), 10**6)
                    own[k] = own.get(k, 0)+whole
                    tomorrow += (new-whole)*F(prices[k][j][1], 100)
        for _, who, name, count, price, fee in [f for f in x["fills"] if f[0] == day and f[1] == "core"]:
            cash -= count*price+fee
            own[name] = own.get(name, 0)+count
        own = {k: q for k, q in own.items() if q}
        out.append(cash+tomorrow+sum((v for _, v in owed), F(0))+sum((q*F(prices[k][j][4], 100) for k, q in own.items()), F(0)))
        cash += tomorrow
    return out, cash, owed


def lively(world, seed, only=None):
    """(prices, events): many events on the core shares that the swing part does not watch. Far more than in a real market."""
    _, core, _, dates = data(world, seed)
    prices, r, events = deepcopy(core), Random(f"events/{world}/{seed}"), []
    names = [k for k in prices if k not in oa.SWING]
    r.shuffle(names)
    first, end = oa.WARM-200, len(dates)-1
    busy = {}
    for n, name in enumerate(names[:70]):
        kind = ("dividend", "split", "merger", "delisting", "dividend")[n % 5]
        if only and kind not in only:
            continue
        j = r.randrange(first if kind in ("split", "dividend") else oa.WARM+2, end)
        price, day, pays = F(prices[name][j-1][4], 100), dates[j], dates[j]+timedelta(r.randrange(0, 40))
        if kind == "dividend":
            money = F(round(price*r.choice((1, 3, 12))), 100)
            later(prices, name, j, 1-float(money/price))
            events.append(E(day, name, kind, money, pays))
        elif kind == "split":
            ratio = r.choice((F(2), F(3, 2), F(1, 10), F(1, 7)))
            later(prices, name, j, float(1/ratio))
            events.append(E(day, name, kind, ratio=ratio))
        elif kind == "merger":
            into, way = names[70+n % 20], n % 3
            if way and busy.get((day, into)):
                continue
            busy[day, into] = True
            ratio = F(round(price*(1 if way == 1 else F(1, 2))/F(prices[into][j-1][4], 100)*1000), 1000) if way else F(0)
            money = F(0) if way == 1 else F(round(price*(110 if way == 0 else 55)), 100)
            events.append(E(day, name, kind, money, pays if money else None, ratio, into if way else ""))
            gone(prices, name, j)
        else:
            money = r.choice((F(0), F(round(price*30), 100)))
            events.append(E(day, name, kind, money, pays if money else None))
            gone(prices, name, j)
    return prices, sorted(events, key=lambda e: (e.day, e.name))


class ByHand(unittest.TestCase):
    """One held share, one event in the middle of a month, everything else as before."""
    def setUp(self):
        self.prices, self.dates, self.before = fresh()
        self.n = 5
        self.day = self.before["days"][self.n]
        self.j = self.dates.index(self.day)
        self.name = next(k for k in sorted(self.before["units"][self.n]) if k not in oa.SWING)
        self.q = F(self.before["units"][self.n][self.name], oa.UNIT)

    def value(self, n, price=4):
        return self.q*F(self.prices[self.name][self.j-self.n+n][price], 100)

    def test_a_reverse_split_changes_nothing(self):
        later(self.prices, self.name, self.j, 10)
        x = go(self.prices, [E(self.day, self.name, "split", ratio=F(1, 10))])
        self.assertTrue(all(abs(a-b) < F(1, 100) for a, b in zip(x["navs"], self.before["navs"])))
        self.assertEqual(x["units"][self.n][self.name], int(self.q*oa.UNIT/10))
        self.assertEqual(x["navs"][:self.n+1], self.before["navs"][:self.n+1])

    def test_without_the_event_the_same_prices_would_look_like_a_gain(self):
        later(self.prices, self.name, self.j, 10)
        self.assertGreater(go(self.prices, [])["navs"][self.n+1]-self.before["navs"][self.n+1], 1000)

    def test_a_dividend_is_owed_and_then_paid(self):
        pays = self.before["days"][self.n+4]
        x = go(self.prices, [E(self.day, self.name, "dividend", F(3, 2), pays)])
        for n in range(len(x["days"])):
            gain = x["navs"][n+1]-self.before["navs"][n+1]
            if n < self.n:
                self.assertEqual(gain, 0)
            elif x["days"][n].month == self.day.month:
                self.assertEqual(gain, self.q*F(3, 2))
        self.assertEqual(x["notes"], [(self.day, self.name, "dividend", self.q, self.q*F(3, 2))])

    def test_a_worthless_delisting_costs_the_whole_position_and_no_more(self):
        loss = self.value(self.n)
        gone(self.prices, self.name, self.j)
        x = go(self.prices, [E(self.day, self.name, "delisting")])
        self.assertEqual(self.before["navs"][self.n+1]-x["navs"][self.n+1], loss)
        self.assertNotIn(self.name, x["units"][self.n])
        self.assertEqual(x["navs"][:self.n+1], self.before["navs"][:self.n+1])

    def test_a_merger_for_money(self):
        kept = self.value(self.n)
        gone(self.prices, self.name, self.j)
        x = go(self.prices, [E(self.day, self.name, "merger", F(200), self.day)])
        self.assertEqual(x["navs"][self.n+1]-self.before["navs"][self.n+1], self.q*200-kept)

    def test_a_merger_for_shares_keeps_them_until_the_next_month(self):
        into = next(k for k in self.prices if k not in oa.SWING and k not in self.before["units"][self.n])
        kept = self.value(self.n)
        gone(self.prices, self.name, self.j)
        x = go(self.prices, [E(self.day, self.name, "merger", F(1), self.day, F(1, 2), into)])
        self.assertEqual(x["units"][self.n][into], int(self.q*oa.UNIT/2))
        self.assertLess(abs(x["navs"][self.n+1]-self.before["navs"][self.n+1]-(self.q+self.q/2*F(self.prices[into][self.j][4], 100)-kept)), F(1, 1000))
        self.assertFalse([f for f in x["fills"] if f[0] == self.day])

    def test_owed_money_buys_nothing(self):
        """A very large payment, not yet there when the core trades again: it counts, and the purchases still fit the cash."""
        gone(self.prices, self.name, self.j)
        far = self.dates[-1]+timedelta(30)
        x = go(self.prices, [E(self.day, self.name, "merger", F(5000), far)], oa.Plan(100, swing=False))
        self.assertEqual(len(x["owed"]), 1)
        self.assertGreater(x["owed"][0][1], x["navs"][-1]/2)
        self.assertGreaterEqual(x["cash"], 0)
        self.assertTrue(all(u < F(1, 2) for u in x["use"][-5:]))

    def test_a_chosen_share_that_is_gone_at_the_opening_leaves_its_part_in_cash(self):
        first = self.before["days"][0]
        gone(self.prices, self.name, self.dates.index(first))
        x = go(self.prices, [E(first, self.name, "delisting")])
        self.assertEqual(len(x["units"][0]), 19)
        self.assertAlmostEqual(float(x["use"][0]), 0.8*19/20, 3)
        self.assertEqual(x["notes"], [])


class Choice(unittest.TestCase):
    def test_a_split_or_dividend_does_not_change_the_order(self):
        _, core, _, dates = data()
        i = oa.WARM-1
        want = oa.picks(core, i)
        for name in (want[0], want[10], want[19]):
            for j in (i-251, i-100, i-21):
                prices = deepcopy(core)
                later(prices, name, j, 10)
                self.assertEqual(oa.picks(prices, i, dates, [E(dates[j], name, "split", ratio=F(1, 10))]), want)
        prices, name, j = deepcopy(core), next(k for k in want if k not in oa.SWING), i-60
        money = F(prices[name][j-1][4], 200)
        later(prices, name, j, 0.5)
        self.assertNotIn(name, oa.picks(prices, i))
        self.assertEqual(oa.picks(prices, i, dates, [E(dates[j], name, "dividend", money, dates[j])]), want)

    def test_an_event_outside_the_year_changes_nothing(self):
        _, core, _, dates = data()
        i = oa.WARM-1
        name = oa.picks(core, i)[-1]
        name = name if name not in oa.SWING else next(k for k in reversed(oa.picks(core, i)) if k not in oa.SWING)
        for j in (i-252, i-20, i):
            self.assertEqual(oa.picks(core, i, dates, [E(dates[j], name, "split", ratio=F(1, 10))]), oa.picks(core, i))

    def test_a_split_before_the_first_day_counts_in_the_first_choice(self):
        prices, dates, before = fresh()
        name = next(k for k in sorted(before["units"][0]) if k not in oa.SWING)
        later(prices, name, oa.WARM-60, 0.25)
        self.assertNotIn(name, go(prices, [])["units"][0])
        x = go(prices, [E(dates[oa.WARM-60], name, "split", ratio=F(4))])
        self.assertEqual(x["units"][0].keys(), before["units"][0].keys())

    def test_a_share_that_is_gone_is_not_chosen(self):
        _, core, _, dates = data()
        i = oa.WARM-1
        name = next(k for k in oa.picks(core, i) if k not in oa.SWING)
        prices = deepcopy(core)
        gone(prices, name, i)
        self.assertNotIn(name, oa.picks(prices, i))


class Everything(unittest.TestCase):
    def test_many_events_against_separate_books(self):
        seen = {}
        for world in oa.WORLDS:
            for seed in (1, 2, 3):
                prices, events = lively(world, seed)
                for plan in (oa.Plan(100, swing=False), oa.Plan(60, swing=False, brake=votes, costs=2)):
                    x = go(prices, events, plan, world, seed)
                    navs, cash, owed = books(x, prices, data(world, seed)[3], events)
                    self.assertEqual(navs, x["navs"][1:])
                    self.assertEqual((cash, sorted(owed)), (x["cash"], sorted(x["owed"])))
                    self.assertTrue(all(0 <= u <= 1 for u in x["use"]) and x["cash"] >= 0)
                    for n in x["notes"]:
                        seen[n[2]] = seen.get(n[2], 0)+1
        self.assertEqual(set(seen), {"split", "dividend", "merger", "delisting"})
        self.assertGreater(min(seen.values()), 5)

    def test_swing_trades_beside_events(self):
        prices, events = lively("rising", 2)
        x = go(prices, events, oa.Plan(60))
        self.assertEqual(x["core"]+x["swing"], x["navs"][-1]-10000)
        self.assertTrue(x["trades"] and x["notes"])

    def test_no_event_no_change(self):
        _, core, _, _ = data()
        a, b = go(core, ()), oa.run(*data(), POLICY, oa.Plan(80, swing=False))
        self.assertEqual(a["navs"], b["navs"])
        self.assertEqual((a["notes"], a["owed"]), ([], []))


class Refused(unittest.TestCase):
    def test_unclear_events(self):
        day = data()[3][oa.WARM+3]
        bad = [dict(kind="split"), dict(kind="split", ratio=F(1)), dict(kind="split", ratio=F(-2)), dict(kind="split", ratio=F(2), into="C002"), dict(kind="dividend"), dict(kind="dividend", money=F(1)),
               dict(kind="dividend", money=F(1), pays=day-timedelta(1)), dict(kind="merger"), dict(kind="merger", ratio=F(1)), dict(kind="merger", ratio=F(1), into="C001"), dict(kind="delisting", money=F(-1), pays=day),
               dict(kind="delisting", pays=day), dict(kind="spin-off", money=F(1), pays=day), dict(kind="merger", money=F(1), pays=day, into="C002")]
        for b in bad:
            with self.subTest(b), self.assertRaises(ValueError):
                E(day, "C001", **b)
        with self.assertRaisesRegex(ValueError, "practice account"):
            E(day, "AAPL", "split", ratio=F(2))
        with self.assertRaisesRegex(ValueError, "practice account"):
            E(day, "C001", "merger", ratio=F(2), into="AAPL")

    def test_prices_and_events_must_agree(self):
        prices, dates, x = fresh()
        day = x["days"][5]
        j, held = dates.index(day), [k for k in sorted(x["units"][5]) if k not in oa.SWING]
        a, b = held[:2]
        with self.assertRaisesRegex(ValueError, "gone has a price"):
            go(prices, [E(day, a, "delisting")])
        with self.assertRaisesRegex(ValueError, "Two events"):
            go(prices, [E(day, a, "dividend", F(1), day), E(day, a, "split", ratio=F(2))])
        lost = deepcopy(prices)
        lost[a][j] = None
        with self.assertRaisesRegex(ValueError, "no price and no event"):
            go(lost, [])
        gone(lost, a, j)
        with self.assertRaisesRegex(ValueError, "Two events"):
            go(lost, [E(day, a, "merger", ratio=F(1), into=b), E(day, b, "split", ratio=F(2))])
        gone(lost, b, j-1)
        with self.assertRaisesRegex(ValueError, "No price for"):
            go(lost, [E(dates[j-1], b, "delisting"), E(day, a, "merger", ratio=F(1), into=b)])
        with self.assertRaisesRegex(ValueError, "outside"):
            go(prices, [E(dates[-1]+timedelta(9), a, "dividend", F(1), dates[-1]+timedelta(9))])


if __name__ == "__main__":
    unittest.main()

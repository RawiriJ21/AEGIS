"""T87, second half. Splits, dividends, mergers and delistings of swing shares in the one account. Invented prices only."""
from copy import deepcopy
from dataclasses import replace
from datetime import timedelta
from fractions import Fraction as F
from functools import lru_cache
from random import Random
import unittest

import one_account as oa
import risk_rehearsal as rr
import sessions
from test_one_account import POLICY, data
from test_one_account_events import gone, later

E, COUNT = oa.Event, 63
KINDS = ("dividend", "split", "merger", "delisting", "dividend", "split", "merger")


def tape_of(tape, core, offers=True):
    """The swing tape again from the core prices, with a wide offer for every share that still exists on every evening."""
    at, days = {r[0]: j for j, r in enumerate(next(iter(core.values()))) if r}, []
    for i, d in enumerate(tape.days):
        rows = {k: core[k][oa.WARM-60+i] for k in oa.SWING}
        bars = tuple(b if b.security not in rows else rr.Bar(b.security, *(F(v, 100) for v in rows[b.security][1:5]), b.volume) for b in d.bars if b.security not in rows or rows[b.security])
        signals = ()
        if offers and 60 <= i < 60+COUNT:
            near = lambda c, n: F(round(c*n), 100)
            signals = tuple(rr.Signal(f"X{i}-{b.security}", b.security, sessions.close(d.day)+sessions.BUFFER, near(b.close, 97), near(b.close, 103), near(b.close, 95), near(b.close, 112), 5, 80, "rising") for b in bars)
        days.append(replace(d, bars=bars, signals=signals))
    return replace(tape, days=tuple(days))


@lru_cache(None)
def lively(world, seed):
    """(tape, prices, market, dates, events): every swing share has an event that really moves its price, and thirty core shares too."""
    tape, core, market, dates = data(world, seed, COUNT)
    prices, r, events = deepcopy(core), Random(f"swing-events/{world}/{seed}"), []
    others = [k for k in prices if k not in oa.SWING]
    r.shuffle(others)
    taken = {}
    for n, name in enumerate((*r.sample(oa.SWING, len(oa.SWING)), *others[:30])):
        kind, j = KINDS[n % len(KINDS)], r.randrange(oa.WARM+3, len(dates)-3)
        while j in taken.values():
            j = r.randrange(oa.WARM+3, len(dates)-3)
        taken[name] = j
        price, day, pays = F(prices[name][j-1][4], 100), dates[j], dates[j]+timedelta(r.randrange(1, 30))
        if kind == "dividend":
            money = F(round(price*3), 100)
            later(prices, name, j, 1-float(money/price))
            events.append(E(day, name, "dividend", money, pays))
        elif kind == "split":
            ratio = r.choice((F(2), F(3, 2), F(1, 7), F(5, 3)))
            later(prices, name, j, float(1/ratio))
            events.append(E(day, name, "split", ratio=ratio))
        else:
            into = next(k for k in others[40:] if k not in taken) if kind == "merger" else ""
            cash = F(round(price*r.choice((40, 70)))) / 100
            events.append(E(day, name, kind, cash, pays, F(r.choice((1, 2)), 3) if into else F(0), into))
            gone(prices, name, j)
    return tape_of(tape, prices), prices, market, dates, tuple(events)


def books(x, prices, dates, events, tape):
    """Every close, the cash, the money owed and the costs, from purchases, sales and events alone. It never looks at a plan or a result."""
    at, half = {d: j for j, d in enumerate(dates)}, F(5, 10000)
    cash, owed, own, out, costs = F(10000), [], {}, [], sum((f[5] for f in x["fills"]), F(0))
    funds = {(d.day, b.security): b.close for d in tape.days for b in d.bars}
    for day in x["days"]:
        j, night = at[day], F(0)
        cash += sum(v for d, v in owed if d <= day)
        owed = [(d, v) for d, v in owed if d > day]
        for (part, name), q in list(own.items()):
            for e in events:
                if e.day != day or e.name != name or not q:
                    continue
                if e.money:
                    owed.append((e.pays, q*e.money))
                if e.kind == "dividend":
                    continue
                del own[part, name]
                if e.ratio:
                    to, count = e.into or name, q*e.ratio
                    price = F(prices[to][j][1], 100)
                    if part == "swing" and e.kind == "merger":
                        night += count*price*(1-half)
                        costs += count*price*half
                    else:
                        step = 1 if part == "swing" else 10**6
                        own[part, to] = own.get((part, to), 0)+F(int(count*step), step)
                        night += (count-F(int(count*step), step))*price
        for _, part, name, count, price, fee in [f for f in x["fills"] if f[0] == day]:
            own[part, name] = own.get((part, name), 0)+count
            if part == "swing" and count < 0:
                night -= count*price+fee
            else:
                cash -= count*price+fee
        own = {k: q for k, q in own.items() if q}
        if min(own.values(), default=0) < 0:
            raise AssertionError("Sold more than was held")
        if cash < 0:                                         # Before the money of the day's sales is there.
            raise AssertionError("Money was used before it came")
        value = lambda k: F(prices[k][j][4], 100) if k in prices else funds[day, k]
        out.append(cash+night+sum((v for _, v in owed), F(0))+sum((q*value(k) for (_, k), q in own.items()), F(0)))
        cash += night
    return out, cash, owed, costs


class Lively(unittest.TestCase):
    def test_a_second_book_agrees_to_the_last_fraction(self):
        seen, both, ended = {}, 0, 0
        for world, seed in (("rising", 1), ("rising", 2), ("long fall", 3), ("crash", 4), ("crash", 5)):
            tape, prices, market, dates, events = lively(world, seed)
            for plan in (oa.Plan(0), oa.Plan(60), oa.Plan(35, budget=oa.Budget())):
                x = oa.run(tape, prices, market, dates, POLICY, plan, events=iter(events))
                navs, cash, owed, costs = books(x, prices, dates, events, tape)
                self.assertEqual(navs, x["navs"][1:])
                self.assertEqual((cash, sorted(owed)), (x["cash"], sorted(x["owed"])))
                self.assertEqual(costs, x["fees"])
                if not plan.core:                            # Then everything is the result of the swing trades, also what the loss pause watches.
                    self.assertEqual(x["core"], 0)
                    self.assertTrue(all(abs(a-b) < F(1, 10**4) for a, b in zip(x["levels"], x["navs"])))
                if len(x["trades"]) == len([f for f in x["fills"] if f[1] == "swing" and f[3] > 0]):      # Nothing open at the end.
                    self.assertEqual(sum((v for _, v in x["trades"].values()), F(0)), x["swing"])
                    ended += 1
                for _, _, kind, *_ in x["notes"]:
                    seen[kind] = seen.get(kind, 0)+1
                both += len({n[1] for n in x["notes"] if n[2].startswith("swing")} & {n[1] for n in x["notes"] if not n[2].startswith("swing")})
        self.assertGreater(min(seen.get("swing "+k, 0) for k in KINDS), 1, seen)
        self.assertGreater(min(both, ended), 0)


class One(unittest.TestCase):
    """AAPL at 100 every day. One plan, ten shares or fewer, one event on the third day."""
    def make(self, event=None, change=lambda prices, j: None, target=110, stop=96, plan=oa.Plan(0), signal=2, low=99, high=101, on=5):
        tape, core, market, dates = data("rising", 2, COUNT)
        prices = deepcopy(core)
        for k in ("AAPL", "C001"):
            for row in prices[k]:
                row[1:5] = [10000, 10050, 9950, 10000]
        j = oa.WARM+on
        change(prices, j)
        tape = tape_of(tape, prices, offers=False)
        d = tape.days[60+signal]
        offer = rr.Signal("one", "AAPL", sessions.close(d.day)+sessions.BUFFER, F(low), F(high), F(stop), F(target), 5, 80, "rising")
        tape = replace(tape, days=tuple(replace(x, signals=(offer,)) if x is d else x for x in tape.days))
        return oa.run(tape, prices, market, dates, POLICY, plan, events=[event(dates[j], dates)] if event else [])

    def setUp(self):
        self.q = self.make()["trades"]["one"][0]
        self.fee = F(5, 10000)*100*self.q
        self.assertGreater(self.q, 5)

    def test_a_split_scales_the_plan(self):
        x = self.make(lambda d, _: E(d, "AAPL", "split", ratio=F(2)), lambda p, j: later(p, "AAPL", j, 0.5))
        self.assertEqual(x["trades"]["one"], (2*self.q, -2*self.fee))      # Without new levels it would have been stopped at 50.

    def test_a_part_of_a_share_is_sold_at_the_opening(self):
        x = self.make(lambda d, _: E(d, "AAPL", "split", ratio=F(1, 4)), lambda p, j: later(p, "AAPL", j, 4))
        whole = self.q//4
        self.assertNotEqual(self.q % 4, 0)
        self.assertEqual(x["trades"]["one"], (whole, -self.fee-F(5, 10000)*400*whole))

    def test_a_split_that_leaves_no_whole_share_ends_it(self):
        x = self.make(lambda d, _: E(d, "AAPL", "split", ratio=F(1, 40)), lambda p, j: later(p, "AAPL", j, 40))
        self.assertEqual(x["trades"]["one"], (self.q, -self.fee))
        self.assertEqual(x["navs"][-1], 10000-self.fee)

    def test_a_dividend_lowers_the_stop_and_not_the_target(self):
        def fall(p, j):
            later(p, "AAPL", j, 0.95)
        pay = lambda d, dates: E(d, "AAPL", "dividend", F(5), dates[-1]+timedelta(9))
        x = self.make(pay, fall)                             # 95 is below the old stop of 96. The new one is 91.
        self.assertEqual(x["trades"]["one"], (self.q, -self.fee-F(5, 10000)*95*self.q))
        self.assertEqual(x["owed"][0][1], 5*self.q)
        self.assertEqual(x["cash"], 10000-self.fee-5*self.q-F(5, 10000)*95*self.q)

        def rise(p, j):
            fall(p, j)
            p["AAPL"][j+1][2] = 10550                        # Old target minus the dividend is 105. It stays at 110.
        self.assertEqual(self.make(pay, rise)["trades"], x["trades"])

    def test_a_plan_of_the_evening_before_follows(self):
        """Bought at the opening of the event, after a split, and with half the price."""
        split = lambda d, _: E(d, "AAPL", "split", ratio=F(2))
        x = self.make(split, lambda p, j: later(p, "AAPL", j, 0.5), signal=4)
        self.assertEqual(x["trades"]["one"][0], 2*self.q)
        x = self.make(lambda d, dates: E(d, "AAPL", "dividend", F(5), d), lambda p, j: later(p, "AAPL", j, 0.95), signal=4)
        self.assertEqual(len(x["trades"]), 1)
        self.assertFalse(x["notes"])                         # It was not a holder the evening before.
        x = self.make(lambda d, dates: E(d, "AAPL", "delisting", F(90), d), lambda p, j: gone(p, "AAPL", j), signal=4)
        self.assertFalse(x["trades"])

    def test_a_merger_sells_the_new_shares_at_once(self):
        x = self.make(lambda d, dates: E(d, "AAPL", "merger", F(20), dates[-1]+timedelta(9), F(9, 10), "C001"), lambda p, j: gone(p, "AAPL", j))
        got = self.q*F(9, 10)*100
        self.assertEqual(x["trades"]["one"], (self.q, 20*self.q+got*(1-F(5, 10000))-100*self.q-self.fee))
        self.assertEqual(x["owed"][0][1], 20*self.q)

    def test_a_dividend_before_a_merger_stays_in_the_result(self):
        tape, core, market, dates = data("rising", 2, COUNT)
        both = lambda d, dates: E(d, "AAPL", "dividend", F(1), dates[-1]+timedelta(9))
        prices, j = deepcopy(core), oa.WARM+5
        for row in prices["AAPL"]:
            row[1:5] = [10000, 10050, 9950, 10000]
        gone(prices, "AAPL", j+1)
        tape = tape_of(tape, prices, offers=False)
        d = tape.days[62]
        offer = rr.Signal("one", "AAPL", sessions.close(d.day)+sessions.BUFFER, F(99), F(101), F(96), F(110), 5, 80, "rising")
        tape = replace(tape, days=tuple(replace(x, signals=(offer,)) if x is d else x for x in tape.days))
        x = oa.run(tape, prices, market, dates, POLICY, oa.Plan(0), events=[both(dates[j], dates), E(dates[j+1], "AAPL", "delisting", F(100), dates[j+1])])
        self.assertEqual(x["trades"]["one"], (self.q, self.q-self.fee))

    def test_money_from_merger_shares_buys_nothing_that_morning(self):
        """The core wants everything at the very opening at which the new shares of a swing position are sold."""
        tape, core, market, dates = data("rising", 2, COUNT)
        prices = deepcopy(core)
        j = next(i for i in range(oa.WARM+5, len(dates)) if oa.month_end(dates, i))+1
        for row in prices["AAPL"]:
            row[1:5] = [10000, 10050, 9950, 10000]
        gone(prices, "AAPL", j)
        tape = tape_of(tape, prices, offers=False)
        d = tape.days[60+j-oa.WARM-2]
        offer = rr.Signal("one", "AAPL", sessions.close(d.day)+sessions.BUFFER, F(99), F(101), F(96), F(110), 5, 80, "rising")
        tape = replace(tape, days=tuple(replace(x, signals=(offer,)) if x is d else x for x in tape.days))
        event, months = E(dates[j], "AAPL", "merger", ratio=F(1), into="C001"), len([i for i in range(oa.WARM) if oa.month_end(dates, i)])
        x = oa.run(tape, prices, market, dates, POLICY, oa.Plan(100, brake=lambda r: [0.0 if len(r) <= months else 1.0]), events=[event])
        self.assertIn("swing merger", {n[2] for n in x["notes"]})
        self.assertTrue([f for f in x["fills"] if f[0] == dates[j] and f[1] == "core"])
        self.assertEqual(books(x, prices, dates, [event], tape)[0], x["navs"][1:])

    def test_a_delisting(self):
        for each in (0, 30):
            x = self.make(lambda d, dates: E(d, "AAPL", "delisting", F(each), d if each else None), lambda p, j: gone(p, "AAPL", j))
            self.assertEqual(x["trades"]["one"], (self.q, (each-100)*self.q-self.fee))
            self.assertEqual(x["navs"][-1], 10000+x["trades"]["one"][1])

    def test_the_loss_pause_sees_what_an_event_costs(self):
        x = self.make(lambda d, dates: E(d, "AAPL", "delisting"), lambda p, j: gone(p, "AAPL", j))
        self.assertGreater(x["paused"], 0)
        x = self.make(lambda d, dates: E(d, "AAPL", "merger", F(100), dates[-1]+timedelta(9)), lambda p, j: gone(p, "AAPL", j))
        self.assertEqual(x["paused"], 0)                     # Owed money is no loss.

    def test_a_dividend_of_an_open_position_counts_at_the_end(self):
        x = self.make(lambda d, dates: E(d, "AAPL", "dividend", F(1), dates[-1]+timedelta(9)), signal=COUNT+1, on=COUNT+3)
        self.assertFalse(x["trades"])
        self.assertEqual((x["swing"], x["core"]), (self.q-self.fee, 0))

    def test_both_parts_hold_the_share(self):
        x = self.make(lambda d, dates: E(d, "AAPL", "dividend", F(1), d), plan=oa.Plan(70))
        self.assertEqual({n[2] for n in x["notes"]} <= {"dividend", "swing dividend"}, True)
        self.assertIn("swing dividend", {n[2] for n in x["notes"]})


class Refused(unittest.TestCase):
    def test_unrelated_event_or_no_event_cannot_hide_two_prices(self):
        tape, core, market, dates = data("rising", 2, COUNT)
        j = oa.WARM+4
        cash = lambda name: E(dates[j], name, "dividend", F(1), dates[j])
        for events, col, part in (([], 1, 70), ([cash("C012")], 4, 70), ([cash("AAPL")], 3, 0), ([], 2, 70)):
            prices = deepcopy(core)
            prices["AAPL"][j][col] += -1 if col == 3 else 1
            with self.subTest(field=col), self.assertRaisesRegex(ValueError, "same prices of AAPL"):
                oa.run(tape, prices, market, dates, POLICY, oa.Plan(part), events=events)

    def test_exit_day_cannot_pay_a_second_event(self):
        tape, core, market, dates = data("rising", 2, COUNT)
        day = dates[oa.WARM+4]
        for part in (0, 70):
            for first in ("dividend", "delisting"):
                pair = [E(day, "AAPL", first, F(1), day), E(day, "AAPL", "split", ratio=2)]
                for order in (pair, pair[::-1]):
                    with self.assertRaisesRegex(ValueError, "Two events"):
                        oa.run(tape, core, market, dates, POLICY, oa.Plan(part), events=order)

    def test_both_parts_must_see_the_same_price(self):
        tape, core, market, dates = data("rising", 2, COUNT)
        prices = deepcopy(core)
        event = E(dates[oa.WARM+5], "AAPL", "split", ratio=F(2))
        later(prices, "AAPL", oa.WARM+5, 0.5)
        with self.assertRaisesRegex(ValueError, "same prices"):
            oa.run(tape, prices, market, dates, POLICY, oa.Plan(0), events=[event])

    def test_nothing_is_planned_or_priced_after_the_end(self):
        tape, core, market, dates = data("rising", 2, COUNT)
        prices, j = deepcopy(core), oa.WARM+5
        gone(prices, "AAPL", j)
        event = E(dates[j], "AAPL", "delisting")
        quiet = replace(tape, days=tuple(replace(d, signals=()) for d in tape.days))
        with self.assertRaisesRegex(ValueError, "price or a plan"):
            oa.run(quiet, prices, market, dates, POLICY, oa.Plan(0), events=[event])
        good = tape_of(tape, prices)
        oa.run(good, prices, market, dates, POLICY, oa.Plan(0), events=[event])
        late = replace(good.days[70], signals=good.days[70].signals+(replace(good.days[60].signals[0], key="late", security="AAPL", decided=sessions.close(good.days[70].day)+sessions.BUFFER),))
        with self.assertRaisesRegex(ValueError, "price or a plan"):
            oa.run(replace(good, days=(*good.days[:70], late, *good.days[71:])), prices, market, dates, POLICY, oa.Plan(0), events=[event])


if __name__ == "__main__":
    unittest.main()

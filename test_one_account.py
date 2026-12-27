from contextlib import redirect_stdout
from copy import deepcopy
from dataclasses import replace
from fractions import Fraction as F
from functools import lru_cache
import io
from pathlib import Path
import unittest
from unittest.mock import patch

import adaptive_risk as risk
import capital_use as cu
import one_account as oa
from paper_rules import _rebalance
import risk_rehearsal as rr
import sessions
from steady_brake import votes

POLICY = risk.revised("balanced", carry_close=True)


@lru_cache(None)
def data(world="rising", seed=2, count=84):
    return oa.prepare(world, seed, count)


@lru_cache(None)
def account(plan, world="rising", seed=2, count=84):
    return oa.run(*data(world, seed, count), POLICY, plan)


def books(x, tape, core, dates, capital=10000):
    """The account again from its list of movements alone: cash, shares and value for each close."""
    cash, own, out = F(capital), {}, []
    close = {}
    for d, day in enumerate(tape.days):
        for b in day.bars:
            close[day.day, "swing", b.security] = b.close
    for name, rows in core.items():
        for day, row in zip(dates, rows):
            close[day, "core", name] = F(row[4], 100)
    for day in x["days"]:
        for _, who, name, count, price, fee in [f for f in x["fills"] if f[0] == day]:
            cash -= count*price+fee
            own[who, name] = own.get((who, name), F(0))+count
            if own[who, name] < 0:
                raise AssertionError("Sold more than was held")
        out.append(cash+sum((q*close[(day, *k)] for k, q in own.items() if q), F(0)))
    return out, cash, own


class Swing(unittest.TestCase):
    def test_without_a_core_it_is_the_existing_swing_account(self):
        for world in oa.WORLDS:
            for seed in (1, 2):
                for costs in (1, 2):
                    tape, *rest = data(world, seed, 126)
                    old, new = cu.account(tape, POLICY, costs=costs), oa.run(tape, *rest, POLICY, oa.Plan(0, costs=costs))
                    self.assertEqual(new["trades"], old["trades"])
                    self.assertEqual(new["navs"], old["navs"])
                    self.assertEqual(new["swing"], old["net"])
                    self.assertEqual(new["core"], 0)

    def test_both_pauses_are_the_same_without_a_core(self):
        tape, *rest = data("long fall", 3, 126)
        a, b = (oa.run(tape, *rest, POLICY, oa.Plan(0, pause=p)) for p in ("swing", "whole"))
        self.assertEqual(a["navs"], b["navs"])


@lru_cache(None)
def crowded(world, seed, count=63, months=False):
    """The same prices with a wide offer for every swing share on every evening, so that all limits are under strain."""
    tape, *rest = data(world, seed, count)
    days = list(tape.days)
    for i in range(60, 60+count):
        offers = []
        for b in days[i].bars:
            c = b.close
            if months and not oa.month_end(sessions.DAYS, sessions.DAYS.index(days[i].day)):
                continue
            decided = sessions.close(days[i].day)+sessions.BUFFER
            low, high, stop, target = (F(round(c*100*F(n, 100)), 100) for n in ((98, 102, 97, 112) if months else (97, 103, 95, 112)))
            offers.append(rr.Signal(f"X{i}-{b.security}", b.security, decided, low, high, stop, target, 5, 80, "rising"))
        days[i] = replace(days[i], signals=tuple(offers))
    return replace(tape, days=tuple(days)), *rest


def limits(day, week, peak):
    return replace(POLICY, caps=(*POLICY.caps[:4], day, week, peak, POLICY.caps[7]))


class Strain(unittest.TestCase):
    def test_a_crowded_swing_account_is_still_the_existing_one(self):
        paused = 0
        for world in oa.WORLDS:
            for seed in (1,):
                tape, *rest = crowded(world, seed)
                for policy in (POLICY, limits(20, 400, 1000), limits(200, 50, 1000), limits(200, 400, 150)):
                    old, new = cu.account(tape, policy), oa.run(tape, *rest, policy, oa.Plan(0))
                    self.assertEqual(new["trades"], old["trades"])
                    self.assertEqual(new["navs"], old["navs"])
                    paused += new["paused"]
        self.assertGreater(paused, 15)

    def test_one_company_stays_within_the_limit_when_the_core_buys_it_the_same_morning(self):
        """Fewer and larger core parts. The offer of the evening before could not know what the core buys at the opening."""
        same = 0
        with patch.object(oa, "PICKS", 10):
            for world in oa.WORLDS:
                for seed in (1, 2, 3):
                    tape, core, market, dates = crowded(world, seed, months=True)
                    x = oa.run(tape, core, market, dates, POLICY, oa.Plan(60))
                    for day, who, name, count, price, _ in x["fills"]:
                        if who == "swing" and count > 0 and name in core:
                            n = x["days"].index(day)
                            mine = F(x["units"][n].get(name, 0)*core[name][dates.index(day)][1], 100*oa.UNIT)
                            self.assertLessEqual(mine+count*price, max(x["navs"][n:n+1])/10)
                            same += bool(mine) and bool(n) and name not in x["units"][n-1]
        self.assertGreater(same, 0)

    def test_the_pause_watches_the_swing_result_with_its_costs(self):
        tape, *rest = crowded("rising", 1)
        x = oa.run(tape, *rest, POLICY, oa.Plan(0))
        self.assertTrue(all(abs(a-b) < F(1, 10**5) for a, b in zip(x["levels"], x["navs"])))
        y = oa.run(tape, *rest, POLICY, oa.Plan(50))
        self.assertLess(abs(y["levels"][-1]-10000-y["swing"]), 40)
        self.assertGreater(abs(y["levels"][-1]-y["navs"][-1]), 40)

    def test_no_swing_means_no_swing_trade(self):
        tape, *rest = crowded("rising", 1)
        x = oa.run(tape, *rest, POLICY, oa.Plan(50, swing=False))
        self.assertEqual((x["trades"], x["swing"]), ({}, 0))
        self.assertTrue(all(f[1] == "core" for f in x["fills"]))

    def test_crowded_books_add_up_and_never_borrow(self):
        for world in oa.WORLDS:
            tape, core, market, dates = crowded(world, 1)
            x = oa.run(tape, core, market, dates, POLICY, oa.Plan(80))
            navs, cash, _ = books(x, tape, core, dates)
            self.assertEqual(navs, x["navs"][1:])
            self.assertTrue(cash == x["cash"] and all(u <= 1 for u in x["use"]))

    def test_losses_are_measured_against_the_whole_account(self):
        """A pause at 2% means 2% of the account, also when most of it is in the core."""
        tape, *rest = crowded("long fall", 1)
        x = oa.run(tape, *rest, limits(20, 400, 1000), oa.Plan(50))
        self.assertGreater(x["paused"], 0)
        late = oa.run(tape, *rest, limits(200, 400, 1000), oa.Plan(50))
        self.assertLess(len(x["trades"]), len(late["trades"]))


class Books(unittest.TestCase):
    def test_every_day_adds_up_from_the_movements_alone(self):
        for world in oa.WORLDS:
            for plan in (oa.Plan(50), oa.Plan(70, brake=votes, costs=2), oa.Plan(100), oa.Plan(70, swing=False)):
                x, (tape, core, _, dates) = account(plan, world), data(world)
                navs, cash, _ = books(x, tape, core, dates)
                self.assertEqual(navs, x["navs"][1:])
                self.assertEqual(cash, x["cash"])
                self.assertEqual(sum((f[5] for f in x["fills"]), F(0)), x["fees"])
                self.assertEqual(x["core"]+x["swing"], x["navs"][-1]-10000)

    def test_costs_are_five_points_a_side_and_double_on_request(self):
        for times in (1, 2):
            for _, _, _, count, price, fee in account(oa.Plan(50, costs=times))["fills"]:
                self.assertEqual(fee, abs(count)*price*F(5*times, 10000))

    def test_no_borrowed_money(self):
        for plan in (oa.Plan(100), oa.Plan(70), oa.Plan(100, brake=votes)):
            for world in oa.WORLDS:
                x = account(plan, world)
                self.assertTrue(all(0 <= u <= 1 for u in x["use"]))
                self.assertGreaterEqual(x["cash"], 0)

    def test_the_core_result_does_not_contain_the_swing_result(self):
        x = account(oa.Plan(70))
        swing = sum((-c*p-f for _, who, _, c, p, f in x["fills"] if who == "swing"), F(0))
        still = {k: q for (who, k), q in books(x, data()[0], data()[1], data()[3])[2].items() if who == "swing" and q}
        last = {b.security: b.close for b in data()[0].days[-1].bars}
        self.assertEqual(x["swing"], swing+sum((q*last[k] for k, q in still.items()), F(0)))
        self.assertTrue(x["trades"])


class Core(unittest.TestCase):
    def test_against_the_frozen_monthly_arithmetic(self):
        """At 100% the core is the frozen equal weight rebalance, except for millionths of a share."""
        _, core, _, dates = data("crash", 2, 126)
        x = account(oa.Plan(100, swing=False), "crash", 2, 126)
        held, cash, at = {}, 10000.0, dates.index(x["days"][0])
        for n, day in enumerate(x["days"]):
            i = at+n
            if n:
                held = {k: v*core[k][i][1]/core[k][i-1][4] for k, v in held.items()}
            if dates[i-1].month != dates[i].month:
                growth = sorted(core, key=lambda k: (-F(core[k][i-22][4], core[k][i-253][4]), k))[:20]
                done = _rebalance(held, {}, cash, growth, 20, set(core), 5)
                held, cash = done["holdings"], done["cash"]
            held = {k: v*core[k][i][4]/core[k][i][1] for k, v in held.items()}
            self.assertAlmostEqual(sum(held.values())+cash, float(x["navs"][n+1]), delta=0.05)

    def test_it_trades_only_at_the_first_opening_of_a_month(self):
        x = account(oa.Plan(70))
        days = sorted({f[0] for f in x["fills"] if f[1] == "core"})
        first = [d for d in x["days"] if sessions.DAYS[sessions.DAYS.index(d)-1].month != d.month]
        self.assertEqual(days, first)

    def test_twenty_equal_parts_of_the_chosen_share(self):
        for part in (50, 70):
            x, (_, core, _, dates) = account(oa.Plan(part, swing=False)), data()
            day = x["days"][0]
            worth = [F(q*core[k][dates.index(day)][1], 100*oa.UNIT) for k, q in x["units"][0].items()]
            self.assertEqual(len(worth), 20)
            self.assertLess(max(worth)-min(worth), F(1, 100))
            self.assertAlmostEqual(float(sum(worth)), 100*part*(1-part/100*0.0005), delta=0.05)

    def test_picks_by_hand(self):
        prices = {f"S{n:02}": [[None]*4+[100]]*231+[[None]*4+[100+n % 25]]*22 for n in range(50)}
        rows = {k: v[:253] for k, v in prices.items()}
        self.assertEqual(oa.picks(rows, 252)[:4], ("S24", "S49", "S23", "S48"))
        self.assertEqual(len(oa.picks(rows, 252)), 20)
        late = {k: v[:232]+[[None]*4+[9999]]*21 if k == "S00" else v for k, v in rows.items()}
        self.assertNotIn("S00", oa.picks(late, 252))         # The last month does not count.

    def test_settle_never_spends_more_than_there_is(self):
        fee = lambda v: v*F(5, 10000)
        new, moved, fees, left = oa.settle({}, F(30), F(1000), F(7, 10), tuple("ABCDEFGHIJKLMNOPQRST"), {k: 1000 for k in "ABCDEFGHIJKLMNOPQRST"}, fee)
        self.assertTrue(0 <= left < F(1, 100))
        self.assertEqual(fees, sum(fee(F(n*1000, 100*oa.UNIT)) for _, n in moved))


class Together(unittest.TestCase):
    def test_one_company_stays_within_the_limit_of_both_parts(self):
        bound = 0
        for world in oa.WORLDS:
            for seed in (1, 2, 3):
                x, (_, core, _, dates) = account(oa.Plan(100, brake=lambda m: [0.6]*len(m)), world, seed, 126), data(world, seed, 126)
                for day, who, name, count, price, _ in x["fills"]:
                    if who == "swing" and count > 0 and name in core:
                        n = x["days"].index(day)
                        mine = F(x["units"][n].get(name, 0)*core[name][dates.index(day)][1], 100*oa.UNIT)
                        self.assertLessEqual(mine+count*price, x["navs"][n]/10)
                        bound += bool(mine) and mine+(count+1)*price > x["navs"][n]/10*F(98, 100)
        self.assertGreater(bound, 0)

    def test_the_core_goes_first_and_swing_gets_what_is_left(self):
        for world in oa.WORLDS:
            self.assertEqual(account(oa.Plan(100), world)["trades"], {})

    def test_a_brake_lowers_the_core_and_uses_whole_months_only(self):
        seen = []
        def brake(m):
            seen.append(m)
            return [0.5]*len(m)
        tape, core, market, dates = data()
        x = oa.run(tape, core, market, dates, POLICY, oa.Plan(80, swing=False, brake=brake))
        self.assertAlmostEqual(float(x["use"][0]), 0.4, 3)
        ends = [i for i, d in enumerate(dates) if sessions.DAYS[sessions.DAYS.index(d)+1].month != d.month]
        first = [market[b][4]/market[a][4]-1 for a, b in zip(ends, ends[1:]) if dates[b] < x["days"][0]]
        self.assertEqual(seen[0], first+[0.0])
        self.assertGreaterEqual(len(first), 12)
        with self.assertRaises(ValueError):
            oa.run(tape, core, market, dates, POLICY, oa.Plan(80, brake=lambda m: [1.2]))

    def test_the_pause_can_follow_the_swing_trades_or_everything(self):
        a, b = (account(oa.Plan(70, pause=p), "crash", 1, 126) for p in ("swing", "whole"))
        self.assertGreater(b["paused"], a["paused"])
        self.assertIn("drawdown", b["locked"])
        self.assertEqual(a["locked"], ())

    def test_a_heavy_loss_of_the_swing_trades_does_stop_them(self):
        """Tight limits of the same kind, so that ordinary losses reach them."""
        tight = replace(POLICY, caps=(*POLICY.caps[:4], 5, 5, 10, POLICY.caps[7]))
        tape, *rest = data("long fall", 3, 126)
        x = oa.run(tape, *rest, tight, oa.Plan(50))
        self.assertGreater(x["paused"], 0)
        self.assertLess(len(x["trades"]), len(account(oa.Plan(50), "long fall", 3, 126)["trades"]))

    def test_nothing_later_changes_what_was_done(self):
        tape, core, market, dates = data()
        a, cut = account(oa.Plan(70, brake=votes)), 50
        day = a["days"][cut]
        i = dates.index(day)
        core2, market2 = deepcopy(core), deepcopy(market)
        for rows in (*(v for k, v in core2.items() if k not in oa.SWING), market2):
            for row in rows[i+1:]:
                row[1:5] = [v*2 for v in row[1:5]]
        b = oa.run(tape, core2, market2, dates, POLICY, oa.Plan(70, brake=votes))
        self.assertEqual(a["navs"][:cut+2], b["navs"][:cut+2])
        self.assertEqual([f for f in a["fills"] if f[0] <= day], [f for f in b["fills"] if f[0] <= day])
        self.assertNotEqual(a["navs"], b["navs"])

    def test_later_prices_of_a_share_that_both_parts_hold_change_nothing_either(self):
        """The test before leaves these seven out, because both parts must see the same price. Here both see the changed one."""
        tape, core, market, dates = data()
        a, cut = account(oa.Plan(70, brake=votes)), 50
        day = a["days"][cut]
        i, core2 = dates.index(day), deepcopy(core)
        for name in oa.SWING:
            for row in core2[name][i+1:]:
                row[1:5] = [v*2 for v in row[1:5]]
        twice = lambda b: replace(b, opening=b.opening*2, high=b.high*2, low=b.low*2, close=b.close*2) if b.security in oa.SWING else b
        later = replace(tape, days=tuple(d if d.day <= day else replace(d, bars=tuple(map(twice, d.bars))) for d in tape.days))
        b = oa.run(later, core2, market, dates, POLICY, oa.Plan(70, brake=votes))
        self.assertEqual(a["navs"][:cut+2], b["navs"][:cut+2])
        self.assertEqual([f for f in a["fills"] if f[0] <= day], [f for f in b["fills"] if f[0] <= day])
        self.assertNotEqual(a["navs"], b["navs"])

    def test_joint_fall_of_everything_is_a_fifth_of_what_is_held(self):
        x = account(oa.Plan(70))
        self.assertTrue(all(j == u/5 for j, u in zip(x["joint"], x["use"])))
        self.assertGreater(max(x["joint"]), F(8, 100))       # The approved 8% of the swing rules cannot hold for the whole account.


class Shell(unittest.TestCase):
    def test_plans_are_checked(self):
        for bad in (dict(core=101), dict(core=-1), dict(core=0.7), dict(core=50, pause="never"), dict(core=50, costs=3), dict(core=50, swing=1)):
            with self.assertRaises(ValueError):
                oa.Plan(**bad)

    def test_the_demo_prints_the_account(self):
        with redirect_stdout(io.StringIO()) as out:
            x = oa.demo()
        self.assertIn(f"USD {float(x['navs'][-1]):>10,.2f}", out.getvalue())
        self.assertIn("No order, no broker, no real price", out.getvalue())

    def test_summary(self):
        x = dict(account(oa.Plan(70)), navs=[F(100), F(120), F(90), F(110)], use=[F(1, 2)]*3)
        s = oa.summary(x)
        self.assertAlmostEqual(s["worst"], 0.25)
        self.assertAlmostEqual(s["end"], 0.1)
        self.assertAlmostEqual(s["year"], 1.1**84-1)

    def test_no_file_and_no_network(self):
        text = Path(oa.__file__).read_text()
        for word in ("urllib", "http", "feeds", "snapshots", "open(", "alpaca"):
            self.assertNotIn(word, text)


if __name__ == "__main__":
    unittest.main()

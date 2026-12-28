"""T115. The proposed pass mark of the breakout journal. Invented prices only."""
from contextlib import redirect_stdout
from fractions import Fraction
import io
from random import Random
from statistics import fmean, stdev
import unittest
from unittest.mock import patch

import breakout_journal as bj
import breakout_lab as lab
import breakout_mark as bm
import breakout_v2 as b2
import test_breakout_journal as other
import test_breakout_splits as saved

N = b2.YEAR


def flat(price, days):
    return [(price,)*4]*days


def rows_of(per_day, open_each=5, days=20, stock=0):
    """`per_day` = bp of one open trade a day, for each block."""
    return [(b*20+d, stock+n, v, v-1) for b, v in enumerate(per_day) for d in range(days) for n in range(open_each)]


class Differences(unittest.TestCase):
    def market(self, end=6):
        """Share 0 breaks. Twenty others grew the same, and five more grew a lot and must not be asked."""
        series = [flat(1_000_000, N+1) for _ in range(26)]
        for n in range(21, 26):
            series[n] = flat(500_000, 1)+flat(1_000_000, N)
        return series

    def trade(self, **more):
        return dict(dict(status="trade", signal=N, entry=N+1, exit=N+3, last=N+3, price=1_000_000, end=1_030_000, risk=60_000, net_bp=290.0, double_bp=280.0, reason="time"), **more)

    def test_by_hand(self):
        series = self.market()
        series[0] += [(1_000_000, 1_020_000, 1_000_000, 1_010_000), (1_010_000,)*4, (1_010_000, 1_030_000, 1_010_000, 1_030_000)]
        for n in range(1, 26):
            series[n] += [(1_000_000, 1_010_000, 1_000_000, 1_004_000 if n < 21 else 2_000_000)]*3
        got = bm.differences(series, [(0, self.trade())])
        self.assertEqual([r[:2] for r in got], [(N+1, 0), (N+2, 0), (N+3, 0)])
        for r, (net, double) in zip(got, ((100-40-5, 100-40-10), (0, 0), (200-5, 200-10))):
            self.assertAlmostEqual(r[2], net, 6)
            self.assertAlmostEqual(r[3], double, 6)

    def test_the_days_add_up_to_the_trade(self):
        """Over a whole invented market: the days of a trade give its result less that of its neighbours, however they are cut."""
        series, market, _ = lab.invented("late buyers", 3, 40, 4)
        states = b2.market_states(market)
        rows = [(n, t) for n, b in enumerate(series) for t in b2.replay(b, states) if t["status"] == "trade"]
        daily = bm.differences(series, rows)
        checked = 0
        for n, t in rows:
            mine = [r for r in daily if r[1] == n and t["entry"] <= r[0] <= t["exit"]]
            if not mine:
                continue
            i = t["signal"]
            held = {m for m, x in rows if x["entry"] <= t["entry"] <= x["exit"]}
            free = [m for m in range(40) if m != n and m not in held]
            growth = lambda m: series[m][i][3]/series[m][i-251][3]
            near = sorted(free, key=lambda m: abs(growth(m)-growth(n)))[:20]
            at = 0 if t["reason"] == "gap through the stop" else 3
            theirs = fmean(10000*(series[m][t["exit"]][at]/series[m][t["entry"]][0]-1) for m in near)
            self.assertAlmostEqual(sum(r[2] for r in mine), t["net_bp"]-theirs, 5)
            self.assertAlmostEqual(sum(r[3] for r in mine), t["double_bp"]-theirs, 5)
            checked += 1
        self.assertGreater(checked, 40)

    def test_splits_change_nothing(self):
        series = self.market()
        series[0] += [(1_000_000, 1_020_000, 1_000_000, 1_010_000)]*3
        for n in range(1, 26):
            series[n] += [(1_000_000, 1_010_000, 1_000_000, 1_004_000)]*3
        want = bm.differences(series, [(0, self.trade(end=1_010_000))])
        halves = [list(b) for b in series]
        for n, i in ((0, N+2), (3, N+3), (4, 100)):
            halves[n][i:] = [tuple(x//2 for x in b) for b in halves[n][i:]]
        got = bm.differences(halves, [(0, self.trade(end=1_010_000))], {0: {N+2: Fraction(2)}, 3: {N+3: Fraction(2)}, 4: {100: Fraction(2)}})
        for a, b in zip(want, got, strict=True):
            self.assertAlmostEqual(a[2], b[2], 6)

    def test_a_trade_lost_from_sight_counts_as_stopped(self):
        series = self.market()
        series[0] += [(1_000_000, 1_020_000, 1_000_000, 1_010_000), None]
        for n in range(1, 26):
            series[n] += flat(1_000_000, 2)
        lost = dict(status="unknown", signal=N, entry=N+1, last=N+2, price=1_000_000, risk=60_000, reason="missing bar")
        got = bm.differences(series, [(0, lost)])
        self.assertAlmostEqual(sum(r[2] for r in got), -600-10000*2*b2.cost(1_000_000)/1_000_000, 6)

    def test_a_neighbour_without_a_price_waits(self):
        series = self.market()
        series[0] += flat(1_000_000, 3)
        for n in range(1, 26):
            series[n] += flat(1_000_000, 3)
        series[1][N+2], series[1][N+3] = None, (1_200_000,)*4
        got = bm.differences(series, [(0, self.trade(end=1_000_000))])
        self.assertAlmostEqual(got[1][2], 0, 6)
        self.assertAlmostEqual(got[2][2], -100-5, 6)
        series[1][N+1:] = [(1_000_000, 1_200_000, 1_000_000, 1_200_000), None, (1_200_000,)*4]          # What it had gained before the gap is counted once.
        self.assertEqual([round(r[2], 6) for r in bm.differences(series, [(0, self.trade(end=1_000_000))])], [-105, 0, -5])

    def test_too_few_neighbours_say_nothing(self):
        series = self.market()[:20]
        for n in range(20):
            series[n] += flat(1_000_000, 3)
        self.assertEqual(bm.differences(series, [(0, self.trade())]), [])

    def test_a_share_that_is_itself_held_is_no_neighbour(self):
        series = self.market()
        for n in range(26):
            series[n] += flat(1_000_000 if n != 1 else 2_000_000, 3)
        held = self.trade(signal=N-1, entry=N)
        got = [r for r in bm.differences(series, [(0, self.trade(end=1_000_000)), (1, held)]) if r[1] == 0]
        self.assertAlmostEqual(got[0][2], -5, 6)              # The held one is not asked. One of the five others takes its place, and it stood still too.


class Verdict(unittest.TestCase):
    def say(self, blocks, lost=0, entered=100, **more):
        return bm.verdict(rows_of(blocks, **more), lost, entered)

    def noisy(self, mean, count, size=1.0, seed=1):
        r = Random(seed)
        x = [r.gauss(0, 1) for _ in range(count)]
        m, s = fmean(x), stdev(x)
        return [mean+size*(v-m)/s for v in x]

    def test_only_at_the_agreed_looks(self):
        self.assertEqual(self.say(self.noisy(9, 12)), dict(says="too early", blocks=12, needs=13))
        self.assertEqual(self.say(self.noisy(9, 13))["says"], "passes")
        good = self.noisy(9, 13)
        self.assertEqual(self.say(good+[-900.0]*12), self.say(good))            # Nobody looks in between.
        self.assertEqual(self.say(good+[-900.0]*13)["blocks"], 26)

    def test_the_range_by_hand(self):
        """t of 12 degrees at 0.625% a side is 2.934 (from a table of the same function in another way: a wide check)."""
        v = self.say(self.noisy(1, 13))
        half = (v["high"]-v["low"])/2
        self.assertAlmostEqual(v["mean"], 20, 6)
        self.assertAlmostEqual(half, 2.934*20/13**0.5, 1)
        self.assertAlmostEqual(bm.LEVEL, 0.0125)

    def test_each_way_not_to_pass(self):
        steady = self.noisy(9, 13)
        self.assertTrue(all(self.say(steady)["checks"].values()))
        self.assertEqual([k for k, v in self.say(steady, lost=6)["checks"].items() if not v], ["few lost from sight"])
        self.assertTrue(self.say(steady, lost=5)["checks"]["few lost from sight"])
        self.assertEqual([k for k, v in self.say(self.noisy(0.9, 13, 0.1))["checks"].items() if not v], ["at doubled costs"])
        one = [(d, n, 100.0 if n == 0 else -2.0, 99.0 if n == 0 else -3.0) for d in range(260) for n in range(6)]
        self.assertEqual([k for k, v in bm.verdict([(d, n, v+d//20*0.1, w+d//20*0.1) for d, n, v, w in one], 0, 9)["checks"].items() if not v], ["without the best share"])
        lucky = self.say([-0.1]*12+[90.0])["checks"]
        self.assertEqual((lucky["range above zero"], lucky["without the best block"], lucky["at doubled costs"]), (False, False, True))

    def test_failing_and_parking(self):
        self.assertEqual(self.say(self.noisy(-9, 13))["says"], "fails, stop")
        self.assertEqual(self.say(self.noisy(0.1, 39))["says"], "go on")
        self.assertEqual(self.say(self.noisy(-0.1, 39))["says"], "go on")          # A poor start is no proof.
        self.assertEqual(self.say(self.noisy(0.1, 65))["says"], "not shown, park it")

    def test_quiet_times_do_not_count(self):
        """A block with four trades open says too little, whatever it says."""
        rows = rows_of(self.noisy(9, 13))+[(13*20+d, n, -500.0, -501.0) for d in range(20) for n in range(4)]
        self.assertEqual(len(bm.blocks(rows)), 13)
        self.assertEqual(len(bm.blocks(rows+[(13*20+d, 4, -500.0, -501.0) for d in range(20)])), 14)

    def test_a_block_counts_once_however_busy(self):
        rows = rows_of([1.0, 3.0])+[(d, 50+n, 1.0, 0.0) for d in range(20) for n in range(100)]
        self.assertEqual(list(bm.blocks(rows).values()), [20.0, 60.0])


class Whole(unittest.TestCase):
    def test_from_the_saved_evenings(self):
        events, doc, _ = other.year()
        self.assertEqual(bm.from_journal(events)["says"], "too early")
        seen = bj.Seen(events)
        with patch.object(bm, "NEIGHBOURS", 5), patch.object(bm, "LEAST_OPEN", 1), patch.object(bm, "LOOKS", (3,)):
            v = bm.from_journal(events)
            rows = [(n, t) for n, t in seen.trades(b2.V2) if "entry" in t]
            self.assertEqual(v, bm.verdict(bm.differences([seen.bars[k] for k in seen.names], rows), 0, len(rows)))
        self.assertEqual(v["blocks"], 3)

    def test_a_split_and_a_lost_price_in_the_journal(self):
        """Four shares that rise alike. A splits, B is lost from sight."""
        night = saved.Saved("test_an_open_trade_goes_through_a_split")
        night.setUp()
        self.addCleanup(night.doCleanups)
        night.begin()
        night.tonight(0)
        self.assertEqual(bm.from_journal(night.j.log.events())["says"], "too early")          # Four signals wait for their opening.
        for n in (1, 2):
            night.tonight(n)
        night.tonight(3, bars=dict(A=night.part(3)), splits=dict(A=night.split(3)))
        night.tonight(4, bars=dict(A=night.part(4), B=None))
        night.tonight(5, bars=dict(A=night.part(5)))
        with patch.object(bm, "NEIGHBOURS", 2), patch.object(bm, "verdict", lambda *x: x):
            # Neighbours may not be held themselves, and here all four are.
            rows, lost, entered = bm.from_journal(night.j.log.events())
            self.assertEqual((rows, lost, entered), ([], 1, 4))
            with patch.object(bm, "differences", lambda series, trades, splits=None: splits):
                self.assertEqual(bm.from_journal(night.j.log.events())[0], {0: {bj.WARM+3: Fraction(2)}, 1: {}, 2: {}, 3: {}})

    def test_shares_with_a_strong_year_move_together(self):
        rows, market, betas = lab.invented("no edge", 4, 12, 3, (0, 0.02))
        own = lambda n, i: rows[n][i][3]/rows[n][i-1][3]-1-betas[n]*(market[i]/market[i-1]-1)
        z = lambda n, i: max(-2, min(2, (rows[n][i-1][3]/rows[n][i-1-N][3]-1)/0.3))
        each = [own(a, i)*own(b, i)/(z(a, i)*z(b, i)) for i in range(N+1, 3*N) for a in range(12) for b in range(a) if abs(z(a, i)*z(b, i)) > 0.5]
        self.assertAlmostEqual(fmean(each), 0.0004, delta=0.0001)

    def test_shares_that_move_together(self):
        """The branches are there, and a market without them is the same market as before."""
        alone, together = lab.invented("no edge", 2, 44, 2), lab.invented("no edge", 2, 44, 2, (0.02, 0))
        self.assertEqual(alone[1:], together[1:])
        moves = lambda rows, n: [b[3]/a[3]-1-(d/c-1) for a, b, c, d in zip(rows[n], rows[n][1:], together[1], together[1][1:])]
        both = lambda rows, a, b: fmean((x-fmean(moves(rows, a)))*(y-fmean(moves(rows, b))) for x, y in zip(moves(rows, a), moves(rows, b)))
        self.assertGreater(both(together[0], 0, 11), 0.0002)
        self.assertLess(abs(both(together[0], 0, 12)), 0.0002)
        self.assertLess(abs(both(alone[0], 0, 11)), 0.0002)
        self.assertEqual(lab.invented((400, 400, 0), 2, 3, 2)[2], lab.invented((400, 400, 0), 2, 3, 2, (0, 0))[2])

    def test_the_practice_says_what_it_is(self):
        with patch.object(bm, "PLANTED", {"no edge": (0, 0, 0)}), patch.object(bm, "LOOKS", (13,)), redirect_stdout(io.StringIO()) as said:
            found = bm.practice(2, 60, 2)
        self.assertIn("no real price", said.getvalue())
        self.assertEqual(len(found["no edge"]), 2)


if __name__ == "__main__":
    unittest.main()

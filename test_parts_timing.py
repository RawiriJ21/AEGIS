"""T98. Better timing, or only more in shares? Hand-made numbers and open practice seeds only."""
from contextlib import redirect_stdout
from io import StringIO
import unittest
from unittest.mock import patch

import momentum_parts as mp
import one_account as oa

COUNT = 252


def grid(value, **other):
    """Constants at the registered numbers. No path is made. `other` names worlds, or (world, cost) pairs through `cells`."""
    cells = other.pop("cells", {})
    return {(w, c): dict.fromkeys(mp.CLOSED, cells.get((w, c), other.get(w.replace(" ", "_"), value))) for w in mp.al.WORLDS for c in mp.COSTS}


class Verdict(unittest.TestCase):
    def test_holding_more_is_not_better_timing(self):
        always_full = grid(5)                                # What 100% does against 76% wherever shares were given a profit.
        self.assertEqual(mp.judge(always_full)[0], "USEFUL")
        self.assertEqual(mp.verdict(always_full, grid(0))[0], "UNCLEAR")

    def test_both_are_needed_in_the_same_world_at_both_costs(self):
        policy = grid(0, crash=5)
        self.assertEqual(mp.verdict(policy, grid(0, crash=1))[0], "USEFUL")
        self.assertEqual(mp.verdict(policy, grid(0, rising=1))[0], "UNCLEAR")
        for c in mp.COSTS:
            self.assertEqual(mp.verdict(policy, grid(0, cells={("crash", c): 1}))[0], "UNCLEAR")
        self.assertEqual(mp.verdict(grid(0), grid(5))[0], "UNCLEAR")

    def test_a_veto_stays_whatever_the_timing(self):
        for timing in (5, 0, -5):
            self.assertEqual(mp.verdict(grid(0, crash=5, rising=-4), grid(timing))[0], "NOT WORTH IT EVERYWHERE")

    def test_a_small_sure_loss_is_named(self):
        said, rows, worse = mp.verdict(grid(-1, crash=5), grid(1))
        self.assertEqual((said, len(worse)), ("USEFUL", 8))
        self.assertNotIn(("crash", 1), worse)
        self.assertEqual(rows["policy"]["rising", 1], (-1, -1))
        self.assertEqual(rows["timing"]["rising", 1], (1, 1))
        self.assertEqual(mp.verdict(grid(0), grid(0))[2], [])

    def test_the_second_comparison_must_be_complete_too(self):
        broken = grid(1)
        del broken["crash", 2][mp.CLOSED[5]]
        for pair in ((grid(5), broken), (broken, grid(5))):
            with self.assertRaises(ValueError):
                mp.verdict(*pair)


class Schedule(unittest.TestCase):
    @classmethod
    def setUpClass(self):
        self.data = mp.al.prepare("crash", 401, COUNT)
        self.dates = self.data[3]
        self.first = self.dates.index(self.data[0].days[0].day)+59
        self.other = mp.al.prepare("crash", mp.lender(401), COUNT)[2]

    def months(self, market):
        """The five averages again, from the closes, without the brake's own code. [(session, share)] of each month-end."""
        end = [i for i in range(len(self.dates)-1) if self.dates[i].month != self.dates[i+1].month]
        level, out = [market[i][4] for i in end], []
        for i in range(len(end)):
            past = level[:i+1]
            yes = sum(len(past) <= n or past[-1] >= sum(past[-n:])/n for n in (4, 6, 8, 10, 12))
            out.append((end[i], 1/3+2/3*yes/5))
        return out

    def test_the_same_shares_at_other_months(self):
        theirs = [s for i, s in self.months(self.other) if i >= self.first]
        plan = oa.Plan(100, swing=False, brake=mp.lent(self.other, self.dates, self.first, 401))
        got = [float(oa.part(plan, self.data[2], self.dates, i)) for i, _ in self.months(self.other) if i >= self.first]
        self.assertGreater(len(set(theirs)), 2)              # Otherwise nothing could be out of place.
        for a, b in zip(sorted(theirs), sorted(got)):
            self.assertAlmostEqual(a, b, places=5)
        self.assertGreater(max(abs(a-b) for a, b in zip(theirs, got)), 0.1)

    def test_every_distance_including_zero(self):
        theirs = [s for i, s in self.months(self.other) if i >= self.first]
        n, found = len(theirs), set()
        for shift in range(n):
            with patch.object(mp, "Random") as rng:
                rng.return_value.randrange.return_value = shift
                plan = oa.Plan(100, swing=False, brake=mp.lent(self.other, self.dates, self.first, 401))
                rng.return_value.randrange.assert_called_once_with(n)
            got = tuple(round(float(oa.part(plan, self.data[2], self.dates, i)), 4) for i, _ in self.months(self.other) if i >= self.first)
            turns = [k for k in range(n) if tuple(round(x, 4) for x in theirs[k:]+theirs[:k]) == got]
            self.assertTrue(turns)
            self.assertIn(shift, turns)
            found.add(got)
        self.assertGreater(len(found), n//2)

    def test_constant_candidate_has_no_timing_advantage(self):
        for brake in (None, lambda seen: [1.0]*len(seen)):
            with patch.dict(mp.PLANS, {mp.MOVING: oa.Plan(100, swing=False, brake=brake)}):
                moved = mp.lent(self.other, self.dates, self.first, 401)
                self.assertEqual(set(moved([0.0]*len(self.dates))), {1.0})

    def test_no_trade_after_the_last_close(self):
        last = [i for i, _ in self.months(self.other) if i > self.first][0]
        days = self.dates[:last+1]
        brake = mp.lent(self.other, days, self.first, 401)
        # Only the first decision can trade. No second target can be rotated in.
        expected = float(oa.part(mp.PLANS[mp.MOVING], self.other, days, self.first))
        self.assertAlmostEqual(brake([0.0]*len(days))[-1], expected, places=5)
        self.assertEqual(len(brake([0.0]*len(days))),
                         sum(oa.month_end(days, i) for i in range(last)))

    def test_the_report_gives_the_borrowed_comparison_no_interval(self):
        out = StringIO()
        with redirect_stdout(out):
            mp.show({"crash": [mp.one(("crash", seed, COUNT, 1))[1] for seed in (401, 402)]}, COUNT)
        lines = [s for s in out.getvalue().splitlines() if "Dynamic against" in s]
        self.assertEqual(["±" in s for s in lines], ["rotated" not in s for s in lines])
        self.assertTrue(any("rotated" in s for s in lines) and any("±" in s for s in lines))

    def test_it_knows_nothing_of_this_market(self):
        brake = mp.lent(self.other, self.dates, self.first, 401)
        for i in (self.first, self.first+80, self.first+200):
            seen = len([1 for j, _ in self.months(self.other) if j <= i])
            self.assertEqual(brake([9.0]*seen), brake([-0.5]*seen))
            self.assertEqual(len(brake([0.0]*seen)), seen)

    def test_another_market_lends(self):
        lenders = [mp.lender(s) for s in mp.PRACTICE]
        self.assertEqual(sorted(lenders), list(mp.PRACTICE))
        self.assertTrue(all(a != b for a, b in zip(lenders, mp.PRACTICE)))
        self.assertEqual(len(mp.LENDERS), len(mp.CLOSED))
        self.assertFalse(set(mp.LENDERS) & {*mp.CLOSED, *mp.PRACTICE})

    def test_the_closed_lenders_are_refused(self):
        with patch.object(mp.al, "prepare", side_effect=AssertionError("started")):
            for seed in (mp.LENDERS[0], mp.LENDERS[-1]):
                with self.assertRaises(ValueError):
                    mp.one(("crash", seed, 63, 1))

    def test_the_account_runs_on_the_lent_schedule(self):
        with patch.object(mp.al, "prepare", wraps=mp.al.prepare) as made:
            _, got = mp.one(("crash", 401, COUNT, 1))
        self.assertEqual([c.args[1] for c in made.call_args_list], [401, 402])
        a, b = got[mp.MOVING], got[mp.LENT]
        self.assertNotEqual(a["months"], b["months"])
        gap = 100*(a["months"][-1]/a["months"][0]-b["months"][-1]/b["months"][0])
        self.assertAlmostEqual(a["lent"]["capital"]["difference"], gap)


if __name__ == "__main__":
    unittest.main()

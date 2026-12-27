from contextlib import redirect_stdout
from datetime import date, timedelta
from fractions import Fraction as F
import io
from pathlib import Path
from random import Random
from statistics import fmean
import unittest
from unittest.mock import patch

import brake_signal as bg
import brake_stress as bs
import steady_brake as sb

DAY = date(2027, 4, 30)


def prices(day=DAY, values=None):
    ends = bg.month_ends(day)
    return dict(zip(ends, values or [100_000+1_000*i for i in range(12)], strict=True))


class Signal(unittest.TestCase):
    def test_by_hand(self):
        self.assertEqual(bg.decide(DAY, prices())["share"], 1)
        self.assertEqual(bg.decide(DAY, prices(values=[100_000-1_000*i for i in range(12)]))["share"], F(1, 3))
        # 100 for eight months, 80 for three, now 90: above the averages of 4 (82.5) and 6 (88.33), and below those of 8 (91.25), 10 and 12.
        x = bg.decide(DAY, prices(values=[100]*8+[80]*3+[90]))
        self.assertEqual(x["above"], {4: True, 6: True, 8: False, 10: False, 12: False})
        self.assertEqual(x["share"], F(1, 3)+F(2, 3)*F(2, 5))
        self.assertEqual(bg.decide(DAY, prices(values=[100]*12))["share"], 1)       # Exactly at the average counts as above.

    def test_the_same_as_the_rule_that_passed(self):
        # The study wants one month-end before the twelve. It changes no average.
        r = Random(5)
        for _ in range(300):
            level = [1_000_000]
            for _ in range(11):
                level.append(round(level[-1]*(1+r.gauss(0.005, 0.05))))
            moves = [b/a-1 for a, b in zip(level, level[1:])]
            self.assertAlmostEqual(float(bg.decide(DAY, prices(values=level))["share"]), sb.votes([0.01]+moves+[0.0])[-1], 9)

    def test_too_little_history_is_refused_where_the_study_says_fully_invested(self):
        self.assertEqual(sb.votes([-0.1, -0.1, 0.0])[-1], 1.0)
        x = prices(values=[100_000-1_000*i for i in range(12)])
        for d in list(x):
            with self.subTest(d), self.assertRaisesRegex(ValueError, f"Missing: {d}"):
                bg.decide(DAY, {k: v for k, v in x.items() if k != d})

    def test_only_these_month_ends(self):
        x = prices()
        for extra in (date(2027, 5, 28), date(2026, 4, 30), date(2027, 4, 29)):
            with self.assertRaisesRegex(ValueError, f"Not wanted: {extra}"):
                bg.decide(DAY, {**x, extra: 5})

    def test_the_day_must_be_the_last_session_of_a_month(self):
        for day in (date(2027, 4, 29), date(2027, 5, 1), date(2027, 5, 31), "2027-04-30"):     # 31 May 2027 is Memorial Day.
            with self.assertRaisesRegex(ValueError, "last session"):
                bg.decide(day, prices())

    def test_april_2026_stays_closed(self):
        ends = [d for d in (date(2026, 12, 31), date(2027, 1, 29), date(2027, 2, 26), date(2027, 3, 31))]
        for day in ends:
            with self.assertRaisesRegex(ValueError, "April 2026"):
                bg.decide(day, prices(day))
        self.assertNotIn((2026, 4), {(d.year, d.month) for d in bg.month_ends(DAY)})

    def test_bad_values(self):
        for bad in (0, -5, 1.5, None, float("nan"), True, "100"):
            x = prices()
            x[DAY] = bad
            with self.assertRaisesRegex(ValueError, "positive whole number"):
                bg.decide(DAY, x)

    def test_a_very_large_move_needs_a_second_look(self):
        ends = bg.month_ends(DAY)
        for at in (3, 11):
            for factor in (F(64, 100), F(136, 100)):
                x = prices(values=[100_000]*at+[int(100_000*factor)]*(12-at))
                with self.assertRaisesRegex(ValueError, "second source"):
                    bg.decide(DAY, x)
                self.assertEqual(bg.decide(DAY, x, [ends[at]])["checked"], [str(ends[at])])
                with self.assertRaisesRegex(ValueError, "second source"):
                    bg.decide(DAY, x, [ends[at-1]])
        bg.decide(DAY, prices(values=[100_000]*11+[65_000]))


class Stress(unittest.TestCase):
    def test_the_vote_is_the_rule_that_passed(self):
        for seed in range(5):
            level = bs.levels(bs.invented("mild falls", seed, years=3)[1])
            for i in range(bs.WARM, len(level), 37):
                ends = [level[i-21*k] for k in range(12)][::-1]
                self.assertAlmostEqual(bs.vote(level, i), sb.votes([0.01]+[b/a-1 for a, b in zip(ends, ends[1:])]+[0.0])[-1], 9)

    def test_nothing_later_changes_a_decision(self):
        market = bs.invented("snap back", 3, years=3)[1]
        for kind in bs.KINDS:
            for cut in (bs.WARM+1, bs.WARM+100, bs.WARM+313):
                a, b = bs.wanted(bs.levels(market), kind), bs.wanted(bs.levels(market[:cut]+[0.2]*(len(market)-cut)), kind)
                self.assertEqual(a[:cut-bs.WARM+1], b[:cut-bs.WARM+1])

    def test_when_each_kind_decides(self):
        level = bs.levels(bs.invented("nothing to see", 1, years=2)[1])
        days = lambda kind, k=0: [i for i, w in enumerate(bs.wanted(level, kind, k)) if w is not None]
        self.assertEqual(days("brake")[:4], [0, 21, 42, 63])
        self.assertEqual(days("brake", 8)[:4], [0, 8, 29, 50])
        self.assertEqual(days("weekly quarters")[:6], [0, 5, 10, 15, 21, 26])
        self.assertEqual(len(days("every day")), 504)

    def test_a_quarter_moves_a_quarter(self):
        level = [100.0]*(bs.WARM+3)+[50.0]*60
        want = [w for w in bs.wanted(level, "weekly quarters") if w is not None]
        self.assertEqual([round(w, 6) for w in want[:5]], [1.0, round(1-1/6, 6), round(1-2/6, 6), round(1-3/6, 6), round(1/3, 6)])

    def test_the_emergency_exit_acts_once_after_ten_percent(self):
        level = [100.0]*(bs.WARM+1)+[94.0]*3+[89.0]*8+[70.0]*40
        want = bs.wanted(level, "emergency exit")
        self.assertEqual(want[:4], [1.0, None, None, None])
        self.assertEqual(want[4], sb.FLOOR)
        self.assertTrue(all(w is None for w in want[5:21]))

    def test_the_account_a_second_time_with_two_pots(self):
        for kind in bs.KINDS:
            core, market = bs.invented("sudden crash", 2, years=3)
            want = bs.wanted(bs.levels(market), kind)
            path, _ = bs.account(core, want)
            stock, bank = 0.0, 1.0
            for n, w in enumerate(want):
                total = stock+bank
                pay = stock*0.7/21*0.001
                if w is not None:
                    pay += abs(w*total-stock)*0.001
                    stock, bank = w*total, total-w*total
                stock, bank = stock*(1+core[bs.WARM+n]), bank*(1+0.0027/21)
                k = 1-pay/(stock+bank)
                stock, bank = stock*k, bank*k
                self.assertAlmostEqual(stock+bank, path[n+1], 10)

    def test_four_parts_lower_the_luck_and_not_the_average(self):
        rows = [bs.one(("nothing to see", s)) for s in range(500, 512)]
        luck = lambda k, m: fmean(x[2][k][m] for x in rows)
        self.assertLess(luck("weekly quarters", "year"), 0.5*luck("brake", "year"))
        self.assertLess(luck("weekly quarters", "worst"), 0.6*luck("brake", "worst"))
        self.assertLess(abs(fmean(x[1]["weekly quarters"]["year"]-x[1]["brake"]["year"] for x in rows)), 0.005)

    def test_a_missing_month_is_the_worst_mistake(self):
        x = bs.mistakes(6, 40)
        self.assertEqual(max(x, key=lambda k: x[k][0]), "last month-end missing, older ones used")
        self.assertTrue(all(0 < often < 1 and 0 < mean < most <= 2/3+1e-9 for often, mean, most in x.values()))

    def test_the_command(self):
        with redirect_stdout(io.StringIO()) as out, patch.object(bs, "WORLDS", {"nothing to see": "x"}):
            self.assertEqual(bs.main(["--markets", "2"]), 0)
        self.assertIn("No real price", out.getvalue())
        self.assertIn("weekly quarters", out.getvalue())

    def test_no_file_and_no_network(self):
        for module in (bs, bg):
            text = Path(module.__file__).read_text()
            for word in ("snapshots", "steady_study", "long_history", "feeds", "urllib", "open("):
                self.assertNotIn(word, text)


if __name__ == "__main__":
    unittest.main()

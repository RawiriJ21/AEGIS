import io
from contextlib import redirect_stderr, redirect_stdout
from decimal import Decimal as D, getcontext
from pathlib import Path
from statistics import correlation, fmean
import unittest
from unittest.mock import patch

import core_brakes as cb
import long_history
import snapshots
import steady_brake as sb

getcontext().prec = 40


def second(regions, side):
    """The three accounts again with two pots of money. Written from STEADY_BRAKE.md."""
    seen = []
    for core, cash, market in regions:
        level, ends, want = D(1), [D(1)], []
        for r in market:
            yes = sum(len(ends) <= n or ends[-1]*n >= sum(ends[-n:]) for n in (4, 6, 8, 10, 12))
            want.append((D(5)+2*yes)/15)
            level *= 1+D(r)
            ends.append(level)
        want = want[-len(core):][12:]
        rows = [(D(a), D(b)) for a, b in zip(core[12:], cash[12:])]
        average, one = sum(want)/len(want), dict()
        for name in ("full", "mine", "less"):
            a, b, top, fall, first, grown = D(0), D(1), D(1), D(0), D(1), []
            for i, (up, bill) in enumerate(rows):
                money = a+b
                hold = money*{"full": D(1), "mine": want[i], "less": average}[name]
                pay = side*(abs(hold-a)+D("0.7")*hold)
                x, y = hold*(1+up), (money-hold)*(1+bill)
                end = x+y-pay
                a, b = end*x/(x+y), end*y/(x+y)
                top = max(top, end)
                fall = max(fall, 1-end/top)
                if i % 12 == 11:
                    grown.append(end/first-1)
                    first = end
            one[name] = grown, fall
        paid = []
        for i in range(0, len(rows), 12):
            g = D(1)
            for _, bill in rows[i:i+12]:
                g *= 1+bill
            paid.append(g-1)
        one["cash"] = paid, D(0)
        seen.append((average, one))
    n = len(seen[0][1]["full"][0])
    lost = lambda v: max(D(0), D("-0.1")-v)
    saved = [sum(lost(o["less"][0][i])-lost(o["mine"][0][i]) for _, o in seen)/len(seen) for i in range(n)]
    given = [sum(o["mine"][0][i]-o["less"][0][i] for _, o in seen)/len(seen) for i in range(n)]
    gain = lambda k: sum(o[k][0][i]-o["cash"][0][i] for _, o in seen for i in range(n))/len(seen)/n
    return dict(each=[a+b for a, b in zip(saved, given)], profit={k: gain(k) for k in ("full", "mine", "less")}, held=sum(a for a, _ in seen)/len(seen), saved=sum(saved)/n, given=sum(given)/n, score=(sum(saved)+sum(given))/n,
                worst={k: sum(o[k][1] for _, o in seen)/len(seen) for k in ("full", "mine", "less")}, big={k: sum(lost(v) > 0 for _, o in seen for v in o[k][0]) for k in ("full", "mine", "less")})


class Votes(unittest.TestCase):
    def test_by_hand(self):
        got = sb.votes([0.0]*12+[-0.5, 0.0, 0.0, 0.0, 0.0, 0.0])
        self.assertEqual([round(x, 9) for x in got[:13]], [1.0]*13)
        self.assertAlmostEqual(got[13], 1/3)                 # Below all five averages: a third stays.
        self.assertAlmostEqual(got[16], 1/3+2/3/5)           # Four month-ends later the fastest average has forgotten the fall.
        self.assertAlmostEqual(got[17], 1/3+2/3/5)

    def test_each_average_waits_until_it_is_complete(self):
        got = sb.votes([-0.01]*14)
        self.assertEqual([round((x-1/3)*7.5) for x in got], [5]*4+[4]*2+[3]*2+[2]*2+[1]*2+[0]*2)

    def test_never_less_than_a_third_and_never_more_than_everything(self):
        for world in cb.WORLDS:
            for _, _, m in sb.invented(world, 1):
                self.assertTrue(all(1/3-1e-12 <= x <= 1+1e-12 for x in sb.votes(m)))

    def test_no_look_ahead(self):
        m = sb.invented("storms", 3)[0][2]
        for cut in (20, 100, 300):
            self.assertEqual(sb.votes(m[:cut]), sb.votes(m[:cut-1]+[9.0]))
            self.assertEqual(sb.votes(m)[:cut], sb.votes(m[:cut]))


class Judge(unittest.TestCase):
    def test_second_calculation(self):
        for world in cb.WORLDS:
            for costs in (1, 2):
                data = sb.invented(world, 5)
                x, y = sb.judge(data, costs), second(data, D("0.0005")*costs)
                for k in ("held", "saved", "given"):
                    self.assertAlmostEqual(x[k], float(y[k]), 10)
                self.assertAlmostEqual(x["score"][0], float(y["score"]), 10)
                for k in ("full", "mine", "less"):
                    self.assertAlmostEqual(x["worst"][k], float(y["worst"][k]), 10)
                    self.assertEqual(x["big"][k], y["big"][k])
                    self.assertAlmostEqual(x["profit"][k], float(y["profit"][k]), 10)

    def test_a_year_counts_once_however_many_regions(self):
        one = sb.invented("mild falls", 2)[0]
        a, b = sb.judge([one]), sb.judge([one]*3)
        for x, y in zip(a["score"], b["score"]):
            self.assertAlmostEqual(x, y, 12)

    def test_a_longer_market_history_is_used_for_the_averages(self):
        core, cash, market = sb.invented("storms", 1)[0]
        flat = sb.judge([(core, cash, [0.0]*4+market)])
        self.assertAlmostEqual(flat["score"][0], sb.judge([(core, cash, market)])["score"][0], 12)

    def test_marks_can_fail_one_at_a_time(self):
        base = sb.judge(sb.invented("long falls", 0))
        self.assertTrue(base["passed"])
        self.assertEqual(set(base["marks"]), {"better", "saves", "keeps", "falls", "rarer"})
        with patch.object(cb, "KEEP", base["kept"]+0.01):
            self.assertEqual([k for k, v in sb.judge(sb.invented("long falls", 0))["marks"].items() if not v], ["keeps"])
        with patch.object(cb, "FALL", 0.01):
            self.assertEqual([k for k, v in sb.judge(sb.invented("long falls", 0))["marks"].items() if not v], ["falls"])

    def test_marks_follow_the_numbers(self):
        for world in cb.WORLDS:
            for seed in range(6):
                x = sb.judge(sb.invented(world, seed))
                self.assertEqual(x["marks"], dict(better=x["score"][1] > 0, saves=x["saved"] > 0, keeps=x["kept"] is not None and x["kept"] >= 0.75, falls=x["worst"]["mine"] <= 0.75*x["worst"]["full"], rarer=x["big"]["mine"] <= x["big"]["full"]))
                self.assertEqual(x["passed"], all(x["marks"].values()))

    def test_refuses_uneven_data(self):
        a, b = sb.invented("storms", 1, years=5)[0], sb.invented("storms", 1, years=6)[0]
        with self.assertRaises(ValueError):
            sb.judge([a, b])
        with self.assertRaises(ValueError):
            sb.judge([(a[0][1:], a[1][1:], a[2][1:])])


class Practice(unittest.TestCase):
    def test_luck_rarely_passes_and_a_strong_brake_often_does(self):
        rate = lambda w: fmean(sb.judge(sb.invented(w, s))["passed"] for s in range(5000, 5080))
        self.assertLessEqual(rate("nothing to see"), 0.0625)
        self.assertLessEqual(rate("snap back"), 0.0625)
        self.assertGreaterEqual(rate("long falls"), 0.75)

    def test_it_loses_less_than_s20_when_a_market_snaps_back(self):
        data = [sb.invented("snap back", s) for s in range(6000, 6030)]
        self.assertGreater(fmean(sb.judge(d)["kept"] for d in data), 0.1+fmean(sb.judge(d, rule=cb.trend)["kept"] for d in data))

    def test_regions_share_about_half_of_their_movement(self):
        got = []
        for seed in range(30):
            a, b, c = (m for _, _, m in sb.invented("nothing to see", seed))
            got += [correlation(a, b), correlation(b, c)]
        self.assertTrue(0.4 < fmean(got) < 0.6, fmean(got))

    def test_regions_differ_and_seeds_repeat(self):
        a = sb.invented("storms", 1)
        self.assertEqual(a, sb.invented("storms", 1))
        self.assertEqual([len(x) for r in a for x in r], [420]*9)
        self.assertNotEqual(a[0][2], a[1][2])


class Lock(unittest.TestCase):
    def test_the_study_opens_nothing(self):
        self.assertFalse(sb.OPEN)
        with patch.object(long_history, "load", side_effect=AssertionError("opened")), patch.object(snapshots, "load", side_effect=AssertionError("opened")):
            for args in (["--run"], [], ["--run", "--practice", "10"]):
                with redirect_stderr(io.StringIO()) as said, redirect_stdout(io.StringIO()) as out:
                    self.assertEqual(sb.main(args), 1)
                self.assertIn("Locked", said.getvalue())
                self.assertEqual(out.getvalue(), "")

    def test_no_file_and_no_network_in_the_module(self):
        text = Path(sb.__file__).read_text()
        for word in ("snapshots", "long_history", "feeds", "urllib", "http", "open("):
            self.assertNotIn(word, text.replace("OPEN", ""))


if __name__ == "__main__":
    unittest.main()

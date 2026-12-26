"""The design of the sizing study: each invented market is what it claims to be, and the rule gives known verdicts. No sizing method is run here."""
import contextlib
import io
from math import sqrt
import random
from statistics import correlation, fmean, stdev
import unittest
from unittest.mock import patch

import risk_rehearsal as rr
import sizing_study as st


def closes(tape):
    return {a.security: [float(next(b.close for b in d.bars if b.security == a.security)) for d in tape.days] for a in tape.assets}


def moves(tape):
    """Average share by day, and every share."""
    each = {s: [b/a-1 for a, b in zip(c, c[1:])] for s, c in closes(tape).items()}
    return [fmean(x) for x in zip(*each.values())], each


class Markets(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.years = {w: [st.tape(w, "none", i) for i in range(16)] for w in st.WORLDS}

    def test_the_engine_accepts_every_market(self):
        for w, years in self.years.items():
            for y in years[:2]:
                rr.validate(y)
                self.assertGreater(sum(len(d.signals) for d in y.days), 100, w)

    def test_the_same_number_gives_the_same_year(self):
        self.assertEqual(st.tape("gaps", "favourable", 3), st.tape("gaps", "favourable", 3))
        others = [st.tape("gaps", "favourable", 3), st.tape("gaps", "favourable", 4), st.tape("gaps", "none", 3), st.tape("gaps", "weak", 3), st.tape("rising", "favourable", 3)]
        self.assertEqual(len({y.days[0].bars for y in others}), 5)
        for bad in (("other", "none", 0), ("gaps", "x", 0), ("gaps", "none", -1), ("gaps", "none", True), ("gaps", "none", 0, "x")):
            with self.assertRaises(ValueError):
                st.tape(*bad)

    def test_no_test_can_look_at_the_study_years(self):
        for part in ("study", "reserve"):
            with self.assertRaisesRegex(ValueError, "closed"):
                st.tape("gaps", "none", 0, part)
        names = [st.path_id(p, w, e, n) for p in st.SEEDS for w in st.WORLDS for e in st.EDGES for n in range(3)]
        self.assertEqual(len(set(names)), len(names))

    def test_another_future_changes_nothing_before_it(self):
        real = st.weather
        with patch.object(st, "weather", lambda w, r: [x if i <= 150 else (0.05, 0.03, 0.03, 0.5, 0.0, 0.05, 1, 0.5) for i, x in enumerate(real(w, r))]):
            other = st.tape("shocks", "favourable", 1)
        same = st.tape("shocks", "favourable", 1)
        self.assertEqual(other.days[:151], same.days[:151])          # Labels, scores and plans as well.
        self.assertNotEqual(other.days[151], same.days[151])

    def test_each_market_is_what_it_says(self):
        yearly = lambda w: [fmean(moves(y)[0][60:]) for y in self.years[w]]
        self.assertGreater(fmean(yearly("rising")), 0.0005)
        self.assertLess(fmean(yearly("falling")), -0.0005)
        self.assertLess(abs(fmean(yearly("sideways"))), 0.0003)
        self.assertLess(stdev(yearly("sideways")), 0.6*stdev(yearly("streaks")))      # The same without anything that pulls it back.
        for w, up in (("wilder", True), ("calmer", False)):
            for y in self.years[w]:
                m = moves(y)[0]
                self.assertEqual(stdev(m[-80:]) > 2*stdev(m[60:140]), up)
                self.assertEqual(stdev(m[60:140]) > 2*stdev(m[-80:]), not up)

    def test_a_reversal_turns(self):
        turned = 0
        for y in self.years["reversal"]:
            m = moves(y)[0]
            turned += (sum(m[60:140]) > 0) != (sum(m[-80:]) > 0)
        self.assertGreaterEqual(turned, 14)

    def test_shares_move_together_and_no_share_gets_wilder(self):
        def link(each, a, b):
            names = list(each)[1:]
            return fmean(correlation(each[p][a:b], each[q][a:b]) for i, p in enumerate(names) for q in names[i+1:])
        up, wild = 0, {a.security: [0.0, 0.0] for a in self.years["together"][0].assets}
        for y in self.years["together"]:
            _, each = moves(y)
            early, late = link(each, 60, 140), link(each, -80, None)
            self.assertGreater(abs(early-late), 0.2)
            up += late > early
            for s, x in each.items():
                calm, joint = (x[60:140], x[-80:]) if late > early else (x[-80:], x[60:140])
                wild[s][0], wild[s][1] = wild[s][0]+stdev(calm)**2, wild[s][1]+stdev(joint)**2
        self.assertTrue(3 <= up <= 13)
        for s, (calm, joint) in wild.items():                    # Every share, also the ones that react most to the market.
            self.assertTrue(0.8 < joint/calm < 1.25, (s, joint/calm))

    def test_gaps_shocks_and_calm(self):
        def far(y, size):
            c = closes(y)
            return sum(abs(float(b.opening)/c[b.security][i]-1) > size for i, d in enumerate(y.days[1:]) for b in d.bars)
        self.assertGreater(min(far(y, 0.08) for y in self.years["gaps"]), 20)
        self.assertLess(max(far(y, 0.08) for w in ("rising", "sideways", "streaks") for y in self.years[w]), 3)
        for y in self.years["shocks"]:
            self.assertGreaterEqual(sum(fmean(float(b.opening) for b in d.bars)/fmean(float(b.close) for b in e.bars)-1 < -0.015 for e, d in zip(y.days[60:], y.days[61:])), 1)

    def test_a_sector_falls_alone_and_turnover_dries_up(self):
        alone = 0
        for y in self.years["sector gaps"]:
            c = closes(y)
            for i, d in enumerate(y.days[1:]):
                fell = {b.security for b in d.bars if float(b.opening)/c[b.security][i]-1 < -0.05}
                if len(fell) > 1:
                    alone += len({next(a.sector for a in y.assets if a.security == s) for s in fell}) == 1
        self.assertGreater(alone, 30)
        for y in self.years["drought"]:
            dry = [min(b.volume for b in d.bars) < 100_000 for d in y.days]
            self.assertEqual(sum(dry), 60)
            self.assertFalse(any(dry[:st.WARMUP]))

    def follow(self, y):
        """[(day, change from the first opening to the last close of a setup, score)], without any account."""
        rows = [{b.security: b for b in d.bars} for d in y.days]
        return [(i, float(rows[i+5][s.security].close/rows[i+1][s.security].opening-1), s.score) for i, d in enumerate(y.days) for s in d.signals]

    def test_edges_and_streaks(self):
        gain = lambda e: fmean(x for i in range(16) for _, x, _ in self.follow(st.tape("sideways", e, i)))
        self.assertLess(abs(gain("none")), 0.003)
        self.assertTrue(0.004 < gain("favourable")-gain("none") < 0.011)
        drift = lambda e: fmean(fmean(moves(st.tape("sideways", e, i))[0][60:]) for i in range(16))
        self.assertTrue(gain("none") < gain("weak") < gain("favourable"))
        self.assertLess(fmean(x for y in self.years["adverse"] for _, x, _ in self.follow(y)), gain("none"))
        self.assertTrue(0.0002 < drift("favourable")-drift("none") < 0.0010)                 # Only while a setup lasts. Otherwise it would be 0.0015.
        def lasting(w):
            pairs = []
            for y in self.years[w]:
                days = {}
                for i, x, _ in self.follow(y):
                    days.setdefault(i//10, []).append(x)
                b = [fmean(v) for _, v in sorted(days.items())]
                pairs += list(zip(b, b[1:]))
            return correlation(*zip(*pairs))
        self.assertGreater(lasting("streaks"), lasting("sideways")+0.25)

    def test_the_score_knows_nothing(self):
        rows = [x for w in ("sideways", "rising") for y in self.years[w] for x in self.follow(y)]
        self.assertLess(abs(correlation([x for _, x, _ in rows], [s for *_, s in rows])), 0.05)

    def test_days_that_touch_both_levels_exist(self):
        both = 0
        for y in self.years["wilder"]:
            rows = [{b.security: b for b in d.bars} for d in y.days]
            both += sum(rows[i+k][s.security].low <= s.stop and rows[i+k][s.security].high >= s.target for i, d in enumerate(y.days) for s in d.signals for k in range(1, 6))
        self.assertGreater(both, 3)


class Schedules(unittest.TestCase):
    def test_days_without_setups_and_the_start(self):
        self.assertEqual(st.schedule({2: [0.5, 0.1, 0.2], 5: [0.4]}, 7), [0.2, 0.2, 0.2, 0.2, 0.2, 0.4, 0.4])
        for bad in ({}, {7: [0.5]}, {0: []}, {0: [1.2]}, {True: [0.5]}):
            with self.assertRaises(ValueError):
                st.schedule(bad, 7)

    def test_the_lending_year_is_fixed_in_advance_and_comes_from_any_market(self):
        lent = [st.donor("wilder", "none", n, d) for n in range(400) for d in range(st.DRAWS)]
        self.assertEqual(lent, [st.donor("wilder", "none", n, d) for n in range(400) for d in range(st.DRAWS)])
        self.assertEqual({w for w, _, _ in lent}, set(st.WORLDS))
        self.assertTrue(all(st.path_id("calibration", *x) for x in lent))


class Luck(unittest.TestCase):
    def test_a_few_very_bad_years_do_not_look_safe_too_often(self):
        """The true mean lies exactly on the limit, so every claim is false. The strictest step for one method is 0.4%, and 2% is used here because it can be counted."""
        r, runs, level = random.Random(5), 3000, 0.02
        shapes = dict(even=lambda: r.gauss(0, 1), rare_losses=lambda: 0.05-1*(r.random() < 0.05)+r.gauss(0, 0.05), long_tail=lambda: 1-r.expovariate(1), rare_gains=lambda: (r.random() < 0.05)-0.05+r.gauss(0, 0.05))
        for name, draw in shapes.items():
            wrong = sum(st.chance([draw() for _ in range(100)]) <= level for _ in range(runs))/runs
            self.assertLess(wrong, 0.032, name)

    def test_holm_by_hand(self):
        self.assertEqual(st.holm(dict(a=0.01, b=0.02, c=0.03), 0.05), {"a", "b", "c"})
        self.assertEqual(st.holm(dict(a=0.01, b=0.03, c=0.03), 0.05), {"a"})
        self.assertEqual(st.holm(dict(a=0.02, b=0.001), 0.01), {"b"})


class Rule(unittest.TestCase):
    """Forty invented years instead of 400, so that the rule itself can be tried often."""
    def setUp(self):
        few = patch.object(st, "PATHS", 40)
        few.start()
        self.addCleanup(few.stop)
        zero = [0.0]*40
        self.rows = {}
        for m in st.METHODS:
            for w in st.WORLDS:
                for e in st.EDGES:
                    for c in st.COSTS:
                        for x in st.ENDS:
                            self.rows[m, w, e, c, x] = dict(paths=st.registered("study", w, e, 40), method=zero, fixed=zero, smaller=self.numbers(0), avoided=[5.0]*40, missed=[5.0]*40, added=zero, fall=[300.0]*40, fall_smaller=self.numbers(300), used=[0.2]*40, used_smaller=[0.2]*40,
                                                            timing=[(300.0, 300.0)]*40, fall_start=[(300.0, 300.0)]*40, tail=[(-1.0, -1.0)]*40, days_under=[(9, 9)]*40, breaches=[(0, 0)]*40, fees=[(4.0, 4.0)]*40, trades=[(30, 30)]*40)
        self.sealed = {}

    def numbers(self, mean, error=1.0):
        half = error*sqrt(40)
        return [mean+half, mean-half]*20

    def put(self, *keys, **values):
        self.rows = {k: {n: v for n, v in {**r, **(values if set(keys) <= set(k) else {})}.items() if n != "seal"} for k, r in self.rows.items()}

    def judge(self, **more):
        for k, r in self.rows.items():
            if "seal" not in r:
                same = (k, *map(id, r.values()))
                self.rows[k] = dict(r, seal=self.sealed.setdefault(same, st.seal(r, k)))
        return st.judge(self.rows, more.pop("sources", st.ENGINE), **more)

    def verdict(self, method="adaptive"):
        return self.judge()[method]

    def better(self, fall=100, timing=60, error=1.0, *keys):
        self.put("adaptive", "wilder", "none", *keys, fall_smaller=self.numbers(300+fall, error), timing=[(300.0+timing+5, 300.0+timing-5)]*40)

    def test_the_four_verdicts(self):
        self.assertEqual({m: r["verdict"] for m, r in self.judge().items()}, dict.fromkeys(st.METHODS, "ONLY SMALLER"))
        self.better()
        found = self.verdict()
        self.assertEqual((found["verdict"], found["helps"], found["harms"]), ("USEFUL", [("wilder", "none")], []))
        self.assertEqual(found["shown"], dict(avoided=5, missed=5, added=0))
        self.assertEqual(self.verdict("drawdown")["verdict"], "ONLY SMALLER")
        self.put("adaptive", "rising", "favourable", "stressed", "stop first", smaller=self.numbers(49))
        self.assertEqual(self.verdict()["verdict"], "UNCLEAR")
        self.put("adaptive", "rising", "favourable", "stressed", "stop first", smaller=self.numbers(56))
        found = self.verdict()
        self.assertEqual((found["verdict"], found["harms"]), ("HARMFUL", [("rising", "favourable")]))

    def test_thenas_three_counterexamples(self):
        """She got USEFUL, ONLY SMALLER and USEFUL from the first version."""
        self.put("volatility", "rising", "favourable", fall_smaller=[150.0, 550.0]*20, timing=[(400.0, 400.0)]*40)       # -150 and +250: 50 on average, and wide.
        self.assertEqual(self.verdict("volatility")["verdict"], "UNCLEAR")
        self.put("volatility", "rising", "favourable", fall=[3000.0]*40, fall_smaller=[1000.0, 5400.0]*20, timing=[(3100.0, 3100.0)]*40)
        self.assertEqual(self.verdict("volatility")["verdict"], "UNCLEAR")
        self.put("volatility", "rising", "favourable", fall=[300.0]*40, fall_smaller=[400.0]*40, timing=[(400.0, 400.0)]*40, avoided=[-10.0]*40, missed=[-20.0]*40)
        with self.assertRaisesRegex(ValueError, "never below zero"):
            self.judge()

    def test_help_must_clear_its_limit_at_every_cost_and_both_ends(self):
        for name, keys, change in (("one cost", ("doubled",), dict(fall_smaller=self.numbers(300))), ("one end", ("normal", "target first"), dict(fall_smaller=self.numbers(352))), ("the schedule", ("stressed", "stop first"), dict(timing=[(324.0, 324.0)]*40))):
            with self.subTest(name):
                self.setUp()
                self.better()
                self.put("adaptive", "wilder", "none", *keys, **change)
                self.assertNotEqual(self.verdict()["verdict"], "USEFUL")
                self.assertEqual(self.verdict()["helps"], [])

    def test_one_chance_finding_among_many_is_not_harm(self):
        self.put("adaptive", "rising", "none", "normal", "stop first", smaller=self.numbers(53.5))                      # 3.5 errors past the limit. A single question would need 2.1.
        self.assertEqual(self.verdict()["verdict"], "UNCLEAR")

    def test_a_deeper_fall_is_harm_too(self):
        self.put("adaptive", "gaps", "weak", "doubled", fall_smaller=self.numbers(230))
        self.assertEqual(self.verdict()["harms"], [("gaps", "weak")])

    def test_two_draws_are_one_year(self):
        self.better()
        self.put("adaptive", "wilder", "none", timing=[(100.0, 700.0)]*40)       # On average 100 better, and one of the two far worse.
        self.assertEqual(self.verdict()["verdict"], "USEFUL")
        self.put("adaptive", "wilder", "none", timing=[(100.0, 520.0)]*40)       # On average 10 better.
        self.assertNotEqual(self.verdict()["verdict"], "USEFUL")

    def test_a_smaller_size_that_uses_other_money_is_no_comparison(self):
        self.put("adaptive", used_smaller=[0.23]*40)
        self.assertEqual((self.verdict()["verdict"], self.verdict()["same_use"], self.verdict("drawdown")["verdict"]), ("UNCLEAR", False, "ONLY SMALLER"))

    def test_nothing_may_be_missing_moved_or_unexplained(self):
        key = next(iter(self.rows))
        first = self.rows[key]
        for change, message in ((dict(method=[0.0]*39), "not a zero"), (dict(tail=[(float("nan"), 0.0)]*40), "not a zero"), (dict(fixed=[None]*40), "not a zero"), (dict(paths=first["paths"][::-1]), "order"), (dict(paths=(first["paths"][0],)*40), "order"), (dict(paths=st.registered("reserve", key[1], key[2], 40)), "order"),
                                (dict(extra=[0.0]*40), "columns"), (dict(missed=[4.0]*40), "do not explain"), (dict(fees=[(-1.0, 0.0)]*40), "never below"), (dict(fall=[10001.0]*40), "over 100%"), (dict(fixed=[1.0]*40, method=[1.0]*40), "same Fixed")):
            with self.subTest(message), self.assertRaisesRegex(ValueError, message):
                self.setUp()
                self.put(*key, **change)
                self.judge()
        self.setUp()
        self.judge()
        moved = [7.0, *[0.0]*39]
        self.rows[key] = dict(self.rows[key], smaller=moved)       # Changed after it was sealed.
        with self.assertRaisesRegex(ValueError, "sealed"):
            st.judge(self.rows, st.ENGINE)
        for more in (dict(part="calibration"), dict(sources={**st.ENGINE, "adaptive_risk.py": "0"*64})):
            self.setUp()
            with self.assertRaisesRegex(ValueError, "registered engine"):
                self.judge(**more)
        self.rows.pop(key)
        with self.assertRaisesRegex(ValueError, "complete"):
            self.judge()

    def test_relocating_an_intact_cell_is_detected(self):
        self.judge()
        key = ("adaptive","rising","none","normal","stop first")
        for index, other in ((0,"drawdown"), (3,"doubled"), (4,"target first")):
            new = (*key[:index],other,*key[index+1:])
            saved = self.rows[new]
            self.rows[new] = self.rows[key]
            with self.assertRaisesRegex(ValueError,"sealed"):
                st.judge(self.rows,st.ENGINE)
            self.rows[new] = saved

    def test_unmatched_effect_cannot_decide_either_way(self):
        self.put("adaptive",used_smaller=[0.30]*40,smaller=self.numbers(99))
        v = self.verdict()
        self.assertEqual((v["verdict"],v["same_use"],v["harms"]),("UNCLEAR",False,[]))
        self.put("adaptive",used=[0.0]*40,used_smaller=[0.0]*40,smaller=self.numbers(0))
        self.assertEqual(self.verdict()["verdict"],"UNCLEAR")

    def test_harm_without_a_fair_control_is_shown_and_decides_nothing(self):
        self.put("adaptive", used_smaller=[0.187]*40, smaller=self.numbers(2000))
        v = self.verdict()
        self.assertEqual((v["verdict"], v["harms"], len(v["apparent_harms"])), ("UNCLEAR", [], len(st.WORLDS)*len(st.EDGES)))
        self.put("adaptive", used_smaller=[0.2]*40)
        v = self.verdict()
        self.assertEqual((v["verdict"], len(v["harms"]), v["apparent_harms"]), ("HARMFUL", len(st.WORLDS)*len(st.EDGES), []))

    def test_a_loss_is_a_fall(self):
        lost = dict(method=[-500.0]*40, missed=[505.0]*40, smaller=self.numbers(-500), fall_smaller=[600.0]*40)
        for change in (dict(lost, fall=[499.0]*40), dict(lost, fall=[500.0]*40, fall_smaller=[490.0]*40)):
            self.put("adaptive", **change)
            with self.assertRaisesRegex(ValueError, "fallen at least as far"):
                self.judge()
        self.put("adaptive", **dict(lost, fall=[500.0]*40))
        self.judge()

    def test_nothing_comes_from_no_trades(self):
        for change in (dict(trades=[(0, 30)]*40), dict(trades=[(30, 0)]*40), dict(trades=[(0, 30)]*40, used=[0.0]*40), dict(trades=[(0, 30)]*40, fees=[(0.0, 4.0)]*40)):
            self.setUp()
            self.put("adaptive", **change)
            with self.assertRaisesRegex(ValueError, "Without a trade"):
                self.judge()
        self.setUp()
        self.put("adaptive", trades=[(0, 30)]*40, used=[0.0]*40, fees=[(0.0, 4.0)]*40)
        self.assertEqual(self.verdict()["verdict"], "UNCLEAR")

    def test_opposite_mismatches_are_visible_under_the_global_rule(self):
        self.put("adaptive","rising",used_smaller=[0.35]*40)
        self.put("adaptive","falling",used_smaller=[0.05]*40)
        v = self.verdict()
        self.assertTrue(v["same_use"])
        self.assertEqual({k[0] for k in v["unmatched_cells"]},{"rising","falling"})

    def test_impossible_counts(self):
        for name,value in (("trades",2.5),("days_under",253),("breaches",1.5)):
            self.put("adaptive",**{name:[(value,0)]*40})
            with self.assertRaisesRegex(ValueError,"whole numbers|underwater"):
                self.judge()
            self.put("adaptive",**{name:[(0,0)]*40})

    def test_it_can_only_describe(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            st.main(["--describe"])
        self.assertIn("NOT RUN", out.getvalue())
        self.assertEqual([n for n in dir(st) if n in ("run", "replay", "account", "compare")], [])


if __name__ == "__main__":
    unittest.main()

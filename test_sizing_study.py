"""The design of the sizing study: each invented market is what it claims to be, and the rule gives known verdicts. No sizing method is run here."""
import contextlib
import io
from math import sqrt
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
        self.assertEqual(st.tape("gaps", "real", 3), st.tape("gaps", "real", 3))
        others = [st.tape("gaps", "real", 3), st.tape("gaps", "real", 4), st.tape("gaps", "none", 3), st.tape("gaps", "real", 3, "study"), st.tape("gaps", "real", 3, "reserve"), st.tape("rising", "real", 3)]
        self.assertEqual(len({y.days[0].bars for y in others}), 6)
        for bad in (("other", "none", 0), ("gaps", "x", 0), ("gaps", "none", -1), ("gaps", "none", True), ("gaps", "none", 0, "x")):
            with self.assertRaises(ValueError):
                st.tape(*bad)

    def test_another_future_changes_nothing_before_it(self):
        real = st.weather
        with patch.object(st, "weather", lambda w, r: [x if i <= 150 else (0.05, 0.03, 0.03, 0.5, 0.0, 0.05) for i, x in enumerate(real(w, r))]):
            other = st.tape("shocks", "real", 1)
        same = st.tape("shocks", "real", 1)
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

    def test_shares_move_together_and_only_that_changes(self):
        def link(each, a, b):
            names = list(each)[1:]
            return fmean(correlation(each[p][a:b], each[q][a:b]) for i, p in enumerate(names) for q in names[i+1:])
        up = 0
        for y in self.years["together"]:
            _, each = moves(y)
            early, late = link(each, 60, 140), link(each, -80, None)
            self.assertGreater(abs(early-late), 0.4)
            up += late > early
            wild = lambda a, b: fmean(stdev(x[a:b]) for x in each.values())
            self.assertLess(max(wild(60, 140), wild(-80, None))/min(wild(60, 140), wild(-80, None)), 1.35)
        self.assertTrue(3 <= up <= 13)

    def test_gaps_shocks_and_calm(self):
        def far(y, size):
            c = closes(y)
            return sum(abs(float(b.opening)/c[b.security][i]-1) > size for i, d in enumerate(y.days[1:]) for b in d.bars)
        self.assertGreater(min(far(y, 0.08) for y in self.years["gaps"]), 20)
        self.assertLess(max(far(y, 0.08) for w in ("rising", "sideways", "streaks") for y in self.years[w]), 3)
        for y in self.years["shocks"]:
            self.assertGreaterEqual(sum(fmean(float(b.opening) for b in d.bars)/fmean(float(b.close) for b in e.bars)-1 < -0.015 for e, d in zip(y.days[60:], y.days[61:])), 1)

    def follow(self, y):
        """[(day, change from the first opening to the last close of a setup, score)], without any account."""
        rows = [{b.security: b for b in d.bars} for d in y.days]
        return [(i, float(rows[i+5][s.security].close/rows[i+1][s.security].opening-1), s.score) for i, d in enumerate(y.days) for s in d.signals]

    def test_edges_and_streaks(self):
        gain = lambda e: fmean(x for i in range(16) for _, x, _ in self.follow(st.tape("sideways", e, i)))
        self.assertLess(abs(gain("none")), 0.003)
        self.assertTrue(0.004 < gain("real")-gain("none") < 0.011)
        drift = lambda e: fmean(fmean(moves(st.tape("sideways", e, i))[0][60:]) for i in range(16))
        self.assertTrue(0.0002 < drift("real")-drift("none") < 0.0010)                 # Only while a setup lasts. Otherwise it would be 0.0015.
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


class Rule(unittest.TestCase):
    def numbers(self, mean, error=1.0):
        half = error*sqrt(st.PATHS-1)
        return [mean+half, mean-half]*(st.PATHS//2)

    def setUp(self):
        self.all = {(m, w, e, c, x): dict(money=self.numbers(0), fall=self.numbers(0), timing=self.numbers(0), taken=self.numbers(5), given=self.numbers(5)) for m in st.METHODS for w in st.WORLDS for e in st.EDGES for c in st.COSTS for x in st.ENDS}

    def put(self, keys, **values):
        for k in self.all:
            if all(want in k for want in keys):
                self.all[k] = dict(self.all[k], **values)

    def verdict(self, method="adaptive"):
        return st.judge(self.all)[method]

    def test_the_four_verdicts(self):
        self.assertEqual({m: r["verdict"] for m, r in st.judge(self.all).items()}, dict.fromkeys(st.METHODS, "ONLY SMALLER"))
        self.put(("adaptive", "wilder", "none"), fall=self.numbers(60), timing=self.numbers(20))
        self.assertEqual(self.verdict(), dict(verdict="USEFUL", helps=[("wilder", "none")], harms=[]))
        self.assertEqual(self.verdict("drawdown")["verdict"], "ONLY SMALLER")
        self.put(("adaptive", "rising", "real", "stressed", "stop first"), money=self.numbers(-49))
        self.assertEqual(self.verdict()["verdict"], "UNCLEAR")
        self.put(("adaptive", "rising", "real", "stressed", "stop first"), money=self.numbers(-53))
        self.assertEqual(self.verdict(), dict(verdict="HARMFUL", helps=[("wilder", "none")], harms=[("rising", "real")]))

    def test_help_must_hold_at_every_cost_both_ends_and_against_other_times(self):
        for name, keys, change in (("one cost", ("adaptive", "wilder", "none", "doubled"), dict(fall=self.numbers(0))), ("one end", ("adaptive", "wilder", "none", "normal", "target first"), dict(fall=self.numbers(49))), ("timing", ("adaptive", "wilder", "none", "stressed", "stop first"), dict(timing=self.numbers(1)))):
            with self.subTest(name):
                self.setUp()
                self.put(("adaptive", "wilder", "none"), fall=self.numbers(60), timing=self.numbers(20))
                self.assertEqual(self.verdict()["verdict"], "USEFUL")
                self.put(keys, **change)
                self.assertEqual(self.verdict()["verdict"], "ONLY SMALLER")

    def test_eighty_questions_make_each_one_stricter(self):
        for errors, verdict in ((3.1, "ONLY SMALLER"), (3.5, "USEFUL")):           # 1.96 would do for a single question.
            self.setUp()
            self.put(("adaptive", "wilder", "none"), fall=self.numbers(60), timing=self.numbers(errors))
            self.assertEqual(self.verdict()["verdict"], verdict)

    def test_nothing_may_be_missing(self):
        key = next(iter(self.all))
        for bad in (dict(money=[0.0]*(st.PATHS-1)), dict(given=[float("nan"), *[0.0]*(st.PATHS-1)]), dict(taken=[None, *[0.0]*(st.PATHS-1)]), dict(extra=[0.0]*st.PATHS)):
            with self.subTest(list(bad)), self.assertRaisesRegex(ValueError, "not a zero|complete"):
                st.judge({**self.all, key: dict(self.all[key], **bad)})
        with self.assertRaisesRegex(ValueError, "complete"):
            st.judge({k: v for k, v in self.all.items() if k != key})

    def test_it_can_only_describe(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            st.main(["--describe"])
        self.assertIn("NOT RUN", out.getvalue())
        self.assertEqual([n for n in dir(st) if n in ("run", "replay", "account", "compare")], [])


if __name__ == "__main__":
    unittest.main()

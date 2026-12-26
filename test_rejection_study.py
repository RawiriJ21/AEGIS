"""The invented markets, the groups and the sums of the study of refused setups, by hand or a second way. Invented data only."""
from dataclasses import replace
from fractions import Fraction as F
from math import log
from statistics import fmean, stdev
import unittest

import adaptive_risk as risk
from capital_scan import NAMES, generated
import capital_use as use
import rejection_study as rs
import risk_rehearsal as rr

P = risk.revised("balanced", carry_close=True)
QUIET = "they say nothing"


def some(truth=QUIET, seed=1003, market="neutral", days=40):
    """A market with everything lifted, so that there are many setups."""
    bars = rs.world(days, seed, market, truth)
    return bars, use.signals(bars, use.raw(bars, days), frozenset(("relative volume",)))[0]


class Worlds(unittest.TestCase):
    def test_nothing_told_is_the_known_market(self):
        for seed, market in ((3, "neutral"), (4, "down"), (1000, "up")):
            self.assertEqual(rs.world(20, seed, market, QUIET), generated(20, seed, settle=True, market=market))

    def test_a_longer_market_begins_in_the_same_way(self):
        for truth in rs.TRUTHS:
            short, long = (rs.world(n, 1001, "down", truth) for n in (20, 40))
            self.assertTrue(all(long[k][:len(short[k])] == short[k] for k in NAMES))

    def test_the_push_is_the_one_that_was_told(self):
        """Close against opening, where the same draw without the push is known. SPY is pushed like any other."""
        self.assertEqual(rs.TRUTHS, {QUIET: (0, 0), "high volume runs on": (0.015, 0), "high volume falls back": (-0.015, 0), "gaps run on": (0, 1), "gaps fall back": (0, -1)})
        plain = rs.world(20, 1002, "neutral", QUIET)["AMD"]
        for truth, (high, gap) in rs.TRUTHS.items():
            rows, loud, gaps, day = rs.world(20, 1002, "neutral", truth)["AMD"], [], [], []
            for i, r in enumerate(rows):
                if i:
                    gaps.append(r[1]/rows[i-1][4]-1)
                told = high/5*sum(loud[-5:])+gap/5*sum(gaps[-5:])
                if i > 30:
                    day.append(log(r[4]/r[1])-log(plain[i][4]/plain[i][1])-told)
                loud.append(0 if i < 20 else 1 if r[5]/fmean(x[5] for x in rows[i-20:i]) >= 1.5 else -0.15/0.85)
            self.assertLess(max(map(abs, day)), 0.0008, truth)        # Whole cents.
            self.assertEqual([r[5] for r in rows], [r[5] for r in plain])

    def test_volume_moves_nothing_on_average(self):
        high = [rs.relative(rows[i-20:i+1]) >= 1.5 for s in range(1000, 1010) for rows in rs.world(20, s, "neutral", QUIET).values() for i in range(20, len(rows))]
        self.assertAlmostEqual(fmean(high), rs.HIGH, delta=0.01)


class Setups(unittest.TestCase):
    def test_a_group_knows_only_the_opening(self):
        _, tape = some()
        seen = set()
        for i, d in enumerate(tape.days):
            for s in d.signals:
                turned = lambda b: replace(b, high=max(b.opening, s.high)*2, low=min(b.opening, s.low)/2, close=b.opening)
                rest = tape.days[:i+1]+tuple(replace(x, bars=tuple(map(turned, x.bars))) for x in tape.days[i+1:])
                where = rs.place(tape, s, i)
                seen.add(where)
                self.assertEqual(where, rs.place(replace(tape, days=rest), s, i))
        self.assertEqual(seen, {"inside", "below", "above"})

    def test_one_setup_by_hand(self):
        """Bought at 100, sold at the target of 106 on the second day. Both shares together did 3% and 1%."""
        s = rr.Signal("x", "A", None, F(98), F(102), F(95), F(106), 5, 80, "mixed")
        bar = lambda name, o, h, l, c: rr.Bar(name, *map(F, (o, h, l, c)), 1000)
        tape = rr.Tape("x", (), (rr.Day(None, ()), rr.Day(None, (bar("A", 100, 101, 99, 100), bar("B", 50, 51, 49, 50))), rr.Day(None, (bar("A", 100, 107, 99, 103), bar("B", 50, 51, 49, F(101, 2)))), *[rr.Day(None, ())]*3))
        self.assertAlmostEqual(rs.alone(tape, s, 0, P, 1), (0.06-0.0005*2.06-0.02)*10_000)
        self.assertAlmostEqual(rs.alone(tape, s, 0, P, 2), (0.06-0.0010*2.06-0.02)*10_000)
        self.assertIsNone(rs.alone(tape, replace(s, target=F(100)), 0, P, 1))

    def test_costs_and_fall_a_second_way(self):
        for costs in (1, 2):
            bars, tape = some()
            got = use.account(tape, P, frozenset(("relative volume",)), costs)
            paid, setups = F(0), {s.key: (s, i) for i, d in enumerate(tape.days) for s in d.signals}
            for key, (q, net) in got["trades"].items():
                s, i = setups[key]
                rows = [next(b for b in d.bars if b.security == s.security) for d in tape.days[i+1:i+6]]
                end = next(e for n, b in enumerate(rows, 1) if (e := rr.exit_at(s, b, n, P.ambiguity)))[0]
                paid += F(5*costs, 10_000)*q*(rows[0].opening+end)
            x = rs.summary(got, tape, P, costs)
            self.assertGreater(paid, 0)
            self.assertAlmostEqual(x["costs"], float(paid))
            self.assertEqual((x["net"], x["trades"]), (float(got["net"]), len(got["trades"])))
        self.assertAlmostEqual(rs.summary(dict(got, trades={}, navs=[F(100), F(110), F(99), F(120), F(114)]), tape, P, 1)["fall"], 1000)

    def test_every_refused_setup_is_counted_once(self):
        volume = 0
        for seed in (1003, 1005):
            *_, row = rs.one((seed, "up", QUIET, 40, 1))
            groups = [k for k, _ in row["single"]]
            refused = groups.count("refused for volume")
            volume += refused
            self.assertEqual(refused, sum(k.startswith("volume ") for k in groups))
            for rule in rs.RULES:
                x = row["rules"][rule]
                self.assertAlmostEqual(x["effect"], x["avoided"]-x["missed"]+x["added"])
                self.assertAlmostEqual(x["effect"], row["base"]["net"]-x["without"]["net"])
                self.assertAlmostEqual(x["better"], row["base"]["net"]-x["small"]["net"])
                self.assertAlmostEqual(x["calmer"], x["small"]["fall"]-row["base"]["fall"])
                self.assertAlmostEqual(x["small"]["use"], row["base"]["use"], delta=25)       # In bp. Whole shares, so one market is matched roughly and many well.
        self.assertGreater(volume, 3)

    def test_only_low_volume_is_called_refused_for_volume(self):
        bars = rs.world(40, 1003, "up", QUIET)
        table = use.raw(bars, 40)
        known = {s.key for d in use.signals(bars, table)[0].days for s in d.signals}
        tape, want = use.signals(bars, table, frozenset(("relative volume",)))[0], []
        for i, d in enumerate(tape.days):
            for s in d.signals:
                rows = bars[s.security][:159+i+1]
                self.assertEqual(rows[-1][0], str(d.day))
                if s.key not in known and rows[-1][5] < 1.5*fmean(r[5] for r in rows[-21:-1]) and rs.place(tape, s, i) == "inside" and (x := rs.alone(tape, s, i, P, 1)) is not None:
                    want.append(x)
        self.assertEqual(want, [x for k, x in rs.one((1003, "up", QUIET, 40, 1))[-1]["single"] if k == "refused for volume"])


class Sums(unittest.TestCase):
    def test_setups_of_one_market_count_together(self):
        alone = rs.average([[1.0], [2.0], [6.0]])
        self.assertAlmostEqual(alone[1], stdev([1, 2, 6])/3**0.5)
        self.assertAlmostEqual(alone[4], 1)
        copies = rs.average([[x]*4 for x in (1.0, 2.0, 6.0)])
        self.assertAlmostEqual(copies[1], alone[1])              # Four copies are no new evidence.
        self.assertGreater(copies[4], 3)
        self.assertEqual((copies[0], copies[2]), (3, 12))
        self.assertEqual(rs.average([[1.0, 5.0], [], [3.0]])[2], 3)

    def test_the_answer_needs_more_than_two_errors(self):
        self.assertEqual([rs.verdict(m, 1, 10, 100) for m in (2.8, 2.9, -2.8, -2.9)], ["not shown", "PRESERVES", "not shown", "LOSES"])
        self.assertEqual(rs.verdict(2.8, 1, 1, 100), "PRESERVES")

    def test_setups_needed(self):
        self.assertEqual(rs.setups_needed(25, 250, 1), 1051)     # (1.960+1.282)² × (250/25)²
        self.assertEqual((rs.setups_needed(25, 250, 0.5), rs.setups_needed(25, 250, 2)), (1051, 2102))


if __name__ == "__main__":
    unittest.main()

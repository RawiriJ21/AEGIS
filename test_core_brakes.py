"""The brake on the momentum core: what it knew, the money a second way, the marks, and the lock. Invented data only."""
from contextlib import redirect_stderr, redirect_stdout
from decimal import Decimal as D, getcontext
import importlib.util
import io
from pathlib import Path
from random import Random
from statistics import fmean, stdev
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import core_brakes as cb
import long_history
import snapshots

getcontext().prec = 50


def record(seed=1, world="long falls"):
    """A saved record in the form of Step A, with invented returns in percent."""
    core, cash, market = cb.invented(world, seed, 1194)
    keys = long_history.months(long_history.FACTOR_START, long_history.END)
    return dict(rows=[[*k, f"{c*100:.2f}" if k >= long_history.START else None, f"{(m-r)*100:.2f}", f"{r*100:.2f}"] for k, c, r, m in zip(keys, core, cash, market, strict=True)])


def ledger(core, cash, share, fee):
    """Dollars in two pots. Every month the pots are set again and the costs are paid from the money of the start."""
    stocks, bank, out = D(0), D(1000), []
    for r, c, w in zip(core, cash, share):
        money = stocks+bank
        want = money*D(w)
        cost = D(fee)*(abs(want-stocks)+D(cb.TURN)*want)
        grown, interest = want*(1+D(r)), (money-want)*(1+D(c))
        end = grown+interest-cost
        out.append(float(end/money-1))
        whole = grown+interest                               # Costs come out of both pots alike, so the mix stays.
        stocks, bank = end*grown/whole, end*interest/whole
    return out


class Brake(unittest.TestCase):
    def test_it_knows_only_the_months_before(self):
        *_, market = cb.invented("long falls", 3, 240)
        share = cb.trend(market)
        self.assertEqual(set(share), {0.0, 1.0})
        for i in range(0, 240, 7):
            self.assertEqual(share[:i+1], cb.trend(market[:i]+[-0.5, 0.9]*5)[:i+1])

    def test_by_hand(self):
        """Ten level months, then a fall of 10%. The next month is out. After a rise of 30% it is in again."""
        self.assertEqual(cb.trend([0.0]*10+[-0.1, 0.0, 0.3, 0.0]), [1.0]*11+[0.0, 0.0, 1.0])

    def test_no_answer_before_ten_months(self):
        self.assertEqual(cb.trend([0.0, -0.5]+[0.0]*10), [1.0]*10+[0.0, 1.0])

    def test_level_with_its_average_is_in(self):
        self.assertEqual(cb.trend([0.0]*24), [1.0]*24)

    def test_the_same_rule_as_a_second_reading(self):
        *_, market = cb.invented("storms", 4, 300)
        level = [1.0]
        for r in market:
            level.append(level[-1]*(1+r))
        want = [1.0 if i < 10 or level[i]*10 >= sum(level[i-9:i+1])*(1-1e-15) else 0.0 for i in range(300)]
        self.assertEqual(cb.trend(market), want)


class Money(unittest.TestCase):
    def test_two_pots_agree(self):
        rng = Random(5)
        core, cash, market = cb.invented("snap back", 5, 120)
        for share in (cb.trend(market), [0.7]*120, [rng.random() for _ in range(120)], [1.0]*120, [0.0]*120):
            for fee in (0.0005, 0.005):
                for a, b in zip(cb.account(core, cash, share, fee), ledger(core, cash, share, fee), strict=True):
                    self.assertAlmostEqual(a, b, places=12)

    def test_leaving_costs_once(self):
        """All in, then out, then out. The first purchase, two months of the portfolio's own trades, and one sale."""
        got = cb.account([0.0]*4, [0.0]*4, [1.0, 1.0, 0.0, 0.0], 0.001)
        for a, b in zip(got, [-0.0017, -0.0007, -0.001, 0.0]):
            self.assertAlmostEqual(a, b)

    def test_years_and_falls(self):
        months = [0.1]+[0.0]*11+[-0.5]+[0.0]*10+[0.2]+[0.3]*5
        for a, b in zip(cb.years(months), [0.1, -0.4], strict=True):
            self.assertAlmostEqual(a, b)
        self.assertAlmostEqual(cb.worst([0.1, -0.5, 0.2, -0.1, 2.0]), 0.5)
        self.assertEqual(cb.worst([-0.25, 0.1]), 0.25)       # The start counts as a high.
        self.assertEqual([round(cb.beyond(x), 3) for x in (0.2, -0.1, -0.15, -0.5)], [0, 0, 0.05, 0.4])


class Verdict(unittest.TestCase):
    def test_the_control_holds_as_much_on_average(self):
        core, cash, market = cb.invented("long falls", 6)
        x = cb.judge(core, cash, market, 2)
        share = cb.trend(market)[12:]
        self.assertAlmostEqual(x["held"], fmean(share))
        full, mine, less = (ledger(core[12:], cash[12:], s, 0.001) for s in ([1.0]*len(share), share, [fmean(share)]*len(share)))
        y = [cb.years(v) for v in (full, mine, less, cash[12:])]
        saved, given = (fmean(max(0, -0.1-b)-max(0, -0.1-a) for a, b in zip(y[1], y[2])), fmean(a-b for a, b in zip(y[1], y[2])))
        both = [a-b+max(0, -0.1-b)-max(0, -0.1-a) for a, b in zip(y[1], y[2])]
        half = 1.98447*stdev(both)/98**0.5                   # Student t for 97 degrees of freedom and 95%.
        for got, want in ((x["saved"], saved), (x["given"], given), (x["score"][0], saved+given), (x["score"][1], saved+given-half), (x["score"][2], saved+given+half),
                          (x["kept"], (fmean(y[1])-fmean(y[3]))/(fmean(y[0])-fmean(y[3]))), (x["fall"], cb.worst(mine)/cb.worst(full)), (x["avoided"]-x["missed"], fmean(y[1])-fmean(y[0]))):
            self.assertAlmostEqual(got, want, places=5)
        self.assertGreater(min(x["avoided"], x["missed"]), 0)

    def test_every_mark_can_fail_alone(self):
        core, cash, market = cb.invented("long falls", 6)
        good = cb.judge(core, cash, market, 2)
        self.assertTrue(good["passed"] and all(good["marks"].values()))
        for name, value, mark in (("KEEP", good["kept"]+0.001, "keeps"), ("FALL", good["fall"]-0.001, "falls")):
            with patch.object(cb, name, value):
                x = cb.judge(core, cash, market, 2)
                self.assertEqual(([k for k, v in x["marks"].items() if not v], x["passed"]), ([mark], False))
        with patch.object(cb, "bounds", lambda v: (fmean(v), 0.0, 1.0)):
            x = cb.judge(core, cash, market, 2)
            self.assertEqual(([k for k, v in x["marks"].items() if not v], x["passed"]), (["better"], False))

    def test_one_good_half_is_not_enough(self):
        falls, snaps = cb.invented("long falls", 6, 612), cb.invented("snap back", 6, 600)
        for first, second in ((falls, snaps), (snaps, falls)):
            data = [list(a)+list(b) for a, b in zip(first, second)]
            self.assertFalse(cb.judge(*data, 2)["marks"]["lasts"])

    def test_whole_years_only(self):
        core, cash, market = cb.invented("storms", 1, 120)
        for bad in ((core[1:], cash[1:], market), (core, cash[1:], market), (core, cash, market[1:]), (core[:24], cash[:24], market[:24])):
            with self.assertRaisesRegex(ValueError, "whole years"):
                cb.judge(*bad, 2)
        self.assertEqual(cb.judge(core[12:], cash[12:], market, 2)["held"], fmean(cb.trend(market)[24:]))       # The market may begin earlier.

    def test_fixed_in_advance(self):
        self.assertEqual((cb.AVERAGE, cb.WARM, cb.FEE, cb.TURN, cb.BIG, cb.KEEP, cb.FALL), (10, 12, 0.0005, 0.7, 0.10, 0.75, 0.75))
        self.assertEqual(cb.AVERAGE, long_history.AVERAGE)

    def test_luck_and_strength(self):
        """150 fresh markets each: a brake that can know nothing hardly ever passes, and a strong one nearly always."""
        rate = lambda w: fmean(cb.one((w, s, 2))[1]["passed"] for s in range(50_000, 50_150))
        self.assertLessEqual(rate("nothing to see"), 0.035)
        self.assertEqual(rate("snap back"), 0)
        self.assertGreater(rate("long falls"), 0.85)


class Lock(unittest.TestCase):
    def test_the_history_stays_closed(self):
        self.assertFalse(cb.OPEN)
        with patch.object(long_history, "load", side_effect=AssertionError("opened")) as load, patch("builtins.open", side_effect=AssertionError("opened")), redirect_stderr(io.StringIO()) as out:
            self.assertEqual(cb.main(["--run"]), 1)
        load.assert_not_called()
        self.assertIn("No file was opened", out.getvalue())

    def test_the_record_is_read_as_step_a_reads_it(self):
        doc = record()
        core, cash, market = cb.history(doc)
        self.assertEqual((len(core), len(cash), len(market)), (1188, 1188, 1194))
        y, m, high, excess, rf = doc["rows"][6]
        self.assertEqual((y, m), (1927, 1))
        self.assertEqual((core[0], cash[0]), (float(high)/100, float(rf)/100))
        self.assertAlmostEqual(market[6], (float(excess)+float(rf))/100)
        doc["rows"][700][2] = "-99.99"
        with self.assertRaisesRegex(ValueError, "missing"):
            cb.history(doc)

    def test_the_whole_command_on_an_invented_file(self):
        doc = dict(record(2), schema=1, source=long_history.SOURCE, fetched="2026-12-27T00:00:00+00:00", files={})
        with TemporaryDirectory() as room, patch.object(cb, "OPEN", True), redirect_stdout(io.StringIO()) as out:
            root = Path(room)
            snapshots.unique_id(long_history.SOURCE, long_history.private(root, True), initialize=True)
            snapshots.save_once(doc, long_history.private(root, True))
            self.assertEqual(cb.main(["--run"], root), 0)
        with redirect_stdout(io.StringIO()) as want:
            cb.study(doc)
        self.assertEqual(out.getvalue(), want.getvalue())

    def test_a_calculation_written_apart_agrees(self):
        spec = importlib.util.spec_from_file_location("check", Path(__file__).parent/"examples/check-core-brakes.py")
        check = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(check)
        for world in cb.WORLDS:
            self.assertEqual(check.compare(record(7, world))[0], [])
        with patch.object(cb, "TURN", 0.6):
            self.assertTrue(check.compare(record(7))[0])

    def test_the_report_on_an_invented_record(self):
        for world, word in (("long falls", "PASS"), ("snap back", "FAIL")):
            with redirect_stdout(io.StringIO()) as out:
                x = cb.study(record(world=world))
            self.assertEqual(x["passed"], word == "PASS")
            self.assertIn(f"The brake · {word}", out.getvalue())
            self.assertEqual(out.getvalue().count("losses avoided"), 3)
            self.assertEqual(x["score"], cb.judge(*cb.history(record(world=world)), 2)["score"])       # Doubled costs decide.


if __name__ == "__main__":
    unittest.main()

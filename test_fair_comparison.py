"""Windows that add up to the path, and comparisons that are refused when they are not fair. Worked out by hand or by brute force. Invented data only."""
from contextlib import redirect_stdout
from copy import deepcopy
from dataclasses import replace
from fractions import Fraction as F
from functools import lru_cache
import io
from math import prod
from random import Random
import unittest
from unittest.mock import patch

import book_ledger as bl
import book_returns as br
import fair_comparison as fc
import paper_fakes
import paper_journal
import paper_rules as rules
import sessions

I = [d for d, x in enumerate(sessions.DAYS) if str(x) >= "2025-03-03"][0]
DAYS = [str(d) for d in sessions.DAYS[I:I+40]]
BEFORE = str(sessions.DAYS[I-1])


def rows(*values, capital=100, money=None):
    return tuple((DAYS[n], None if v is None else F(v), F((money or {}).get(n, 0 if n else capital))) for n, v in enumerate(values))


def run(*values, name="a", **more):
    x = rows(*values, **{k: more.pop(k) for k in ("capital", "money") if k in more})
    return fc.Run(name, x, **dict(dict(costs=(5, F(1, 20)), inputs={d: "p"+d for d, *_ in x}, benchmark=fc.ALL_500), **more))


class Windows(unittest.TestCase):
    def test_by_hand(self):
        got = fc.windows(rows(90, 99, 110, 88, 132), [DAYS[1], DAYS[3]])
        self.assertEqual([(w["start"], w["end"], w["state"], w["growth"], w["worst"]) for w in got],
                         [(None, DAYS[1], "measured", F(-1, 100), F(-1, 10)), (DAYS[1], DAYS[3], "measured", F(-1, 9), F(-1, 5)), (DAYS[3], DAYS[4], "partial", F(1, 2), 0)])

    def test_the_first_loss_is_measured_from_the_capital(self):
        (w,) = fc.windows(rows(80), [DAYS[0]])
        self.assertEqual((w["start"], w["growth"], w["worst"]), (None, F(-1, 5), F(-1, 5)))

    def test_a_path_that_can_be_read_only_once(self):
        path = rows(90, 99, 110)
        for marks in ([], [DAYS[1]]):
            self.assertEqual(fc.windows(iter(path), iter(marks)), fc.windows(path, marks))
        self.assertEqual(len(fc.windows(iter(path), [])), 1)
        seen = []
        for results in ([fc.compare(run(100, name="a"), run(100, name="b", benchmark="other"), DAYS[:1])], ):
            for given in (results, iter(results)):
                with redirect_stdout(io.StringIO()) as out:
                    fc.show(given)
                seen.append(out.getvalue())
        self.assertEqual(seen[0], seen[1])
        self.assertIn("not compared", seen[1])

    def test_they_multiply_to_the_whole_path_whatever_is_missing(self):
        for seed in range(300):
            r = Random(seed)
            n = r.randrange(1, 30)
            values = [None if r.random() < .25 else r.randrange(50, 200) for _ in range(n)]
            path = rows(*values)
            marks = sorted(r.sample(DAYS[:n], r.randrange(0, n+1)))
            got = fc.windows(path, marks)
            known = [v for v in values if v is not None]
            self.assertEqual(prod((1+w["growth"] for w in got if w["growth"] is not None), start=F(1)), F(known[-1], 100) if known else 1)
            self.assertEqual([w["start"] for w in got[1:]], [w["end"] for w in got[:-1]])            # No gap and no overlap.
            self.assertEqual((got[0]["start"], got[-1]["end"]) if got else None, (None, DAYS[n-1]) if got else None)
            self.assertEqual(sum(w["missing"] for w in got), values.count(None))
            self.assertEqual({m for w in got for m in w["joined"]} | {w["end"] for w in got if w["state"] == "measured"}, set(marks))
            for w in got:
                i, j = -1 if w["start"] is None else DAYS.index(w["start"]), DAYS.index(w["end"])
                inside = [100 if i < 0 else values[i], *values[i+1:j+1]]
                real = [v for v in inside if v is not None]
                deepest = min(F(b, a)-1 for k, a in enumerate(real) for b in real[k:])               # Every pair, by brute force.
                if w["growth"] is not None:
                    self.assertEqual((w["at_least"], w["worst"]), (deepest, None if None in inside else deepest))
            self.assertEqual(fc.errors([(w["start"], w["end"], w["growth"]) for w in got if w["growth"] is not None], path), [])

    def test_a_cut_without_a_value_joins_two_windows_and_says_so(self):
        got = fc.windows(rows(110, None, 121), [DAYS[0], DAYS[1], DAYS[2]])
        self.assertEqual([(w["start"], w["end"], w["growth"], w["joined"], w["missing"], w["worst"]) for w in got], [(None, DAYS[0], F(1, 10), (), 0, 0), (DAYS[0], DAYS[2], F(1, 10), (DAYS[1],), 1, None)])

        got = fc.windows(rows(110, None, 121, 133), DAYS[:4])
        self.assertEqual([w["joined"] for w in got], [(), (DAYS[1],), ()])                            # Only that one window is a joined one.

    def test_the_end_without_values_is_unknown_and_not_zero(self):
        got = fc.windows(rows(110, 120, None, None), [DAYS[0], DAYS[3]])
        self.assertEqual([(w["end"], w["state"], w["growth"]) for w in got], [(DAYS[0], "measured", F(1, 10)), (DAYS[1], "partial", F(1, 11)), (DAYS[3], "not measured", None)])
        got = fc.windows(rows(None, None), [DAYS[1]])
        self.assertEqual([(w["start"], w["state"], w["growth"], w["joined"]) for w in got], [(None, "not measured", None, (DAYS[1],))])

    def test_money_that_moves_over_a_gap_ends_what_is_known(self):
        got = fc.windows(rows(110, None, 230, 240, money={2: 100}), [DAYS[0], DAYS[2], DAYS[3]])
        self.assertEqual([(w["end"], w["state"]) for w in got], [(DAYS[0], "measured"), (DAYS[3], "not measured")])
        got = fc.windows(rows(110, 210, 231, money={1: 100}), [DAYS[0], DAYS[2]])
        self.assertEqual([w["growth"] for w in got], [F(1, 10), F(1, 10)])                           # Money that was added is no gain.

    def test_cuts_must_be_in_the_path(self):
        for marks in ([DAYS[1], DAYS[0]], [DAYS[0], DAYS[0]], [DAYS[9]]):
            with self.assertRaises(ValueError):
                fc.windows(rows(1, 2, 3), marks)


class Errors(unittest.TestCase):
    PATH = rows(110, 121, 60, 90, None, 99)

    def first(self, *claimed):
        found = fc.errors(claimed, self.PATH)
        return found[0] if found else None

    def test_what_a_wrong_report_gets_wrong(self):
        good = [(None, DAYS[1], F(21, 100)), (DAYS[1], DAYS[3], F(90, 121)-1), (DAYS[3], DAYS[5], F(1, 10))]
        self.assertEqual(fc.errors(good, self.PATH), [])
        self.assertIn("in no window", self.first(good[0], (DAYS[2], DAYS[3], F(1, 2)), good[2]))     # The fall of day 3 has disappeared.
        self.assertIn("counted twice", self.first(good[0], (DAYS[0], DAYS[3], F(90, 110)-1), good[2]))
        self.assertIn("in no window", self.first((DAYS[0], DAYS[1], F(1, 10)), *good[1:]))           # Starts after the first day, not from the capital.
        self.assertIn("the path says", self.first(good[0], (DAYS[1], DAYS[3], F(0)), good[2]))
        self.assertIn("known through "+DAYS[5], self.first(*good[:2]))
        self.assertIn("no growth can be given", self.first(*good[:2], (DAYS[3], DAYS[4], F(0)), (DAYS[4], DAYS[5], F(1, 10))))
        self.assertIn("not stated, although", self.first((None, DAYS[1], None), *good[1:]))
        self.assertIn("not a window", self.first((None, "2030-01-01", F(0))))


class Fair(unittest.TestCase):
    def test_equal_conditions_are_compared_from_the_capital(self):
        got = fc.compare(run(90, 99, 108), run(100, 110, 99, name="all"), DAYS[:3])
        self.assertEqual((got["state"], got["growth"], got["benchmark"], got["through"]), ("compared", F(8, 100), F(-1, 100), DAYS[2]))
        self.assertEqual((got["fall"]["worst"], got["benchmark_fall"]["worst"]), (F(-1, 10), F(-1, 10)))
        self.assertEqual((got["ahead"], got["behind"], got["worst"], got["best"]), (1, 1, (DAYS[0], F(-1, 10)), (DAYS[2], F(108, 99)-1+F(1, 10))))
        self.assertEqual(got["gap"], (F(-1, 10)+0+F(108, 99)-F(9, 10))/3)

    def test_each_difference_alone_refuses_it_and_is_named(self):
        a = run(100, 110, 120)
        other = dict(a.inputs, **{DAYS[1]: "changed"})
        short = {k: v for k, v in a.inputs.items() if k != DAYS[2]}
        for b, what, words in ((run(200, 220, 240, capital=200), "capital", "200.00"), (run(100, 160, 170, money={1: 50}), "money", DAYS[1]), (run(100, 110, 120, costs=(10, F(1, 20))), "costs", "(10,"), (run(100, 110, 120, costs=(5, 0)), "costs", "0)"),
                               (run(100, 110, 120, inputs=other), "inputs", DAYS[1]), (run(100, 110, 120, inputs=short), "inputs", DAYS[2]), (run(100, 110, 120, benchmark="top 50"), "benchmark", "top 50")):
            with self.subTest(what=what, words=words):
                for x, y in ((a, b), (b, a)):
                    got = fc.compare(x, y, DAYS[:3])
                    self.assertEqual((got["state"], [k for k, _ in got["why"]]), ("not compared", [what]))
                    self.assertIn(words, got["why"][0][1])
                    self.assertNotIn("growth", got)
        gone = replace(a, rows=(a.rows[0], a.rows[2]))
        self.assertEqual(fc.unequal(a, gone), [("sessions", f"1 are in only one of them, first {DAYS[1]}")])

    def test_what_is_not_stated_is_never_equal(self):
        for what in ("costs", "inputs", "benchmark"):
            blank = run(100, 110, **{what: None})
            self.assertEqual(fc.unequal(blank, blank), [(what, "not stated for a or a")])
        both = run(100, 110, inputs={DAYS[0]: "p"})
        self.assertEqual(fc.unequal(both, both), [("inputs", "not stated on "+DAYS[1])])             # The same hole on both sides.

    def test_all_reasons_are_given_together(self):
        got = fc.compare(run(100, 110), run(200, 210, capital=200, costs=None, benchmark="x"), DAYS[:2])
        self.assertEqual([k for k, _ in got["why"]], ["capital", "costs", "benchmark"])

    def test_a_date_without_both_values_joins_its_periods(self):
        got = fc.compare(run(110, None, 121, None), run(100, 105, 110, 111, name="all"), DAYS[:4])
        self.assertEqual((got["growth"], got["benchmark"], got["through"], got["joined"], got["left_after"]), (F(21, 100), F(1, 10), DAYS[2], 2, 1))
        self.assertIsNone(got["fall"]["worst"])
        got = fc.compare(run(None, None), run(100, 105), DAYS[:2])
        self.assertEqual((got["state"], got["why"][0][0]), ("not compared", "values"))

    def test_bad_results_are_refused(self):
        for bad in ((), ((DAYS[1], F(1), F(1)), (DAYS[0], F(1), F(0))), ((DAYS[0], 1.0, F(1)),), ((DAYS[0], F(1), F(0)),), ((DAYS[0], F(1), None),)):
            with self.assertRaises(ValueError):
                fc.Run("x", bad)


@lru_cache(None)
def journal():
    with patch("socket.socket", side_effect=AssertionError("offline only")):
        return paper_journal.rehearse(paper_fakes.Market(rules._months()[0]))[1]


class Frozen(unittest.TestCase):
    """The recorded comparison of the monthly top 100 with all 500. This only reads it, and must say what the frozen report says."""
    def test_it_agrees_with_the_report_of_the_frozen_rules(self):
        history = deepcopy(journal())
        doc = rules.report(history)
        for case in rules.CASES:
            a, b = (fc.from_journal(history, n, case) for n in ("momentum", "benchmark"))
            marks = [d for d, *_ in a.rows]
            got = fc.compare(a, b, marks)
            self.assertEqual(got["state"], "compared")
            for run, name, growth, fall in ((a, "momentum", got["growth"], got["fall"]), (b, "benchmark", got["benchmark"], got["benchmark_fall"])):
                self.assertAlmostEqual(float(1+growth), doc["books"][f"{name}.{case}"]["value"], 12)
                self.assertAlmostEqual(float(fall["worst"]), doc["books"][f"{name}.{case}"]["worst_fall"], 12)
                self.assertEqual(prod(1+w["growth"] for w in fc.windows(run.rows, marks)), 1+growth)
            self.assertAlmostEqual(float(got["growth"]-got["benchmark"]), doc["difference"][case], 12)
        self.assertEqual(history, journal())

    def test_costs_and_changed_prices_keep_two_books_apart(self):
        history = deepcopy(journal())
        a, b = fc.from_journal(history, "momentum"), fc.from_journal(history, "benchmark", "doubled")
        self.assertEqual([k for k, _ in fc.unequal(a, b)], ["costs"])
        done = [e for e in history if e["kind"] == "rebalance"]
        key = next(iter(done[1]["marks"]))
        done[1]["marks"][key] += 1
        self.assertEqual(fc.unequal(a, fc.from_journal(history, "benchmark")), [("inputs", "different or missing, first on "+done[1]["session"])])
        with self.assertRaises(ValueError):
            fc.from_journal(history, "top 50")


class Others(unittest.TestCase):
    def test_the_ledger_and_the_simulated_account_keep_their_own_numbers(self):
        calc = bl.Calculation(bl.example())
        r = fc.from_book(calc, "demo")
        self.assertEqual(br.chain(r.rows)["total"], br.chain(br.series(calc, "demo"))["total"])
        self.assertEqual({k for k, _ in fc.unequal(r, r)}, {"costs", "inputs", "benchmark"})         # Nothing is taken for granted.
        x = dict(days=sessions.DAYS[I:I+3], navs=[F(10_000), F(9_000), F(9_900), F(9_900)])
        got = fc.from_account(x, "account")
        self.assertEqual((got.capital, got.before, br.fall(br.chain(got.anchored)["points"])["worst"], br.chain(got.rows)["total"]), (10_000, BEFORE, F(-1, 10), F(-1, 100)))
        with self.assertRaises(ValueError):
            fc.from_account(dict(x, navs=x["navs"][1:]), "one evening short")

    def test_the_demo(self):
        with patch.object(paper_journal, "rehearse", return_value=([], journal())), redirect_stdout(io.StringIO()) as out:
            self.assertEqual(fc.main(["--demo"]), 0)
        for words in ("against all 500", "not compared · costs", "the frozen test plan stays as it is"):
            self.assertIn(words, out.getvalue())


if __name__ == "__main__":
    unittest.main()

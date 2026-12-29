"""Why the paper book gained or lost, and what a proposed block would have done. Invented data only."""
from contextlib import redirect_stderr, redirect_stdout
import copy
from datetime import datetime, timedelta
from fractions import Fraction as F
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import loss_review as lr
from paper_journal import Journal, rehearse
import paper_rules as rules
from test_paper_rules import Case, DEC, FEB, JAN, MAR, rows

FLAT = 10_000_000


class Month(Case):
    """Two rebalances. Equal weights and flat first prices, so every line can be worked out by hand."""
    def after(self, moves, actions=None, drop=()):
        self.run_month(DEC)
        self.decide(JAN)
        opens = {k: FLAT for k in self.needed()}
        opens.update({k: int(FLAT*(1+m)) for k, m in moves.items()})
        for k in drop:
            opens.pop(k)
        self.execute(JAN, opens, actions)
        return lr.explain(self.h)

    def books(self):
        self.run_month(DEC)
        ranked = [k for k, _ in self.h[0]["ranking"]]
        self.h.clear()
        return ranked, ranked[:rules.PICKS]


class Explain(Month):
    def test_every_line_matches_a_plain_calculation(self):
        ranked, picks = self.books()
        moves = {k: F((n*37) % 41-20, 100) for n, k in enumerate(ranked)}
        doc = self.after(moves)
        sector, unit = self.h[0]["sectors"], F(self.h[1]["books"]["momentum.original"]["holdings"][picks[0]])
        mean = lambda keys: sum((moves[k] for k in keys), F())/len(keys)
        market = mean(ranked)
        by = {s: mean([k for k in ranked if sector[k] == s]) for s in set(sector.values())}
        want = dict(market=100*unit*market, sector=sum(unit*(by[sector[k]]-market) for k in picks), names=sum(unit*(moves[k]-by[sector[k]]) for k in picks),
                    funding=-F(self.h[1]["books"]["momentum.original"]["value"])*F(5, 100)*28/365)
        p, = doc["periods"]
        for part, amount in want.items():
            self.assertAlmostEqual(p["parts"][part], float(amount), 12, part)
        self.assertGreater(min(abs(want["sector"]), abs(want["names"])), 1e-5)                                   # Neither is zero by chance.
        self.assertAlmostEqual(p["parts"]["fees"], -self.h[-1]["books"]["momentum.original"]["fees"], 12)
        self.assertAlmostEqual(sum(p["parts"].values()), p["result"], 12)
        self.assertAlmostEqual(sum(doc["parts"].values()), self.h[-1]["books"]["momentum.original"]["value"]-1, 12)
        self.assertAlmostEqual(sum(p["sectors"].values()), p["parts"]["sector"], 12)
        self.assertEqual((p["months"], p["start"], p["end"], doc["process"]), (1, "2027-01-04", "2027-02-01", []))

    def test_a_later_sector_label_never_rewrites_a_month(self):
        """Thena's third check of 23 December. The newest label was used for every month."""
        ranked, picks = self.books()
        old = self.after({picks[0]: 0.2, ranked[-1]: -0.1})
        self.decide(FEB, [dict(r, sector="New industry") for r in rows(FEB)])
        new = lr.explain(self.h)
        self.assertEqual((new["parts"], new["periods"], new["names"]), (old["parts"], old["periods"], old["names"]))
        self.execute(FEB, {k: FLAT for k in self.needed()})
        after = lr.explain(self.h)
        self.assertEqual(after["periods"][0], old["periods"][0])
        self.decide(MAR, rows(MAR))
        self.execute(MAR, {k: FLAT if k != picks[0] else 2*FLAT for k in self.needed()})
        self.assertEqual(list(lr.explain(self.h)["periods"][2]["sectors"]), ["New industry"])                    # Its own month uses its own label.

    def test_missing_prices_of_the_500_are_shown(self):
        """Thena's third check of 23 December. The average used 499 shares and did not say so."""
        ranked, picks = self.books()
        full, = self.after({picks[0]: 0.1})["periods"]
        self.assertEqual((full["benchmark_unpriced"], full["coverage"]["benchmark"], full["unmatched_sectors"]), ([], dict(priced=500, held=500, value=1.0), []))
        self.h.clear()
        gone = sorted(ranked[-2:])
        doc = self.after({picks[0]: 0.1}, drop=gone)
        p, = doc["periods"]
        self.assertEqual((p["benchmark_unpriced"], p["unpriced"], p["coverage"]["benchmark"]["priced"]), (gone, [], 498))
        self.assertAlmostEqual(p["coverage"]["benchmark"]["value"], 0.996, 9)
        self.assertEqual(p["coverage"]["momentum"], dict(priced=100, held=100, value=1.0))
        self.assertEqual(doc["process"], ["2027-02-01 · the 500 had prices for 498 of 500, 99.6% of their value. The market and sector lines use only those"])
        self.assertAlmostEqual(p["parts"]["market"], 0.1/498*2000/2001, 12)

    def test_coverage_is_by_value_as_well_as_by_count(self):
        ranked, picks = self.books()
        self.after({picks[0]: 0.1})
        before, checked = self.h[1], lr._checked
        def heavy(a, b, name, case):                                                                          # One priced share is worth three of the others.
            moves, *more = checked(a, b, name, case)
            keys = sorted(moves)[:4]
            return ({k: (0.5 if k == keys[0] else 1/6, None if k == keys[1] else 0.0) for k in keys} if name == "benchmark" else moves, *more)
        with patch.object(lr, "_checked", heavy):
            p = lr._period(before, copy.deepcopy(self.h[3]), "original", self.h[0]["sectors"])
        got = p["coverage"]["benchmark"]
        self.assertEqual((got["priced"], got["held"], round(got["value"], 12)), (3, 4, round(5/6, 12)))

    def test_a_sector_with_no_priced_share_in_the_500_is_named(self):
        """It cannot happen while the 100 are among the 500. A carried share could still end up there, so it is shown and never guessed."""
        ranked, picks = self.books()
        self.after({picks[0]: 0.1})
        before, after = self.h[1], copy.deepcopy(self.h[3])
        checked = lr._checked
        def without(a, b, name, case):
            moves, *more = checked(a, b, name, case)
            return ({k: m for k, m in moves.items() if k != picks[0]} if name == "benchmark" else moves, *more)
        labels = {**self.h[0]["sectors"], picks[0]: "Alone"}
        with patch.object(lr, "_checked", without):
            p = lr._period(before, after, "original", labels)
        self.assertEqual(p["unmatched_sectors"], ["Alone"])
        self.assertIn("no share of the 500 had a price in Alone, so", lr._process([], [p])[0])

    def test_each_cause_is_named(self):
        ranked, picks = self.books()
        rest, group = ranked[rules.PICKS:], lambda s: [k for k in ranked if self.sector[k] == s]
        self.run_month(DEC)
        self.sector = self.h[0]["sectors"]
        self.h.clear()
        top = max(set(self.sector.values()), key=lambda s: sum(self.sector[k] == s for k in picks))
        for moves, worst, few in (({k: -0.1 for k in ranked}, "market", 0.05), ({k: -0.9 for k in picks[:3]}, "names", 1.0), ({k: 0.1 for k in rest}, "names", None),
                                  ({k: -0.02 if k in picks else 0.005 for k in ranked}, "names", 0.05), ({}, "funding", None)):
            self.h.clear()
            with self.subTest(worst=worst, few=few):
                p, = self.after(moves)["periods"]
                self.assertEqual((p["worst"], p["few"] and round(p["few"], 6)), (worst, few))
        self.h.clear()
        doc = self.after({k: (-0.5 if self.sector[k] == top else 0.05) for k in ranked})
        self.assertLess(doc["periods"][0]["sectors"][top], 0)
        self.assertAlmostEqual(doc["periods"][0]["parts"]["names"], 0, 12)
        self.h.clear()
        self.assertIsNone(self.after({k: 0.1 for k in ranked})["periods"][0]["worst"])                             # A gain has no cause of loss.

    def test_company_events_are_part_of_the_move(self):
        _, picks = self.books()
        a, b, c, d, e, f = picks[:6]
        event = lambda into, ratio, cash, **more: dict(into=into, ratio=ratio, cash=cash, evidence="invented", **more)
        doc = self.after({a: -0.5, c: -0.4, "NEW": 0}, {a: event(a, [2, 1], 0), b: event(None, [0, 1], 4_000_000), c: event(c, [1, 1], 1_000_000), d: event(e, [1, 2], 3_000_000), f: event(f, [1, 1], 0, spun={"NEW": [1, 4]})}, drop=(b, d))
        unit = self.h[1]["books"]["momentum.original"]["holdings"][a]
        gains = doc["periods"][0]["gains"]
        for key, move in ((a, 0), (b, -0.6), (c, -0.3), (d, -0.2), (e, 0), (f, 0.25)):
            self.assertAlmostEqual(gains[key], unit*move, 12, key)
        self.assertEqual([n["id"] for n in doc["names"][:3]], [b, c, d])

    def test_a_share_without_a_price_is_never_a_zero(self):
        _, picks = self.books()
        doc = self.after({}, drop=picks[:2])
        p, = doc["periods"]
        self.assertEqual((p["unpriced"], p["priced"], set(picks[:2]) & set(p["gains"])), (sorted(picks[:2]), 98, set()))
        self.assertEqual(len(doc["process"]), 2)
        self.assertIn("the 500 had prices for 498 of 500", doc["process"][0])
        self.assertIn("2 holdings without a price, 2.0% of starting capital", doc["process"][1])
        self.assertIn("a loss may still be hidden", doc["process"][1])

    def test_an_edited_record_cannot_be_explained(self):
        ranked, picks = self.books()
        self.after({k: 0.01*(n % 5) for n, k in enumerate(ranked)})
        def book(n, name, key, by):
            def change(h):
                h[n]["books"][f"{name}.original"][key] += by
            return change
        for n, change in enumerate((book(3, "momentum", "value", 1e-6), book(3, "momentum", "traded", 0.01), book(3, "benchmark", "value", 1e-6), book(1, "momentum", "value", 1e-6),
                                    lambda h: h[3]["marks"].update({picks[0]: 11_000_000}), lambda h: h[1]["books"]["momentum.original"]["holdings"].pop(picks[0]), book(3, "benchmark", "cash", 1e-6))):
            history = copy.deepcopy(self.h)
            change(history)
            with self.subTest(n=n), self.assertRaisesRegex(ValueError, "cannot be explained"):
                lr.explain(history)

    def test_whole_histories_add_up_in_every_cost_case(self):
        for history in (rules.demo(), rehearse()[1]):
            for case in rules.CASES:
                doc = lr.explain(history, case)
                value = [e for e in history if e["kind"] == "rebalance"][-1]["books"][f"momentum.{case}"]["value"]
                self.assertAlmostEqual(1+sum(doc["parts"].values()), value, 11)
                self.assertAlmostEqual(doc["opening"]+sum(p["result"] for p in doc["periods"]), value-1, 11)
                self.assertAlmostEqual(sum(n["gain"] for n in doc["names"]), sum(doc["parts"][k] for k in ("market", "sector", "names")), 11)
                self.assertEqual(doc["parts"]["funding"] == 0, case == "unborrowed")

    def test_our_own_faults_are_listed_apart(self):
        history = rehearse()[1]
        doc = lr.explain(history)
        self.assertEqual(len([t for t in doc["process"] if "missed · deadline passed" in t]), 1)
        self.assertEqual(len([t for t in doc["process"] if "opening prices failed" in t]), 1)
        self.assertNotIn("2027-04-30", " ".join(doc["process"]))                                                 # The planned April gap is not a fault.
        with self.assertRaisesRegex(ValueError, "No rebalance"):
            lr.explain([])
        n = next(n for n, e in enumerate(history) if e["kind"] == "attempt" and e["cause"] == rules.OURS)
        for cause, error, said in ((rules.UNCLEAR, "ProviderUnavailable: connection refused", "no complete answer (connection refused)"), (rules.UNCLEAR, "TimeoutError: timed out", "no complete answer (timeout)"), (rules.PROVIDER, "FeedError: HTTP 503", None)):
            told = [t for t in lr.explain([*history[:n], dict(history[n], cause=cause, error=error), *history[n+1:]])["process"] if "no complete answer" in t or "opening prices failed" in t]
            self.assertEqual([said in t for t in told], [True] if said else [])

    def test_a_result_over_two_months_says_so(self):
        """A missed month joins two periods. Its result must never look like that of one month."""
        doc = lr.explain(rehearse()[1])
        rows = {(p["start"], p["end"]): p["months"] for p in doc["periods"]}
        self.assertEqual({k: n for k, n in rows.items() if n != 1}, {("2027-02-01", "2027-04-01"): 2, ("2027-04-01", "2027-06-01"): 2})
        out = StringIO()
        with redirect_stdout(out):
            lr.terminal(doc)
        for (start, end), months in rows.items():
            line, = (x for x in out.getvalue().splitlines() if x.startswith(f"{start} {end}"))
            self.assertEqual(line.endswith("  2 months"), months == 2, line)


class Judge(Month):
    def setUp(self):
        super().setUp()
        self.after({})
        self.picks = [k for k, _ in self.h[2]["ranking"][:rules.PICKS]]
        self.decide(FEB)
        opens = {k: FLAT for k in self.needed()}
        opens.update({self.picks[0]: 5_000_000, self.picks[1]: 12_000_000, self.picks[2]: 9_000_000})
        self.execute(FEB, opens)
        self.unit = self.h[3]["books"]["momentum.original"]["holdings"][self.picks[0]]

    def block(self, ids, made=None, frozen=None, **more):
        plan = next(e for e in self.h if e["kind"] == "decision" and e["day"] == str(JAN))
        late = next(e for e in self.h if e["kind"] == "decision" and e["day"] == str(FEB))
        return dict(name="invented", reason="invented", frozen=frozen or self.h[1]["observed"],
                    skips={str(JAN): dict(made=made or plan["frozen"], ids=ids), str(FEB): dict(made=late["frozen"], ids=[])}, **more)

    def test_losses_avoided_and_gains_given_up(self):
        doc = lr.judge(self.h, self.block(self.picks[:4]))
        for key, moved in dict(avoided=0.6, missed=0.2, net=0.4, random=4*0.4/100, better_than_random=0.4*0.96).items():
            self.assertAlmostEqual(doc[key], self.unit*moved, 12, key)
        self.assertEqual((doc["before_it"], doc["no_result"], doc["enough"], doc["evidence"]), ([str(DEC)], [str(FEB)], False, "1 of 64 monthly results with a skipped share that had a price"))
        self.assertEqual([doc[k] for k in ("skipped", "unknown", "losses", "wins", "flat")], [4, 0, 2, 1, 1])
        self.assertEqual((doc["largest_missed"]["id"], doc["largest_missed"]["day"]), (self.picks[1], str(JAN)))
        self.assertAlmostEqual(doc["largest_missed"]["gain"], 0.2*self.unit, 12)
        for case, bp in (("original", 5), ("doubled", 10)):                                                        # Four bought, then sold at 0.5, 1.2, 0.9 and 1.
            self.assertAlmostEqual(doc["costs_saved_at_most"][case], (4+3.6)*self.unit*bp/10_000, 12)
        self.assertIsNone(lr.judge(self.h, self.block(self.picks[:1]))["largest_missed"])
        self.assertAlmostEqual(lr.judge(self.h, self.block(self.picks))["better_than_random"], 0, 12)               # Blocking everything shows no skill.
        self.assertAlmostEqual(lr.judge(self.h, self.block([self.picks[1]]))["net"], -0.2*self.unit, 12)

    def test_a_block_cannot_use_what_it_already_knew(self):
        plan = self.h[2]
        self.assertEqual(plan["kind"], "decision")
        doc = lr.judge(self.h, self.block(self.picks[:1], frozen=plan["frozen"]))                                  # Written down at the decision, not before it.
        self.assertEqual((doc["before_it"], doc["months"], doc["net"]), ([str(DEC), str(JAN)], [], None))
        for bad, text in ((self.block(self.picks[:1], made=self.h[3]["observed"]), "not made between"), (self.block(self.picks[:1], made=self.h[0]["frozen"]), "not made between"), (self.block(self.picks[:1], made=self.h[1]["observed"]), "not made between"),
                          (self.block(self.picks[:1], made=(datetime.fromisoformat(plan["frozen"])-timedelta(seconds=1)).isoformat()), "not made between"), (self.block(self.picks[:1], made=plan["opening"]), "not made between"),
                          (self.block(["ZZZ"]), "not one of the 100 picks"), (self.block(self.picks[:1]*2), "not one of the 100 picks"), (self.block([], extra=1), "needs a name"),
                          (dict(self.block([]), reason=" "), "needs a name"), (dict(self.block([]), skips={}), "Every month after freezing"), (dict(self.block([]), skips={"2027-07-30": {}}), "No decision for")):
            with self.subTest(text=text), self.assertRaisesRegex(ValueError, text):
                lr.judge(self.h, bad)

    def test_an_unpriced_skip_is_unknown(self):
        self.h.pop()
        opens = {k: FLAT for k in self.needed() if k != self.picks[0]}
        self.execute(FEB, opens)
        doc = lr.judge(self.h, self.block(self.picks[:2]))
        self.assertEqual((doc["months"][0]["skipped"], doc["months"][0]["unknown"], doc["net"], doc["evidence"][:7]), (2, 1, 0, "1 of 64"))

    def test_nothing_measured_is_not_a_tie(self):
        """Thena's third check of 23 December. A skipped share without a price showed as zero better than random."""
        self.h.pop()
        self.execute(FEB, {k: FLAT for k in self.needed() if k != self.picks[0]})
        for ids, unknown in ((self.picks[:1], 1), ([], 0)):
            doc = lr.judge(self.h, self.block(ids))
            with self.subTest(unknown=unknown):
                self.assertEqual({doc[k] for k in ("avoided", "missed", "net", "random", "better_than_random")} | set(doc["costs_saved_at_most"].values()), {None})
                self.assertEqual((doc["unknown"], doc["enough"], doc["evidence"][:7], doc["months"][0]["net"]), (unknown, False, "0 of 64", None))
                out = StringIO()
                with redirect_stdout(out):
                    lr.verdict(doc)
                self.assertIn("Not enough evidence for any estimate", out.getvalue())
                self.assertNotIn("better than random", out.getvalue())
                json.dumps(doc, allow_nan=False)

    def test_the_most_a_skip_can_save_covers_what_was_really_paid(self):
        """Thena's third check of 23 December. A winner is sold for more than it was bought for."""
        for move in (0.2, 3.0, -0.6):
            self.h.pop()
            only = next(k for k, _ in self.h[2]["ranking"][:rules.PICKS] if k not in self.h[1]["books"]["momentum.original"]["holdings"] and k not in dict(self.h[4]["ranking"][:rules.PICKS]))
            opens = {k: FLAT for k in self.needed()}
            self.execute(FEB, dict(opens, **{only: int(FLAT*(1+move))}))
            got = lr.judge(self.h, self.block([only]))["costs_saved_at_most"]["original"]
            bought = self.h[3]["books"]["momentum.original"]["holdings"][only]
            with self.subTest(move=move):
                self.assertAlmostEqual(got, bought*(2+move)*5/10_000, 12)


class Stuck(Month):
    """Thena's fourth check of 23 December. An old holding without an opening price cannot be sold, so no skip could have avoided what came next."""
    def carried(self, price=None, never=False):
        """One pick without a price at the January opening. It is an old holding, or with `never` a new one that was never bought."""
        self.setUp()
        self.after({})
        book = "momentum.original"
        picks = [k for k, _ in self.h[2]["ranking"][:rules.PICKS]]
        old = self.h[1]["books"][book]["holdings"]
        k = next(i for i in picks if (i not in old) == never)
        self.h = self.h[:3]
        self.execute(JAN, {i: FLAT for i in self.needed() if i != k})
        self.assertEqual((k in self.h[3]["books"][book]["stuck"], k in self.h[3]["books"][book]["holdings"]), (not never, not never))
        self.decide(FEB)
        moved = next(i for i in picks if i != k)
        opens = {i: FLAT for i in self.needed()}
        opens[moved] = FLAT*9//10
        opens.pop(k, None)
        self.execute(FEB, dict(opens, **({k: price} if price else {})))
        self.assertEqual(self.h[4]["kind"], "decision")
        return k, moved, self.h[3]["books"][book]["holdings"][moved], picks

    def judged(self, ids):
        late = self.h[4]
        return lr.judge(self.h, dict(name="invented", reason="invented", frozen=self.h[1]["observed"],
                                     skips={str(JAN): dict(made=self.h[2]["frozen"], ids=ids), str(FEB): dict(made=late["frozen"], ids=[])}))

    def test_a_skip_that_could_change_nothing_is_not_measured(self):
        for price, never in ((FLAT//2, False), (2*FLAT, False), (FLAT, False), (None, False), (FLAT//2, True), (2*FLAT, True)):
            with self.subTest(price=price, never=never):
                k, *_ = self.carried(price, never)
                doc = self.judged([k])
                self.assertEqual({doc[x] for x in ("avoided", "missed", "net", "random", "better_than_random", "largest_missed")} | set(doc["costs_saved_at_most"].values()), {None})
                self.assertEqual([doc[x] for x in ("skipped", "untradeable", "unknown", "losses", "wins", "flat")], [1, 1, 0, 0, 0, 0])
                self.assertEqual((doc["evidence"][:7], doc["enough"]), ("0 of 64", False))
                out = StringIO()
                with redirect_stdout(out):
                    lr.verdict(doc)
                self.assertIn("not tradeable at that opening, so a skip changes nothing · 1", out.getvalue())
                self.assertIn("Not enough evidence for any estimate", out.getvalue())

    def test_neither_side_of_the_comparison_counts_it(self):
        """The random skips are drawn from the shares that could be traded, with the same average for each."""
        for price in (FLAT//2, 2*FLAT):
            with self.subTest(price=price):
                k, moved, unit, picks = self.carried(price)
                doc = self.judged([k, moved])
                self.assertAlmostEqual(doc["net"], 0.1*unit, 12)
                self.assertAlmostEqual(doc["random"], 0.1*unit/(len(picks)-1), 12)                               # 99 could be traded, and one of them fell 10%.
                self.assertAlmostEqual(doc["costs_saved_at_most"]["original"], 1.9*unit*5/10_000, 12)
                self.assertEqual([doc[x] for x in ("skipped", "untradeable", "unknown", "losses", "wins")], [2, 1, 0, 1, 0])
                self.assertAlmostEqual(self.judged(picks)["better_than_random"], 0, 12)
                self.assertNotEqual(lr.explain(self.h)["periods"][-1]["gains"][k], 0)                            # What the book really made is still explained.

    def test_a_holding_that_gets_stuck_later_is_unknown_instead(self):
        self.after({})
        k = next(i for i, _ in self.h[2]["ranking"][:rules.PICKS])
        self.decide(FEB)
        self.execute(FEB, {i: FLAT for i in self.needed() if i != k})
        doc = self.judged([k])
        self.assertEqual([doc[x] for x in ("untradeable", "unknown", "net")], [0, 1, None])


class Commands(unittest.TestCase):
    def run_it(self, *args):
        out, err = StringIO(), StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = lr.main(args)
        return code, out.getvalue(), err.getvalue()

    def test_demo_says_what_it_is(self):
        code, out, _ = self.run_it("--demo")
        self.assertEqual(code, 0)
        for text in ("MADE-UP PRICES", "4 of 64 monthly results", "the 500 had prices for", "Not enough to turn it on", "Largest gain given up", "not whether the strategy works", "Where it came from"):
            self.assertIn(text, out)
        self.assertNotIn("nan", out)
        doc = json.loads(self.run_it("--demo", "--json")[1])
        self.assertEqual((doc["schema"], doc["invented"], len(doc["periods"])), (lr.SCHEMA, True, 4))

    def test_a_saved_journal_is_checked_first_and_never_changed(self):
        with TemporaryDirectory() as root, patch.object(lr, "Journal", lambda: Journal(Path(root))):
            code, out, err = self.run_it("--saved")
            self.assertEqual((code, out, "No rebalance" in err, list(Path(root).iterdir())), (1, "", True, []))
        history = rules.demo()
        for good in (True, False):
            with self.subTest(good=good), patch.object(lr, "Journal") as made:
                made().verify.side_effect = None if good else ValueError("damaged")
                made().history.return_value = history
                code, out, err = self.run_it("--saved")
                self.assertEqual((code, "MADE-UP" in out, "Proposed block" in out, "damaged" in err), (0 if good else 1, False, False, not good))


if __name__ == "__main__":
    unittest.main()

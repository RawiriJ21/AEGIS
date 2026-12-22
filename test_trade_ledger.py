import contextlib
from datetime import date
from decimal import Decimal, localcontext
from fractions import Fraction
import io
from itertools import product
import json
import random
import unittest
from unittest.mock import patch

import payoffs
from trade_ledger import Ledger, candidate_id

DAYS = ("2025-03-03", "2025-03-04", "2025-03-05", "2025-03-06", "2025-03-07", "2025-03-10")
START, END = date(2025, 3, 3), date(2025, 3, 14)
FREE = dict(spread_bps=0, slippage_bps=0)


def facts(day=DAYS[0], n=1, side="long", **changes):
    return dict(dict(experiment="T", rule="r.v1", stage="generated", security_id=f"SIM-{n}", side=side,
                     decided=f"{day}T10:00:00-05:00", session=day, action="enter", reason="Made-up signal"), **changes)


def done(day=DAYS[0], entry="100", exit="101", carry="0", **changes):
    return dict(dict(result="traded", entered=f"{day}T10:01:00-05:00", exited=f"{day}T10:31:00-05:00",
                     recorded=f"{day}T16:30:00-05:00", entry=entry, exit=exit, carry=carry), **changes)


def unknown(day=DAYS[0], doubt="payoff", limits=None):
    o = dict(result="unknown", reason="Missing minutes", doubt=doubt, recorded=f"{day}T16:30:00-05:00")
    if limits:
        o.update(entry="100", exit_low=limits[0], exit_high=limits[1], carry="0", basis="Stop and target were resting orders")
    return o


def book(nets, side="long", carry="0"):
    """One trade per (day, net bp before costs), at a $100 entry."""
    ledger = Ledger()
    for n, (day, net) in enumerate(nets):
        key = ledger.decide(**facts(day, n, side))
        move = Decimal(net)/100*(1 if side == "long" else -1)
        ledger.resolve(key, **done(day, exit=str(100+move), carry=carry))
    return ledger


def measured(ledger, costs=FREE, side="all"):
    return payoffs.measure(ledger, START, END, costs)["blocks"][0][side]


class Decisions(unittest.TestCase):
    def test_one_row_per_candidate_and_every_state(self):
        ledger = Ledger()
        ledger.resolve(ledger.decide(**facts(n=1)), **done())
        ledger.decide(**facts(n=2, action="abstain", reason="Filter"))
        ledger.resolve(ledger.decide(**facts(n=3)), result="no_entry", reason="Cancelled", recorded=f"{DAYS[0]}T16:30:00-05:00")
        ledger.resolve(ledger.decide(**facts(n=4)), **unknown())
        ledger.decide(**facts(n=5, action="capacity", reason="Book full"))
        ledger.decide(**facts(n=6))
        rows = ledger.rows()
        self.assertEqual([r["state"] for r in rows], ["traded", "abstained", "no_entry", "unknown", "capacity", "unknown"])
        self.assertEqual(rows[-1]["outcome"]["reason"], "No outcome recorded")
        v = measured(ledger)
        self.assertEqual((v["candidates"], sum(v["states"].values())), (6, 6))

    def test_duplicate_and_conflicting_candidates_are_refused(self):
        ledger = Ledger()
        key = ledger.decide(**facts())
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            ledger.decide(**facts())
        for change in (dict(action="abstain"), dict(reason="Other"), dict(score=80, score_version="s.v1"),
                       dict(decided=f"{DAYS[0]}T15:00:00+00:00", reason="Same moment in UTC")):
            with self.subTest(change=change), self.assertRaisesRegex(ValueError, "Conflicting"):
                ledger.decide(**facts(**change))
        self.assertEqual([r["id"] for r in ledger.rows()], [key])
        for change in (dict(side="short"), dict(stage="forward"), dict(rule="r.v2"), dict(experiment="U"), dict(security_id="X")):
            self.assertNotEqual(candidate_id(facts(**change)), key)

    def test_outcomes_append_without_rewriting_the_decision(self):
        ledger = Ledger()
        key = ledger.decide(**facts())
        before = json.dumps(ledger.events()[0])
        ledger.resolve(key, **unknown())
        settled = done(recorded=f"{DAYS[1]}T09:00:00-05:00")
        with self.assertRaisesRegex(ValueError, "later record time"):
            ledger.resolve(key, **done())
        ledger.resolve(key, **settled)
        with self.assertRaisesRegex(ValueError, "Final outcome"):
            ledger.resolve(key, **done(exit="150", recorded=f"{DAYS[2]}T09:00:00-05:00"))
        self.assertEqual(json.dumps(ledger.events()[0]), before)
        self.assertEqual([e["event"] for e in ledger.events()], ["decision", "outcome", "outcome"])
        self.assertEqual(Ledger(ledger.events()).rows(), ledger.rows())

    def test_returned_copies_cannot_change_the_ledger(self):
        ledger = Ledger()
        body = facts()
        ledger.resolve(ledger.decide(**body), **done())
        body["side"] = "short"
        ledger.rows()[0]["decision"]["side"] = "short"
        ledger.events()[0]["body"]["side"] = "short"
        self.assertEqual(ledger.rows()[0]["decision"]["side"], "long")

    def test_altered_history_is_refused(self):
        ledger = Ledger()
        ledger.resolve(ledger.decide(**facts()), **done())
        def altered(change):
            events = ledger.events()
            change(events)
            return events
        for change in (lambda e: e[0]["body"].update(reason="Rewritten"), lambda e: e[0]["body"].update(side="short"),
                       lambda e: e[0].update(schema="other"), lambda e: e.pop(0), lambda e: e.append(e[0]),
                       lambda e: e.append(e[1]), lambda e: e[1].update(extra=1)):
            with self.assertRaises(ValueError):
                Ledger(altered(change))

    def test_candidate_id_must_match_its_own_facts(self):
        ledger = Ledger()
        ledger.decide(**facts())
        event = ledger.events()[0]
        event["body"]["side"] = "short"
        with self.assertRaisesRegex(ValueError, "does not match"):
            Ledger([event])

    def test_invalid_decisions_and_outcomes_are_refused(self):
        for change in (dict(stage="live"), dict(side="buy"), dict(action="skip"), dict(session="2025-03-01"),
                       dict(session="2025-3-3"), dict(decided=f"{DAYS[0]}T10:00:00"), dict(decided=f"{DAYS[1]}T09:30:00-05:00"),
                       dict(decided="2025-02-28T10:00:00-05:00"), dict(reason=""), dict(regime="up"), dict(score=80),
                       dict(score=float("nan"), score_version="s"), dict(score=True, score_version="s"),
                       dict(probability=0.8), dict(score=80, score_version="s", probability=0.8)):
            with self.subTest(change=change), self.assertRaises(ValueError):
                Ledger().decide(**facts(**change))
        for change in (dict(entry="0"), dict(entry="-1"), dict(entry=100), dict(entry="1e3"), dict(exit="nan"), dict(carry="-1"),
                       dict(entered=f"{DAYS[0]}T09:59:00-05:00"), dict(exited=f"{DAYS[0]}T10:00:30-05:00"),
                       dict(recorded=f"{DAYS[0]}T10:30:00-05:00"), dict(result="won"), dict(shadow=1)):
            ledger = Ledger()
            key = ledger.decide(**facts())
            with self.subTest(change=change), self.assertRaises(ValueError):
                ledger.resolve(key, **done(**change))
        for action in ("abstain", "capacity"):
            ledger = Ledger()
            key = ledger.decide(**facts(action=action))
            with self.assertRaisesRegex(ValueError, "Shadow"):
                ledger.resolve(key, **done())

    def test_partial_or_reversed_bounds_are_refused(self):
        good = unknown(limits=("99", "101"))
        for change in (dict(doubt="maybe"), dict(exit_low="102"), dict(basis="")):
            ledger = Ledger()
            with self.assertRaises(ValueError):
                ledger.resolve(ledger.decide(**facts()), **{**good, **change})
        for missing in ("entry", "exit_low", "exit_high", "carry", "basis"):
            ledger = Ledger()
            with self.subTest(missing=missing), self.assertRaises(ValueError):
                ledger.resolve(ledger.decide(**facts()), **{k: v for k, v in good.items() if k != missing})


class Payoffs(unittest.TestCase):
    def test_worked_example_from_the_proposal(self):
        doc = payoffs.measure(payoffs.example(), START, END, FREE)
        v = doc["blocks"][0]["all"]
        normal, double = (v["cases"][k] for k in ("baseline", "doubled"))
        self.assertEqual(normal["by_date"]["expectancy"], Fraction(35, 3))
        self.assertEqual(double["by_date"]["expectancy"], Fraction(5, 3))
        self.assertEqual((normal["by_trade"]["expectancy"], double["by_trade"]["expectancy"]), (Fraction(13, 2), Fraction(-7, 2)))
        shown = payoffs.plain([[c["by_date"][k] for k in ("average_win", "average_loss", "win_rate", "break_even", "profit_factor")]
                               for c in (normal, double)])
        self.assertEqual([[round(x, 3) for x in row] for row in shown],
                         [[49.75, 35.938, 0.556, 0.419, 1.73], [39.75, 45.938, 0.556, 0.536, 1.082]])
        self.assertEqual(v["states"], dict(traded=10, abstained=1, no_entry=1, unknown=0, capacity=1))
        self.assertEqual(v["dates"], dict(scheduled=10, scored=6, unscored=2, empty=2))

    def test_second_calculation_in_decimal_agrees(self):
        """Plain loops in Decimal from raw prices, sharing no code with payoffs.py."""
        def second(trades, times, floor):
            dates = {}
            for day, side, entry, out, carry in trades:
                e, x = Decimal(entry), Decimal(out)
                cost = Decimal(carry)
                for leg in (e, x):
                    half = leg*Decimal("0.0002")
                    if floor and half < Decimal("0.005"):
                        half = Decimal("0.005")
                    cost += half + leg*Decimal("0.0003")
                move = x-e if side == "long" else e-x
                dates.setdefault(day, []).append((move-times*cost)/e*10000)
            total = gain = loss = won = lost = Decimal(0)
            for nets in dates.values():
                for net in nets:
                    w = 1/Decimal(len(dates)*len(nets))
                    total += w*net
                    if net > 0: gain, won = gain+w*net, won+w
                    if net < 0: loss, lost = loss-w*net, lost+w
            win, down = gain/won, loss/lost
            return total, win, down, won/(won+lost), down/(win+down), gain/loss
        rng = random.Random(20261222)
        with localcontext() as c:
            c.prec = 40
            for _ in range(60):
                ledger, trades = Ledger(), []
                for n in range(rng.randrange(12, 40)):
                    day, side = rng.choice(DAYS), rng.choice(("long", "short"))
                    entry = rng.randrange(400, 20000)
                    row = (day, side, f"{entry/100:.2f}", f"{entry*(1+rng.gauss(0, .02))/100:.4f}", rng.choice(("0", "0.013")))
                    ledger.resolve(ledger.decide(**facts(day, n, side)), **done(day, *row[2:]))
                    trades.append(row)
                v = measured(ledger, payoffs.COSTS)
                for name, times, floor in (("baseline", 1, 0), ("doubled", 2, 0), ("one_cent", 1, 1), ("one_cent_doubled", 2, 1)):
                    s = v["cases"][name]["by_date"]
                    if not s["wins"] or not s["losses"]:
                        continue
                    mine = [s[k] for k in ("expectancy", "average_win", "average_loss", "win_rate", "break_even", "profit_factor")]
                    for a, b in zip(mine, second(trades, times, floor), strict=True):
                        self.assertAlmostEqual(float(a), float(b), places=9)

    def test_identities_hold_in_every_case(self):
        rng = random.Random(7)
        for _ in range(100):
            v = measured(book([(rng.choice(DAYS), rng.randrange(-80, 81)) for _ in range(rng.randrange(1, 25))]), payoffs.COSTS)
            for case in v["cases"].values():
                for s in (case["by_date"], case["by_trade"]):
                    gain = (s["profit_factor"] or 0)
                    if s["wins"] and s["losses"]:
                        self.assertEqual(s["win_rate"] > s["break_even"], s["expectancy"] > 0)
                        self.assertEqual(gain > 1, s["expectancy"] > 0)
                gain, loss, net = (sum(d[k] for d in case["daily"].values()) for k in ("gain", "loss", "net"))
                self.assertEqual(net/len(case["daily"]), case["by_date"]["expectancy"])
                self.assertTrue(all(d["net"] == d["gain"]-d["loss"] for d in case["daily"].values()))
                self.assertEqual(gain/loss if loss else None, case["by_date"]["profit_factor"])
                self.assertEqual(sum(case["by_date"][k] for k in ("wins", "losses", "flats")), v["states"]["traded"])

    def test_one_sided_dates_stay_exact(self):
        v = measured(book([(DAYS[0], 10), (DAYS[1], -10), (DAYS[2], 0)]), payoffs.COSTS)
        for case in v["cases"].values():
            for d in case["daily"].values():
                self.assertEqual({type(x) for x in d.values()}, {Fraction})

    def test_wins_can_become_losses_when_costs_double(self):
        v = measured(book([(DAYS[0], 15), (DAYS[1], 40), (DAYS[2], -10)]), payoffs.COSTS)
        self.assertEqual((v["cases"]["baseline"]["by_date"]["wins"], v["cases"]["doubled"]["by_date"]["wins"]), (2, 1))
        # Doubling subtracts exactly one more baseline cost from the same trades.
        free = measured(book([(DAYS[0], 15), (DAYS[1], 40), (DAYS[2], -10)]))["cases"]["baseline"]["by_date"]["expectancy"]
        one, two = (v["cases"][k]["by_date"]["expectancy"] for k in ("baseline", "doubled"))
        self.assertEqual(free-one, one-two)
        self.assertEqual(v["cost_multiple"]["baseline"], free/(free-one))

    def test_one_cent_floor_is_charged_on_each_leg(self):
        # $25 is where 4 bp equals one cent. Here only the $20 exit is below it.
        ledger = Ledger()
        ledger.resolve(ledger.decide(**facts()), **done(entry="30", exit="20"))
        v = measured(ledger, payoffs.COSTS)["cases"]
        more = v["baseline"]["by_date"]["expectancy"]-v["one_cent"]["by_date"]["expectancy"]
        self.assertEqual(more, 10000*(Fraction(1, 200)-20*Fraction(2, 10000))/30)
        above = measured(book([(DAYS[0], 50)]), payoffs.COSTS)["cases"]
        self.assertEqual(above["baseline"], above["one_cent"])

    def test_mirrored_long_and_short_agree(self):
        rows = [(DAYS[0], 60), (DAYS[0], -40), (DAYS[1], 30), (DAYS[2], -50), (DAYS[3], 0)]
        long, short = measured(book(rows, "long", "0.10")), measured(book(rows, "short", "0.10"), side="short")
        self.assertEqual(long["cases"]["baseline"], short["cases"]["baseline"])
        self.assertEqual(long["cases"]["doubled"], short["cases"]["doubled"])

    def test_empty_flat_all_win_and_all_loss(self):
        ledger = Ledger()
        ledger.decide(**facts(action="abstain"))
        v = measured(ledger)
        self.assertIsNone(v["cases"]["baseline"]["by_date"])
        self.assertEqual((v["cost_multiple"], v["dates"]["unscored"]), ({}, 1))
        self.assertEqual(payoffs.measure(Ledger(), START, END)["blocks"], [])
        flat = measured(book([(DAYS[0], 0), (DAYS[1], 0)]))["cases"]["baseline"]["by_date"]
        self.assertEqual((flat["expectancy"], flat["flats"], flat["win_rate"], flat["break_even"], flat["profit_factor"]),
                         (0, 2, None, None, None))
        won = measured(book([(DAYS[0], 10), (DAYS[1], 0)]))["cases"]["baseline"]["by_date"]
        self.assertEqual((won["win_rate"], won["break_even"], won["profit_factor"], won["expectancy"]), (1, None, None, 5))
        lost = measured(book([(DAYS[0], -10)]))["cases"]["baseline"]["by_date"]
        self.assertEqual((lost["win_rate"], lost["break_even"], lost["profit_factor"], lost["average_win"]), (0, None, 0, None))

    def test_experiments_rules_and_stages_are_never_pooled(self):
        ledger = Ledger()
        for change in (dict(), dict(stage="inspected"), dict(rule="r.v2"), dict(experiment="U")):
            ledger.resolve(ledger.decide(**facts(**change)), **done())
        blocks = payoffs.measure(ledger, START, END)["blocks"]
        self.assertEqual(len(blocks), 4)
        self.assertTrue(all(b["all"]["candidates"] == 1 for b in blocks))

    def test_range_and_costs_are_checked(self):
        with self.assertRaisesRegex(ValueError, "outside"):
            payoffs.measure(book([(DAYS[5], 10)]), START, date(2025, 3, 7))
        with self.assertRaisesRegex(ValueError, "No scheduled"):
            payoffs.measure(Ledger(), date(2025, 3, 1), date(2025, 3, 2))
        for costs in (dict(spread_bps=4), dict(spread_bps=-1, slippage_bps=3), dict(spread_bps=4.0, slippage_bps=3)):
            with self.assertRaises(ValueError):
                payoffs.measure(Ledger(), START, END, costs)


class Unknowns(unittest.TestCase):
    def test_unknown_is_never_zero_and_needs_justified_limits(self):
        ledger = book([(DAYS[0], 20)])
        ledger.resolve(ledger.decide(**facts(DAYS[1], 50)), **unknown(DAYS[1]))
        v = measured(ledger)
        self.assertEqual((v["cases"]["baseline"]["by_date"]["expectancy"], v["unbounded"]), (20, 1))
        self.assertIsNone(v["cases"]["baseline"]["bounds"])
        self.assertEqual(v["dates"]["unscored"], 1)

    def test_doubt_about_entry_can_leave_the_trade_out(self):
        for doubt, worst, best in (("payoff", 0, 35), ("participation", 0, 35)):
            ledger = book([(DAYS[0], 20)])
            ledger.resolve(ledger.decide(**facts(DAYS[1], 50)), **unknown(DAYS[1], doubt, ("99.8", "100.5")))
            self.assertEqual(measured(ledger)["cases"]["baseline"]["bounds"], dict(worst=worst, best=best))
        # A sure gain raises both limits. A possible one may never have happened.
        for doubt, worst in (("payoff", 25), ("participation", 20)):
            ledger = book([(DAYS[0], 20)])
            ledger.resolve(ledger.decide(**facts(DAYS[1], 50)), **unknown(DAYS[1], doubt, ("100.3", "100.5")))
            self.assertEqual(measured(ledger)["cases"]["baseline"]["bounds"], dict(worst=worst, best=35))

    def test_bounds_match_every_combination(self):
        rng = random.Random(3)
        for trial in range(250):
            ledger = Ledger()
            fixed, options = [], []
            for n in range(rng.randrange(1, 7)):
                day, side, kind = rng.choice(DAYS[:3]), rng.choice(("long", "short")), rng.choice(("known", "payoff", "participation"))
                key, sign = ledger.decide(**facts(day, n, side)), 1 if side == "long" else -1
                low, high = sorted((rng.randrange(9900, 10100), rng.randrange(9900, 10100)))
                if kind == "known":
                    ledger.resolve(key, **done(day, exit=f"{low/100:.2f}"))
                    fixed.append((day, sign*(low-10000)))
                else:
                    ledger.resolve(key, **unknown(day, kind, (f"{low/100:.2f}", f"{high/100:.2f}")))
                    choices = [(day, sign*(p-10000)) for p in (low, high)]
                    options.append(choices+([None] if kind == "participation" else []))
            means = []
            for chosen in product(*options):
                dates = {}
                for day, net in [*fixed, *(c for c in chosen if c)]:
                    dates.setdefault(day, []).append(net)
                if dates:
                    means.append(sum(Fraction(sum(v), len(v)) for v in dates.values())/len(dates))
            got = measured(ledger)["cases"]["baseline"]["bounds"]
            with self.subTest(trial=trial):
                self.assertEqual(got, dict(worst=min(means), best=max(means)) if options else None)


class Output(unittest.TestCase):
    def test_demo_is_offline_and_reads_no_files(self):
        with patch("socket.socket", side_effect=AssertionError("network")), patch("builtins.open", side_effect=AssertionError("file")):
            for form in ("text", "json"):
                with contextlib.redirect_stdout(io.StringIO()) as out:
                    self.assertEqual(payoffs.main(["--demo", "--format", form]), 0)
        doc = json.loads(out.getvalue())
        self.assertEqual((doc["schema"], doc["probability"]), ("aegis.payoffs.v1", "No calibrated probability"))

    def test_scores_never_reach_the_measures(self):
        plain = book([(DAYS[0], 20)])
        scored = Ledger()
        scored.resolve(scored.decide(**facts(n=0, score=92, score_version="s.v1")), **done(exit="100.2"))
        a, b = (payoffs.plain(payoffs.measure(x, START, END)) for x in (plain, scored))
        self.assertEqual(a, b)
        self.assertNotIn("92", json.dumps(b))


if __name__ == "__main__":
    unittest.main()

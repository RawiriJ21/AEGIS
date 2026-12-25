"""Frozen forecasts and their measures, against hand-worked numbers and a second calculation. Generated data only."""
from copy import deepcopy
from datetime import date
from fractions import Fraction as F
from itertools import permutations
import json
import random
import unittest
from unittest.mock import patch

import abstention
import calibration as cal
import confidence
from forecasts import Forecasts, check_card
import payoffs
import sessions
from trade_ledger import Ledger

DAYS = [str(d) for d in sessions.DAYS if date(2024, 1, 2) <= d <= date(2025, 12, 31)]
CARD = dict(id="cal.v1", event="net_above_zero", rule="r.v1", score_version="s.v1", base="0.5", low=0, high=10, limits=["0.45", "0.55"], trained_to="2023-12-29", expires="2025-12-31")
FREE = dict(spread_bps=0, slippage_bps=0)


def decide(book, day, n, side="long", action="enter", score=5, **more):
    return book.decide(**dict(dict(experiment="T", rule="r.v1", stage="generated", security_id=f"SIM-{n}", side=side, decided=f"{day}T10:00:00-05:00", session=day, action=action, reason="Invented", score=score, score_version="s.v1"), **more))


def settle(book, key, day, won, action="enter", side="long", **more):
    up = {1: 1, 0: -1, None: 0}[won]*(1 if side == "long" else -1)
    (book.shadow if action == "abstain" else book.resolve)(key, **dict(dict(result="traded", entered=f"{day}T10:02:00-05:00", exited=f"{day}T10:30:00-05:00", recorded=f"{day}T16:30:00-05:00", entry="100", exit=str(100+up), carry="0"), **more))


def say(p="0.6", day=DAYS[0], **more):
    return dict(dict(probability=p, event="net_above_zero", calibrator="cal.v1", recorded=f"{day}T10:01:00-05:00"), **more)


def world(table, **card):
    """`table` = [(day, side, action, probability, won)]. won: 1, 0, None for flat or "?" for unknown."""
    book, told = Ledger(), Forecasts([dict(CARD, **card)])
    for n, (day, side, action, p, won) in enumerate(table):
        key = decide(book, day, n, side, action)
        if p:
            told.add(book, key, **say(p, day))
        if won != "?":
            settle(book, key, day, won, action, side)
    return book, told


def measured(table, last=160, condition=1, **card):
    plan = confidence.plan(date.fromisoformat(DAYS[0]), date.fromisoformat(DAYS[last-1]), 1, 1)
    return cal.report(*world(table, **card), plan, condition=condition, now="2026-01-02", costs=FREE)["blocks"][0]


class Records(unittest.TestCase):
    def setUp(self):
        self.book, self.told = Ledger(), Forecasts([CARD])
        self.key = decide(self.book, DAYS[0], 1)

    def test_the_ledger_stays_byte_for_byte_the_same(self):
        settled = deepcopy(self.book)
        before = json.dumps([self.book.events(), self.book.rows(), self.book.shadows()])
        self.told.add(self.book, self.key, **say())
        self.assertEqual(json.dumps([self.book.events(), self.book.rows(), self.book.shadows()]), before)
        for b in (settled, self.book):
            settle(b, self.key, DAYS[0], 1)
        plan = confidence.plan(date.fromisoformat(DAYS[0]), date.fromisoformat(DAYS[30]), 1, 1)
        for make in (lambda b: payoffs.measure(b, date.fromisoformat(DAYS[0]), date.fromisoformat(DAYS[30])), lambda b: abstention.report(b, plan), lambda b: confidence.report(b, plan)):
            self.assertEqual(repr(make(settled)), repr(make(self.book)))

    def test_late_changed_repeated_and_unlinked_forecasts_are_refused(self):
        self.told.add(self.book, self.key, **say())
        with self.assertRaisesRegex(ValueError, "cannot be replaced"):
            self.told.add(self.book, self.key, **say("0.7"))
        with self.assertRaisesRegex(ValueError, "needs its decision"):
            self.told.add(self.book, "nothing", **say())
        other = decide(self.book, DAYS[0], 2)
        settle(self.book, other, DAYS[0], 1)
        with self.assertRaisesRegex(ValueError, "already recorded"):
            self.told.add(self.book, other, **say())
        skipped = decide(self.book, DAYS[0], 3, action="abstain")
        settle(self.book, skipped, DAYS[0], 1, "abstain")
        with self.assertRaisesRegex(ValueError, "already recorded"):
            self.told.add(self.book, skipped, **say())
        for change, words in ((dict(recorded=f"{DAYS[0]}T09:59:59-05:00"), "after its decision"), (dict(recorded=f"{DAYS[1]}T09:30:00-05:00"), "before the next open"), (dict(calibrator="other"), "Unknown calibrator"),
                              (dict(event="hits target"), "Unknown calibrator or event"), (dict(note="x"), "Unexpected forecast"), *((dict(probability=p), "between 0 and 1") for p in (0.6, "60", "60%", "1.0", "0.0", "0", "nan", "-0.1", 1, None))):
            with self.subTest(change=change), self.assertRaisesRegex(ValueError, words):
                Forecasts([CARD]).add(Ledger(self.book.events()[:1]), self.key, **say(**change))
        for facts, words in ((dict(score=11), "outside everything"), (dict(score_version="s.v2"), "another rule"), (dict(rule="r.v2"), "another rule")):
            book = Ledger()
            with self.subTest(facts=facts), self.assertRaisesRegex(ValueError, words):
                self.told.add(book, decide(book, DAYS[0], 9, **facts), **say())

    def test_a_forecast_at_or_after_the_entry_is_found_later(self):
        self.told.add(self.book, self.key, **say(recorded=f"{DAYS[0]}T10:02:00-05:00"))
        settle(self.book, self.key, DAYS[0], 1)
        with self.assertRaisesRegex(ValueError, "at or after the entry"):
            self.told.linked(self.book)

    def test_saved_forecasts_are_checked_again_when_they_are_read(self):
        self.told.add(self.book, self.key, **say())
        events = self.told.events()
        self.assertEqual(Forecasts([CARD], events).linked(self.book), {self.key: say()})
        for change in (lambda e: e.append(e[0]), lambda e: e[0].update(decision="0"*64), lambda e: e[0]["body"].update(probability="60"), lambda e: e[0].update(id="x"), lambda e: e[0].update(extra=1)):
            bad = deepcopy(events)
            change(bad)
            with self.assertRaises(ValueError):
                Forecasts([CARD], bad).linked(self.book)

    def test_training_and_expiry(self):
        for change in (dict(trained_to=DAYS[0]), dict(trained_to="2023-01-03", expires="2023-12-29")):
            with self.subTest(change=change), self.assertRaisesRegex(ValueError, "inside the calibrator's training"):
                Forecasts([dict(CARD, **change)]).add(self.book, self.key, **say())
        for change in (dict(base="50"), dict(limits=["0.6", "0.4"]), dict(limits=["0.1", "0.2", "0.3", "0.4", "0.5"]), dict(event="x"), dict(low=5, high=5), dict(expires="2023-01-01"), dict(extra=1)):
            with self.subTest(change=change), self.assertRaises(ValueError):
                check_card(dict(CARD, **change))


class Measures(unittest.TestCase):
    def test_the_worked_example_of_the_design(self):
        """Five forecasts of 60% with three wins and five of 40% with two: 0.24 against 0.25."""
        table = [(DAYS[0], "long", "enter", p, int(n < wins)) for p, wins in (("0.6", 3), ("0.4", 2)) for n in range(5)]
        got = measured(table)["all"]
        self.assertEqual((got["improvement"]["value"], got["base_error"], got["forecasts"]), (0.01, 0.25, 10))
        # 60% and 40%, and only the first wins: 0.16 against 0.26 on average over both orders.
        self.assertEqual(measured([(DAYS[0], "long", "enter", "0.6", 1), (DAYS[0], "long", "enter", "0.4", 0)])["all"]["ranking"]["value"], 0.1)

    def test_ranking_equals_every_shuffle(self):
        rng = random.Random(3)
        for _ in range(20):
            p, won = [rng.choice((F(3, 10), F(1, 2), F(7, 10))) for _ in range(5)], [rng.randint(0, 1) for _ in range(5)]
            brier = lambda order: sum((a-b)**2 for a, b in zip(p, order))/5
            orders = [brier(o) for o in permutations(won)]
            got = measured([(DAYS[0], "long", "enter", str(float(a)), b) for a, b in zip(p, won)])["all"]["ranking"]
            if len(set(p)) == 1:
                self.assertEqual((got["comparable"], got["value"]), (0, None))
            else:
                self.assertAlmostEqual(got["value"], float(sum(orders)/len(orders)-brier(won)), places=6)

    def test_dates_weigh_alike_and_groups_without_a_difference_stay(self):
        busy = [(DAYS[1], "long", "enter", p, 1) for p in ("0.6", "0.4", "0.6", "0.4")]     # All won. The ranking there is exactly zero.
        got = measured([(DAYS[0], "long", "enter", "0.6", 1), (DAYS[0], "long", "enter", "0.4", 0), *busy])["all"]
        self.assertEqual((got["ranking"]["value"], got["ranking"]["comparable"], got["ranking"]["varied"]), (0.05, 2, 1))
        first, second = 0.25-0.16, (2*(0.25-0.16)+2*(0.25-0.36))/4
        self.assertAlmostEqual(got["improvement"]["value"], (first+second)/2, places=6)

    def test_long_and_short_are_ranked_apart(self):
        """The short wins and has the higher forecast. Across sides that would look like skill at choosing."""
        got = measured([(DAYS[0], "long", "enter", "0.4", 0), (DAYS[0], "short", "enter", "0.6", 1)])["all"]["ranking"]
        self.assertEqual((got["groups"], got["comparable"], got["value"]), (2, 0, None))

    def test_a_market_guess_is_not_a_ranking(self):
        """Everyone gets 60% and most win. It beats the base rate and says nothing about choosing."""
        got = measured([(DAYS[20*b+i], "long", "enter", "0.6", int(i % 5 > 0)) for b in range(8) for i in range(10)])
        self.assertGreater(got["all"]["improvement"]["low"], 0)
        self.assertEqual((got["all"]["ranking"]["comparable"], got["all"]["ranking"]["withheld"]), (0, "Too little to compare on the same day"))

    def test_skipped_flat_unknown_and_full(self):
        table = [(DAYS[0], "long", "enter", "0.6", 1), (DAYS[0], "short", "abstain", "0.4", 0), (DAYS[1], "short", "enter", "0.6", None), (DAYS[1], "long", "capacity", "0.6", "?"), (DAYS[2], "long", "enter", "0.6", "?"),
                 (DAYS[2], "long", "abstain", "0.6", "?"), (DAYS[3], "long", "enter", None, 1)]
        got = measured(table)
        a = got["all"]
        self.assertEqual((a["forecasts"], a["simulated"], a["unknown"], a["wins"], a["flat"], got["left_out"], got["not_forecast"]), (3, 1, 2, 1, 1, {"capacity": 1}, 1))
        self.assertEqual((got["long"]["forecasts"], got["short"]["forecasts"]), (1, 2))
        self.assertEqual([(g["count"], g["happened"]) for g in a["table"]], [(1, None), (0, None), (2, None)])
        self.assertIn("No frozen forecast for 1 candidates", got["probability"])

    def test_the_range_is_the_one_of_m2(self):
        rng, table = random.Random(5), []
        for i in range(160):
            table += [(DAYS[i], "long", "enter", p, int(rng.random() < float(p))) for p in ("0.6", "0.4")]
        got = measured(table)["all"]
        blocks = [[0, 0.0, 0.0] for _ in range(8)]
        for i in range(160):
            pair = table[2*i:2*i+2]
            blocks[i//20][0] += 1
            blocks[i//20][1] += sum(0.25-(float(p)-w)**2 for *_, p, w in pair)/2
        want = confidence.expectancy(blocks)
        self.assertAlmostEqual(got["improvement"]["low"], want["low"], places=6)
        self.assertAlmostEqual(got["improvement"]["high"], want["high"], places=6)


class Withheld(unittest.TestCase):
    def table(self):
        """Clear skill on 160 days: the higher forecast nearly always wins."""
        return [(DAYS[i], "long", "enter", p, int((p == "0.9") != (i % 17 == 0))) for i in range(160) for p in ("0.9", "0.1")]

    def test_no_probability_is_shown_whatever_the_result(self):
        got = measured(self.table())
        self.assertGreater(got["all"]["improvement"]["low"], 0)
        self.assertEqual((got["shown"], got["probability"]), (False, "No calibrated probability · Lasting conditions not covered: ranges are validated for 0 sessions, this test needs 1"))
        with patch.object(cal, "VALIDATED", 5):                            # Even a validated range would only bring it to the next decision.
            got = measured(self.table(), condition=5)
            self.assertEqual((got["shown"], got["probability"]), (False, "No calibrated probability · validated, but showing one still needs approval"))
            self.assertIn("Lasting conditions", measured(self.table(), condition=6)["probability"])

    def test_each_reason_in_its_order(self):
        with patch.object(cal, "VALIDATED", 5):
            plan = confidence.plan(date.fromisoformat(DAYS[0]), date.fromisoformat(DAYS[159]), 1, 1)
            early = cal.report(*world(self.table()), plan, condition=1, now=DAYS[159], costs=FREE)["blocks"][0]
            self.assertIn("Test not finished", early["probability"])
            self.assertIn("Too few blocks: 7 of 8", measured(self.table()[:280])["probability"])
            self.assertIn("No skill shown", measured([(d, s, a, {"0.9": "0.1", "0.1": "0.9"}[p], w) for d, s, a, p, w in self.table()])["probability"])
            self.assertIn("compare on the same day", measured([r for r in self.table() if r[3] == "0.9"])["probability"])
            weak = [(DAYS[i], "long", "enter", p, int((p == "0.6") != (i % 4 == 0))) for i in range(160) for p in ("0.6", "0.4")]
            self.assertIn("validated, but", measured(weak)["probability"])
            gone = [(DAYS[i], "long", "enter", "0.6", "?") for i in range(160) for _ in range(2)]
            got = measured(weak+gone)
            self.assertIn("Missing results could change", got["probability"])
            self.assertLess(got["all"]["unknown_limits"]["worst"]["value"], got["all"]["improvement"]["value"])

    def test_generated_decisions_only(self):
        book = Ledger()
        decide(book, DAYS[0], 1, stage="forward")
        plan = confidence.plan(date.fromisoformat(DAYS[0]), date.fromisoformat(DAYS[159]), 1, 1)
        with self.assertRaisesRegex(ValueError, "Generated decisions"):
            cal.report(book, Forecasts([CARD]), plan, condition=1, now="2026-01-02")
        for condition in (0, 1.5, None, True and "x"):
            with self.assertRaises(ValueError):
                cal.report(Ledger(), Forecasts([CARD]), plan, condition=condition, now="2026-01-02")


if __name__ == "__main__":
    unittest.main()

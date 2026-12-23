"""Generated decisions only. No archives, reserve inputs or orders."""
from contextlib import redirect_stdout
from datetime import date
from io import StringIO
from itertools import combinations
import json
import random
from statistics import fmean, stdev
import unittest
from unittest.mock import patch

import abstention as m
import confidence
import payoffs
from regime_contrast import contrast
from regimes import quantile
import sessions
from test_trade_ledger import DAYS, START, END, FREE, done, facts, unknown
from trade_ledger import Ledger

PLAN = confidence.plan(START, END, 1, 314)


def add(ledger, n, action="enter", bp=None, day=DAYS[0], side="long", label="rising", **change):
    tags = dict(regime=label, regime_definition=m.DEFINITION) if label else {}
    key = ledger.decide(**facts(day, n, side, action=action, **{**tags, **change}))
    if bp is not None:
        sign = 1 if side == "long" else -1
        record = ledger.shadow if action == "abstain" else ledger.resolve
        record(key, **done(day, exit=f"{100+sign*bp/100:.2f}"))
    return key


def section(ledger, side="all", costs=FREE):
    return m.report(ledger, PLAN, costs)["blocks"][0][side]


def skips(ledger, side="all"):
    return section(ledger, side)["cases"]["baseline"]["skips"]


class Shadows(unittest.TestCase):
    def test_round_trip_and_main_measurements_unchanged(self):
        l = Ledger()
        add(l, 1, bp=-11)
        key = add(l, 2, "abstain")
        before = confidence.report(l, PLAN)
        l.shadow(key, **done(exit="150"))
        self.assertEqual(before, confidence.report(l, PLAN))
        self.assertEqual(l.rows()[1]["state"], "abstained")
        self.assertIsNone(l.rows()[1]["outcome"])
        l.shadows()[key]["entry"] = "5"
        self.assertEqual(l.shadows()[key]["entry"], "100")
        self.assertEqual(Ledger(l.events()).shadows(), l.shadows())
        self.assertEqual(skips(l)["missed_sum"], 5000)

    def test_no_shadow_on_other_actions_or_outcomes_on_skip(self):
        l = Ledger()
        for i, action in enumerate(("enter", "capacity")):
            key = add(l, i, action)
            with self.assertRaises(ValueError):
                l.shadow(key, **done())
        with self.assertRaises(ValueError):
            l.resolve(add(l, 3, "abstain"), **done())
        with self.assertRaises(ValueError):
            l.shadow("absent", **done())

    def test_replay_bound_to_decision_and_schema(self):
        l = Ledger()
        add(l, 1, "abstain", 10)
        for i, change in ((0, {"reason": "changed"}), (1, {"schema": "aegis.trade-ledger.v1"}),
                          (1, {"event": "outcome"}), (1, {"id": "other"})):
            events = l.events()
            (events[i]["body"] if i == 0 else events[i]).update(change)
            with self.assertRaises(ValueError):
                Ledger(events)

    def test_unknown_can_only_settle_later_once(self):
        l = Ledger()
        key = add(l, 1, "abstain")
        l.shadow(key, **unknown())
        with self.assertRaises(ValueError):
            l.shadow(key, **done())
        l.shadow(key, **done(recorded="2025-03-04T12:00:00-05:00"))
        with self.assertRaises(ValueError):
            l.shadow(key, **done(recorded="2025-03-05T12:00:00-05:00"))
        self.assertEqual(len(l.events()), 3)
        self.assertEqual(skips(l)["known"], 1)

    def test_unknown_and_unavailable_shadows_keep_distinct_counts(self):
        l = Ledger()
        add(l, 0, "capacity")
        add(l, 1, "abstain")
        l.shadow(add(l, 2, "abstain"), **unknown())
        l.shadow(add(l, 3, "abstain"), result="no_entry", reason="Gap", recorded="2025-03-03T16:00:00-05:00")
        add(l, 4, "abstain", -10)
        add(l, 5, bp=12)
        s = section(l)
        self.assertEqual(s["coverage"], 0.2)
        self.assertEqual(s["states"]["capacity"], 1)
        self.assertEqual(s["shadows"], dict(missing=1, unknown=1, no_entry=1, traded=1))
        self.assertEqual(skips(l)["incomplete"], 1)
        self.assertIsNone(skips(l)["advantage"])

    def test_check_plan_hold_and_session_on_both_paths(self):
        for action in ("enter", "abstain"):
            for last in ("2025-03-04", "2025-03-08"):
                l = Ledger()
                key = add(l, 1, action)
                record = l.shadow if action == "abstain" else l.resolve
                record(key, **done(last, entered="2025-03-03T10:01:00-05:00"))
                with self.assertRaises(ValueError):
                    section(l)
        with self.assertRaises(ValueError):
            m.report(Ledger(), dict(PLAN, block=2))
        l = Ledger()
        add(l, 0, day="2025-03-17")
        with self.assertRaises(ValueError):
            section(l)


class Abstention(unittest.TestCase):
    def test_hand_calculation_and_equal_dates(self):
        l = Ledger()
        add(l, 1, "abstain", -40)
        add(l, 2, "abstain", 20)
        add(l, 3, "enter", 50)
        add(l, 4, "abstain", -30, DAYS[1])
        add(l, 5, "enter", 0, DAYS[1])
        s = skips(l)
        self.assertEqual((s["avoided"], s["avoided_sum"], s["missed"], s["missed_sum"]), (2, 70, 1, 20))
        self.assertEqual((s["dates"], s["matched"], s["actual"], s["random"], s["advantage"]), (2, 3, 20, 2.5, 17.5))
        self.assertEqual(s["stay_out"], 20)
        self.assertAlmostEqual(s["per_skip"], 50/3, places=5)

    def test_random_baseline_matches_enumerating_every_subset(self):
        rng = random.Random(38)
        for i in range(20):
            l = Ledger()
            numbers = [rng.randint(-100, 100) for _ in range(7)]
            k = i%6+1
            for j, bp in enumerate(numbers):
                add(l, j, "abstain" if j < k else "enter", bp)
            expected = fmean(-fmean(v) for v in combinations(numbers, k))
            self.assertAlmostEqual(skips(l)["random"], expected, places=5)

    def test_same_date_and_side_only_even_in_combined_report(self):
        l = Ledger()
        add(l, 1, "abstain", -20)
        add(l, 2, bp=600, side="short")
        add(l, 3, bp=400, day=DAYS[1])
        self.assertEqual(skips(l)["no_control"], 1)
        self.assertIsNone(skips(l)["random"])
        add(l, 4, bp=40)
        add(l, 5, "abstain", 100, side="short")
        self.assertEqual(skips(l)["random"], -180)
        self.assertEqual(skips(l, "long")["random"], -10)
        self.assertEqual(skips(l, "short")["random"], -350)

    def test_only_complete_strata_contribute_to_both_matched_means(self):
        l = Ledger()
        add(l, 1, "abstain", -100)
        add(l, 2, bp=5)
        add(l, 3)  # unknown actual
        add(l, 4, "abstain", 10, DAYS[1])
        add(l, 5, "enter", 30, DAYS[1])
        s = skips(l)
        self.assertEqual((s["stay_out"], s["actual"], s["random"], s["incomplete"]), (45, -10, -20, 1))

    def test_empty_flat_all_win_loss_and_missing(self):
        self.assertEqual(m.report(Ledger(), PLAN)["blocks"], [])
        for value in (0, 10, -10, None):
            l = Ledger()
            add(l, 1, "abstain", value)
            s = skips(l)
            self.assertEqual(s["flat"], int(value == 0))
            self.assertEqual(s["stay_out"], -value if value is not None else None)
            self.assertIsNone(s["advantage"])
            self.assertIsNone(section(l, "short")["coverage"])

    def test_mirror_no_selection_edge(self):
        for side in ("long", "short"):
            l = Ledger()
            for i, bp in enumerate((-30, 20, 0)):
                for action in ("enter", "abstain"):
                    add(l, f"{action}-{i}", action, bp, side=side)
            self.assertEqual(skips(l)["advantage"], 0)
            self.assertEqual(skips(l)["avoided_sum"], 30)
            self.assertEqual(skips(l)["missed_sum"], 20)

    def test_apply_four_cost_cases_on_identical_legs(self):
        l = Ledger()
        for action in ("enter", "abstain"):
            key = add(l, action, action)
            record = l.shadow if action == "abstain" else l.resolve
            record(key, **done(entry="10", exit="10.015", carry="0.001"))
        c = section(l, costs=payoffs.COSTS)["cases"]
        for name, value in c.items():
            self.assertEqual(value["skips"]["known"], 1)
            self.assertAlmostEqual(value["skips"]["stay_out"], -value["regimes"]["rising"]["value"])
        self.assertEqual(c["baseline"]["skips"]["missed"], 1)
        for case in ("doubled", "one_cent", "one_cent_doubled"):
            self.assertEqual(c[case]["skips"]["avoided"], 1)


class RegimeReports(unittest.TestCase):
    def test_definition_labels_and_conflicts(self):
        for tag in (dict(label="other"), dict(regime_definition="another.v1"), dict(label="falling")):
            l = Ledger()
            add(l, 1, bp=12)
            add(l, 2, bp=18, **tag)
            with self.assertRaises(ValueError):
                section(l)

    def test_empty_unknown_and_unlabelled_visible(self):
        l = Ledger()
        add(l, 0)
        add(l, 1, bp=40, label=None)
        add(l, 2, "abstain", 200)
        r = section(l)["cases"]["baseline"]["regimes"]
        self.assertEqual((r["rising"]["unknown"], r["rising"]["trades"]), (1, 0))
        self.assertEqual(r["unlabelled"]["value"], 40)
        self.assertIsNone(r["falling"]["value"])

    def test_no_pooling_across_rules_experiments_or_stages(self):
        l = Ledger()
        for j, change in enumerate(({}, dict(stage="inspected"), dict(rule="another"), dict(experiment="B"))):
            add(l, j, "abstain" if j else "enter", 10, **change)
        groups = m.report(l, PLAN)["blocks"]
        self.assertEqual(len(groups), 4)
        for g in groups:
            self.assertEqual(g["all"]["cases"]["baseline"]["skips"]["matched"], 0)

    def test_common_block_shocks_cancel_in_paired_interval(self):
        a = [(1, 100*i+i%3) for i in range(8)]
        b = [(1, 100*i) for i in range(8)]
        r = contrast(a, b)
        delta = [i%3 for i in range(8)]
        self.assertEqual(r["value"], fmean(delta))
        self.assertAlmostEqual(r["high"]-r["value"], quantile(7)*stdev(delta)/8**0.5)
        self.assertAlmostEqual(r["high"], -contrast(b, a)["low"])
        self.assertGreater(contrast(a, b[::-1])["high"], r["high"])

    def test_blank_blocks_minimum_and_zero_variation(self):
        a = [(1, i) for i in range(8)]
        blank = [(0, 0)]*8
        self.assertIsNone(contrast(a, blank)["value"])
        self.assertIsNone(contrast(a, a)["low"])
        self.assertIsNone(contrast(a, a[:7]+[(0, 0)])["low"])
        r = contrast(a+blank, blank+a)
        self.assertEqual(r["shared"], 0)
        self.assertAlmostEqual(r["high"], quantile(14)*(2*stdev(range(8))**2/8)**0.5)

    def test_end_to_end_uneven_dates_and_empty_blocks(self):
        l = Ledger()
        start = sessions.DAYS.index(date(2024, 1, 2))
        for i in range(9):
            if i == 3:
                continue
            d, e = map(str, sessions.DAYS[start+20*i:start+20*i+2])
            add(l, 1, "enter", i, d)
            add(l, 2, "enter", 3*i, d)
            add(l, 3, "enter", 10, e, label="falling")
        p = confidence.plan(date(2024, 1, 2), date(2024, 12, 31), 1, 9)
        c = m.report(l, p, FREE)["blocks"][0]["all"]["cases"]["baseline"]
        self.assertEqual(c["regimes"]["rising"]["occupied"], 8)
        self.assertEqual(c["differences"]["falling minus rising"]["value"], 1.75)
        self.assertIsNotNone(c["differences"]["falling minus rising"]["low"])

    def test_offline_demo_and_json(self):
        for fmt in ("text", "json"):
            with patch("builtins.open", side_effect=AssertionError), patch("socket.socket", side_effect=AssertionError), \
                    redirect_stdout(StringIO()) as buf:
                m.main(["--demo", "--format", fmt])
            if fmt == "json":
                self.assertEqual(json.loads(buf.getvalue())["schema"], m.SCHEMA)
            else:
                for phrase in ("Avoided", "Missed", "falling minus rising", "No calibrated probability"):
                    self.assertIn(phrase, buf.getvalue())

"""Hand examples for the generated shadow exit comparison."""
from dataclasses import replace
import unittest

import exit_attribution as ea
from shadow_setup import freeze
from test_shadow_setup import P, B, C, NOW

SHORT = replace(P, side="short", stop="110", target="90")


def review(p, *bars):
    return ea.report([p], freeze([p]), bars, recorded=NOW)


def first(p, *bars):
    return review(p, *bars)["rows"][0]


class ExitAudit(unittest.TestCase):
    def test_two_identical_stops_can_have_opposite_effects(self):
        doc = ea.demo()
        c = doc["groups"]["taken"]["cases"]["baseline"]
        self.assertEqual((c["improved"], c["worse"], c["unchanged"]), (1, 1, 0))
        self.assertEqual((c["avoided_loss_sum"], c["largest_forgone_gain"], c["added_loss_sum"]),
                         (1000.5, 788.6, 509.75))
        self.assertEqual(c["mean_benefit"], -148.925)
        self.assertEqual(c["largest_deterioration"], 1298.35)
        self.assertEqual(c["planned_net"], -509.75)
        self.assertFalse(doc["promotion"])

    def test_net_reconciles_in_two_ways_every_case(self):
        for row in ea.demo()["rows"]:
            for c in row["cases"].values():
                p = c["paired"]
                self.assertAlmostEqual(c["net"] - p["control_net"], p["benefit"])
                self.assertAlmostEqual(p["price_effect"] + p["costs_saved"], p["benefit"])
                self.assertAlmostEqual(p["profit_change"] + p["loss_reduction"], p["benefit"])

    def test_stop_wicks_bound_the_opposite_move(self):
        for plan, bar in ((P, replace(B, low="76")), (SHORT, replace(B, high="150"))):
            row = first(plan, bar, C)
            self.assertEqual(row["adverse_r"], [1, 1])
            self.assertEqual(row["favourable_r"], [0, .8])
            self.assertEqual(row["giveback_r"], [1, 1.8])

    def test_target_wicks_do_not_guarantee_adverse_move(self):
        for plan, bar in ((P, replace(B, high="130")), (SHORT, replace(B, low="80"))):
            row = first(plan, bar, C)
            self.assertEqual(row["favourable_r"], [1, 1])
            self.assertEqual(row["adverse_r"], [0, .8])
            self.assertEqual(row["giveback_r"], [0, 0])

    def test_time_exit_has_full_coverage_and_no_difference(self):
        for plan, gain in ((P, .5), (SHORT, -.5)):
            row = first(plan, B, C)
            self.assertEqual(row["gross_r"], gain)
            self.assertEqual(row["favourable_r"], [.8, .8])
            self.assertEqual(row["adverse_r"], [.8, .8])
            for c in row["cases"].values():
                self.assertEqual(c["paired"]["benefit"], 0)

    def test_gap_stop_is_not_capped_and_exit_day_wicks_do_not_count(self):
        for plan, opening in ((P, "80"), (SHORT, "120")):
            row = first(plan, B, replace(C, opening=opening, low="5", high="225"))
            self.assertEqual(row["adverse_r"], [2, 2])
            self.assertEqual(row["gap_beyond_stop_r"], 1)
            self.assertEqual(row["favourable_r"], [.8, .8])
            self.assertEqual(row["risk_usd"], 10)
            self.assertLess(row["cases"]["baseline"]["net_r"], -2)

    def test_target_gap_never_assumes_improvement(self):
        r = first(P, B, replace(C, opening="130", high="140"))
        self.assertEqual((r["exit"], r["gross_r"], r["favourable_r"]), (110, 1, [1, 1]))

    def test_schedule_continues_only_in_the_control(self):
        stop = replace(B, low="89")
        x = first(P, stop, C)
        y = first(P, stop, replace(C, low="1", close="2", carry="15"))
        for field in x.keys()-{"cases"}:
            self.assertEqual(x[field], y[field])
        for key, c in x["cases"].items():
            other = y["cases"][key]
            self.assertEqual(c["net"], other["net"])
            self.assertNotEqual(c["paired"]["control_net"], other["paired"]["control_net"])
        self.assertEqual(x["cases"]["baseline"]["paired"]["costs_saved"], 2.75)

    def test_no_carry_guess_for_missing_post_exit_session(self):
        doc = review(P, replace(B, high="111"))
        self.assertEqual(doc["groups"]["taken"]["status"], "incomplete")
        self.assertEqual(doc["groups"]["taken"]["cases"], {})
        self.assertIsNone(doc["rows"][0]["cases"]["baseline"]["paired"])
        self.assertEqual(doc["rows"][0]["missing_control_days"], [C.day])

    def test_skips_and_capacity_never_change_taken_mean(self):
        batch = [P, replace(P, security_id="B", action="abstain"), replace(P, security_id="C", action="capacity")]
        doc = ea.report(batch, freeze(batch), [B, C], recorded=NOW)
        self.assertEqual(doc["capacity"], 1)
        self.assertEqual(doc["groups"]["shadow"]["status"], "incomplete")
        self.assertEqual(doc["groups"]["taken"]["cases"]["baseline"]["mean_benefit"], 0)

    def test_no_advantage_from_ambiguous_missing_or_unentered(self):
        for bars, status in (([replace(B, high="111", low="89"), C], "incomplete"),
                             ([C], "incomplete"), ([replace(B, high="111", opening="110")], "no fills")):
            c = review(P, *bars)["groups"]["taken"]
            self.assertEqual((c["status"], c["cases"]), (status, {}))

    def test_no_comparison_on_altered_plan_or_early_replay(self):
        with self.assertRaises(ValueError):
            ea.report([replace(P, target="112")], freeze([P]), [B, C], recorded=NOW)
        with self.assertRaises(ValueError):
            ea.report([P], freeze([P]), [B, C], recorded="2025-03-11T19:59:59Z")

    def test_different_entry_price_changes_risk_and_reward(self):
        row = first(P, replace(B, opening="95"), C)
        self.assertEqual((row["risk_usd"], row["target_r"], row["gross_r"]), (5, 3, 2))

    def test_only_the_incomplete_group_is_withheld(self):
        batch = [P, replace(SHORT, security_id="S")]
        doc = ea.report(batch, freeze(batch), [B, C], recorded=NOW)
        self.assertEqual(doc["groups"]["taken"]["status"], "incomplete")
        self.assertEqual(doc["groups"]["taken/short"]["status"], "incomplete")
        self.assertEqual(doc["groups"]["taken/long"]["status"], "paired")

    def test_short_stress_reprices_exit_and_carry(self):
        p = replace(SHORT, target="8", stop="11")
        first_bar = replace(B, opening="10", high="10.50", low="7", close="9")
        final = replace(C, opening="9", low="8", high="11", close="10")
        r = first(p, first_bar, final)
        # Short USD 10 -> 8. One cent total spread cost, 0.0054 slippage,
        # 0.01 carry. Control closes flat with 0.03 carry instead.
        c = r["cases"]["one_cent_doubled"]
        self.assertEqual(c["cost"], 50.8)
        self.assertEqual(c["net"], 1949.2)
        self.assertEqual(c["paired"]["control_net"], -92)
        self.assertEqual(c["paired"]["costs_saved"], 41.2)
        self.assertEqual(c["paired"]["benefit"], 2041.2)

    def test_intraday_open_is_a_known_extreme_before_touch(self):
        r = first(P, B, replace(C, opening="109", high="109.5", low="82"))
        self.assertEqual(r["favourable_r"], [.9, .95])
        self.assertEqual(r["giveback_r"], [1.9, 1.95])


class ReviewOfTheControl(unittest.TestCase):
    """Added in the independent review. A control must be as trustworthy as the trade it is compared with."""
    LAST = replace(C, day="2025-03-12")

    def three(self, p, *bars, **more):
        p = replace(p, hold=3)
        doc = ea.report([p], freeze([p]), bars, recorded="2025-03-12T20:00:00Z", **more)
        return doc["rows"][0], doc["groups"]["taken"], doc

    def test_a_split_after_the_exit_is_never_a_loss_avoided(self):
        first_day, second = replace(B, high="111", close="110"), replace(C, opening="110", high="111", low="109", close="110")
        halved = replace(self.LAST, opening="55", high="56", low="54", close="55")
        for p, why in ((P, "target"), (SHORT, "stop")):
            for actions, words in (([("SIM", halved.day)], "Corporate action"), (None, "at least 25%"), ([], "at least 25%")):
                row, group, doc = self.three(p, first_day, second, halved, actions=actions)
                self.assertEqual((row["exit_reason"], group["status"], group["missing_control"], group["cases"]), (why, "incomplete", 1, {}))
                self.assertIn(words, row["control_doubt"])
                self.assertIsNone(row["cases"]["baseline"]["paired"])
                self.assertIsNotNone(row["cases"]["baseline"]["net"])      # The trade itself was over before the split.
                self.assertEqual(doc["corporate_actions"], "not checked" if actions is None else "supplied")

    def test_a_small_action_after_the_exit_counts_only_when_it_is_named(self):
        bars = replace(B, high="111", close="110"), replace(C, opening="108", close="108"), replace(self.LAST, opening="108", close="107")
        self.assertEqual(self.three(P, *bars, actions=[])[1]["status"], "paired")
        self.assertEqual(self.three(P, *bars, actions=[("SIM", C.day)])[1]["status"], "incomplete")
        with self.assertRaisesRegex(ValueError, "Corporate action"):
            self.three(P, *bars, actions=[("OTHER", C.day)])

    def test_a_split_during_the_trade_is_unknown_as_in_the_replay(self):
        halved = replace(C, opening="52", high="53", low="51", close="52")
        batch = [SHORT]
        doc = ea.report(batch, freeze(batch), [B, halved], recorded=NOW, actions=[("SIM", C.day)])
        self.assertEqual((doc["rows"][0]["status"], doc["rows"][0]["exit_reason"]), ("unknown", "corporate action"))
        self.assertEqual(doc["groups"]["taken"]["status"], "incomplete")

    def test_the_gap_limit_is_exact_and_ignores_days_before_the_exit(self):
        start = replace(B, high="111", close="100")
        for opening, status in (("75", "incomplete"), ("75.01", "paired"), ("125", "incomplete"), ("124.99", "paired")):
            day = replace(C, opening=opening, high="130", low="70", close=opening)
            self.assertEqual(self.three(P, start, day, replace(self.LAST, opening=opening, high="130", low="70", close=opening))[1]["status"], status)
        fall = replace(C, opening="70", high="80", low="60", close="70")       # The stop itself gapped. That is the trade, not the control.
        row, group, _ = self.three(P, B, fall, replace(self.LAST, opening="70", high="75", low="65", close="70"))
        self.assertEqual((row["exit_reason"], group["status"]), ("gap stop", "paired"))

    def test_a_hole_in_the_middle_of_the_control_is_missing(self):
        row, group, _ = self.three(P, replace(B, high="111"), self.LAST)
        self.assertEqual((row["missing_control_days"], group["status"], row["cases"]["baseline"]["paired"]), ([C.day], "incomplete", None))

    def test_a_complete_side_names_an_incomplete_whole(self):
        batch = [P, replace(SHORT, security_id="S")]
        groups = ea.report(batch, freeze(batch), [B, C], recorded=NOW)["groups"]
        self.assertEqual((groups["taken/long"]["status"], groups["taken/long"]["overall"], groups["taken"]["overall"]), ("paired", "incomplete", "incomplete"))

    def test_time_in_the_market_is_shown_beside_the_difference(self):
        batch = [P, replace(P, security_id="Z")]
        bars = [replace(B, high="111"), C, replace(B, security_id="Z"), replace(C, security_id="Z")]
        doc = ea.report(batch, freeze(batch), bars, recorded=NOW)
        self.assertEqual([(r["sessions_held"], r["control_sessions"]) for r in doc["rows"]], [(1, 2), (2, 2)])
        self.assertEqual((doc["groups"]["taken"]["sessions_held"], doc["groups"]["taken"]["control_sessions"]), (1.5, 2))

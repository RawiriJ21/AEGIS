"""Synthetic contrasts for matched trade diagnostics."""
import unittest

import matched_study


def trade(r, side="long", cost=0.1):
    model = (dict(status="modelled", net_r=r, net_usd=2*r, costs_usd=2*cost, risk_usd=2)
             if isinstance(r, (int, float)) else dict(status=r))
    return dict(side=side, setups=dict(exit_30=model))


class MatchedStudy(unittest.TestCase):
    def test_equal_dates_and_equal_sides_within_date(self):
        left = {("1", "A"): trade(3), ("1", "B"): trade(1), ("1", "C"): trade(-1, "short"),
                ("2", "A"): trade(0), ("3", "Z"): trade(100)}
        right = {("1", "D"): trade(1), ("1", "E"): trade(-2, "short"),
                 ("2", "F"): trade(1), ("2", "G"): trade(-0.5)}
        result = matched_study.evaluate(left, right)
        s = result["summary"]
        self.assertEqual((s["days"], s["cells"], s["pooled_n"], s["dropped_n"]), (2, 3, 4, 4))
        self.assertEqual((s["ahead"], s["behind"], s["tied"]), (1, 1, 0))
        self.assertEqual((s["pooled"], s["dropped"], s["delta"]), (0.25, -0.125, 0.375))
        self.assertEqual(result["omit_date"]["1"]["delta"], -0.25)
        self.assertEqual(result["omit_date"]["2"]["delta"], 1)
        self.assertNotIn("Z", result["omit_stock"])
        self.assertEqual(result["omit_stock"]["A"]["days"], 1)
        self.assertEqual(result["omit_stock"]["A"]["delta"], 0.5)

    def test_modelled_only_same_day_same_side(self):
        left = {("1", "A"): trade(-1), ("2", "A"): trade("unresolved"), ("3", "A"): trade("no_entry")}
        right = {("1", "B"): trade(-2, "short"), ("2", "B"): trade(1), ("3", "B"): trade(1)}
        result = matched_study.evaluate(left, right)
        self.assertEqual(result["pooled"], dict(candidates=3, trades=1, unknown=1, no_entry=1))
        self.assertEqual(result["summary"]["days"], 0)
        self.assertIsNone(result["summary"]["delta"])
        self.assertIsNone(result["summary"]["pooled_2x"])
        self.assertFalse(result["daily"])

    def test_relative_improvement_can_still_lose(self):
        result = matched_study.evaluate({("1", "A"): trade(-0.2, cost=0.3)},
                                        {("1", "B"): trade(-0.3, cost=0.05)})
        s = result["summary"]
        self.assertEqual((s["pooled"], s["delta"]), (-0.2, 0.1))
        self.assertEqual((s["pooled_2x"], s["delta_2x"]), (-0.5, -0.15))
        self.assertIsNone(result["omit_date"]["1"]["delta"])
        self.assertIsNone(result["omit_stock"]["B"]["delta"])

    def test_open_replays_apply_symmetrically_and_do_not_mutate_strict(self):
        left = {("1", "A"): trade("unresolved"), ("2", "B"): trade(1)}
        right = {("1", "C"): trade("unresolved"), ("2", "D"): trade(1)}
        left["1", "A"]["opening_30"] = trade(-1)["setups"]["exit_30"]
        right["1", "C"]["opening_30"] = trade(1)["setups"]["exit_30"]
        strict = matched_study.evaluate(left, right)
        alt = matched_study.evaluate(left, right, alternate=True)
        self.assertEqual((strict["summary"]["days"], strict["summary"]["tied"]), (1, 1))
        self.assertEqual((alt["summary"]["days"], alt["summary"]["delta"]), (2, -1))
        self.assertEqual(strict, matched_study.evaluate(left, right))

    def test_contrast_rejects_shared_stock_dates(self):
        group = {("1", "A"): trade(1)}
        with self.assertRaises(ValueError):
            matched_study.contrast(group, group)

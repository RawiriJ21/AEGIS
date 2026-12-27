"""T96. Hand-built paths and constants only. Never generate a registered path."""
import unittest
from unittest.mock import patch

import momentum_parts as mp
from test_momentum_parts import market


class Review(unittest.TestCase):
    def test_the_money_can_disagree_with_summed_returns(self):
        a = mp.split([100, 150, 75], [1, 1, 1])
        self.assertEqual(a["difference"], 0)     # The old diagnostic remains available.
        self.assertEqual(a["capital"]["difference"], -25)
        self.assertEqual(a["capital"]["extra_losses"], 75)
        self.assertEqual(a["capital"]["extra_profits"], 50)

    def test_the_example_in_the_original_suite(self):
        a = mp.split([100, 90, 108, 102.6, 106.704], [100, 80, 104, 109.2, 102.648])
        self.assertAlmostEqual(a["capital"]["difference"], 4.056)
        self.assertAlmostEqual(a["difference"], 0)
        b = a["capital"]
        self.assertAlmostEqual(b["losses_avoided"]+b["extra_profits"]-b["profits_missed"]-b["extra_losses"], b["difference"])

    def test_one_one_sided_cell_cannot_win(self):
        with self.assertRaises(ValueError):
            mp.judge({("rising", 1): [5, 5, 5]})

    def test_76_is_an_account(self):
        row = market()
        actual = row["76%"]["months"]
        chosen = row[mp.MOVING]["chosen_before"]
        self.assertEqual(chosen["worst"], mp.falls(actual)["worst"])
        self.assertAlmostEqual(chosen["capital"]["difference"], 100*(row[mp.MOVING]["months"][-1]/row[mp.MOVING]["months"][0]-actual[-1]/actual[0]))

    def test_foregone_match_is_reported(self):
        with patch.object(mp, "like", return_value=None):
            row = mp.one(("crash", 401, 63, 1))[1]
        self.assertIsNone(row[mp.MOVING]["same_size"])
        self.assertIsNotNone(row[mp.MOVING]["chosen_before"])

    def test_only_open_integer_practice_seeds(self):
        for seed in ("9000", 1234, 400.0):
            with patch.object(mp.al, "prepare", side_effect=AssertionError("started")), self.assertRaises(ValueError):
                mp.one(("crash", seed, 63, 1))

    def test_illustrative_full_grid_and_margin(self):
        def grid(down):
            return {(w, c): {i: 5 if w == "rising" else down for i in mp.CLOSED} for w in mp.al.WORLDS for c in mp.COSTS}
        for x, expect in [(0, "USEFUL"), (-1, "USEFUL"), (-3, "UNCLEAR"), (-4, "NOT WORTH IT EVERYWHERE")]:
            self.assertEqual(mp.judge(grid(x))[0], expect)
        for change in ("world", "cost", "short", "duplicate replacement", "nan", "boolean"):
            rows = grid(0)
            if change == "world":
                for c in mp.COSTS:
                    del rows["crash", c]
            elif change == "cost":
                del rows["crash", 2]
            else:
                cell = rows["crash", 2]
                value = cell.pop(mp.CLOSED[0])
                if change == "duplicate replacement":
                    cell[1] = value
                elif change != "short":
                    cell[mp.CLOSED[0]] = True if change == "boolean" else float("nan")
            with self.subTest(change=change), self.assertRaises(ValueError):
                mp.judge(rows)

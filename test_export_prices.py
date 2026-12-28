"""The sizing export can refuse a history without rewriting its journal."""
import unittest
from copy import deepcopy
import sessions
import risk_export as ex


class PriceBounds(unittest.TestCase):
    def setUp(self):
        self.rows = [[str(d),100,101,99,100,1200] for d in sessions.DAYS[400:461]]
        self.day = self.rows[-1][0]

    def history(self):
        return ex._history({"record":{"bars":{"X":self.rows}}},"X",self.day)

    def test_extremes_and_exact_boundary(self):
        for i, bad, ok in ((2,125,124),(3,75,76)):
            self.rows[-1][i] = bad
            self.assertIn("25%",self.history()[1])
            self.rows[-1][i] = ok
            self.assertIsNone(self.history()[1])

    def test_bad_range_or_truncated(self):
        self.rows[-1][3] = 101
        self.assertIn("Contradictory",self.history()[1])
        self.rows[-1].pop()
        self.assertIn("missing",self.history()[1])

    def test_bad_later_wick_never_changes_this_evening(self):
        before = self.history()
        self.rows.append([str(sessions.DAYS[461]),100,101,1,100,1200])
        self.assertEqual(before,self.history())

    def test_interior_prices_and_dates_rechecked(self):
        good,_ = self.history()
        self.assertTrue(ex._complete(good,self.day))
        for replacement in ([good["closes"][8][0],100],[good["closes"][9][0],True],
                            [good["closes"][9][0],1],[good["closes"][9][0],0],[]):
            bad = deepcopy(good)
            bad["closes"][9] = replacement
            self.assertFalse(ex._complete(bad,self.day))

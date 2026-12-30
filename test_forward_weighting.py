"""Hand-counted checks for the per-trade mean and its session blocks."""
from datetime import date
import unittest
from statistics import mean

import forward_report as report
import forward_rules as rules
import test_forward_journal as examples

COUNTED = date(2027, 1, 11)                                   # Any first session will do. The run itself has no fixed one.


class Weighting(unittest.TestCase):
    def test_many_losses_on_one_day_cannot_hide_behind_a_quiet_day(self):
        # Seven groups in each of eight 48-session blocks. Each group has nine
        # losing positions on one date and a different winner on the next date.
        rows = []
        for block in range(8):
            for group in range(7):
                start = 48*block + 6*group
                for i in range(10):
                    day = rules.after(COUNTED, start + int(i == 9))
                    outcome = -100 if i < 9 else 300 + 2*block
                    rows.append(examples.Figures().row(len(rows), outcome, day=day, company=chr(65+i)))
        doc = report.describe(rows, str(COUNTED))
        # 504 losses of 100 bp and 56 wins averaging 307 bp.
        self.assertEqual(doc["closed"], 560)
        self.assertAlmostEqual(doc["net_bp"], (-504*100 + 56*307)/560)
        for key in ("quick", "safe"):
            self.assertAlmostEqual(doc[key]["value"], doc["net_bp"])
        self.assertEqual(doc["safe"]["occupied"], 8)
        self.assertLess(doc["safe"]["high"], 0)

    def test_uneven_blocks_use_closed_trade_counts_and_keep_empty_blocks(self):
        rows, values = [], []
        for block in (0, 2, 3, 4, 5, 6, 7, 8):
            for i in range(block+1):
                value = 10*block - 50
                rows.append(dict(session=str(rules.after(COUNTED, block*48)),
                                 outcome=dict(net_bp=value)))
                values.append(value)
        span = report.span(rows[::-1], str(COUNTED), 48)
        self.assertAlmostEqual(span["value"], mean(values))
        self.assertEqual((span["occupied"], span["empty"]), (8, 1))
        self.assertLess(span["low"], span["value"])
        self.assertGreater(span["high"], span["value"])
        self.assertAlmostEqual(span["busiest"], 9/len(rows))                             # The last block has nine of the 43 trades.

    def test_same_busiest_share_can_hide_different_concentration(self):
        def measure(counts):
            rows = [dict(session=str(rules.after(COUNTED, i*12)), outcome=dict(net_bp=i))
                    for i, count in enumerate(counts) for _ in range(count)]
            return report.span(rows, str(COUNTED), 12)
        a = measure([8, 8]+[1]*14)
        b = measure([8]+[2]*7+[1]*8)
        self.assertEqual(a["busiest"], b["busiest"])
        self.assertAlmostEqual(a["effective_blocks"], 900/142)
        self.assertEqual(b["effective_blocks"], 9)
        self.assertEqual(measure([2, 0, 2])["effective_blocks"], 2)
        self.assertEqual(measure([250])["effective_blocks"], 1)
        self.assertIsNone(measure([])["effective_blocks"])

    def test_more_positions_do_not_create_more_independent_blocks(self):
        rows = [dict(session=str(COUNTED), outcome=dict(net_bp=i)) for i in range(250)]
        span = report.span(rows, str(COUNTED), 48)
        self.assertEqual((span["value"], span["occupied"], span["low"], span["high"]),
                         (124.5, 1, None, None))

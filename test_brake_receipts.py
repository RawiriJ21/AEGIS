"""Independent review of the simulated decision. No file inputs."""
from datetime import timedelta
import unittest

import brake_signal as bg
from test_brake_stress import prices, DAY


class Evidence(unittest.TestCase):
    def test_one_shot_confirmations_are_retained(self):
        x = prices(values=[100]*11+[140])
        got = bg.decide(DAY, x, iter([DAY]))
        self.assertEqual(got["checked"], [str(DAY)])

    def test_order_has_no_effect_on_multiple_checks(self):
        x = prices(values=[100]*10+[150, 80])
        previous, last = list(x)[-2:]
        self.assertEqual(bg.decide(DAY, x, iter([last, previous])),
                         bg.decide(DAY, x, [previous, last]))

    def test_cannot_attach_evidence_outside_this_window(self):
        for d in (DAY+timedelta(days=1), str(DAY), None):
            with self.subTest(d=d), self.assertRaises(ValueError):
                bg.decide(DAY, prices(), [d])

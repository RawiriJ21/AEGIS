"""T89. All prices invented. The report and its account need the same start."""
from unittest.mock import patch
import unittest
import breakout_v2 as b
import breakout_lab as lab


class Boundary(unittest.TestCase):
    def test_stale_cache_after_correction(self):
        quiet = [(100000, 103000, 97000, 100000)]*260
        old = list(quiet)
        old[253] = (100000, 105000, 97000, 105000)
        stale = b.signals(old, b.YEAR)
        self.assertTrue(stale)
        with self.assertRaises(ValueError):
            b.replay(quiet, ["mixed"]*260, found=stale)

    def test_cache_does_not_bypass_bar_checks(self):
        with self.assertRaises(ValueError):
            b.replay([(123, 1, 123, 123)], ["mixed"], found={})

    def test_first_year_is_warmup_for_shorter_lookbacks_too(self):
        quiet = [(100000, 103000, 97000, 100000)]*270
        quiet[230] = (100000, 105000, 97000, 105000)
        states = ["rising"]*len(quiet)
        self.assertTrue(b.replay(quiet, states, b.OLD))
        with patch.object(lab, "invented", return_value=([quiet], [100]*len(quiet), [1])), \
             patch.object(b, "market_states", return_value=states), patch.object(b, "variants", return_value={"old": b.OLD}):
            x = lab.one(("no edge", 0))[1]["old"]
        self.assertFalse(x["trades"])
        self.assertEqual(x["year"], 0)

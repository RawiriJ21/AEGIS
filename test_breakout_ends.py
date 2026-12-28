"""T89. The statistics take only trades that had their full time before the data end. Invented prices."""
from random import Random
from statistics import fmean
from unittest.mock import patch
import unittest

import breakout_lab as lab
import breakout_v2 as b2


class Ends(unittest.TestCase):
    def setUp(self):
        self.one, self.whole = [], []
        real = b2.replay

        def spy(bars, states, rule):
            rows = real(bars, states, rule)
            self.whole.append((rule, len(bars), rows))
            return rows
        with patch.object(b2, "replay", spy), patch.object(lab, "STOCKS", 12), patch.object(lab, "YEARS", 4), \
             patch.object(lab, "invented", lambda w, s, real=lab.invented: real(w, s, 12, 4)):
            self.one = lab.one(("late buyers", 7))[1]

    def test_every_counted_trade_had_its_full_time(self):
        late = {}
        for rule, days, rows in self.whole:
            name = next(k for k, v in b2.variants().items() if v == rule)
            a = late.setdefault(name, [0, []])
            for t in rows:
                if t["status"] == "trade":
                    cut = t["entry"]+rule.hold > days
                    a[0] += cut
                    if not cut:
                        a[1].append(t["net_bp"])
                        self.assertNotEqual(t["reason"], "end of data")
        for name, (count, kept) in late.items():
            self.assertEqual(self.one[name]["late"], count)
            self.assertEqual([t[1] for t in self.one[name]["trades"]], kept)
        self.assertGreater(late["v2"][0], 3)
        self.assertGreater(len(late["v2"][1]), 10)

    def test_a_late_trade_that_was_stopped_is_left_out_too(self):
        """Otherwise the losers of the last months would stay and the winners would go."""
        reasons = {t["reason"] for rule, days, rows in self.whole if rule == b2.V2 for t in rows if t["status"] == "trade" and t["entry"]+rule.hold > days}
        self.assertTrue(reasons-{"end of data"}, reasons)

    def test_the_last_counted_entry_is_the_one_with_just_enough_days(self):
        """An entry at session n uses the closes n to n+hold-1."""
        days = lab.YEARS*b2.YEAR
        for left, counted in ((0, 1), (1, 1), (-1, 0)):
            row = dict(status="trade", state="rising", side="long", signal=days-b2.V2.hold-left-1, entry=days-b2.V2.hold-left, exit=days-1, net_bp=1, double_bp=1, gross_bp=2, days=1, r=1, price=100, end=100, risk=10)
            quiet = [(100000, 100000, 100000, 100000)]*days
            with patch.object(lab, "invented", return_value=([quiet], [100.0]*days, [1])), patch.object(b2, "variants", return_value={"v2": b2.V2}), patch.object(b2, "replay", return_value=[row]):
                x = lab.one(("no edge", 0))[1]["v2"]
            self.assertEqual((len(x["trades"]), x["late"]), (counted, 1-counted))

    def test_the_account_still_holds_them(self):
        with patch.object(lab, "account", side_effect=lambda series, trades, days: ([1.0, 1.0], len(trades))), patch.object(lab, "invented", lambda w, s, real=lab.invented: real(w, s, 12, 4)):
            x = lab.one(("late buyers", 7))[1]["v2"]
        self.assertEqual(x["used"], len(x["trades"])+x["late"])


class Years(unittest.TestCase):
    def test_trades_a_year_count_only_the_time_in_which_they_can_start(self):
        self.assertAlmostEqual(lab.open_years(b2.V2), lab.YEARS-1-120/252)
        self.assertAlmostEqual(lab.open_years(b2.OLD), lab.YEARS-1-5/252)


class Moments(unittest.TestCase):
    def test_the_market_is_a_fair_measure_at_a_stop(self):
        """A stop is hit during the day, and the lab compares with the market at the close. In a market without memory that is right on average.

        Half of the day's market move would be wrong: days with a stop are falling days, and the stop comes before the end of the fall."""
        r, stock, market, half, n = Random(5), [], [], [], 0
        while n < 4000:
            p = m = 0.0
            for minute in range(60):
                step = r.gauss(0, 1)
                p, m = p+step+r.gauss(0, 1), m+step
                if p <= -8:
                    at, n = m, n+1
                    break
            else:
                continue
            for _ in range(59-minute):
                m += r.gauss(0, 1)
            stock.append(at)
            market.append(m)
            half.append(m/2)
        self.assertLess(abs(fmean(market)-fmean(stock)), 0.25)
        self.assertGreater(fmean(half)-fmean(stock), 1.5)


if __name__ == "__main__":
    unittest.main()

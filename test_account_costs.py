import contextlib
from decimal import Decimal, localcontext
from fractions import Fraction as F
import io
import json
from pathlib import Path
import random
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import account_costs as a


def fees(**changes):
    return a.schedule({**dict(schema=1, name="Test", effective="2026-12-01", source="Made up", converts_each_trade=True,
                              per_order_usd="0", per_share_usd="0", of_value_bps="0", minimum_usd="0", conversion_bps="0"), **changes})


class Schedules(unittest.TestCase):
    def test_bad_schedules_are_refused(self):
        for change in (dict(schema=2), dict(name=""), dict(source=" "), dict(effective="soon"), dict(converts_each_trade="yes"),
                       dict(per_order_usd=1), dict(per_order_usd="-1"), dict(conversion_bps="nan"), dict(conversion_bps="1000"),
                       dict(of_value_bps="5000"), dict(extra="x")):
            with self.subTest(change=change), self.assertRaises(ValueError):
                fees(**change)
        with self.assertRaises(ValueError):
            a.schedule({"schema": 1})

    def test_commission_minimum_and_sum(self):
        f = fees(per_order_usd="0.35", per_share_usd="0.005", of_value_bps="1", minimum_usd="1")
        self.assertEqual(a.commission(f, 10, 50), 1)
        self.assertEqual(a.commission(f, 1000, 50), F("0.35")+5+5)


class RoundTrips(unittest.TestCase):
    def test_hand_calculation(self):
        # USD 600 of stock at 0.60 is NZD 1000. Sold 10% higher at the same rate, 1% conversion each way.
        r = a.round_trip(fees(conversion_bps="100"), 10, 60, 66, F("0.6"), F("0.6"), 0)
        self.assertEqual((r["paid"], r["received"]), (F(1000)/F("0.99"), 1100*F("0.99")))
        self.assertEqual((r["price_move"], r["currency"], r["commission"]), (100, 0, 0))

    def test_currency_alone_can_make_or_lose_money(self):
        # The NZD falls from 0.60 to 0.50, so the same dollars buy more NZD.
        up = a.round_trip(fees(), 10, 60, 60, F("0.6"), F("0.5"), 0)
        self.assertEqual((up["profit"], up["currency"], up["price_move"]), (200, 200, 0))
        self.assertLess(a.round_trip(fees(), 10, 60, 60, F("0.6"), F("0.7"), 0)["profit"], 0)

    def test_second_calculation_follows_the_cash(self):
        """Walk the money step by step in Decimal, sharing no code with the model."""
        rng = random.Random(5)
        with localcontext() as c:
            c.prec = 40
            for _ in range(300):
                shares, entry, out = rng.randrange(1, 400), Decimal(rng.randrange(200, 30000))/100, Decimal(rng.randrange(200, 30000))/100
                r1, r2 = Decimal(rng.randrange(50, 75))/100, Decimal(rng.randrange(50, 75))/100
                per, least, fx, each = Decimal(rng.randrange(0, 20))/1000, Decimal(rng.randrange(0, 3)), Decimal(rng.randrange(0, 90)), rng.random() < 0.7
                f = fees(per_share_usd=str(per), minimum_usd=str(least), conversion_bps=str(fx), converts_each_trade=each)
                need = shares*entry*(1+Decimal("0.0005"))+max(least, per*shares)
                nzd = need/r1
                if each:
                    nzd /= 1-fx/10000
                back = (shares*out*(1-Decimal("0.0005"))-max(least, per*shares))/r2
                if each:
                    back -= back*fx/10000
                got = a.round_trip(f, shares, F(entry), F(out), F(r1), F(r2))
                self.assertAlmostEqual(float(got["paid"]), float(nzd), places=9)
                self.assertAlmostEqual(float(got["profit"]), float(back-nzd), places=9)

    def test_cost_with_no_moves(self):
        flat = a.cost_bps(fees(), F(1000), F(50), F("0.6"))
        self.assertEqual((flat["total"], flat["trading"]), (10, 10))
        small, large = (a.cost_bps(fees(minimum_usd="1"), F(n), F(50), F("0.6")) for n in (500, 5000))
        self.assertEqual(small["commission"], 10*large["commission"])
        self.assertEqual(small["total"], sum(small[k] for k in ("trading", "commission", "conversion")))
        self.assertEqual(a.cost_bps(fees(conversion_bps="50", converts_each_trade=False), F(500), F(50), F("0.6"))["conversion"], 0)
        self.assertGreater(a.cost_bps(fees(conversion_bps="50"), F(500), F(50), F("0.6"))["conversion"], 100)

    def test_invalid_inputs(self):
        for bad in ((0, 1, 1, 1, 1), (1, -1, 1, 1, 1), (1, 1, 1, 0, 1)):
            with self.assertRaises(ValueError):
                a.round_trip(fees(), *bad)


class Commands(unittest.TestCase):
    def run_main(self, *args):
        with contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()) as err, \
                patch("socket.socket", side_effect=AssertionError("network")):
            return a.main(list(args)), out.getvalue(), err.getvalue()

    def test_demo_is_labelled_invented(self):
        code, out, _ = self.run_main("--demo")
        self.assertEqual(code, 0)
        self.assertIn("INVENTED FEES AND RATE", out)

    def test_template_is_filled_in_and_used(self):
        code, out, _ = self.run_main("--template")
        doc = json.loads(out)
        with TemporaryDirectory() as folder:
            path = Path(folder)/"fees.json"
            path.write_text(out)
            self.assertEqual(self.run_main("--fees", str(path), "--rate", "0.58")[0], 1)
            path.write_text(json.dumps({**doc, "effective": "2026-12-01", "conversion_bps": "25"}))
            code, out, _ = self.run_main("--fees", str(path), "--rate", "0.58", "--size-nzd", "1000")
            self.assertEqual(code, 0)
            self.assertNotIn("INVENTED", out)
            self.assertIn("effective 2026-12-01", out)
            code, _, err = self.run_main("--fees", str(path))
            self.assertIn("Give --rate", err)
            for extra in (["--size-nzd", "0"], ["--size-nzd", "a"], ["--price", "-1"]):
                self.assertEqual(self.run_main("--fees", str(path), "--rate", "0.58", *extra)[0], 1)


if __name__ == "__main__":
    unittest.main()

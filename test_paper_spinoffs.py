"""Spin-offs in the paper books. New shares are never spendable cash until a real price sells them. Invented data only."""
from datetime import date
import unittest

import paper_inputs as pi
import paper_journal as pj
import paper_rules as rules
from test_paper_findings import Case, FIRST, SECOND, MONTHS, sample
import forward_paper as v1

OLD, NEW = date(2027, 1, 4), date(2027, 2, 1)
MOMENTUM = "momentum.unborrowed"


def spin(ex="2027-01-12", ratio=(1, 4), into="SPUN", cash=0, evidence="invented spin-off notice"):
    return dict(kind="spin", ex=ex, ratio=list(ratio), cash=cash, into=into, evidence=evidence)


class Events(unittest.TestCase):
    def test_shares_follow_the_dates(self):
        split = dict(kind="split", ex="2027-01-20", ratio=[2, 1], cash=0, into=None, evidence="invented")
        got = pi.compose("X", [spin(), split], OLD, NEW)                     # Spun first, so the later split does not change it.
        self.assertEqual((got["into"], got["ratio"], got["cash"], got["spun"]), ("X", [2, 1], 0, {"SPUN": [1, 4]}))
        got = pi.compose("X", [spin("2027-01-26"), split], OLD, NEW)
        self.assertEqual(got["spun"], {"SPUN": [1, 2]})                      # Two shares each received a quarter.
        got = pi.compose("X", [spin(cash=50_000), spin("2027-01-26", (1, 1), "SPUN2")], OLD, NEW)
        self.assertEqual((got["cash"], got["spun"]), (50_000, {"SPUN": [1, 4], "SPUN2": [1, 1]}))
        merged = dict(kind="merger", ex="2027-01-26", ratio=[1, 2], cash=0, into="BUYER", evidence="invented")
        got = pi.compose("X", [spin(), merged], OLD, NEW)
        self.assertEqual((got["into"], got["ratio"], got["spun"]), ("BUYER", [1, 2], {"SPUN": [1, 4]}))
        self.assertNotIn("spun", pi.compose("X", [split], OLD, NEW))
        for bad in ([spin(into=None)], [spin(into="X")], [spin(ratio=(0, 1))], [spin(), spin("2027-01-26")], [spin(into="BUYER"), merged],
                    [spin(cash=-1)], [spin(evidence="")]):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                pi.compose("X", bad, OLD, NEW)

    def test_it_must_fit_the_providers_prices(self):
        # Worth 10. A quarter of a 8.00 share leaves, so the adjusted price shows 20% paid out.
        p = {"X": dict(raw=[10_000_000, 8_000_000], split=[10_000_000, 8_000_000], all=[8_000_000, 8_000_000])}
        run = lambda events, opens: pi.actions_from(p, {"X": events}, {"X": OLD}, NEW, opens)
        self.assertEqual(run([spin()], {"SPUN": 8_000_000})["X"]["spun"], {"SPUN": [1, 4]})
        self.assertEqual(run([spin()], {})["X"]["cash"], 0)                  # No price yet, so its size waits.
        with self.assertRaisesRegex(ValueError, "no dated event"):
            pi.actions_from(p, {}, {"X": OLD}, NEW, {})
        for ratio in ((4, 1), (1, 40)):
            with self.subTest(ratio=ratio), self.assertRaisesRegex(ValueError, "spin-off for X does not fit"):
                run([spin(ratio=ratio)], {"SPUN": 8_000_000})
        flat = {"X": dict(raw=[10_000_000]*2, split=[10_000_000]*2, all=[10_000_000]*2)}
        with self.assertRaisesRegex(ValueError, "not in the provider"):
            pi.actions_from(flat, {"X": [spin()]}, {"X": OLD}, NEW, {})


class Books(Case):
    ACTION = {"0": dict(into="0", ratio=[1, 1], cash=0, spun={"SPUN": [1, 4]}, evidence="invented")}

    def execute(self, h, day, opens, actions):
        return rules.execute(h, day, opens, actions, observed=rules.marks_window(v1.schedule(day))[0], source="invented")

    def opens(self, **change):
        return {**{str(i): 10_000_000 for i in range(500)}, **change}

    def test_new_shares_are_sold_at_a_real_price_with_costs(self):
        h = self.decided(SECOND)
        plain = self.execute(h, SECOND, self.opens(), {})["books"]
        got = self.execute(h, SECOND, self.opens(**{"0": 8_000_000, "SPUN": 8_000_000}), self.ACTION)
        paid = self.execute(h, SECOND, self.opens(**{"0": 8_000_000}), {"0": dict(into="0", ratio=[1, 1], cash=2_000_000, evidence="invented")})["books"]
        for name in plain:
            with self.subTest(name=name):
                self.assertAlmostEqual(got["books"][name]["before"], plain[name]["before"])      # Splitting a company creates no value.
                self.assertGreater(got["books"][name]["fees"], paid[name]["fees"])                # Selling shares costs money. Cash does not.
                self.assertNotIn("SPUN", got["books"][name]["holdings"])
        unit = h[1]["books"][MOMENTUM]["holdings"]["0"]
        self.assertAlmostEqual(got["books"][MOMENTUM]["fees"]-paid[MOMENTUM]["fees"], .2*unit*5/10_000, places=8)
        self.assertEqual(got["unpriced"], [])

    def test_no_price_means_no_cash_and_no_sale(self):
        h = self.decided(SECOND)
        before = h[1]["books"][MOMENTUM]["holdings"]["0"]
        got = self.execute(h, SECOND, self.opens(**{"0": 8_000_000}), self.ACTION)
        b = got["books"][MOMENTUM]
        self.assertEqual((b["holdings"]["0"], b["stuck"], got["unpriced"], got["carried"]), (before, ["0"], ["SPUN"], ["0"]))
        self.assertEqual((got["marks"]["0"], got["marked"]["0"]), (10_000_000, "2027-01-04"))
        self.assertAlmostEqual(b["cash"], 0, places=9)
        h.append(got)                                                                             # A month later the new shares trade.
        day = MONTHS[2]
        t = v1.schedule(day)["ready"]
        h.append(rules.decide(h, day, sample(day, 500), source="invented", captured=t, now=t))
        got = self.execute(h, day, self.opens(**{"0": 8_000_000, "SPUN": 12_000_000}), self.ACTION)
        self.assertAlmostEqual(got["books"][MOMENTUM]["before"]-b["value"], before*(.8+.3-1))
        self.assertEqual(got["carried"], [])

    def test_a_ranked_spin_off_is_kept(self):
        h = self.decided(SECOND)
        rows = [dict(r, id="SPUN" if r["id"] == "7" else r["id"]) for r in sample(SECOND, 500)]
        t = v1.schedule(SECOND)["ready"]
        h[-1] = rules.decide(h[:-1], SECOND, rows, source="invented", captured=t, now=t)
        got = self.execute(h, SECOND, self.opens(**{"0": 8_000_000, "SPUN": 8_000_000}), self.ACTION)
        self.assertIn("SPUN", got["books"]["benchmark.original"]["holdings"])

    def test_bad_details_are_refused(self):
        h = self.decided(SECOND)
        for spun in ({"SPUN": [0, 1]}, {"SPUN": [1, 0]}, {"SPUN": [1]}, {"": [1, 1]}, {"0": [1, 1]}, ["SPUN"]):
            with self.subTest(spun=spun), self.assertRaises(ValueError):
                self.execute(h, SECOND, self.opens(**({"SPUN": 8_000_000} if "SPUN" in spun else {})), {"0": dict(self.ACTION["0"], spun=spun)})

    def test_the_whole_path_through_the_journal(self):
        self.take(FIRST)
        self.open(FIRST)
        key = sorted(self.j.history()[-1]["books"]["momentum.original"]["holdings"])[0]
        name, new = self.j.history()[0]["symbols"][key], self.market.symbol(600)
        day = v1.schedule(SECOND)["liquid"][-3]
        self.market.dividends[name] = (day, v1.Fraction(1, 10))             # A tenth of the company leaves on this day.
        ratio = (self.market.price(name, day)/9/self.market.price(new, day)).limit_denominator(1000)
        event = dict(spin(str(day), (ratio.numerator, ratio.denominator), "NEWCO"))
        self.take(SECOND)
        with self.assertRaisesRegex(ValueError, "No symbol for NEWCO"):
            self.open(SECOND, events={key: [event]})
        self.open(SECOND, events={key: [event]}, renamed={"NEWCO": new})
        action = self.j.history()[-1]["actions"][key]
        self.assertEqual((action["cash"], list(action["spun"])), (0, ["NEWCO"]))
        self.assertEqual(self.j.verify()["unaudited"], 0)
        # A wrong share count saved everywhere is still caught, because the prices do not fit it.
        records = self.j.records()
        with pj.snapshots.database(self.j.folder, False) as db:
            data = pj.json.loads(pj.Journal._stored(db)[records[-1]["inputs"]])
        trail, past = self.j.audit(records[-1]["digest"]), [r["event"] for r in records[:-1]]
        pj.check_audit(past, records[-1]["event"], data, trail)
        trail["events"][key][0]["ratio"][0] *= 10
        data["actions"][key] = pi.compose(key, trail["events"][key], pi.mark_days(past)[key], v1.schedule(SECOND)["opening"].date())
        with self.assertRaisesRegex(ValueError, "does not fit"):
            pj.check_audit(past, records[-1]["event"], data, trail)


if __name__ == "__main__":
    unittest.main()

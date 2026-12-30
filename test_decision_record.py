"""One main reason, all the others, and what each refusal cost. Results are worked out by hand or by another part of AEGIS. Invented data only."""
from contextlib import redirect_stdout
from dataclasses import replace
from datetime import timedelta
from fractions import Fraction as F
import io
import itertools
import unittest
from unittest.mock import patch

import adaptive_risk as risk
import capital_recovery as cr
import decision_record as dr
import risk_rehearsal as rr
import risk_review
import sessions
import test_company_events as ev

POLICY = risk.revised("balanced", carry_close=True)
FREE = replace(POLICY, spread=0, slippage=0)
SETUP = risk.Setup("k", "Issuer B", "Sector B", 100, 100, 98, 10**8, 100, "rising", 100, 0)
OK = dict.fromkeys(dr.REQUIRED, "passed")
texts = lambda fs: [f.text for f in fs]


def bar(o, h, l, c):
    return rr.Bar("AAA", F(o), F(h), F(l), F(c), 1_000_000)


def signal(**more):
    return rr.Signal(**dict(dict(key="s", security="AAA", decided=sessions.close(ev.DAYS[0]), low=F(99), high=F(101), stop=F(96), target=F(108), hold=2, score=80, regime="mixed"), **more))


class Reasons(unittest.TestCase):
    def test_the_main_reason_does_not_depend_on_the_order(self):
        given = ["trade", "daily", "issuer already held", "unknown liquidity", "unresolved stop", "stop too close to costs"]
        want = ["unknown liquidity", "unresolved stop", "daily", "issuer already held", "trade", "stop too close to costs"]
        for order in itertools.permutations(given):
            self.assertEqual(texts(dr.flags(*order, *order[:2])), want)
        self.assertEqual(texts(dr.flags("daily", "opening outside the zone", "unknown liquidity"))[0], "opening outside the zone")
        own = [dr.Flag("limit", "written elsewhere"), "daily", dr.Flag("unavailable", "AMD: missing price"), "halted"]
        for order in itertools.permutations(own):                            # Words of another part of AEGIS keep their kind's place.
            self.assertEqual([f.kind for f in dr.flags(*order)], ["market", "unavailable", "pause", "limit"])

    def test_a_new_reason_must_be_given_a_place_first(self):
        with self.assertRaisesRegex(ValueError, "No kind is known"):
            dr.flags("daily", "a reason nobody has heard of")
        for bad in (("other", "x"), ("limit", " "), ("limit", 3)):
            with self.assertRaises(ValueError):
                dr.Flag(*bad)

    def test_every_reason_of_the_risk_rules_has_a_place(self):
        """All the reasons that adaptive_risk can give are read from what it really says in many different accounts."""
        seen = set()
        lot = lambda i, s, q, m=100, stop=98: risk.Lot(i, s, q, F(m), F(stop))
        books = [risk.Budget(10_000, c, lots, p) for c in (10_000, 700, 0) for lots in ((), (lot("Issuer B", "x", 5),), (lot("Z", "Sector B", 24),), (lot("Z", "y", 9, 90, 95),), tuple(lot(f"I{n}", f"S{n}", 9) for n in range(6)), tuple(lot(f"I{n}", f"S{n}", 9, 100, 60) for n in range(4)))
                 for p in ((), ("daily",), ("weekly", "drawdown"))]
        for b, s in itertools.product(books, (SETUP, replace(SETUP, volume=0), replace(SETUP, volume=1000), replace(SETUP, stop=F("99.9")), replace(SETUP, low=9000, high=9000, stop=8000), replace(SETUP, stop=60))):
            for ceiling in (None, 0):
                plan, _ = risk.reserve(POLICY, b, s, peak=10_000, ceiling=ceiling)
                seen |= set(plan["reasons"])
                dr.flags(*plan["reasons"])
        self.assertGreaterEqual(len(seen), 14, seen)


class Guard(unittest.TestCase):
    BOOK = risk.Budget(10_000, 10_000)

    def test_with_every_check_it_is_the_risk_rule_and_nothing_else(self):
        plain, after = risk.reserve(POLICY, self.BOOK, SETUP, peak=10_000)
        plan, mine = dr.guarded(POLICY, self.BOOK, SETUP, OK, peak=10_000)
        self.assertGreater(plan["shares"], 0)
        self.assertEqual((dict(plan, reasons=plain["reasons"]), mine), (plain, after))

    def test_one_missing_check_is_enough_and_an_absent_one_is_missing(self):
        for name, answer in itertools.product(dr.REQUIRED, ("failed", "unavailable", None)):
            checks = {k: v for k, v in dict(OK, **{name: answer}).items() if v}
            plan, book = dr.guarded(POLICY, self.BOOK, SETUP, checks, peak=10_000)
            self.assertEqual((plan["shares"], plan["state"], texts(plan["reasons"])), (0, "blocked", [f"{name} check {answer or 'unavailable'}"]))
            self.assertIs(book, self.BOOK)
            self.assertEqual(plan["reasons"][0].kind, "account" if answer == "failed" else "unavailable")
        self.assertEqual(dr.guarded(POLICY, self.BOOK, None, {}, peak=10_000)[0]["shares"], 0)
        self.assertEqual(len(dr.guarded(POLICY, self.BOOK, None, {}, peak=10_000)[0]["reasons"]), len(dr.REQUIRED))

    def test_the_limits_that_would_also_refuse_are_named(self):
        book = risk.Budget(10_000, 9_000, (risk.Lot("ISSUER  B", "Sector B", 10, 100, 98),), ("weekly",))
        plan, same = dr.guarded(POLICY, book, SETUP, dict(OK, notices="unavailable"), peak=10_000)
        self.assertEqual((texts(plan["reasons"]), same), (["notices check unavailable", "weekly", "issuer already held"], book))
        self.assertEqual((book.equity, same.lots), (10_000, book.lots))

    def test_other_answers_are_refused(self):
        for bad in (dict(OK, price=True), dict(OK, price="ok"), dict(OK, weather="passed")):
            with self.assertRaises(ValueError):
                dr.guarded(POLICY, self.BOOK, SETUP, bad, peak=10_000)


class Company(unittest.TestCase):
    def test_share_classes_share_one_limit_in_both_orders(self):
        other = replace(SETUP, key="other class", issuer="ISSUER B", high=F(50), low=F(50), stop=F(49))
        for first, second in ((SETUP, other), (other, SETUP)):
            plan, book = dr.guarded(POLICY, risk.Budget(10_000, 10_000), first, OK, peak=10_000)
            self.assertTrue(plan["shares"])
            refused, same = dr.guarded(POLICY, book, second, OK, peak=10_000)
            self.assertEqual((refused["shares"], texts(refused["reasons"]), same), (0, ["issuer already held"], book))
            (value, above), = dr.companies(POLICY, 10_000, same.lots).values()
            self.assertLessEqual(value, 1000)
            self.assertFalse(above)

    def test_a_correction_can_put_a_company_above_its_limit_and_sells_nothing(self):
        """Two names were two companies. Then a corrected record says that they are one."""
        a, b = risk.Lot("Issuer A", "Tech", 9, 100, 98), risk.Lot("Issuer B", "Tech", 9, 100, 98)
        before = risk.Budget(10_000, 8_200, (a, b))
        self.assertEqual(dr.companies(POLICY, 10_000, before.lots), {"issuer a": (900, False), "issuer b": (900, False)})
        after = replace(before, lots=(a, replace(b, issuer="ISSUER  A")))
        self.assertEqual(dr.companies(POLICY, 10_000, after.lots), {"issuer a": (1800, True)})
        plan, same = dr.guarded(POLICY, after, replace(SETUP, issuer="issuer a", sector="Tech"), OK, peak=10_000)
        self.assertEqual((plan["shares"], same.lots), (0, after.lots))
        self.assertEqual(dr.companies(POLICY, 9_000, (risk.Lot("Issuer A", "Tech", 9, 100, 98),)), {"issuer a": (900, False)})      # At the limit is not above it.


class Follow(unittest.TestCase):
    def test_by_hand_without_costs(self):
        # Planned risk 101 - 96 = 5 for each share.
        for path, want in (([bar(100, 109, 100, 108)], (F(8, 5), "target")), ([bar(100, 101, 95, 97)], (F(-4, 5), "stop")), ([bar(100, 103, 99, 102), bar(102, 104, 100, 103)], (F(3, 5), "time")),
                           ([bar(100, 103, 99, 102), bar(90, 91, 89, 90)], (-2, "gap through stop")), ([bar(100, 103, 99, 102)], (None, "not finished yet")), ([bar(100, 103, 99, 102), None], (None, "a price is missing before the exit"))):
            self.assertEqual(dr.follow(FREE, signal(), F(100), path, 1), want)
        self.assertEqual(dr.follow(replace(FREE, ambiguity="stop"), signal(), F(100), [bar(100, 109, 95, 100)], 1)[0], F(-4, 5))

    def test_costs_are_on_both_sides_and_doubled(self):
        path, risked = [bar(100, 109, 100, 108)], 5+(101+96)*F(10, 10_000)
        for costs in (1, 2):
            self.assertEqual(dr.follow(POLICY, signal(), F(100), path, costs)[0], (8-costs*208*F(5, 10_000))/risked)
        with self.assertRaisesRegex(ValueError, "minimum"):
            dr.follow(replace(POLICY, minimum=1), signal(), F(100), path, 1)

    def test_an_observation_needs_the_whole_window(self):
        two = [bar(110, 111, 109, 110), bar(110, 122, 109, 121)]
        self.assertEqual(dr.observe(signal(), F(110), two+[None]), (F(1, 10), "observed"))
        self.assertEqual((dr.observe(signal(), F(110), two[:1])[1], dr.observe(signal(), F(110), [two[0], None])[1]), ("not finished yet", "gap"))


class Replay(unittest.TestCase):
    def test_every_plan_has_one_state_and_the_money_adds_up(self):
        for count, costs in ((64, 1), (40, 2)):
            tape = rr.demo(count)
            account = rr.replay(tape, POLICY, costs=costs)
            rows = dr.from_replay(tape, POLICY, account)
            doc = dr.report(rows)
            self.assertEqual(len(rows), sum(len(d.signals) for d in tape.days))
            self.assertEqual(sum(doc["counts"].values()), len(rows))
            self.assertEqual(doc["realised"]["net"], account["days"][-1]["nav"]-10_000)
            again = risk_review.refused(tape, POLICY, costs, account)      # Written earlier, and it sizes each plan on its own capital.
            mine = {r["key"]: r["net_r"] for r in rows if r["state"] == "skipped" and r["net_r"] is not None}
            self.assertEqual(mine | {k: None for k in again["unknown"]}, {r["key"]: r["net_r"] for r in again["rows"]} | {k: None for k in again["unknown"]})
            w = doc["skipped"]
            self.assertEqual((w["avoided_r"], w["missed_r"], w["avoided"], w["missed"]), (again["avoided_r"], again["missed_r"], again["avoided_count"], again["missed_count"]))
            self.assertEqual(w["largest_missed"][2], again["largest_missed_r"])
            self.assertEqual(sum(x["count"] for x in doc["by_reason"].values()), w["count"])      # A plan is under one main reason only.
            self.assertGreaterEqual(sum(n for n, _ in doc["named"].values()), w["count"])

    def test_an_opening_outside_the_zone_costs_the_filter_nothing(self):
        """The same plan twice, once refused. The price jumps over the zone and doubles. Neither one missed a gain."""
        s = signal()
        path = [bar(150, 151, 149, 150), bar(150, 301, 150, 300)]
        rows = [dr._row(POLICY, 1, replace(s, key=k), ev.DAYS[0], ev.DAYS[1], "refused", why, F(150), path) for k, why in (("planned", ()), ("refused", ("daily", "issuer already held")))]
        doc = dr.report(rows)
        self.assertEqual((doc["skipped"]["count"], doc["skipped"]["missed_r"], doc["skipped"]["coverage"]), (0, 0, None))
        self.assertEqual((doc["unfilled"]["count"], doc["unfilled"]["rose"], doc["unfilled"]["also_refused"]), (2, 2, 1))
        self.assertEqual((rows[1]["primary"].text, texts(rows[1]["flags"][1:]), rows[1]["seen"], rows[1]["net_r"]), ("opening outside the zone", ["daily", "issuer already held"], 1, None))

    def test_one_unknown_result_leaves_the_net_unknown(self):
        good, bad = [bar(100, 109, 100, 108)], [bar(100, 103, 99, 102), None]
        rows = [dr._row(FREE, 1, signal(key=k), ev.DAYS[0], ev.DAYS[1], "refused", (why,), F(100), path) for k, why, path in (("a", "daily", good), ("b", "daily", [bar(100, 101, 95, 97)]), ("c", "trade", bad), ("d", "trade", [bar(100, 105, 99, 100), bar(100, 101, 99, 100)]))]
        doc = dr.report(rows)
        w = doc["skipped"]
        self.assertEqual((w["count"], w["measured"], w["coverage"], w["avoided_r"], w["missed_r"], w["flat"], w["net_r"]), (4, 3, F(3, 4), F(4, 5), F(8, 5), 1, None))
        self.assertEqual((w["unknown"], w["largest_missed"]), ({"c": "a price is missing before the exit"}, ("a", "AAA", F(8, 5))))
        self.assertEqual({f.text: x["net_r"] for f, x in doc["by_reason"].items()}, {"daily": F(-4, 5), "trade": None})

    def test_a_plan_with_two_reasons_is_weighed_once_and_named_twice(self):
        lost = [bar(100, 101, 95, 97)]
        rows = [dr._row(FREE, 1, signal(key=k), ev.DAYS[0], ev.DAYS[1], "refused", why, F(100), lost) for k, why in (("a", ("trade", "daily")), ("b", ("trade",)))]
        doc = dr.report(rows)
        self.assertEqual({f.text: (w["count"], w["avoided_r"]) for f, w in doc["by_reason"].items()}, {"daily": (1, F(4, 5)), "trade": (1, F(4, 5))})
        self.assertEqual(({f.text: n for f, n in doc["named"].items()}, doc["skipped"]["avoided_r"]), ({"daily": (1, 0), "trade": (2, 1)}, F(8, 5)))

    def test_refused_at_the_opening_after_a_gap_in_another_share(self):
        """B was reserved in the evening. At its opening A falls from 100 to 70, under its stop. Both that and the daily pause refuse B."""
        days = rr.demo(8).days
        assets = tuple(rr.Asset(k, "id "+k, "s "+k, days[0].day, sessions.close(days[0].day), "known") for k in "AB")
        made = lambda k, i: rr.Signal(k, k, sessions.close(days[i].day), F(100), F(100), F(95), F(105), 2, 100, "rising")
        out = []
        for i, d in enumerate(days):
            a, b = rr.Bar("A", 100, 101, 99, 100, 100_000), rr.Bar("B", 100, 101, 99, 100, 100_000)
            if i == 62:
                a, b = rr.Bar("A", 70, 71, 69, 70, 100_000), rr.Bar("B", 100, 106, 99, 105, 100_000)
            out.append(rr.Day(d.day, (a, b), (made("A", 60),) if i == 60 else (made("B", 61),) if i == 61 else ()))
        tape = rr.Tape("fake", assets, tuple(out))
        account = rr.replay(tape, POLICY)
        self.assertTrue(account["decisions"]["B"]["plan"]["shares"])
        r = next(r for r in dr.from_replay(tape, POLICY, account) if r["key"] == "B")
        self.assertEqual((r["state"], texts(r["flags"])), ("skipped", ["unresolved stop", "daily"]))
        self.assertEqual(r["net_r"], (5-205*F(5, 10_000))/(5+195*F(10, 10_000)))                    # The target was reached, so this one was a missed gain.

    def test_nothing_can_be_refused_without_a_reason(self):
        with self.assertRaisesRegex(ValueError, "No reason"):
            dr._row(FREE, 1, signal(), ev.DAYS[0], ev.DAYS[1], "refused", (), F(100), [bar(100, 101, 99, 100)])

    def test_the_demo(self):
        with redirect_stdout(io.StringIO()) as out:
            self.assertEqual(dr.main(["--demo"]), 0)
        for words in ("Losses avoided R", "Gains missed R", "An observation. It is in no total", "no advice to loosen"):
            self.assertIn(words, out.getvalue())


class Saved(unittest.TestCase):
    """The practice account of Step H. An evening with a missing check buys nothing, keeps every reason, is still valued, and is corrected later."""
    def setUp(self):
        for target in ("socket.socket", "feeds.download"):
            self.enterContext(patch(target, side_effect=AssertionError("offline only")))

    def row(self, a, key):
        return next(r for r in dr.from_account(a) if r["key"] == key)

    def test_bought_and_sold(self):
        a = ev.drive(ev.market())
        r = self.row(a, "one")
        self.assertEqual((r["state"], r["shares"], r["net"]), ("realised", ev.size(a), ev.last(a).outcomes[0]["net"]))
        self.assertEqual(dr.report([r])["realised"]["net"], ev.last(a).nav-10_000)
        self.assertEqual(self.row(ev.drive(ev.market(), 3), "one")["state"], "open")
        self.assertEqual(self.row(ev.drive(ev.market(), 2), "one")["state"], "open")               # Bought this morning.
        self.assertEqual(self.row(ev.drive(ev.market(), 1), "one")["state"], "waiting")

    def test_a_gap_over_the_zone_is_an_observation(self):
        r = self.row(ev.drive(ev.market(ev.after((12_000, 12_100, 11_900, 12_000, 3_000_000), 1))), "one")
        self.assertEqual((r["state"], r["primary"].text, r["seen"], r["net"], r["net_r"]), ("unfilled", "opening outside the zone", 0, None, None))

    def test_missing_evidence_refuses_values_and_is_corrected(self):
        base = ev.market({3: None})
        late = ev.bar("AMD", ev.DAYS[3], ev.FLAT, cr.decided_at(ev.DAYS[4])+timedelta(hours=1))
        for facts in (base, [*base, late]):
            a = ev.drive(facts, 9, also=3)
            two = self.row(a, "two")
            self.assertEqual((two["state"], two["primary"].kind, two["shares"]), ("skipped", "unavailable", 0))
            self.assertIn("missing price", two["primary"].text)              # As it was decided that evening, also after the price arrived.
            self.assertTrue(two["net_r"] is not None or two["note"])
            evening = ev.evenings(a)[3]
            self.assertTrue(all(w.nav > 0 for w in evening["worlds"]))
            self.assertEqual(ev.evenings(a)[3]["worlds"][0].held[0][0].key, "one")
        self.assertEqual(self.row(a, "one")["state"], "realised")            # And the correction settled the position itself.
        self.assertTrue(any(e["restated"] for e in ev.evenings(a)))

    def test_two_names_become_one_company_while_both_are_held(self):
        joined = cr.Fact("identity", "IWM", ev.DAYS[3], next(f.value for f in ev.ROSTER if (f.kind, f.security) == ("identity", "AMD")), "corrected notice", sessions.close(ev.DAYS[3]))
        a, plain = ev.drive([*ev.market(), joined], 6, also=1), ev.drive(ev.market(), 6, also=1)
        self.assertEqual([[(s.security, q) for s, q, *_ in e["worlds"][0].held] for e in ev.evenings(a)], [[(s.security, q) for s, q, *_ in e["worlds"][0].held] for e in ev.evenings(plain)])
        view, held = cr.View(a.evidence, a.moment, a.last, a.names), ev.last(a, 4).held
        self.assertEqual({s.security for s, *_ in held}, {"AMD", "IWM"})
        lots = tuple(risk.Lot(*view.who(s.security), q, view.bar(s.security, ev.DAYS[4]).close, s.stop) for s, q, *_ in held)
        self.assertEqual(list(dr.companies(POLICY, ev.last(a, 4).nav, lots).values()), [(sum(x.quantity*x.mark for x in lots), False)])     # Now counted as one, and still below the limit.

    def test_more_than_one_reason_stays(self):
        other = cr.Fact("identity", "QQQ", ev.DAYS[3], ("fixture-AMD", "Another sector"), "invented notice", sessions.close(ev.DAYS[3]))
        r = self.row(ev.drive([*ev.market({3: None}), other], 9, also=3), "two")
        self.assertEqual({f.kind for f in r["flags"]}, {"unavailable"})
        self.assertGreater(len(r["flags"]), 1)

    def test_the_cost_of_a_missing_check_is_counted_too(self):
        a = ev.drive(ev.market({3: None}), 12, also=3)
        r = self.row(a, "two")
        view = cr.View(a.evidence, a.moment, a.last, a.names)
        days = ev.DAYS[4:9]
        first, end = view.bar("IWM", days[0]).opening, None
        c = view.bar("IWM", ev.DAYS[3]).close
        for n, d in enumerate(days):                                         # The plan again by hand: wide zone, five sessions.
            b = view.bar("IWM", d)
            if b.low <= c*F(7, 10) or b.high >= c*F(13, 10):
                self.fail("The example should end by time")
            end = b.close
        cost = F(5, 10_000)
        self.assertEqual(r["net_r"], (end-first-(first+end)*cost)/(c*F(12, 10)-c*F(7, 10)+(c*F(12, 10)+c*F(7, 10))*2*cost))
        self.assertEqual(dr.report([r])["by_reason"][r["primary"]]["measured"], 1)

    def test_an_event_during_the_plan_is_not_guessed(self):
        a = ev.drive([*ev.market({3: None}), ev.event("dividend", ev.DAYS[5], 500_000, str(ev.DAYS[7]), name="IWM")], 12, also=3)
        r = self.row(a, "two")
        self.assertEqual((r["state"], r["net_r"], r["note"]), ("skipped", None, "a company event during the plan"))
        self.assertIsNone(dr.report([r])["skipped"]["net_r"])


if __name__ == "__main__":
    unittest.main()

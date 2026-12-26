"""Missing prices, unclear exits and corrected facts, each against the same account with complete prices."""
from dataclasses import replace
from datetime import timedelta
from fractions import Fraction as F
import random
import unittest

import adaptive_risk as risk
import capital_recovery as cr
from capital_scan import FIRST, GROUPS, NAMES, generated, scan
import risk_rehearsal as rr
import risk_second
import sessions

START = sessions.DAYS.index(FIRST)
DAYS = sessions.DAYS[START:START+60]
P = risk.revised("balanced", carry_close=True)
ROSTER = [cr.Fact("identity", k, sessions.DAYS[START-219], ("fixture-"+k, g), "roster", sessions.close(sessions.DAYS[START-219])) for k, g in zip(NAMES, GROUPS)]


def learned(day, minutes=30):
    """A moment after the evening of `day` and before the next one."""
    return cr.decided_at(day)+timedelta(minutes=minutes)


def drive(facts, count, account=None, late=(), **settings):
    """Run evening after evening. Each fact arrives in time for its own session, or when `late` says so."""
    a = account or cr.Account(policy=settings.pop("policy", P), **settings)
    a.learn([*ROSTER, *(f for f in facts if f.session <= FIRST)])
    for n in range(count):
        new = [f for f in facts if n and f.session == DAYS[n]]+[f for f in late if n and DAYS[n-1] < cr_day(f) <= DAYS[n]]
        if new:
            a.learn(new)
        a.evening(DAYS[n])
    return a


def cr_day(fact):
    """The evening that is the first to know this fact."""
    return next(d for d in DAYS if fact.available <= cr.decided_at(d))


def evenings(a):
    return [e for e in a.events if e["kind"] == "evening"]


def change(facts, name, day, value=None):
    """The same facts with another price for one day, or without it."""
    return [f if (f.security, f.session) != (name, day) else replace(f, value=value) for f in facts if (f.security, f.session) != (name, day) or value]


class Clean(unittest.TestCase):
    """With complete prices this is the strict account, evening by evening."""
    def test_equal_to_the_strict_account(self):
        paused = 0
        for seed, market, profile, relax, tight in ((3, "neutral", "balanced", False, False), (4, "down", "dynamic", True, False), (4, "down", "balanced", True, True)):
            policy, count = risk.revised(profile, carry_close=True), 25
            if tight:                                        # Pauses after a loss of 0.05% in a day and 0.1% in a week, so that they really happen.
                policy = replace(policy, caps=(*policy.caps[:4], 5, 10, *policy.caps[6:]))
            prices = generated(count, seed, market=market)
            strict = scan(prices, count, relax_volume=relax)
            a, plans = drive(cr.bars_of(prices), count, policy=policy, relax_volume=relax), 0
            for n, e in enumerate(evenings(a)):
                tape = replace(strict.tape, days=strict.tape.days[:61+n])
                b, (w,) = rr.at_close(tape, policy), e["worlds"]
                paused += "daily" in w.paused
                self.assertEqual((w.nav, w.cash, w.settling, w.paused, w.exposure), tuple(b["latest"][k] for k in ("nav", "cash", "settling", "next_reservation_pauses", "exposure")))
                self.assertEqual([(r["security"], r["action"], r["reasons"]) for r in e["rows"]], [(r["security"], r["action"], r["reasons"]) for r in strict.census[n]["rows"]])
                self.assertEqual({o["key"]: o["net"] for o in w.outcomes}, {k: o["net"] for k, o in b["exits"].items()})
                for r in e["rows"]:
                    if "decisions" in r:
                        plans += 1
                        self.assertEqual(r["decisions"], [b["decisions"][r["key"]]["plan"]])
            self.assertGreater(plans, 5)
        self.assertGreater(paused, 1)


class Facts(unittest.TestCase):
    def test_malformed_or_early_facts(self):
        ok = cr.Fact("bar", "AMD", FIRST, (100, 101, 99, 100, 5), "x", learned(FIRST))
        for bad in (dict(kind="split"), dict(value=(100, 101, 99, 100)), dict(value=(100, 101, 99, 100, True)), dict(available=sessions.close(FIRST)-timedelta(minutes=1)), dict(source=""), dict(session=FIRST-timedelta(days=1)),
                    dict(kind="halt"), dict(kind="first", value=("k", "middle")), dict(kind="identity", value=("unknown", "Technology")), dict(available=ok.available.replace(tzinfo=None))):
            with self.assertRaises(ValueError, msg=bad):
                replace(ok, **bad)

    def test_one_moment_has_one_answer(self):
        ok = cr.Fact("bar", "AMD", FIRST, (100, 101, 99, 100, 5), "x", learned(FIRST))
        with self.assertRaisesRegex(ValueError, "Two answers"):
            cr.Evidence([ok, replace(ok, kind="halt", value=())])

    def test_a_correction_is_seen_only_after_it_arrives(self):
        ok = cr.Fact("bar", "AMD", FIRST, (100, 101, 99, 100, 5), "x", learned(FIRST))
        e = cr.Evidence([ok, replace(ok, value=(102, 103, 99, 100, 5), available=learned(FIRST, 60))])
        for minutes, opening in ((59, 1), (60, F(102, 100))):
            self.assertEqual(cr.View(e, learned(FIRST, minutes), FIRST, ["AMD"]).bar("AMD", FIRST).opening, opening)

    def test_a_large_move_waits_for_its_own_confirmation(self):
        day, bars = [FIRST, *DAYS[1:4]], [(100, 101, 99, 100, 5), (70, 71, 69, 70, 5), (71, 72, 70, 71, 5), (100, 101, 99, 100, 5)]
        facts = [cr.Fact("bar", "AMD", d, b, "x", learned(d)) for d, b in zip(day, bars)]
        view = lambda *more: cr.View(cr.Evidence([*facts, *more]), learned(day[3], 90), day[3], ["AMD"])
        self.assertEqual([view().problem("AMD", d) for d in day], [None, "unchecked move of 25%", "unchecked move of 25%", None])      # One wrong day does not poison the next.
        real = cr.Fact("real", "AMD", day[1], bars[1], "exchange notice", learned(day[3], 60))
        self.assertEqual([view(real).problem("AMD", d) for d in day], [None, None, None, "unchecked move of 25%"])
        self.assertEqual(view(replace(real, value=(70, 71, 69, 71, 5))).problem("AMD", day[1]), "unchecked move of 25%")               # It confirms these prices and no others.

    def test_nothing_is_slipped_in_before_a_saved_evening(self):
        a = drive(cr.bars_of(generated(1)), 1)
        before = list(a.evidence.facts)
        with self.assertRaisesRegex(ValueError, "after the last saved evening"):
            a.learn([cr.Fact("halt", "AMD", FIRST, (), "x", cr.decided_at(FIRST))])
        extra = cr.Fact("bar", "AMD", DAYS[1], (100, 101, 99, 100, 5), "x", learned(DAYS[1]))
        with self.assertRaisesRegex(ValueError, "Two answers"):
            a.learn([replace(extra, security="IWM"), extra, extra])
        self.assertEqual(a.evidence.facts, before)              # A refused message leaves nothing behind.
        a.learn([extra])
        with self.assertRaisesRegex(ValueError, "Two answers"):
            a.learn([replace(extra, security="IWM"), extra])
        self.assertEqual(a.evidence.facts, [*before, extra])
        self.assertEqual(a.events[-1], dict(kind="facts", facts=[extra]))
        a = drive(cr.bars_of(generated(1)), 1)
        with self.assertRaisesRegex(ValueError, "in order"):
            a.evening(DAYS[2])
        with self.assertRaisesRegex(ValueError, "in order"):
            a.evening(FIRST)


class Repair(unittest.TestCase):
    """One market in which AMD, among others, is bought, held and sold."""
    COUNT = 25

    @classmethod
    def setUpClass(cls):
        cls.facts = cr.bars_of(generated(cls.COUNT))
        cls.clean = drive(cls.facts, cls.COUNT)
        cls.trades = evenings(cls.clean)[-1]["worlds"][0].outcomes
        cls.trade = next(o for o in cls.trades if DAYS.index(o["day"])-DAYS.index(o["entered"]) >= 2)

    def bar(self, name, day):
        return next(f.value for f in self.facts if (f.security, f.session) == (name, day))

    def test_a_hole_stops_only_its_own_share(self):
        idle = next(k for k in NAMES if k != "SPY" and k not in {o["security"] for o in self.trades})
        a = drive(change(self.facts, idle, DAYS[2]), 12)
        for n, (x, y) in enumerate(zip(evenings(a), evenings(self.clean))):
            mine, theirs = ([r for r in e["rows"] if r["security"] != idle] for e in (x, y))
            self.assertEqual(mine, theirs)
            self.assertEqual((x["worlds"], x["doubts"]), (y["worlds"], []))
            if n >= 2:
                self.assertEqual([(r["instruction"], r["reasons"]) for r in x["rows"] if r["security"] == idle], [("unknown", [f"missing price on {DAYS[2]}"])])

    def test_a_held_share_without_a_price_stops_new_money_until_it_is_found(self):
        t = self.trade
        day = sessions.DAYS[sessions.DAYS.index(t["entered"])+1]
        n = DAYS.index(day)
        for wrong in (None, (*self.bar(t["security"], day)[:2], 1, *self.bar(t["security"], day)[3:])):
            found = cr.Fact("bar", t["security"], day, self.bar(t["security"], day), "second source", learned(DAYS[n+1]))
            a = drive(change(self.facts, t["security"], day, wrong), n+6, late=[found])
            for i in (n, n+1):
                e = evenings(a)[i]
                self.assertIn(t["security"], {s.security for s, *_ in e["worlds"][0].held})
                self.assertTrue(e["doubts"])
                self.assertFalse([r for r in e["rows"] if r["instruction"] in ("reserve", "no capacity")])
                self.assertNotIn(t["key"], [o["key"] for o in e["worlds"][0].outcomes])        # A cent in the low never becomes a sale.
            e = evenings(a)[n+2]
            self.assertEqual((e["doubts"], e["restated"]["session"]), ([], DAYS[n+1]))
            mine = {o["key"]: o for o in evenings(a)[-1]["worlds"][0].outcomes}
            self.assertEqual(mine[t["key"]], t)                                                 # The same trade as if nothing had been missing.

    def test_a_reservation_waits_for_its_opening(self):
        t = self.trade
        n = DAYS.index(t["entered"])
        found = cr.Fact("bar", t["security"], t["entered"], self.bar(t["security"], t["entered"]), "second source", learned(DAYS[n]))
        a = drive(change(self.facts, t["security"], t["entered"]), n+2, late=[found])
        self.assertIn(f"{t['key']}: opening not known", evenings(a)[n]["doubts"])
        self.assertNotIn(t["key"], [o["key"] for o in evenings(a)[n]["openings"]])
        late = next(o for o in evenings(a)[n+1]["openings"] if o["key"] == t["key"])
        self.assertEqual((late["shares"], late["opening"], late["session"], late["late"]), (t["shares"], t["entry"], t["entered"], True))

    def test_a_halt_sells_nothing_and_time_goes_on(self):
        base = cr.bars_of(generated(self.COUNT, 5, market="up"))
        t = next(o for o in evenings(drive(base, self.COUNT))[-1]["worlds"][0].outcomes if o["reason"] == "time" and o["day"] < DAYS[self.COUNT-2])
        n = DAYS.index(t["day"])
        facts = [f if (f.security, f.session) != (t["security"], t["day"]) else cr.Fact("halt", t["security"], t["day"], (), "exchange", f.available) for f in base]
        a = drive(facts, n+2)
        self.assertTrue(any("halted" in x for x in evenings(a)[n]["doubts"]))
        self.assertNotIn(t["key"], [o["key"] for o in evenings(a)[n]["worlds"][0].outcomes])
        end = next(o for o in evenings(a)[n+1]["worlds"][0].outcomes if o["key"] == t["key"])
        self.assertEqual((end["day"], end["shares"]), (DAYS[n+1], t["shares"]))

    def test_a_corrected_opening_can_undo_an_entry_and_never_adds_one(self):
        t = self.trade
        n = DAYS.index(t["entered"])
        o, h, l, c, v = self.bar(t["security"], t["entered"])
        plan = next(p for p in self.clean.plans[DAYS[n-1]] if p.signal.key == t["key"]).signal
        high = int(plan.high*100)+1
        outside = cr.Fact("bar", t["security"], t["entered"], (high, max(h, high), l, c, v), "exchange correction", learned(DAYS[n]))
        a = drive(self.facts, n+2, late=[outside])
        self.assertEqual(evenings(a)[:n+1], evenings(self.clean)[:n+1])                         # What was decided before stays as it was.
        e = evenings(a)[n+1]
        self.assertEqual(e["restated"]["voided"], [t["key"]])
        self.assertNotIn(t["key"], [s.key for s, *_ in e["worlds"][0].held])
        again = cr.Fact("bar", t["security"], t["entered"], (o, h, l, c, v), "correction withdrawn", learned(DAYS[n], 40))
        first = [f if (f.security, f.session) != (t["security"], t["entered"]) else replace(f, value=outside.value) for f in self.facts]
        b = drive(first, n+2, late=[again])
        self.assertEqual([x["status"] for x in evenings(b)[n]["openings"] if x["key"] == t["key"]], ["no entry"])
        self.assertNotIn(t["key"], [s.key for s, *_ in evenings(b)[n+1]["worlds"][0].held])     # Buying it afterwards would use hindsight.

    def late_halt(self, moment):
        """A second share is reserved while the first is held. At `moment` it turns out that the first did not trade at all yesterday."""
        facts = cr.bars_of(generated(self.COUNT, 8, market="up"))
        base = drive(facts, self.COUNT, relax_volume=True)
        n, held, new = next((n, s, o) for n, (x, y) in enumerate(zip(evenings(base), evenings(base)[1:])) for s, *_, first in x["worlds"][0].held for o in y["openings"] if o["shares"] and first < x["session"])
        fact = cr.Fact("halt", held.security, DAYS[n], (), "exchange", moment(DAYS[n], DAYS[n+1]))
        a = drive(facts, n+2, late=[fact], relax_volume=True)
        return next(o for o in evenings(a)[n+1]["openings"] if o["key"] == new["key"]), new

    def test_the_opening_knows_what_came_before_it_and_nothing_later(self):
        got, clean = self.late_halt(lambda day, following: cr.opened_at(following)+timedelta(minutes=1))
        self.assertEqual(got, clean)
        got, clean = self.late_halt(lambda day, following: cr.opened_at(following)-timedelta(minutes=1))
        self.assertEqual((got["status"], got["shares"]), ("withheld", 0))

    def test_an_opening_waits_while_a_held_share_has_no_price(self):
        base = drive(self.facts, self.COUNT, relax_volume=True)
        n, held, new = next((n, s, o) for n, (x, y) in enumerate(zip(evenings(base), evenings(base)[1:])) for s, *_ in x["worlds"][0].held for o in y["openings"] if o["shares"])
        found = cr.Fact("bar", held.security, DAYS[n+1], self.bar(held.security, DAYS[n+1]), "second source", learned(DAYS[n+1]))
        a = drive(change(self.facts, held.security, DAYS[n+1]), n+3, late=[found], relax_volume=True)
        self.assertNotIn(new["key"], [o["key"] for o in evenings(a)[n+1]["openings"]])
        self.assertIn(dict(new, late=True), evenings(a)[n+2]["openings"])

    def test_a_confirmed_gap_leaves_the_share_out_of_the_screen(self):
        idle = next(k for k in NAMES if k != "SPY" and k not in {o["security"] for o in self.trades})
        facts = [f if f.security != idle or f.session < DAYS[2] else replace(f, value=(*(round(x*0.6) for x in f.value[:4]), f.value[4])) for f in self.facts]
        fact = next(f for f in facts if (f.security, f.session) == (idle, DAYS[2]))
        a = drive([*facts, replace(fact, kind="real", source="exchange notice")], 5)
        for e in evenings(a)[2:]:
            self.assertEqual([r["reasons"] for r in e["rows"] if r["security"] == idle], [["opening gap of 25% within the screen"]])
            self.assertEqual(e["doubts"], [])

    def test_without_spy_nothing_new_and_held_shares_still_leave(self):
        n = DAYS.index(self.trade["entered"])
        a = drive(change(self.facts, "SPY", DAYS[n]), n+6)
        for e in evenings(a)[n:]:
            self.assertIn("no market trend", e["doubts"])
            self.assertFalse([r for r in e["rows"] if r["instruction"] == "reserve"])
            self.assertTrue([r for r in e["rows"] if r["action"] == "filtered"])                 # What fails the screen is not called unknown.
        self.assertIn(self.trade, evenings(a)[-1]["worlds"][0].outcomes)

    def test_another_company_needs_an_agreeing_sector(self):
        t = self.trade
        n = DAYS.index(t["entered"])
        other = next(k for k in NAMES if k not in ("SPY", t["security"]))
        same = lambda sector: cr.Fact("identity", other, DAYS[n], ("fixture-"+t["security"], sector), "register", learned(DAYS[n]))
        mine = dict(zip(NAMES, GROUPS))[t["security"]]
        a = drive(self.facts, n+2, late=[same("Elsewhere")])
        self.assertTrue(any("no single company" in x for x in evenings(a)[n+1]["doubts"]))
        a = drive(self.facts, n+2, late=[same(mine)])
        self.assertEqual(evenings(a)[n+1]["doubts"], [])
        self.assertEqual(evenings(a)[:n+1], evenings(self.clean)[:n+1])


class Parts(unittest.TestCase):
    def test_one_size_for_two_histories(self):
        setup = risk.Setup("k", "one", "tech", F(99), F(100), F(95), F(10**9), 80, "rising")
        books = [risk.Budget(F(10000), F(10000)), risk.Budget(F(6000), F(6000))]
        alone = [risk.reserve(P, b, setup, peak=F(10000))[0]["shares"] for b in books]
        self.assertGreater(alone[0], alone[1])
        for both in (books, books[::-1]):
            made, after = cr.agree(P, both, [setup]*2, [F(10000)]*2, [()]*2)
            self.assertEqual([d["shares"] for d in made]+[b.lots[0].quantity for b in after], [alone[1]]*4)
        made, after = cr.agree(P, [books[0], replace(books[1], pauses=("daily",))], [setup]*2, [F(10000)]*2, [()]*2)
        self.assertEqual(([d["shares"] for d in made], [b.lots for b in after], made[0]["reasons"]), ([0, 0], [(), ()], ("another possible history",)))

    def test_results_stay_with_their_trend(self):
        w = cr.World(F(1), F(0), risk.Circuit.start(1), history=(("rising", F(1)), ("falling", F(2)), ("rising", F(3))))
        self.assertEqual((w.past("rising"), w.past("falling"), w.past("mixed")), ((1, 3), (2,), ()))

    def test_a_slot_stays_taken_after_a_gap(self):
        facts = [cr.Fact("bar", k, d, (x, x, x, x, 10**7), "x", learned(d)) for k, x in (("AMD", 11000), ("IWM", 10000)) for d in DAYS[:2]]
        now = cr.View(cr.Evidence(facts), learned(DAYS[1], 40), DAYS[1], ["AMD", "IWM"])
        plan = lambda key, name, q: cr.Plan(rr.Signal(key, name, cr.decided_at(FIRST), F(99), F(101), F(96), F(120), 5, 80, "rising"), q, risk.Setup(key, "of "+name, "tech", F(99), F(101), F(96), F(10**9), 80, "rising"), ((),))
        w = cr.World(F(1500), F(0), risk.Circuit.start(1500), nav=F(1500))
        first, second = plan("a", "AMD", 3), plan("b", "IWM", 1)
        got = cr.fill(now, now, [w], FIRST, [first, second], P, "hold")
        self.assertEqual((got["a"], got["b"][:2]), ((0, "no entry", 110), (0, "restricted")))
        self.assertEqual(cr.fill(now, now, [w], FIRST, [second], P, "hold")["b"][:2], (1, "entered"))


class Unclear(unittest.TestCase):
    """A day that touches both the stop and the target gives two histories."""
    COUNT = 25

    @classmethod
    def setUpClass(cls):
        cls.facts = cr.bars_of(generated(cls.COUNT))
        t = cls.trade = next(o for o in evenings(drive(cls.facts, cls.COUNT))[-1]["worlds"][0].outcomes if DAYS.index(o["day"])-DAYS.index(o["entered"]) >= 2)
        clean = drive(cls.facts, DAYS.index(t["entered"])+1)
        s = next(p.signal for p in clean.plans[DAYS[DAYS.index(t["entered"])-1]] if p.signal.key == t["key"])
        cls.day = sessions.DAYS[sessions.DAYS.index(t["entered"])+1]
        o, h, l, c, v = next(f.value for f in cls.facts if (f.security, f.session) == (t["security"], cls.day))
        cls.both = change(cls.facts, t["security"], cls.day, (o, max(h, int(s.target*100)), min(l, int(s.stop*100)), c, v))
        cls.n, cls.signal = DAYS.index(cls.day), s

    def test_hold_waits_and_agree_goes_on_with_what_fits_both(self):
        hold, both = (drive(self.both, self.COUNT, mode=m) for m in cr.MODES)
        bought = lambda a: [r for e in evenings(a)[self.n:] for r in e["rows"] if r["instruction"] == "reserve"]
        self.assertEqual(bought(hold), [])
        self.assertTrue(bought(both))
        for a in (hold, both):
            end = evenings(a)[self.n]["worlds"]
            self.assertEqual([w.choices for w in end], [((self.trade["key"], "stop"),), ((self.trade["key"], "target"),)])
            self.assertLess(end[0].nav, end[1].nav)
        for e in evenings(both)[self.n:]:
            self.assertEqual(len({w.held for w in e["worlds"]}), 1)                              # The same shares in every history.
            self.assertTrue(all(w.cash >= 0 for w in e["worlds"]))

    def test_the_size_is_the_smallest_of_two_separate_calculations(self):
        a, seen = drive(self.both, self.COUNT, mode="agree", relax_volume=True), 0
        p = dict(caps=P.caps, method="fixed", spread=4, slippage=3, commission=0, minimum=0, scale=1, v2=True)
        for e in evenings(a)[self.n:]:
            books = []
            for w in e["worlds"]:
                view = cr.View(a.evidence, e["decided"], e["session"])
                lots = [dict(issuer=view.who(s.security)[0], sector=view.who(s.security)[1], q=q, mark=view.bar(s.security, e["session"]).close, stop=s.stop, pending=False) for s, q, *_ in w.held]
                books.append(dict(equity=w.nav, cash=w.cash, lots=lots, paused=bool(w.paused)))
            for r in e["rows"]:
                if "decisions" not in r:
                    continue
                s = dict(issuer=r["setup"].issuer, sector=r["setup"].sector, low=r["low"], high=r["high"], stop=r["stop"], score=r["score"], regime=r["regime"], volume=r["setup"].volume, vol=r["setup"].vol_bp, corr=r["setup"].correlation_bp)
                self.assertEqual(r["shares"], min(risk_second.shares(p, b, s, w.circuit.peak) for b, w in zip(books, e["worlds"])))
                seen += 1
                if r["shares"]:
                    books = [dict(b, lots=[*b["lots"], dict(issuer=s["issuer"], sector=s["sector"], q=r["shares"], mark=r["high"], stop=r["stop"], pending=True)]) for b in books]
        self.assertGreater(seen, 3)

    def test_a_sourced_answer_leaves_one_history(self):
        for end in ("stop", "target"):
            fact = cr.Fact("first", self.trade["security"], self.day, (self.trade["key"], end), "minute prices", learned(DAYS[self.n+1]))
            a = drive(self.both, self.n+4, late=[fact])
            self.assertTrue(evenings(a)[self.n+1]["doubts"])
            e = evenings(a)[self.n+2]
            (w,) = e["worlds"]
            self.assertEqual((e["doubts"], w.choices, len(e["restated"]["before"]), len(e["restated"]["after"])), ([], (), 2, 1))
            self.assertEqual(next(o for o in w.outcomes if o["key"] == self.trade["key"])["exit"], getattr(self.signal, end))

    def test_too_many_histories_stop_new_money_in_both_modes(self):
        a = drive(self.both, self.n+1, mode="agree")
        view, found = cr.View(a.evidence, a.moment, a.last), evenings(a)[-1]["worlds"]
        self.assertEqual(cr.doubts(view, found*4, a.last, "mixed", "agree"), [])
        self.assertIn("possible histories", cr.doubts(view, found*5, a.last, "mixed", "agree")[0])

    def test_an_overdrawn_history_stops_new_money(self):
        a = drive(self.both, self.n+1, mode="agree")
        view, found = cr.View(a.evidence, a.moment, a.last), evenings(a)[-1]["worlds"]
        self.assertIn("less than nothing", cr.doubts(view, [found[0], replace(found[1], cash=F(-1))], a.last, "mixed", "agree")[0])


class Storm(unittest.TestCase):
    """Random holes, wrong prices and late answers. The rules must hold on every evening."""
    def test_rules_hold_whatever_goes_wrong(self):
        stopped = bought = 0
        for seed in range(6):
            r, count = random.Random(seed), 24
            facts, late = cr.bars_of(generated(count, 40+seed, market=("up", "neutral", "down")[seed % 3])), []
            good = {(f.security, f.session): f for f in facts}
            for f in facts:
                if f.session >= FIRST and r.random() < 0.03:
                    o, h, l, c, v = f.value
                    facts = change(facts, f.security, f.session, r.choice((None, (o, h, 1, c, v), (o, h*3, l, c, v), (o, l, h, c, v))))
                    late.append(replace(good[f.security, f.session], source="second source", available=learned(DAYS[DAYS.index(f.session)+r.randrange(4)], r.randrange(20, 90))))
            for mode in cr.MODES:
                a = drive(facts, count, late=late, mode=mode)
                for e in evenings(a):
                    reserved = [x for x in e["rows"] if x["instruction"] == "reserve"]
                    stopped, bought = stopped+bool(e["doubts"]), bought+len(reserved)
                    self.assertFalse(e["doubts"] and reserved)
                    self.assertEqual(sorted(x["security"] for x in e["rows"]), sorted(NAMES))
                    for w in e["worlds"]:
                        self.assertGreaterEqual(w.cash, 0)
                        if not w.unknown:
                            open_ = sum((q*(cr.View(a.evidence, e["decided"], e["session"]).bar(s.security, e["session"]).close-entry)-paid for s, q, entry, paid, _ in w.held), F(0)) if not e["doubts"] else None
                            if open_ is not None:
                                self.assertEqual(w.nav-10000, sum((o["net"] for o in w.outcomes), F(0))+open_)
                again = cr.Account(policy=P, mode=mode)          # The saved inputs alone give every event again.
                for e in a.events[1:]:
                    again.learn(e["facts"]) if e["kind"] == "facts" else again.evening(e["session"])
                self.assertEqual(again.events, a.events)
        self.assertGreater(min(stopped, bought), 10)


if __name__ == "__main__":
    unittest.main()

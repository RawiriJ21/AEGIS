"""Splits, dividends, mergers and delistings in the simulated account. Amounts worked out by hand, late news, and a second calculation. Invented data only."""
from datetime import date, timedelta
from fractions import Fraction as F
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import capital_recovery as cr
from capital_scan import FIRST, NAMES, generated
import event_ledger as el
import paper_account as pa
import sessions

START = sessions.DAYS.index(FIRST)
DAYS = sessions.DAYS[START:START+20]
ROSTER = pa.roster()
FLAT = (10_000, 10_100, 9_900, 10_000, 3_000_000)
LEG = F(5, 10_000)


def morning(day):
    """After the evening before `day`, and before its opening."""
    return cr.opened_at(day)-timedelta(hours=1)


def bar(name, day, value, available=None):
    return cr.Fact("bar", name, day, tuple(value), "x", available or sessions.close(day)+sessions.BUFFER)


def event(kind, day, *value, name="AMD", available=None):
    return cr.Fact(kind, name, day, value, "notice", available or morning(day))


def market(path=None, days=12):
    """Invented prices for all. AMD closes at 100.00 on the first evening, and then follows `path` or stays there."""
    prices, facts = generated(days, 3), []
    last = {r[0]: r[4] for r in prices["AMD"]}[str(FIRST)]
    for name, rows in prices.items():
        for i, (text, *v) in enumerate(rows):
            day = date.fromisoformat(text)
            if name == "AMD":
                n = DAYS.index(day) if day in DAYS else -1
                v = [round(x*10_000/last) for x in v[:4]]+[v[4]] if n < 1 else (path or {}).get(n, FLAT)
                if n == 0:
                    v[3], v[1], v[2] = 10_000, max(v[1], 10_000), min(v[2], 10_000)
            if v is not None:
                facts.append(bar(name, day, v))
    return facts


def offer(n, name="AMD", hold=5, low=97, high=103, stop=90, target=115):
    """Buy one share on the first evening, and nothing afterwards."""
    rows = [dict(security=k, action="filtered", reasons=["quiet"]) for k in NAMES if n or k != name]
    if not n:
        rows.append(dict(security=name, action="enter", reasons=[], side="long", key="one", decided=sessions.close(FIRST)+sessions.BUFFER+timedelta(minutes=5), hold=hold, score=80, regime="mixed",
                         low=F(low), high=F(high), stop=F(stop), target=F(target)))
    return "mixed", rows


def second(facts, n):
    """Also a plan for IWM on evening `n`, wide enough to be entered."""
    c = next(F(f.value[3], 100) for f in facts if (f.kind, f.security, f.session) == ("bar", "IWM", DAYS[n]))
    return [dict(security="IWM", action="enter", reasons=[], side="long", key="two", decided=sessions.close(DAYS[n])+sessions.BUFFER+timedelta(minutes=5), hold=5, score=80, regime="mixed",
                 low=c*F(8, 10), high=c*F(12, 10), stop=c*F(7, 10), target=c*F(13, 10))]


def drive(facts, count=9, also=None, costs=1, **plan):
    a = cr.Account(costs=costs)
    known = sorted([*ROSTER, *facts], key=lambda f: f.available)
    for n in range(count):
        new = [f for f in known if f.available <= cr.decided_at(DAYS[n]) and (n == 0 or f.available > cr.decided_at(DAYS[n-1]))]
        if new:
            a.learn(new)
        trend, rows = offer(n, **plan)
        if n == also:
            rows = [x for x in rows if x["security"] != "IWM"]+second(facts, n)
        a.evening(DAYS[n], (trend, rows))
    return a


def evenings(a):
    return [e for e in a.events if e["kind"] == "evening"]


def last(a, n=-1):
    (w,) = evenings(a)[n]["worlds"]
    return w


def size(a):
    (_, q), = a.fills[DAYS[1]]
    return q


def after(bars, first, until=12):
    return {n: bars for n in range(first, until)}


class Shares(unittest.TestCase):
    def test_a_split_changes_shares_and_plan_and_no_money(self):
        half = after((5_000, 5_050, 4_950, 5_000, 6_000_000), 3)
        a = drive([*market(half), event("split", DAYS[3], 2, 1)])
        q = size(a)
        self.assertGreater(q, 1)
        (s, n, entry, _, _), = last(a, 3).held
        self.assertEqual((n, entry, s.stop, s.low, s.high, s.target), (2*q, 50, 45, F(97, 2), F(103, 2), F(115, 2)))
        self.assertEqual(last(a, 3).nav, last(a, 2).nav)
        o, = last(a).outcomes
        self.assertEqual((o["net"], o["reason"], o["shares"]), (-2*q*100*LEG, "time", 2*q))
        plain = drive(market())
        self.assertEqual(last(a).nav, last(plain).nav)

    def test_a_part_of_a_share_becomes_money_the_next_day(self):
        # Three shares for two at 66.00 instead of 66.67: an odd number leaves half a share.
        path = after((6_600, 6_650, 6_550, 6_600, 4_500_000), 3)
        a = drive([*market(path), event("split", DAYS[3], 3, 2)], hold=5, stop=F(181, 2))
        q = size(a)
        self.assertEqual(q % 2, 1, "The example needs an odd number")
        w = last(a, 3)
        self.assertEqual((w.held[0][1], w.owed), ((3*q-1)//2, ((DAYS[4], "one", F(33)),)))
        self.assertEqual(last(a, 4).cash-w.cash, 33)
        self.assertEqual(w.nav, last(a, 4).nav)
        o, = last(a).outcomes
        self.assertEqual(o["net"], F(3*q, 2)*66-q*100-(F(3*q-1, 2)*66+q*100)*LEG)

    def test_a_reverse_split_can_leave_nothing(self):
        path = after((400_000, 404_000, 396_000, 400_000, 75_000), 3)
        a = drive([*market(path), event("split", DAYS[3], 1, 40)])
        q = size(a)
        self.assertLess(q, 40)
        o, = last(a, 3).outcomes
        self.assertEqual((o["reason"], o["net"], last(a, 3).held), ("split left no whole share", -q*100*LEG, ()))
        self.assertEqual(last(a, 3).owed, ((DAYS[4], "one", q*F(100)),))

    def test_an_order_waits_in_new_shares(self):
        half = after((5_000, 5_050, 4_950, 5_000, 6_000_000), 1)
        a = drive([*market(half), event("split", DAYS[1], 2, 1, available=sessions.close(FIRST))])
        o, = evenings(a)[1]["openings"]
        self.assertEqual((o["status"], o["shares"], o["opening"]), ("entered", 2*size(drive(market())), 50))
        late = drive([*market(half), event("split", DAYS[1], 2, 1, available=cr.opened_at(DAYS[1])+timedelta(minutes=1))])
        o, = evenings(late)[1]["openings"]
        self.assertEqual((o["status"], o["shares"]), ("withheld", 0))

    def test_a_split_during_a_halt(self):
        path = {3: None, **after((5_000, 5_050, 4_950, 5_000, 6_000_000), 4)}
        a = drive([*market(path), cr.Fact("halt", "AMD", DAYS[3], (), "notice", sessions.close(DAYS[3])+sessions.BUFFER), event("split", DAYS[3], 2, 1)])
        self.assertEqual((last(a, 3).nav, last(a, 3).held[0][1], evenings(a)[3]["doubts"][1:]), (last(a, 2).nav, 2*size(a), []))
        self.assertEqual(last(a).nav, last(drive(market())).nav)

    def test_an_old_price_in_new_shares_says_nothing_new(self):
        half = after((5_000, 5_050, 4_950, 5_000, 6_000_000), 3)
        facts = [*market(half), event("split", DAYS[3], 2, 1)]
        view = cr.View(cr.Evidence(facts), cr.decided_at(DAYS[4]), DAYS[4])
        self.assertEqual(view.row("AMD", DAYS[1], DAYS[4]), [5_000, 5_050, 4_950, 5_000, 6_000_000])
        self.assertEqual(view.row("AMD", DAYS[4], DAYS[1]), [*FLAT])
        self.assertIsNone(view.problem("AMD", DAYS[3]))
        unknown = cr.View(cr.Evidence(facts[:-1]), cr.decided_at(DAYS[4]), DAYS[4])
        self.assertEqual(unknown.problem("AMD", DAYS[3]), "unchecked move of 25%")


class Money(unittest.TestCase):
    def test_a_dividend_is_owed_then_paid(self):
        path = after((9_800, 9_900, 9_700, 9_800, 3_000_000), 3)
        a = drive([*market(path), event("dividend", DAYS[3], 2_000_000, str(DAYS[6]))], hold=5)
        q = size(a)
        w = last(a, 3)
        self.assertEqual((w.owed, w.nav), (((DAYS[6], "one", F(2*q)),), last(a, 2).nav))
        self.assertEqual((w.held[0][0].stop, w.held[0][0].target), (88, 115))
        self.assertEqual([last(a, n).cash-w.cash for n in (4, 5)], [0, 0])
        self.assertEqual(last(a, 5).outcomes[0]["net"], q*(98-100)+2*q-q*198*LEG)
        self.assertEqual(last(a, 6).cash, last(a, 6).nav)       # The sale of the day before and the dividend.
        self.assertEqual((last(a, 6).nav, last(a, 6).owed), (last(a, 5).nav, ()))

    def test_the_stop_waits_for_the_price_without_the_dividend(self):
        path = after((8_900, 9_000, 8_850, 8_900, 3_000_000), 3)
        got = [last(drive([*market(path), *more])).outcomes[0]["reason"] for more in ([event("dividend", DAYS[3], 2_000_000, "")], [])]
        self.assertEqual(got, ["time", "gap through stop"])

    def test_nobody_gets_a_dividend_who_buys_that_morning(self):
        a = drive([*market(), event("dividend", DAYS[1], 1_000_000, "")])
        self.assertEqual((last(a).owed, last(a).nav), ((), 10_000-size(a)*200*LEG))

    def test_a_payment_without_a_day_buys_nothing(self):
        path = after((9_800, 9_900, 9_700, 9_800, 3_000_000), 3)
        a = drive([*market(path), event("dividend", DAYS[3], 2_000_000, "")])
        q = size(a)
        self.assertEqual((last(a).owed, last(a).nav-last(a).cash), (((None, "one", F(2*q)),), 2*q))
        a.learn([event("dividend", DAYS[3], 2_000_000, str(DAYS[8]), available=cr.decided_at(DAYS[8])+timedelta(hours=1))])
        a.evening(DAYS[9], offer(9))
        self.assertEqual((last(a).owed, last(a).cash), ((), last(a).nav))

    def test_a_large_dividend_explains_a_large_fall(self):
        path = after((6_000, 6_060, 5_940, 6_000, 3_000_000), 3)
        for more, reason in (([event("dividend", DAYS[3], 40_000_000, "")], None), ([], "unchecked move of 25%")):
            self.assertEqual(cr.View(cr.Evidence([*market(path), *more]), cr.decided_at(DAYS[4]), DAYS[4]).problem("AMD", DAYS[3]), reason)


    def test_money_that_is_owed_is_still_money(self):
        """Paid the next day or much later: the same pauses, the same peak and the same size for the next share."""
        gone = market(after(None, 3))
        soon, later = (drive([*gone, event("merger", DAYS[3], 100_000_000, "", 0, 0, str(DAYS[n]))], also=4) for n in (4, 8))
        self.assertEqual([last(soon, n).circuit for n in range(9)], [last(later, n).circuit for n in range(9)])
        self.assertGreater(later.fills[DAYS[5]][0][1], 0)
        self.assertEqual(soon.fills[DAYS[5]], later.fills[DAYS[5]])

    def test_an_opening_with_late_news_about_a_held_share_buys_nothing(self):
        for minutes, status in ((-60, "entered"), (1, "withheld")):
            a = drive([*market(), event("dividend", DAYS[3], 100_000, "", available=cr.opened_at(DAYS[3])+timedelta(minutes=minutes))], also=2)
            self.assertEqual([o["status"] for o in evenings(a)[3]["openings"]], [status])


class Endings(unittest.TestCase):
    GONE = after(None, 3)

    def test_a_merger_for_money(self):
        a = drive([*market(self.GONE), event("merger", DAYS[3], 112_500_000, "", 0, 0, str(DAYS[5]))])
        q = size(a)
        o, = last(a, 3).outcomes
        self.assertEqual((o["reason"], o["exit"], o["sell_fee"], o["net"]), ("merger", F(225, 2), 0, q*F(25, 2)-q*100*LEG))
        self.assertEqual([last(a, n).nav-last(a, n).cash for n in (3, 4, 5)], [q*F(225, 2)]*2+[0])
        self.assertTrue(all(not e["doubts"] for e in evenings(a)))

    def test_doubled_costs_reach_every_opening(self):
        with patch.object(cr, "_morning", wraps=cr._morning) as seen:
            drive([*market(self.GONE), event("merger", DAYS[3], 0, "IWM", 1, 1, "")], costs=2)
        self.assertEqual({c.args[-1] for c in seen.call_args_list}, {2})

    def test_a_merger_for_shares_and_money(self):
        facts = market(self.GONE)
        other = next(F(f.value[0], 100) for f in facts if (f.security, f.session) == ("IWM", DAYS[3]))
        a = drive([*facts, event("merger", DAYS[3], 10_000_000, "IWM", 3, 4, str(DAYS[4]))])
        q, (o,) = size(a), last(a, 3).outcomes
        worth = q*other*F(3, 4)
        self.assertEqual((last(a, 3).settling, o["net"]), (worth*(1-LEG), worth*(1-LEG)+10*q-q*100*(1+LEG)))
        self.assertEqual(last(a, 4).cash, last(a, 4).nav)

    def test_a_delisting_with_and_without_an_answer(self):
        nothing = drive([*market(self.GONE), event("delisting", DAYS[3], 0, "")])
        q = size(nothing)
        self.assertEqual((last(nothing).nav, last(nothing).outcomes[0]["net"]), (10_000-q*100*(1+LEG), -q*100*(1+LEG)))
        open_ = drive([*market(self.GONE), event("delisting", DAYS[3])])
        self.assertIn("nobody knows what it pays", evenings(open_)[-1]["doubts"][0])
        self.assertEqual((last(open_).outcomes, last(open_).cash), ((), 10_000-q*100*(1+LEG)))      # Nothing is spent that nobody has.
        open_.learn([event("delisting", DAYS[3], 25_000_000, str(DAYS[7]), available=cr.decided_at(DAYS[8])+timedelta(hours=1))])
        e = open_.evening(DAYS[9], offer(9))
        self.assertEqual((e["doubts"], last(open_).nav, last(open_).cash), ([], *[10_000-q*75-q*100*LEG]*2))
        self.assertEqual(e["restated"]["after"], [last(open_).nav])

    def test_what_nobody_can_tell_stops_new_money(self):
        gone, facts = self.GONE, market(self.GONE)
        cash = event("merger", DAYS[3], 112_500_000, "", 0, 0, "")
        shares = event("merger", DAYS[3], 0, "IWM", 1, 2, "")
        cases = {"later price": [*facts, cash, bar("AMD", DAYS[5], FLAT)], "two events": [*market(), event("dividend", DAYS[3], 1_000_000, ""), event("split", DAYS[3], 2, 1)],
                 "event of its own": [*facts, shares, event("dividend", DAYS[3], 10_000, "", name="IWM")],
                 "no price": [*(f for f in facts if (f.security, f.session) != ("IWM", DAYS[3])), shares]}
        for words, known in cases.items():
            e = evenings(drive(known, 7))[-1]
            self.assertTrue(any(words in d for d in e["doubts"]), (words, e["doubts"]))
            self.assertEqual([k for k, _ in e["worlds"][0].unknown], ["one"])

    def test_an_opening_that_never_was_does_not_wait_forever(self):
        for minutes in (-300, 1, 60*24*3):
            a = drive([*market(after(None, 1)), event("merger", DAYS[1], 112_500_000, "", 0, 0, "", available=cr.opened_at(DAYS[1])+timedelta(minutes=minutes))])
            status = [o["status"] for e in evenings(a) for o in e["openings"]]
            self.assertEqual((status, evenings(a)[-1]["doubts"], last(a).nav), (["no longer listed"], [], 10_000), minutes)

    def test_it_leaves_the_screen(self):
        a = cr.Account()
        a.learn([*ROSTER, *(f for f in market(after(None, 1)) if f.session <= DAYS[1]), event("delisting", DAYS[1], 0, "")])
        a.evening(FIRST)
        row = next(r for r in a.evening(DAYS[1])["rows"] if r["security"] == "AMD")
        self.assertEqual((row["action"], row["reasons"]), ("filtered", [f"no longer listed since {DAYS[1]}"]))


class News(unittest.TestCase):
    def test_malformed_events(self):
        day, pay = DAYS[3], str(DAYS[5])
        good = [("split", 2, 1), ("dividend", 1, ""), ("dividend", 1, pay), ("merger", 1, "", 0, 0, pay), ("merger", 0, "IWM", 1, 2, ""), ("delisting",), ("delisting", 0, ""), ("split", "withdrawn")]
        bad = [("split", 1, 1), ("split", 0, 1), ("split", 2.0, 1), ("split", True, 2), ("split",), ("dividend", 0, ""), ("dividend", -1, ""), ("dividend", 1, str(DAYS[2])), ("dividend", 1, "2026-12-26"), ("dividend", 1, DAYS[5]),
               ("merger", 0, "", 0, 0, ""), ("merger", 1, "AMD", 1, 1, ""), ("merger", 1, "IWM", 0, 1, ""), ("merger", 0, "IWM", 1, 1, pay), ("merger", 1, "", 1, 1, ""), ("delisting", 0, pay), ("delisting", 1), ("dividend",)]
        for kind, *value in good:
            event(kind, day, *value)
        for kind, *value in bad:
            with self.assertRaises(ValueError, msg=(kind, value)):
                event(kind, day, *value)

    def test_announced_is_not_yet_effective(self):
        """Known a week before, a split changes nothing until its own opening."""
        half = after((5_000, 5_050, 4_950, 5_000, 6_000_000), 4)
        early, late = (drive([*market(half), event("split", DAYS[4], 2, 1, available=when)], 6) for when in (sessions.close(FIRST), morning(DAYS[4])))
        for x, y in zip(evenings(early), evenings(late), strict=True):
            self.assertEqual((x["worlds"], x["rows"], x["openings"]), (y["worlds"], y["rows"], y["openings"]))

    def test_late_news_restates_and_a_withdrawal_takes_it_back(self):
        path = after((9_800, 9_900, 9_700, 9_800, 3_000_000), 3)
        paid = event("dividend", DAYS[3], 2_000_000, "", available=cr.decided_at(DAYS[4])+timedelta(hours=1))
        back = event("dividend", DAYS[3], "withdrawn", available=cr.decided_at(DAYS[7])+timedelta(hours=1))
        a, never = drive([*market(path), paid, back]), drive(market(path))
        q, e = size(a), evenings(a)
        self.assertEqual([bool(x["restated"]) for x in e], [n in (5, 8) for n in range(9)])
        self.assertEqual([x["restated"]["after"][0]-x["restated"]["before"][0] for x in e if x["restated"]], [2*q, -2*q])
        self.assertEqual(last(a), last(never))
        self.assertEqual(e[4]["worlds"], evenings(never)[4]["worlds"])       # What was saved that evening stays as it was.


class Second(unittest.TestCase):
    def test_two_calculations_agree(self):
        kinds, reasons = set(), set()
        for seed in range(5):
            a, prices, events = el.run(seed, 30, 1+seed % 2)
            self.assertEqual(el.compare(a, prices, events, 1+seed % 2), [])
            kinds |= {k for k, _ in events.values()}
            reasons |= {o["reason"] for w in evenings(a)[-1]["worlds"] for o in w.outcomes}
        self.assertEqual(kinds, set(cr.EVENTS))
        self.assertLessEqual({"merger", "delisted", "split left no whole share", "stop", "target", "time"}, reasons)

    def test_it_sees_a_difference(self):
        a, prices, events = el.run(1, 30)
        w, = evenings(a)[-1]["worlds"]
        used = {o["security"] for o in w.outcomes if "income" in o}
        key = next(k for k, (kind, _) in events.items() if kind == "dividend" and k[0] in used and any(o["security"] == k[0] and o["entered"] < k[1] <= o["day"] for o in w.outcomes))
        self.assertTrue(el.compare(a, prices, {k: v for k, v in events.items() if k != key}))

    def test_late_news_ends_at_the_same_money(self):
        """Every second event arrives two sessions late. What it once stopped differs, and the books are right again in the end."""
        def late(facts):
            out, n = [], 0
            for f in facts:
                if f.kind in cr.EVENTS:
                    n += 1
                    if n % 2:
                        f = cr.Fact(f.kind, f.security, f.session, f.value, f.source, cr.decided_at(cr.after(f.session, 2))-timedelta(hours=1))
                out.append(f)
            return out
        restated = 0
        for seed in range(3):
            a, prices, events = el.run(seed, 30, late=late)
            restated += sum(bool(e["restated"]) for e in evenings(a))
            known = {(f.security, f.session) for f in a.evidence.facts if f.kind in cr.EVENTS}
            w = evenings(a)[-1]["worlds"][0]
            if not w.unknown and not w.voided:
                final = [d for d in el.compare(a, prices, {k: v for k, v in events.items() if k in known or k[1] > evenings(a)[-1]["session"]}) if d[0] != "evening"]
                self.assertEqual(final, [], seed)
        self.assertGreater(restated, 3)


class Saved(unittest.TestCase):
    def test_a_restart_every_evening_changes_nothing(self):
        path = {**after((4_900, 4_950, 4_850, 4_900, 6_000_000), 3), **after(None, 5)}
        path[2] = (5_000, 5_050, 4_950, 5_000, 6_000_000)
        facts = [*ROSTER, *market(path), event("split", DAYS[2], 2, 1), event("dividend", DAYS[3], 1_000_000, str(DAYS[6])), event("merger", DAYS[5], 55_000_000, "", 0, 0, str(DAYS[7]))]
        with TemporaryDirectory() as room:
            whole, again = pa.PaperAccount(Path(room)/"whole"), None
            for n in range(9):
                new = [f for f in facts if f.available <= cr.decided_at(DAYS[n]) and (n == 0 or f.available > cr.decided_at(DAYS[n-1]))]
                again = pa.PaperAccount(Path(room)/"again")
                for book in (whole, again):
                    book.learn(new)
                    book.evening(DAYS[n], offer(n))
                if n == 4:
                    self.assertEqual(again.report()["histories"][0]["held"], 1)          # It refuses when the trades and dividends do not explain the money.
                if n == 5:
                    seen = again.report()["histories"][0]
                    self.assertEqual(seen["owed"], seen["equity"]-seen["cash"]-seen["settling"])
                    self.assertGreater(seen["owed"], 0)
            self.assertEqual(whole.store.file.read_bytes(), again.store.file.read_bytes())
            books, = pa.PaperAccount(Path(room)/"again").report()["histories"]
            q = whole.account.fills[DAYS[1]][0][1]
            self.assertEqual((books["owed"], books["equity"], books["realised"]), (0, books["cash"], 2*q*(55+1-50)-q*100*LEG))
            self.assertTrue(json.loads(whole.store.file.read_text().splitlines()[-1]))


if __name__ == "__main__":
    unittest.main()

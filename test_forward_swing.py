"""The forward adapter against the existing one, and every trade calculated four ways. Invented prices, offline."""
from collections import Counter
from copy import deepcopy
from datetime import date, timedelta
from fractions import Fraction
from pathlib import Path
import random
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import aegis
from backtest.execution import simulate
import forward_check
import forward_invented as invented
import forward_prices as prices
import forward_rules as rules
import forward_settle as settle
import forward_swing as swing
import payoffs
import sessions
import shadow_setup as setup
import swing_adapter

SOURCES = dict(prices="Invented bars", second=None, actions="Invented actions", actions_second=None)
TWO = dict(prices="Invented bars", second="Invented bars, second", actions="Invented actions", actions_second="Invented actions, second")
FIRST, COUNT = "2027-04-01", 24


def text(row):
    """The existing adapter's bar in cents, as a provider would write it."""
    return [f"{x//100}.{x%100:02}" for x in row[1:5]]+[row[5]]


def batch(rows, day, provider="Invented bars", errors=()):
    return dict(kind="prices", nature="invented", provider=provider, session=str(day), adjustment="raw", currency="USD", published=None, received=rules.window(day)[0].isoformat(), rows=rows, errors=dict(errors))


def look(names, first, last, rows=(), provider="Invented actions", received=None):
    return dict(kind="actions", nature="invented", provider=provider, first=str(first), last=str(last), received=(received or rules.window(last)[0]).isoformat(), securities=sorted(names), rows=list(rows))


def feed(view, bars, days):
    for d in days:
        view.add(batch({k: text(r) for k, v in bars.items() for r in v if r[0] == str(d)}, d))
    view.add(look(bars, days[0], days[-1]))
    return view


class Same(unittest.TestCase):
    """The frozen strategy through both adapters, on the same invented prices, for long and short."""
    @classmethod
    def setUpClass(cls):
        cls.runs = []
        for seed in (1, 2, 3, 4, 5):
            bars, start = swing_adapter.invented(seed, FIRST, COUNT), sessions.DAYS.index(date.fromisoformat(FIRST))
            with TemporaryDirectory() as folder:
                old = [r["event"] for r in swing_adapter.rehearse(Path(folder), seed, FIRST, COUNT, bars=bars).records()]
            known = [date.fromisoformat(r[0]) for r in bars["SPY"]]
            assert known[0] >= rules.FLOOR
            view, members, history = prices.View(SOURCES), [dict(security_id=k) for k in sorted(bars) if k != "SPY"], []
            feed(view, bars, [d for d in known if d < sessions.DAYS[start]])
            for day in sessions.DAYS[start:start+COUNT]:
                feed(view, bars, [day])
                begin = rules.window(day)[0]
                recent = {str(rules.after(day, -n)) for n in range(1, 6)}
                history.append(swing.decide(view, members, day, begin, begin+timedelta(minutes=5), [p for e in history if e["session"] in recent for p in e["plans"]], "practice"))
            feed(view, bars, sessions.DAYS[start+COUNT:start+COUNT+5])
            cls.runs.append((bars, old, history, view))

    def test_every_plan_is_the_same(self):
        kinds = Counter()
        for _, old, new, _ in self.runs:
            for a, b in zip([e for e in old if e["kind"] == "session"], new, strict=True):
                mine = [(p["security_id"], p["side"], p["action"], p["why"], p["score"], *(swing_adapter.usd(p[k]) for k in ("stop", "target", "entry_low", "entry_high", "close")), p["hold"]) for p in b["plans"]]
                theirs = [(p["security_id"], p["side"], p["action"], p["reason"], p["score"], p["stop"], p["target"], p["entry_low"], p["entry_high"], p["close"], p["hold"]) for p in a["plans"] if p["security_id"] != "SPY"]
                self.assertEqual((a["session"], sorted(mine)), (b["session"], sorted(theirs)))
                self.assertEqual({k: v for k, v in a["passed"].items() if k != "SPY"}, b["passed"])
                self.assertEqual(a["regime"], b["label"])
                kinds.update((m[1], m[2]) for m in mine)
        self.assertEqual(set(kinds), {("long", "enter"), ("long", "abstain"), ("short", "enter"), ("short", "abstain")})
        self.assertGreater(sum(kinds.values()), 60)

    def test_every_result_is_the_same(self):
        counts = Counter()
        for bars, old, new, view in self.runs:
            known = {}
            for e in old:
                if e["kind"] == "results":
                    known.update({(e["session"], k): v for k, v in (e["entered"] | e["hypothetical"]).items()})
            ids = {(e["session"], p["security_id"]): k for e in old if e["kind"] == "session" for p in e["plans"] for k in [e["candidates"][p["security_id"]]]}
            for p in (p for e in new for p in e["plans"]):
                was, now = known[p["session"], ids[p["session"], p["security_id"]]], self.result(p, view)
                want = dict(no_entry="no entry").get(was["result"], was["result"])
                self.assertEqual(now["result"], want)
                counts[want] += 1
                if want == "traded":
                    entry, at, carry = (Fraction(was[k]) for k in ("entry", "exit", "carry"))
                    gross, cost = payoffs.split(p["side"], entry, at, carry, payoffs.COSTS, False)
                    self.assertEqual((now["entry"], now["exit"], now["exited"]), (float(entry*100), float(at*100), was["exited"][:10]))
                    self.assertAlmostEqual(now["gross_bp"], float(gross), places=5)
                    self.assertAlmostEqual(now["net_bp"], float(gross-cost), places=2)     # The older journal cuts the loan to a millionth of a dollar.
        self.assertGreater(counts["traded"], 12)

    def result(self, p, view):
        i = rules.index(p["session"])+1
        days = sessions.DAYS[i:i+5]
        return settle.first(p, view.path(p["security_id"], days), view.path("SPY", days))

    def test_the_label_cannot_change_a_decision(self):
        """Withheld, wrong or a crash: the plans, levels and verdicts stay byte for byte the same."""
        bars, _, new, _ = self.runs[0]
        start = sessions.DAYS.index(date.fromisoformat(FIRST))
        view = feed(prices.View(SOURCES), bars, sessions.DAYS[start-150:start+1])          # 150 closes: enough to score, too few for the label.
        day, members = sessions.DAYS[start], [dict(security_id=k) for k in sorted(bars) if k != "SPY"]
        begin = rules.window(day)[0]
        short = swing.decide(view, members, day, begin, begin+timedelta(minutes=5), [], "practice")
        self.assertEqual(short["label"], rules.UNKNOWN)
        self.assertNotEqual(new[0]["label"], rules.UNKNOWN)
        self.assertEqual({k: v for k, v in short.items() if k != "label"}, {k: v for k, v in new[0].items() if k != "label"})
        with patch.object(rules, "label", side_effect=AssertionError("asked for the label")):
            self.assertEqual(swing.verdicts(view, members, day, begin, begin+timedelta(minutes=5), [], "practice"), (short["plans"], short["passed"], short["spy"]))

    def test_no_report_or_tougher_view_is_read_by_a_decision(self):
        bars, _, new, view = self.runs[1]
        broken = AssertionError("a decision read a report")
        with patch.object(settle, "tougher", side_effect=broken), patch.object(settle, "market", side_effect=broken), patch.object(settle, "first", side_effect=broken), patch.object(forward_check, "second", side_effect=broken):
            Same.setUpClass.__func__(type("Again", (), {}))
        for name in ("forward_report", "forward_watch", "forward_page", "forward_check", "price_sources"):
            self.assertNotIn(name, Path(swing.__file__).read_text())

    def test_the_frozen_files_are_the_frozen_ones(self):
        self.assertRegex(rules.code(), "^[0-9a-f]{64}$")
        with patch.dict(rules.FROZEN, dict(min_score=59)):
            self.assertNotEqual(rules.code(), self.code)
        with patch.dict(swing_adapter.RULES["files"], {"swing/levels.py": "0"*64}), self.assertRaisesRegex(ValueError, "not the frozen"):
            rules.code()
        self.assertEqual((rules.FROZEN["min_score"], rules.FROZEN["min_rr"], rules.HOLD, rules.FROZEN["parked"], rules.RULE), (60, "1.5", 5, ["breakout_retest"], "swing.daily.v1"))
    code = rules.code()


class Missing(unittest.TestCase):
    def setUp(self):
        self.bars, self.start = swing_adapter.invented(1, FIRST, 3), sessions.DAYS.index(date.fromisoformat(FIRST))
        self.day = sessions.DAYS[self.start]
        self.days = sessions.DAYS[self.start-110:self.start+1]
        self.members = [dict(security_id=k) for k in sorted(self.bars) if k != "SPY"]

    def decide(self, view, earlier=()):
        begin = rules.window(self.day)[0]
        return swing.decide(view, self.members, self.day, begin, begin+timedelta(minutes=1), list(earlier), "practice")

    def view(self, **more):
        return feed(prices.View(dict(SOURCES, **more)), self.bars, self.days)

    def test_one_bad_company_stops_nobody_else(self):
        plain = self.decide(self.view())
        for name, change in dict(missing=lambda r: None, zero=lambda r: r.__setitem__(5, 0), crossed=lambda r: r.__setitem__(2, 1)).items():
            bars = deepcopy(self.bars)
            row = next(r for r in bars["AMD"] if r[0] == str(self.day))
            change(row)
            if name == "missing":
                bars["AMD"].remove(row)
            made = self.decide(feed(prices.View(SOURCES), bars, self.days))
            with self.subTest(name):
                self.assertEqual(made["passed"]["AMD"][0], "unknown")
                self.assertEqual([p for p in made["plans"] if p["security_id"] != "AMD"], [p for p in plain["plans"] if p["security_id"] != "AMD"])
                self.assertEqual({k: v for k, v in made["passed"].items() if k != "AMD"}, {k: v for k, v in plain["passed"].items() if k != "AMD"})

    def test_after_a_gap_the_place_stays_taken_until_the_last_possible_exit(self):
        """The trade may still be on, so no second one starts. After both levels were touched it is over, whichever came first."""
        name, view, n = "AMD", self.view(), len(self.days)-1
        close = view.bar(name, self.days[n-3])[0][3]
        plan = dict(PLAN, session=str(self.days[n-3]), close=close, entry_low=1, entry_high=10**7, stop=2, target=10**7)
        self.assertTrue(swing.running(plan, view, self.day))
        bars = dict(self.bars, AMD=[r for r in self.bars["AMD"] if r[0] != str(self.days[n-1])])
        holed = feed(prices.View(SOURCES), bars, self.days)
        self.assertTrue(swing.running(plan, holed, self.day))
        self.assertFalse(swing.running(dict(plan, session=str(self.days[n-5])), holed, self.day))
        o, h, l, c, _ = view.bar(name, self.days[n-2])[0]
        self.assertFalse(swing.running(dict(plan, stop=l, target=h), view, self.day))

    def test_a_setup_that_is_already_wrong_is_no_setup(self):
        view, real = self.view(), swing.build_swing
        for self.day in reversed(self.days[-9:]):
            if plans := self.decide(view)["plans"]:
                break
        name = plans[0]["security_id"]

        def broken(*a, **k):
            doc = real(*a, **k)
            for r in doc["rows"]:
                if r["symbol"] == name and r["state"] == "ranked":
                    r["entry"] = dict(r["entry"], group="invalidated")
            return doc
        with patch.object(swing, "build_swing", broken):
            self.assertEqual(self.decide(view)["passed"][name], ["no setup", "The close is already beyond the invalidation"])

    def test_without_spy_nothing_is_scored(self):
        bars = dict(self.bars, SPY=[r for r in self.bars["SPY"] if r[0] != str(self.day)])
        made = self.decide(feed(prices.View(SOURCES), bars, self.days))
        self.assertEqual((made["plans"], made["spy"], made["label"]), ([], "unknown", "unknown"))
        self.assertNotIn("no setup", {v[0] for v in made["passed"].values()})

    def test_the_first_price_stands_and_a_change_is_a_dispute(self):
        view, day = self.view(), self.day
        old = view.bar("AMD", day)[0]
        near, far = [f"{x/100*1.0009:.2f}" for x in old[:4]]+[old[4]], [f"{x/100*1.0013:.2f}" for x in old[:4]]+[old[4]]
        view.add(batch({"AMD": near}, day))
        self.assertEqual(view.bar("AMD", day)[0], old)
        view.add(batch({"AMD": far}, day))
        self.assertIn("changed its prices", view.bar("AMD", day)[1])
        view.add(batch({"AMD": text([0, *old])}, day))                                     # Saying the first one again does not settle it.
        self.assertIn("Disputed", view.bar("AMD", day)[1])
        self.assertEqual(self.decide(view)["passed"]["AMD"][0], "unknown")

    def test_two_sources(self):
        view = self.view(second="Invented bars, second")
        row = {k: text(next(r for r in v if r[0] == str(self.day))) for k, v in self.bars.items()}
        self.assertFalse(view.confirmed("AMD", self.day))
        view.add(batch(row, self.day, "Invented bars, second"))
        self.assertTrue(view.confirmed("AMD", self.day))
        other = self.view(second="Invented bars, second")
        other.add(batch(dict(row, SPY=[f"{float(x)*1.01:.2f}" for x in row["SPY"][:4]]+[1]), self.day, "Invented bars, second"))
        self.assertIn("two price sources disagree", other.bar("SPY", self.day)[1])
        self.assertEqual((self.decide(other)["spy"], self.decide(other)["plans"]), ("unknown", []))
        only = prices.View(dict(SOURCES, second="Invented bars, second"))                  # The second source never stands in for the first.
        only.add(batch(row, self.day, "Invented bars, second"))
        self.assertIn("Missing", only.bar("AMD", self.day)[1])

    def test_a_split_cuts_the_history_and_no_look_means_unknown(self):
        ex = self.days[-30]
        notice = invented.action("AMD", prices.SPLIT, ex, rules.window(ex)[0]-timedelta(days=9), ratio=["6", "5"])          # Under 25%, so the frozen gap rule would miss it.
        view = self.view()
        view.add(look(["AMD"], ex, self.day, [notice]))
        bars, why = view.history("AMD", self.day)
        self.assertEqual((len(bars), bars[0].session, why), (30, ex, None))
        made = self.decide(view)
        self.assertEqual(made["passed"].get("AMD", ["unknown"])[0] in ("unknown", "not eligible"), True)
        blind = prices.View(SOURCES)
        for d in self.days:
            blind.add(batch({k: text(r) for k, v in self.bars.items() for r in v if r[0] == str(d)}, d))
        blind.add(look(self.bars, self.days[0], self.days[-2]))
        self.assertEqual({v[0] for v in self.decide(blind)["passed"].values()}, {"unknown"})
        self.assertIn("were not checked", self.decide(blind)["passed"]["AMD"][1])
        early = prices.View(SOURCES)                                                       # Asked before the close of that very day.
        early.add(batch({"AMD": text(self.bars["AMD"][-6])}, self.day))
        early.add(look(["AMD"], self.day, self.day, received=sessions.close(self.day)-timedelta(minutes=1)))
        self.assertFalse(early.looked("AMD", self.day))

    def test_a_notice_that_changes_or_vanishes_is_a_conflict(self):
        ex, known = self.days[-10], rules.window(self.days[-10])[0]-timedelta(days=9)
        one, two = (invented.action("AMD", prices.SPLIT, ex, known, ratio=r) for r in (["2", "1"], ["3", "1"]))
        for later in ([two], []):
            view = self.view()
            view.add(look(["AMD"], ex, self.day, [one]))
            view.add(look(["AMD"], ex, self.day, later))
            self.assertEqual(view.history("AMD", self.day), ((), f"Conflicting notices of a split on {ex}"))
        same = self.view()
        same.add(look(["AMD"], ex, self.day, [one]))
        same.add(look(["AMD"], ex, self.day, [dict(one, ref="another id", ratio=["4", "2"])]))
        self.assertIsNone(same.history("AMD", self.day)[1])
        apart = self.view(actions_second="Invented actions, second")
        apart.add(look(["AMD"], self.days[0], self.day, [one], "Invented actions, second"))
        self.assertIn("Conflicting", apart.history("AMD", self.day)[1])


PLAN = dict(id="x", security_id="AMD", session="2027-01-11", side="long", action="enter", hold=5, close=10000, entry_low=9900, entry_high=10050, stop=9700, target=10600)
SHORT = dict(PLAN, side="short", entry_low=9950, entry_high=10100, stop=10300, target=9400)
DAYS = rules.between(date(2027, 1, 12), date(2027, 1, 19))


def world(rows, spy=None, notices=(), sources=SOURCES, more=(), looked=True):
    """Batches for one trade: `rows` = five bars [open, high, low, close] in dollars, None for a missing one."""
    out = [batch({k: [f"{x:.2f}" for x in r]+[1000] for k, r in (("AMD", row), ("SPY", (spy or [[600]*4]*5)[i])) if r}, d) for i, (d, row) in enumerate(zip(DAYS, rows))]
    if looked:
        out += [look(["AMD", "SPY"], DAYS[0], DAYS[-1], notices, p) for p in (sources["actions"], sources["actions_second"]) if p]
    return [*out, *more]


def both(plan, batches, sources=SOURCES):
    view = prices.View(sources)
    for b in batches:
        view.add(b)
    path = view.path(plan["security_id"], DAYS)
    one, two = settle.first(plan, path, view.path("SPY", DAYS)), forward_check.second(plan, batches, sources)
    return one, two, path


QUIET = [100, 101, 99, 100]


class Trades(unittest.TestCase):
    def check(self, plan, batches, sources=SOURCES):
        one, two, path = both(plan, batches, sources)
        self.assertEqual(forward_check.differences(one, two), [])
        return one, path

    def test_a_long_by_hand(self):
        """Bought at 100, sold at the target of 106 on the third day. SPY goes from 600 to 606."""
        one, path = self.check(PLAN, world([QUIET, QUIET, [101, 107, 100, 105], QUIET, QUIET], [[600]*4, [600]*4, [603, 606, 603, 606], [1]*4, [1]*4]))
        self.assertEqual((one["entry"], one["exit"], one["how"], one["entered"], one["exited"], one["sessions"]), (10000, 10600, "target", "2027-01-12", "2027-01-14", 3))
        self.assertEqual((one["gross_bp"], one["spread_bp"], one["slippage_bp"], one["borrow_bp"]), (600, 4.12, 6.18, 0))      # 206 dollars times 2 and 3 bp.
        self.assertAlmostEqual(one["net_bp"], 589.7)
        self.assertAlmostEqual(one["r"], 5.897/3.5, places=6)                              # From the top of the zone, 100.50, to 97.
        self.assertEqual((one["spy_bp"], round(one["beyond_spy_bp"], 6)), (100, 489.7))

    def test_a_short_by_hand_pays_for_every_night(self):
        """Sold at 100 on Tuesday, bought back at the fifth close of 98. The nights: three single ones and one of four, over a holiday."""
        one, path = self.check(SHORT, world([QUIET, QUIET, QUIET, QUIET, [99, 100, 97, 98]]))
        self.assertEqual((one["how"], one["sessions"], one["gross_bp"]), ("fifth close", 5, 200))
        self.assertAlmostEqual(one["borrow_bp"], 10000*0.03*7/365, places=5)
        self.assertAlmostEqual(one["net_bp"], 200-198*.05-10000*.03*7/365, places=5)
        tough = settle.tougher(SHORT, path)
        self.assertAlmostEqual(tough["doubled_costs"], 200-198*.1-10000*.03*7/365, places=5)
        self.assertAlmostEqual(tough["borrow_30"], 200-198*.05-10000*.30*7/365, places=5)
        self.assertAlmostEqual(tough["harder_fills"], one["net_bp"]-19.8, places=5)
        self.assertIs(tough["borrow_shown"], False)

    def test_every_way_out(self):
        cases = [([QUIET, [96, 98, 95, 97], QUIET, QUIET, QUIET], "opened past the invalidation", 9600, 9600), ([QUIET, [107, 108, 106, 107], QUIET, QUIET, QUIET], "opened past the target", 10600, None),
                 ([[100, 101, 97, 98], QUIET, QUIET, QUIET, QUIET], "invalidation", 9700, None), ([[100, 106, 99, 100], QUIET, QUIET, QUIET, QUIET], "target", 10600, None), ([QUIET]*4+[[100, 105.99, 97.01, 102]], "fifth close", 10200, None)]
        for rows, how, at, _ in cases:
            with self.subTest(how):
                one, _ = self.check(PLAN, world(rows))
                self.assertEqual((one["result"], one["how"], one["exit"]), ("traded", how, at))

    def test_no_entry_and_unknown_stay_what_they_are(self):
        for opening, words in ((100.51, "above"), (98.99, "below")):
            one, _ = self.check(PLAN, world([[opening, 107, 90, 100], *[QUIET]*4]))
            self.assertEqual((one["result"], words in one["reason"]), ("no entry", True))
        for opening in (99, 100.50):
            self.assertEqual(self.check(PLAN, world([[opening, 101, 98, 100], *[QUIET]*4]))[0]["result"], "traded")
        one, path = self.check(PLAN, world([QUIET, [100, 107, 96, 100], *[QUIET]*3]))
        self.assertEqual((one["result"], one["cause"], one["entry"]), ("unknown", "both", 10000))
        self.assertAlmostEqual(one["limits"][0], -300-19700*.05/100, places=4)
        self.assertAlmostEqual(one["limits"][1], 600-20600*.05/100, places=4)
        self.assertIsNone(settle.tougher(PLAN, path)["doubled_costs"])
        self.assertLess(settle.tougher(PLAN, path)["harder_fills"], one["limits"][0])
        for n, doubt in ((0, "participation"), (2, "payoff")):
            rows = [QUIET]*5
            rows[n] = None
            one, _ = self.check(PLAN, world(rows))
            self.assertEqual((one["result"], one["doubt"], one["limits"], one["indicated"]), ("unknown", doubt, None, None))
        self.assertEqual(self.check(PLAN, world([[100, 106, 99, 100], None, None, None, None]))[0]["how"], "target")       # Over before the gap.
        one, _ = self.check(PLAN, world([QUIET]*5, looked=False))
        self.assertIn("not checked", one["reason"])

    def test_a_jump_of_exactly_a_quarter(self):
        for opening, result in ((75, "unknown"), (75.01, "traded"), (125, "unknown"), (124.99, "traded")):
            one, _ = self.check(PLAN, world([QUIET, [opening, opening+1, opening-1, opening], *[QUIET]*3]))
            self.assertEqual(one["result"], result, opening)

    def test_any_difference_between_the_two_is_told(self):
        one, two, _ = both(SHORT, world([QUIET]*5))
        for key in forward_check.MONEY:
            for wrong in (one[key]+.01, None):
                self.assertEqual([d[0] for d in forward_check.differences(one, dict(two, **{key: wrong}))], [key])
        for key in forward_check.FACTS:
            self.assertIn(key, [d[0] for d in forward_check.differences(one, dict(two, **{key: "other"}))])
        double = dict(one, net_bp=one["net_bp"]-one["spread_bp"])                          # Both charge the spread twice in the net.
        self.assertEqual([d[0] for d in forward_check.differences(double, dict(two, net_bp=double["net_bp"]))], ["sum of the parts"])

    def test_a_crash_stays_unknown_but_shows_what_it_would_have_cost(self):
        one, _ = self.check(PLAN, world([QUIET, [70, 72, 69, 70], *[[70, 71, 69, 70]]*3]))
        self.assertEqual((one["result"], one["cause"], one["indicated"]["how"], one["indicated"]["basis"]), ("unknown", "jump", "opened past the invalidation", "a real move"))
        self.assertAlmostEqual(one["indicated"]["net_bp"], -3000-17000*.05/100, places=4)

    def test_splits_and_dividends(self):
        note = lambda kind, n, **k: invented.action("AMD", kind, DAYS[n], rules.opening(DAYS[0])-timedelta(days=9), **k)
        half = [[x/2 for x in QUIET]]*4
        one, _ = self.check(PLAN, world([QUIET, *half[:3], [50, 54, 50, 53]], notices=[note(prices.SPLIT, 1, ratio=["2", "1"])]))
        self.assertEqual((one["result"], one["cause"], one["indicated"]["how"]), ("unknown", "action", "target"))
        self.assertAlmostEqual(one["indicated"]["net_bp"], 600-20600*.05/100, places=4)
        wrong, _ = self.check(PLAN, world([QUIET]*5, notices=[note(prices.SPLIT, 1, ratio=["2", "1"])]))
        self.assertIsNone(wrong["indicated"])                                              # The prices show no split: adjusted on one side only.
        for plan, sign in ((PLAN, 1), (SHORT, -1)):
            one, path = self.check(plan, world([QUIET]*5, notices=[note(prices.DIVIDEND, 2, amount="0.55"), note(prices.DIVIDEND, 0, amount="9"), dict(note(prices.DIVIDEND, 2, amount="0.20"), ref="extra")]))
            self.assertEqual((one["result"], one["dividend_bp"]), ("traded", sign*75))     # Bought on the first ex-day, so that one belongs to others.
            self.assertAlmostEqual(one["net_with_dividends_bp"]-one["net_bp"], sign*75, places=5)
            self.assertAlmostEqual(settle.tougher(plan, path)["dividends"], one["net_with_dividends_bp"])
        one, _ = self.check(PLAN, world([QUIET]*5, notices=[note(prices.DIVIDEND, 2, amount="0.55")], more=[look(["AMD"], DAYS[0], DAYS[-1], [note(prices.DIVIDEND, 2, amount="0.65")])]))
        self.assertEqual((one["result"], one["dividend_bp"], one["net_with_dividends_bp"]), ("traded", None, None))
        for kind in (prices.ENDING, prices.OTHER):
            self.assertEqual(self.check(PLAN, world([QUIET]*5, notices=[note(kind, 3)]))[0]["result"], "unknown")
        one, _ = self.check(PLAN, world([QUIET]*5, notices=[note(prices.RENAME, 3, ticker="ZZN"), note(prices.HALT, 1)]))
        self.assertEqual((one["result"], one["halts"]), ("traded", ["2027-01-13"]))

    def test_no_spy_price_is_never_a_zero(self):
        for spy in ([[600]*4]*4+[None], [None]+[[600]*4]*4):
            one, _ = self.check(PLAN, world([QUIET]*5, spy))
            self.assertEqual((one["result"], one["spy_bp"], one["beyond_spy_bp"]), ("traded", None, None))

    def test_four_calculations_on_random_paths(self):
        """The forward two against the shadow replay and the old backtest, on 3,000 random trades."""
        rng, counts = random.Random(11), Counter()
        for n in range(3000):
            plan, at, rows = rng.choice((PLAN, SHORT)), 100.0, []
            wild = rng.choice((.004, .012, .03, .05))
            for i in range(5):
                o = at*(1+rng.gauss(0, wild/3 if not i else wild)) if rng.random() > .02 else at*rng.choice((.7, 1.3))
                c = o*(1+rng.gauss(0, wild))
                h, l = max(o, c)*(1+abs(rng.gauss(0, wild/2))), min(o, c)*(1-abs(rng.gauss(0, wild/2)))
                rows.append([round(x, 2) for x in (o, h, l, c)] if rng.random() > .02 else None)
                at = c
            one, path = self.check(plan, world(rows))
            bars = {d: r["bar"] for d, r in zip(DAYS, path)}
            usd = swing_adapter.usd
            old = setup.Plan("T", "t.v1", "AMD", plan["session"], sessions.close(date(2027, 1, 11)).isoformat(), rules.window(date(2027, 1, 11))[0].isoformat(), plan["side"], "enter", "x", "mixed", 60, "v", usd(plan["stop"]), usd(plan["target"]), 5, usd(plan["entry_low"]), usd(plan["entry_high"]), usd(plan["close"]))
            raw = dict(bars={"AMD": [[str(d), *b] for d, b in bars.items() if b]})
            why, o = setup._result(old, {(b.security_id, b.day): b for b in swing_adapter.held(raw, [old])}, "2027-02-01T00:00:00+00:00")
            self.assertEqual(one["result"], dict(no_entry="no entry").get(o["result"], o["result"]))
            if o["result"] == "traded":
                gross, cost = payoffs.split(plan["side"], *(Fraction(o[k]) for k in ("entry", "exit", "carry")), payoffs.COSTS, False)
                self.assertAlmostEqual(one["net_bp"], float(gross-cost), delta=.02)
            levels = dict(entry_low=plan["entry_low"], entry_high=plan["entry_high"], invalidation=plan["stop"], target1=plan["target"], direction=plan["side"])
            back, _ = simulate(levels, aegis.Bar(date(2027, 1, 11), *[plan["close"]]*4, 1), DAYS, {d: aegis.Bar(d, *b) for d, b in bars.items() if b}, 5, 5)
            if one["result"] == "traded":
                self.assertEqual((back["entry"]*100, round(back["exit"]*100), back["exit_day"]), (one["entry"], one["exit"], one["exited"]))
                self.assertAlmostEqual(float(back["net_r"])-one["r"], one["borrow_bp"]*one["entry"]/10000/(350), places=5)
            counts[one["result"], one.get("how") or one.get("cause")] += 1
        self.assertGreaterEqual(len(counts), 9, counts)
        self.assertGreater(min(counts.values()), 5, counts)

    def test_both_read_the_same_messy_batches(self):
        """Second sources, corrections, late and contradicting notices, in any order: 2,000 random piles, and never a difference."""
        rng, counts = random.Random(5), Counter()
        for n in range(2000):
            sources = rng.choice((SOURCES, TWO, dict(SOURCES, second="Invented bars, second")))
            rows = [[round(100+rng.uniform(-2, 2), 2)]*4 if rng.random() > .05 else None for _ in range(5)]
            known = rules.opening(DAYS[0])-timedelta(days=9)
            pool = [invented.action("AMD", k, rng.choice(DAYS), known, ratio=["2", "1"] if k == prices.SPLIT else None, amount=rng.choice(("0.10", "0.20")) if k == prices.DIVIDEND else None, ref=str(i)) for i, k in enumerate(rng.choices((prices.DIVIDEND, prices.SPLIT, prices.OTHER), (8, 1, 1), k=3))]
            looks = [look(["AMD", "SPY"] if rng.random() > .1 else ["SPY"], DAYS[0], DAYS[rng.choice((3, 4, 4, 4))], [r for r in pool if rng.random() < .3], p) for p in (sources["actions"], sources["actions_second"]) if p for _ in range(rng.choice((1, 1, 2)))]
            for b in looks:
                b["rows"] = [r for r in b["rows"] if r["ex"] <= b["last"] and r["security_id"] in b["securities"]]
            more = [batch({"AMD": [f"{x*rng.choice((1, 1, 1.0005, 1.002)):.2f}" for x in rows[i]]+[rng.choice((5, 5, 0))]}, DAYS[i], rng.choice([p for p in (sources["prices"], sources["second"]) if p])) for i in range(5) if rows[i] and rng.random() < .3]
            pile = [*world(rows, looked=False), *looks, *more]
            rng.shuffle(pile)
            one, _ = self.check(rng.choice((PLAN, SHORT)), pile, sources)
            counts[one["result"], one.get("cause"), "net_with_dividends_bp" in one and one["net_with_dividends_bp"] is None] += 1
        self.assertGreater(min(counts[k] for k in (("traded", None, False), ("traded", None, True), ("unknown", "missing", False), ("unknown", "action", False))), 30, counts)


class Answers(unittest.TestCase):
    """The readers of real answers, on invented ones in the documented form."""
    def test_alpaca_bars(self):
        answer = dict(bars=dict(ZZA=[dict(t="2027-01-12T05:00:00Z", o="10.005", h="11", l="9.9", c="10.5", v=1200, n=3, vw="10.1")]), next_page_token=None)
        got = prices.alpaca_bars(answer, dict(ZZA="X0001", ZZB="X0002"), "2027-01-12", "2027-01-13T06:00:00+00:00")
        self.assertEqual((got["rows"], got["errors"]), (dict(X0001=["10.005", "11", "9.9", "10.5", 1200]), dict(X0002="no bar in the answer")))
        self.assertEqual(prices.check(got, rules.moment("2027-01-13T06:00:00+00:00"), "real", {"X0001", "X0002"}), got)
        for change, words in ((dict(next_page_token="more"), "every page"), (dict(bars=dict(ZZC=[])), "not asked for"), (dict(bars=dict(ZZA=[dict(t="2027-01-11T05:00:00Z", o="1", h="1", l="1", c="1", v=1)])), "another session"), (dict(bars=dict(ZZA=[dict(t="2027-01-12T05:00:00Z", o=10.1, h="1", l="1", c="1", v=1)])), "no plain number")):
            with self.subTest(words), self.assertRaisesRegex(ValueError, words):
                prices.alpaca_bars(dict(answer, **change), dict(ZZA="X0001"), "2027-01-12", "2027-01-13T06:00:00+00:00")

    def test_alpaca_actions_never_drop_a_notice(self):
        base = dict(symbol="ZZA", day="2027-01-14", process="2027-01-14", currency=None, missing=[])
        records = [dict(base, id="1", kind="forward_split", new_rate="2", old_rate="1"), dict(base, id="2", kind="cash_dividend", rate="0.5"), dict(base, id="3", kind="cash_dividend", rate=None), dict(base, id="4", kind="name_change", new_symbol="ZZN"), dict(base, id="5", kind="spin_off"), dict(base, id="6", kind="stock_merger"),
                   dict(base, id="7", kind="cash_dividend", rate="0.5", currency="CAD"), dict(base, id="8", kind="reverse_split", new_rate=None, old_rate="1"), dict(base, id="9", kind="cash_dividend", rate="1", symbol="OTHER")]
        read = dict(records=records, first="2027-01-04", last="2027-01-20", started="2027-01-15T06:00:00+00:00", finished="2027-01-15T06:01:00+00:00")
        got = prices.alpaca_actions(read, [dict(security_id="X0001", ticker="ZZA", tickers=[["ZZA", "2020-01-02"]])], {"X0001"})
        self.assertEqual([r["kind"] for r in got["rows"]], ["split", "cash dividend", "other", "ticker change", "other", "ending", "other", "other"])
        prices.check(got, rules.moment("2027-01-15T06:01:00+00:00"), "real", {"X0001"})
        with self.assertRaisesRegex(ValueError, "has no day"):
            prices.alpaca_actions(dict(read, records=[dict(base, id="1", kind="other", day=None, process=None)]), [dict(security_id="X0001", ticker="ZZA", tickers=[])], {"X0001"})


if __name__ == "__main__":
    unittest.main()

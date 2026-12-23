from contextlib import redirect_stdout
from datetime import date, timedelta
from fractions import Fraction as F
from io import StringIO
import json
import random
import unittest
from unittest.mock import patch

import forward_paper as v1
import paper_rules as p

MONTHS = p._months()
DEC, JAN, FEB, MAR, APR, MAY = MONTHS[:6]


def rows(day):
    """505 clean invented listings with distinct scores that change each month."""
    w = v1.schedule(day)
    return [dict(r, issuer=f"C{i//2}", kind="common", sector="Tech" if i % 2 else "Energy", listed="2010-01-04",
                 adjusted={str(w["start"]): 10_000_000, str(w["end"]): 10_000_000+((i*(day.month*6+1)) % 505)*1000})
            for i, r in enumerate(v1.fixtures(day))]


class Case(unittest.TestCase):
    def setUp(self):
        self.h = []

    def decide(self, day, data=None, now=None):
        w = v1.schedule(day)
        self.h.append(p.decide(self.h, day, rows(day) if data is None else data, source="invented", captured=w["ready"], now=now or w["ready"]))

    def needed(self):
        last = p._state(self.h)[2]
        return {k for k, _ in self.h[-1]["ranking"]} | ({k for b in last["books"].values() for k in b["holdings"]} if last else set())

    def execute(self, day, opens=None, actions=None):
        opens = {k: 10_000_000 for k in self.needed()} if opens is None else opens
        self.h.append(p.execute(self.h, day, opens, actions or {}, observed=p.marks_window(v1.schedule(day))[0], source="invented"))
        return self.h[-1]

    def run_month(self, day):
        self.decide(day)
        return self.execute(day)


class Ranking(unittest.TestCase):
    def setUp(self):
        self.w, self.rows = v1.schedule(DEC), rows(DEC)

    def test_formula_matches_a_plain_calculation(self):
        got, out = p.rank(self.w, self.rows)
        by = {r["id"]: r["adjusted"] for r in self.rows}
        plain = {k: v[str(self.w["end"])]/v[str(self.w["start"])]-1 for k, v in by.items() if k not in out}
        self.assertEqual([k for k, _ in got], sorted(plain, key=lambda k: (-plain[k], k)))
        self.assertTrue(all(abs(score-plain[k]) < 1e-12 for k, score in got))
        self.assertEqual((len(got), set(out.values())), (500, {"outside liquid 500"}))

    def test_same_order_as_version_1_on_clean_data(self):
        old = [{k: r[k] for k in ("id", "symbol", "raw", "adjusted")} for r in self.rows]
        self.assertEqual([k for k, _ in p.rank(self.w, self.rows)[0]], v1.rank(self.w, old)[0])

    def test_every_exclusion_has_a_reason(self):
        self.rows[0].update(listed=str(self.w["end"]), adjusted={})
        for i in (1, 3):  # Complete stocks trade about USD 10 million a day here.
            self.rows[i]["raw"] = {str(d): [10_000_000, 5] for d in self.w["liquid"]}
        self.rows[1]["raw"].pop(str(self.w["liquid"][0]))
        self.rows[1]["listed"] = None
        self.rows.append(dict(self.rows[5], id="EXTRA", symbol="EXTRA"))
        self.rows[2]["raw"][str(DEC)] = [4_999_999, 5]
        self.rows[3]["adjusted"].pop(str(self.w["start"]))
        self.rows[4]["raw"][str(DEC)] = [0, 0]
        _, out = p.rank(self.w, self.rows)
        self.assertEqual([out[f"ID{i:04}"] for i in range(5)],
                         ["short history", "too small to matter: 1 of 60 sessions missing", "close below $5",
                          "too small to matter: adjusted price missing", "did not trade on the decision day"])

    def test_types(self):
        for i, kind in enumerate(p.KINDS[1:5]):
            self.rows[i].update(kind=kind, raw={}, adjusted={})
        _, out = p.rank(self.w, self.rows)
        self.assertEqual([out[f"ID{i:04}"] for i in range(4)], ["not eligible: "+k for k in p.KINDS[1:5]])
        small = dict(self.rows[9], id="SMALL", symbol="SMALL", kind="unknown", raw={str(d): [10_000_000, 5] for d in self.w["liquid"]})
        self.assertEqual(p.rank(self.w, self.rows+[small])[1]["SMALL"], "too small to matter: type unknown")
        for raw in ({}, {str(d): [10_000_000, 9_000_000] for d in self.w["liquid"]}):
            with self.assertRaisesRegex(ValueError, "SMALL .type unknown"):
                p.rank(self.w, self.rows+[dict(small, raw=raw)])
        self.rows[0]["kind"] = "stock"
        with self.assertRaises(ValueError):
            p.rank(self.w, self.rows)

    def test_gaps_in_large_stocks_stop_the_month_but_small_ones_do_not(self):
        more = [dict(r, id="X"+r["id"], symbol="X"+r["symbol"]) for r in self.rows[:12]]
        for r in more:
            r["raw"] = {d: [10_000_000, 5] for d in list(r["raw"])[1:]}
        p.rank(self.w, self.rows+more)
        for r in more:
            r["raw"] = {d: [10_000_000, 9_000_000] for d in r["raw"]}
        with self.assertRaisesRegex(ValueError, "1 unresolved .*XSIM0000 .1 of 60 sessions missing"):
            p.rank(self.w, self.rows+more[:1])
        with self.assertRaisesRegex(ValueError, "12 unresolved .* and more"):
            p.rank(self.w, self.rows+more)
        with self.assertRaisesRegex(ValueError, "60 of 60"):
            p.rank(self.w, self.rows+[dict(more[0], raw={})])

    def test_a_partial_median_cannot_hide_a_stock_that_could_qualify(self):
        """Thena's case. The complete median is 101, the partial one is 99 and the cutoff is 100."""
        for r in self.rows:
            r["raw"] = {d: [10_000_000, 100] for d in r["raw"]}
        days = list(map(str, self.w["liquid"]))
        bars = {d: [10_000_000, 99 if i < 30 else 103] for i, d in enumerate(days)}
        odd = dict(self.rows[0], id="ODD", symbol="ODD", raw=bars)
        p.rank(self.w, self.rows+[odd])                      # Complete, so it simply takes part.
        for kind in ("common", "unknown"):
            with self.assertRaisesRegex(ValueError, "ODD"):
                p.rank(self.w, self.rows+[dict(odd, kind=kind, raw={d: v for d, v in bars.items() if d != days[35]})])
        tie = {d: [10_000_000, 100 if i < 40 else 1] for i, d in enumerate(days[1:])}   # At best exactly 100.
        with self.assertRaisesRegex(ValueError, "ODD"):
            p.rank(self.w, self.rows+[dict(odd, raw=tie)])
        # One missing session cannot lift this one to 100, whatever happened that day.
        low = {d: [10_000_000, 99 if i < 32 else 103] for i, d in enumerate(days[:-1])}
        self.assertIn("ODD", p.rank(self.w, self.rows+[dict(odd, raw=low)])[1])

    def test_the_bound_is_never_below_any_completed_median(self):
        rng = random.Random(8)
        for _ in range(300):
            size = 2*rng.randrange(1, 6)
            true = {n: [rng.randrange(1, 9), rng.randrange(1, 9)] for n in range(size)}
            known = {n: v for n, v in true.items() if rng.random() < .7}
            bound = p._reach(known, size)
            whole = sorted(a*b for a, b in true.values())
            self.assertTrue(bound is None or bound >= F(whole[size//2-1]+whole[size//2], 2))
            if known == true:
                self.assertEqual(bound, F(whole[size//2-1]+whole[size//2], 2))

    def test_a_known_day_without_trading_is_not_a_gap(self):
        busiest = self.rows[-1]
        busiest["raw"][str(self.w["liquid"][9])] = [0, 0]
        got, out = p.rank(self.w, self.rows)
        self.assertIn(busiest["id"], dict(got))
        for bad in ([10_000_000, 0], [0, 5], [-1, -1], [0]):
            busiest["raw"][str(self.w["liquid"][9])] = bad
            with self.subTest(bad=bad), self.assertRaisesRegex(ValueError, "1 of 60"):
                p.rank(self.w, self.rows)

    def test_dates_outside_the_window_are_refused(self):
        for change in (lambda r: r["raw"].update({"2027-02-01": [1, 1]}), lambda r: r["adjusted"].update({"2026-04-29": 1}),
                       lambda r: r.update(listed="2027-02-01"), lambda r: r.update(symbol="SIM0009"), lambda r: r.update(id="ID0009"),
                       lambda r: r.pop("sector"), lambda r: r.update(sector=" ")):
            data = rows(DEC)
            change(data[0])
            with self.assertRaises(ValueError):
                p.rank(self.w, data)
        with self.assertRaisesRegex(ValueError, "Protected"):
            p.rank(v1.schedule(APR), [])
        with self.assertRaisesRegex(ValueError, "Fewer"):
            p.rank(self.w, self.rows[:499])


class Order(Case):
    def test_decisions_are_frozen_before_the_open_and_never_replaced(self):
        w = v1.schedule(DEC)
        for now in (w["ready"]-timedelta(seconds=1), w["opening"]):
            with self.assertRaisesRegex(ValueError, "window"):
                self.decide(DEC, now=now)
        with self.assertRaisesRegex(ValueError, "next month"):
            self.decide(JAN)
        self.decide(DEC)
        with self.assertRaisesRegex(ValueError, "never replaced"):
            self.decide(DEC)

    def test_a_month_cannot_be_dodged(self):
        w = v1.schedule(DEC)
        with self.assertRaisesRegex(ValueError, "still be completed"):
            p.miss(self.h, DEC, "deadline passed", w["opening"]-timedelta(seconds=1))
        self.decide(DEC)
        with self.assertRaisesRegex(ValueError, "still be completed"):
            p.miss(self.h, DEC, "opening prices withheld", p.marks_window(w)[1])
        with self.assertRaisesRegex(ValueError, "Expected one of"):
            p.miss(self.h, DEC, "I disliked the list", w["opening"]+timedelta(days=30))
        self.execute(DEC)
        with self.assertRaisesRegex(ValueError, "next month"):
            p.miss(self.h, DEC, "deadline passed", w["opening"]+timedelta(days=1))

    def test_a_missed_month_carries_holdings_and_the_next_one_works(self):
        self.run_month(DEC)
        w = v1.schedule(JAN)
        self.h.append(p.miss(self.h, JAN, "deadline passed", w["opening"]))
        self.decide(FEB)
        b = self.execute(FEB, {k: 11_000_000 for k in self.needed()})["books"]["momentum.unborrowed"]
        self.assertAlmostEqual(b["before"], 1.1/1.0005)
        doc = p.report(self.h)
        self.assertEqual((doc["rebalances"], doc["missed"][0]["planned"], doc["gates"]["first_3"]), (2, False, "not met"))

    def test_april_is_skipped_by_design_and_does_not_count_against_the_process(self):
        for day in (DEC, JAN, FEB, MAR):
            self.run_month(day)
        w = v1.schedule(APR)
        with self.assertRaisesRegex(ValueError, "Protected"):
            self.decide(APR, data=[])
        with self.assertRaisesRegex(ValueError, "still be completed"):
            p.miss(self.h, APR, "", w["ready"]-timedelta(seconds=1))
        self.h.append(p.miss(self.h, APR, "", w["ready"]))
        self.run_month(MAY)
        self.assertEqual(p.report(self.h)["gates"], dict(first_3="met", first_12="pending"))

    def test_history_with_a_gap_or_another_rule_is_refused(self):
        self.run_month(DEC)
        self.run_month(JAN)
        for bad in (self.h[2:], [self.h[1]], [self.h[0], self.h[0]], [dict(self.h[0], rule="other")], [dict(self.h[0], kind="other")]):
            with self.assertRaises(ValueError):
                p._state(bad)

    def test_opening_window(self):
        self.decide(DEC)
        first, final = p.marks_window(v1.schedule(DEC))
        self.assertEqual([x.astimezone(v1.NZ).strftime("%d %b %H:%M") for x in (first, final)], ["05 Jan 11:00", "12 Jan 11:00"])
        for when in (first-timedelta(seconds=1), final+timedelta(seconds=1)):
            with self.assertRaisesRegex(ValueError, "window"):
                p.execute(self.h, DEC, {}, {}, observed=when, source="invented")


class Accounts(Case):
    def test_first_purchase(self):
        books = self.run_month(DEC)["books"]
        for name, n in p.BOOKS.items():
            for case, (bp, _) in p.CASES.items():
                b = books[f"{name}.{case}"]
                self.assertAlmostEqual(b["value"], 1/(1+bp/10000))
                self.assertEqual(len(b["holdings"]), n)
                self.assertAlmostEqual(b["cash"], 0)

    def test_corporate_actions_by_hand(self):
        first = self.run_month(DEC)
        a, b, c, d = list(first["books"]["momentum.unborrowed"]["holdings"])[:4]
        unit = first["books"]["momentum.unborrowed"]["holdings"][a]
        self.decide(JAN)
        opens = {k: 10_000_000 for k in self.needed()}
        opens[b] = 5_000_000
        opens["NEWCO"] = 40_000_000
        for k in (a, c, d):
            opens.pop(k, None)
        actions = {a: dict(into=None, ratio=[0, 1], cash=15_000_000, evidence="takeover"),      # 10 becomes 15 in cash
                   b: dict(into=b, ratio=[2, 1], cash=1_000_000, evidence="split and dividend"),  # 2 x 5 plus 1
                   c: dict(into="NEWCO", ratio=[1, 4], cash=2_000_000, evidence="merger"),        # 40 / 4 plus 2
                   d: dict(into=None, ratio=[0, 1], cash=0, evidence="cancelled")}
        got = self.execute(JAN, opens, actions)["books"]["momentum.unborrowed"]
        self.assertAlmostEqual(got["before"], unit*(96+1.5+1.1+1.2+0))
        self.assertNotIn("NEWCO", got["holdings"])

    def test_bad_actions_are_refused(self):
        first = self.run_month(DEC)
        key = next(iter(first["books"]["momentum.unborrowed"]["holdings"]))
        self.decide(JAN)
        good = dict(into=None, ratio=[0, 1], cash=5, evidence="x")
        for item in (dict(good, evidence=""), dict(good, ratio=[1, 1]), dict(good, into=key), dict(good, cash=-1), dict(good, cash=1.5),
                     dict(good, ratio=[0, 0]), {"cash": 5}):
            with self.subTest(item=item), self.assertRaises(ValueError):
                self.execute(JAN, actions={key: item})
        with self.assertRaisesRegex(ValueError, "was replaced"):
            self.execute(JAN, {k: 10_000_000 for k in self.needed()} | {key: 10_000_000}, {key: good})
        with self.assertRaisesRegex(ValueError, "for a holding"):
            self.execute(JAN, actions={"OTHER": good})

    def test_unpriced_names(self):
        self.decide(DEC)
        picks = [k for k, _ in self.h[-1]["ranking"]]
        opens = {k: 10_000_000 for k in self.needed() if k != picks[0]}
        b = self.execute(DEC, opens)["books"]["momentum.unborrowed"]
        self.assertNotIn(picks[0], b["holdings"])
        self.assertAlmostEqual(b["cash"], next(iter(b["holdings"].values())))  # Its share waits in cash.
        halted = picks[1]
        before = b["holdings"][halted]
        self.decide(JAN)
        opens = {k: 12_000_000 for k in self.needed() if k != halted}
        b = self.execute(JAN, opens)["books"]["momentum.unborrowed"]
        self.assertEqual((b["holdings"][halted], b["stuck"], self.h[-1]["marks"][halted]), (before, [halted], 10_000_000))
        doc = p.report(self.h)
        self.assertAlmostEqual(doc["books"]["momentum.unborrowed"]["if_unpriced_worthless"], b["value"]-before)
        self.assertTrue(any("no opening price" in w for w in doc["warnings"]))
        self.decide(FEB)
        opens = {k: 12_000_000 for k in self.needed()} | {halted: 20_000_000}
        after = self.execute(FEB, opens)["books"]["momentum.unborrowed"]
        self.assertAlmostEqual(after["before"], b["value"]+before)  # It doubled from the last price it had.

    def test_a_merger_partner_without_a_price_keeps_the_old_date_until_it_trades(self):
        first = self.run_month(DEC)
        key = next(iter(first["books"]["momentum.unborrowed"]["holdings"]))
        unit = first["books"]["momentum.unborrowed"]["holdings"][key]
        deal = {key: dict(into="NEWCO", ratio=[1, 2], cash=1_000_000, evidence="merger")}
        gone = lambda day: [r for r in rows(day) if r["id"] != key]
        for day in (JAN, FEB, MAR):
            if day == MAR:  # 86 days since the last real price.
                self.h.append(p.review(self.h, key, "Merged. The new shares have not traded yet", "Invented merger notice", v1.schedule(day)["ready"]))
            self.decide(day, gone(day))
            got = self.execute(day, {k: 10_000_000 for k in self.needed()-{key}}, deal)
            self.assertEqual((got["unpriced"], got["carried"], got["marked"][key], got["marks"][key]), (["NEWCO"], [key], first["session"], 10_000_000))
            self.assertEqual(got["books"]["momentum.unborrowed"]["holdings"][key], unit)
        self.assertTrue(any("two rebalances running" in x for x in p.report(self.h)["warnings"]))
        self.h.append(p.miss(self.h, APR, "", v1.schedule(APR)["ready"]))
        before = self.h[-2]["books"]["momentum.unborrowed"]["value"]
        with self.assertRaisesRegex(ValueError, "Write a review first"):
            self.decide(MAY, gone(MAY))
        self.h.append(p.review(self.h, key, "Merged. The new shares have not traded yet", "Invented merger notice", v1.schedule(MAY)["ready"]))
        self.decide(MAY, gone(MAY))
        got = self.execute(MAY, {k: 10_000_000 for k in self.needed()-{key}} | {"NEWCO": 30_000_000}, deal)
        # Half a share at 30 plus 1 in cash, from 10.
        self.assertAlmostEqual(got["books"]["momentum.unborrowed"]["before"], before+unit*(1.6-1))
        self.assertEqual((got["carried"], got["unpriced"]), ([], []))

    def test_a_halt_that_turns_into_a_merger_still_counts_as_waiting_twice(self):
        first = self.run_month(DEC)
        key = next(iter(first["books"]["momentum.unborrowed"]["holdings"]))
        self.decide(JAN)
        self.execute(JAN, {k: 10_000_000 for k in self.needed()-{key}})
        self.decide(FEB, [r for r in rows(FEB) if r["id"] != key])
        got = self.execute(FEB, {k: 10_000_000 for k in self.needed()-{key}}, {key: dict(into="NEWCO", ratio=[1, 1], cash=0, evidence="merger")})
        self.assertEqual((got["unpriced"], got["marked"][key]), (["NEWCO"], first["session"]))
        self.assertIn(f"Unpriced two rebalances running: {key}", p.report(self.h)["warnings"])

    def test_a_halted_stock_that_is_still_picked_leaves_no_idle_cash(self):
        def same(day):
            ends = sorted(v1.schedule(day)[k] for k in ("start", "end"))
            return [dict(r, adjusted={str(ends[0]): 10_000_000, str(ends[1]): 10_000_000+i*1000}) for i, r in enumerate(rows(day))]
        self.decide(DEC, same(DEC))
        first = self.execute(DEC)["books"]["momentum.unborrowed"]
        halted = next(iter(first["holdings"]))
        self.decide(JAN, same(JAN))
        b = self.execute(JAN, {k: 12_000_000 for k in self.needed() if k != halted})["books"]["momentum.unborrowed"]
        self.assertAlmostEqual(b["cash"], 0)
        self.assertAlmostEqual(sum(b["holdings"].values()), b["value"])
        self.assertEqual(len({round(v, 12) for k, v in b["holdings"].items() if k != halted}), 1)

    def test_a_holding_merging_into_another_holding_keeps_both_values(self):
        first = self.run_month(DEC)["books"]["momentum.unborrowed"]["holdings"]
        a, b = list(first)[:2]
        self.decide(JAN)
        opens = {k: 10_000_000 for k in self.needed() if k != a}
        got = self.execute(JAN, opens, {a: dict(into=b, ratio=[1, 1], cash=0, evidence="merger")})
        self.assertAlmostEqual(got["books"]["momentum.unborrowed"]["before"], sum(first.values()))

    def test_many_missing_prices_mean_a_feed_problem(self):
        self.decide(DEC)
        keys = sorted(self.needed())
        with self.assertRaisesRegex(ValueError, "Withhold both"):
            self.execute(DEC, {k: 10_000_000 for k in keys[6:]})
        with self.assertRaisesRegex(ValueError, "Unexpected"):
            self.execute(DEC, {k: 10_000_000 for k in keys} | {"EXTRA": 1})
        with self.assertRaisesRegex(ValueError, "Unexpected"):
            self.execute(DEC, {k: 0 for k in keys})
        self.execute(DEC, {k: 10_000_000 for k in keys[5:]})

    def test_a_few_names_can_still_be_too_much_of_a_book(self):
        self.run_month(DEC)
        held = list(self.h[1]["books"]["momentum.unborrowed"]["holdings"])
        self.decide(JAN)
        crash = {k: 6_000_000 for k in self.needed()}
        with self.assertRaisesRegex(ValueError, "of the momentum book"):    # Four names, but the rest of the book fell 40%.
            self.execute(JAN, {k: v for k, v in crash.items() if k not in held[:4]})
        self.execute(JAN, {k: v for k, v in crash.items() if k not in held[:2]})

    def test_five_new_picks_without_prices_are_the_limit(self):
        self.decide(DEC)
        picks = [k for k, _ in self.h[-1]["ranking"]][:5]
        self.assertAlmostEqual(self.execute(DEC, {k: 10_000_000 for k in self.needed()-set(picks)})["books"]["momentum.unborrowed"]["cash"], .05, places=3)

    def test_second_calculation_counts_shares(self):
        """Follow exact share counts and cash with fractions, sharing no accounting code with the rules."""
        rng, fee = random.Random(4), F(5, 10000)
        shares, cash = {}, F(1)
        for day in (DEC, JAN, FEB):
            self.decide(day)
            needed = sorted(self.needed())
            opens = {k: rng.randrange(5_000_000, 90_000_000) for k in needed}
            halted = rng.sample(needed, 3)
            for k in halted:
                opens.pop(k)
            book = self.execute(day, opens)["books"]["momentum.unborrowed"]
            targets = [k for k, _ in self.h[-2]["ranking"]][:100]
            frozen = {k: s for k, s in shares.items() if k in halted}
            wealth = cash+sum(s*opens[k] for k, s in shares.items() if k in opens)
            live = [k for k in targets if k in opens]
            slots = 100-sum(k in frozen for k in targets)
            # The unit solves: wealth = slots*unit + fee*(sales + changes). Repeat until settled.
            unit = wealth/slots
            for _ in range(12):
                moved = sum(s*opens[k] for k, s in shares.items() if k in opens and k not in live)
                moved += sum(abs(unit-shares.get(k, 0)*opens[k]) for k in live)
                unit = F(round((wealth-fee*moved)/slots*10**30), 10**30)
            shares = {k: unit/opens[k] for k in live} | frozen
            cash = wealth-fee*moved-unit*len(live)
            marks = self.h[-1]["marks"]
            self.assertAlmostEqual(book["value"], float(cash+sum(s*marks[k] for k, s in shares.items())), places=11)
            self.assertAlmostEqual(book["cash"], float(cash), places=11)
            self.assertAlmostEqual(book["before"], book["value"]+book["fees"], places=12)

    def test_same_fees_as_version_1(self):
        old = {f"S{i}": 0.01+i/50000 for i in range(100)}
        targets = [f"S{i}" for i in range(20, 120)]
        a = p._rebalance(old, {}, 0.0, targets, 100, dict.fromkeys(targets, 1), 5)
        b = v1.rebalance(old, targets, 5, 0)
        self.assertAlmostEqual(a["value"], b["nav"], places=12)
        self.assertAlmostEqual(a["traded"], b["traded"], places=12)

    def test_funding_is_charged_only_where_stated(self):
        self.run_month(DEC)
        books = self.run_month(JAN)["books"]
        self.assertAlmostEqual(books["benchmark.unborrowed"]["before"], 1/1.0005)
        self.assertAlmostEqual(books["benchmark.original"]["before"], (1-.05*28/365)/1.0005)
        self.assertAlmostEqual(books["benchmark.doubled"]["before"], (1-.10*28/365)/1.001)


class Reports(Case):
    def test_order_list(self):
        self.run_month(DEC)
        self.decide(JAN)
        o = p.orders(self.h)
        old, new = ({k for k, _ in e["ranking"][:100]} for e in (self.h[0], self.h[2]))
        self.assertEqual((set(o["buy"]), set(o["hold"]), set(o["sell"])), (new-old, new & old, old-new))
        self.execute(JAN)
        self.assertEqual(p.orders(self.h), o)
        with self.assertRaisesRegex(ValueError, "No decision"):
            p.orders([])

    def test_returns_never_move_a_process_gate(self):
        for day in (DEC, JAN, FEB):
            self.decide(day)
            self.execute(day, {k: 10_000_000 if day == DEC else 1_000_000 for k in self.needed()})
        doc = p.report(self.h)
        self.assertLess(doc["books"]["momentum.unborrowed"]["worst_fall"], -0.89)
        self.assertEqual(doc["gates"]["first_3"], "met")
        self.assertAlmostEqual(doc["largest_issuer"][1], 0.02)  # Two share classes of one company, 1% each.
        self.assertIsNone(doc["range"]["low"])
        self.assertIn("2 of 64", doc["range"]["withheld"])

    def test_one_paired_result_per_holding_period(self):
        self.run_month(DEC)
        self.decide(JAN)
        held = set(self.h[1]["books"]["momentum.original"]["holdings"])
        self.execute(JAN, {k: 11_000_000 if k in held else 10_000_000 for k in self.needed()})
        self.h.append(p.miss(self.h, FEB, "deadline passed", v1.schedule(FEB)["opening"]))
        self.run_month(MAR)
        pairs = p.report(self.h)["pairs"]
        self.assertEqual([(x["start"], x["end"], x["months"]) for x in pairs], [("2027-01-04", "2027-02-01", 1), ("2027-02-01", "2027-04-01", 2)])
        for case in p.CASES:
            a, b = (self.h[i]["books"][f"momentum.{case}"]["value"] for i in (1, 3))
            self.assertAlmostEqual(pairs[0][case]["momentum"], b/a-1)
        x = pairs[0]["unborrowed"]
        self.assertAlmostEqual(x["momentum"], .1, delta=.002)   # Less costs.
        self.assertAlmostEqual(x["benchmark"], .02, delta=.002)   # A hundred of the 500 rose 10%.
        self.assertAlmostEqual(x["difference"], x["momentum"]-x["benchmark"])

    def test_carried_holdings_show_age_weight_and_a_zero_case(self):
        self.run_month(DEC)
        halted = next(iter(self.h[1]["books"]["momentum.original"]["holdings"]))
        for day, days, warned in ((JAN, 28, False), (FEB, 56, True), (MAR, 87, True)):  # Warned from February, because it is 86 days old by the March decision.
            if day == MAR:
                self.h.append(p.review(self.h, halted, "Still halted, no date given", "Invented exchange notice", v1.schedule(day)["ready"]))
            self.decide(day)
            self.execute(day, {k: 10_000_000 for k in self.needed()-{halted}})
            doc = p.report(self.h)
            c, = doc["carried"]
            self.assertEqual((c["id"], c["last_price"], c["days"]), (halted, "2027-01-04", days))
            self.assertEqual(any("no real price" in w for w in doc["warnings"]), warned)
        self.assertAlmostEqual(c["weight"]["momentum"], .01, places=3)
        lost = {n: self.h[-1]["books"][f"{n}.original"]["holdings"][halted] for n in p.BOOKS}
        self.assertAlmostEqual(doc["difference_if_worthless"]["original"], doc["difference"]["original"]-lost["momentum"]+lost["benchmark"])
        with redirect_stdout(StringIO()) as out:
            p.terminal(self.h)
        self.assertIn("2027-01-04, 87 days, 1.0%", out.getvalue())
        self.assertIn("Several share classes", out.getvalue())
        issuers = p._labels(self.h, "issuers")
        book = self.h[-1]["books"]["momentum.original"]
        held = {}
        for k, amount in book["holdings"].items():
            held.setdefault(issuers[k], []).append(amount/book["value"])
        self.assertTrue(any(len(v) == 1 for v in held.values()) and any(len(v) > 1 for v in held.values()))
        self.assertEqual({k: round(x, 9) for k, x in doc["several_classes"].items()}, {k: round(sum(v), 9) for k, v in held.items() if len(v) > 1})

    def test_review_warning_needs_a_full_year_and_a_large_gap(self):
        history = []
        for n, day in enumerate(MONTHS[:14]):
            value = 1.0 if n < 11 else 0.7
            history.append(dict(rule=p.RULE, kind="decision", day=str(day), ranking=[], sectors={}, issuers={}, symbols={}))
            book = lambda v: dict(value=v, before=v, traded=0, fees=0, cash=0, holdings={}, stuck=[])
            history.append(dict(rule=p.RULE, kind="rebalance", day=str(day), session=str(v1.schedule(day)["opening"].date()) if day != APR else "2027-05-03", unpriced=[], marked={},
                                books={f"{b}.{c}": book(value if b == "momentum" else 1.0) for b in p.BOOKS for c in p.CASES}))
        self.assertTrue(any("INVESTIGATE" in w for w in p.report(history)["warnings"]))
        self.assertFalse(any("INVESTIGATE" in w for w in p.report(history[:-4])["warnings"]))  # Eleven months only.
        self.assertEqual(p.report(history)["gates"]["first_12"], "met")
        april = history[:8]+[dict(rule=p.RULE, kind="missed", day=str(APR), planned=True, discretionary=False, decided=False, attempts=0, reason="x")]+history[10:24]
        self.assertEqual(p.report(april)["gates"]["first_12"], "pending")  # Eleven counted months and the planned skip.
        history[-2-1]["unpriced"] = history[-1]["unpriced"] = ["HALTED"]
        self.assertEqual(p.report(history)["gates"]["first_12"], "not met")

    def test_commands_are_offline_and_labelled(self):
        for args in (["--demo"], ["--demo", "--json"], ["--schedule"], ["--schedule", "--json"]):
            with patch("socket.socket", side_effect=AssertionError("network")), redirect_stdout(StringIO()) as out:
                self.assertEqual(p.main(args), 0)
            if "--json" in args:
                json.loads(out.getvalue())
            elif args == ["--demo"]:
                self.assertIn("MADE-UP PRICES", out.getvalue())
            else:
                self.assertIn("02 Feb 2027 03:30", out.getvalue())


if __name__ == "__main__":
    unittest.main()

"""The trade view. Hand examples in temporary folders, invented data only."""
from contextlib import redirect_stderr, redirect_stdout
from datetime import timedelta
import io
import json
import re
import unittest
from unittest.mock import patch

import sessions
from test_dashboard import Words
from test_shadow_journal import Case, D, at, bar, plan
import trade_view as tv


class View(Case):
    def book(self):
        """After the close of D[1]: A long and B short are open, C hit its target, D was skipped."""
        self.begin()
        self.decide(0, [plan(D[0], "SIM-A"), plan(D[0], "SIM-B", side="short"), plan(D[0], "SIM-C"), plan(D[0], "SIM-D", "abstain", score=2, reason="Score below the limit")])
        self.bars = {"SIM-A": [bar("SIM-A", D[1], 100, 103, 98, 102, carry="0.01")], "SIM-B": [bar("SIM-B", D[1], 100, 104, 97, 103)], "SIM-C": [bar("SIM-C", D[1], 100, 111, 99, 104)], "SIM-D": [bar("SIM-D", D[1], 100, 103, 99, 101)]}
        self.decide(1, [plan(D[1], "SIM-A", side="short", score=4), plan(D[1], "SIM-B", score=7), plan(D[1], "SIM-C", "abstain", score=9, reason="Too late"), plan(D[1], "SIM-D", "capacity", score=8)])
        return self.build()

    def build(self, **more):
        return tv.build(self.j, self.bars, self.now, **more)

    def test_active_trades_by_hand(self):
        doc = self.book()
        a, b = doc["active"]
        # Long 100 -> 102: +$20, less 5 bp on both legs ($0.50 + $0.51) and 1 cent a share of carry ($0.10).
        self.assertEqual((a["share"], a["side"], a["entry"], a["now"], a["result"], a["percent"], a["left"]), ("SIM-A", "long", 100, 102, 18.89, 1.89, 1))
        # The carry already paid counts at the stop too: -$50 - $0.975 - $0.10.
        self.assertEqual((a["stop"], a["at_stop"], a["target"], a["at_target"], a["to_stop"], a["worst"]), (95, -51.08, 110, 98.85, 6.86, -1000.6))
        # Short 100 -> 103: -$30, less $0.50 + $0.515.
        self.assertEqual((b["side"], b["result"], b["at_stop"], b["at_target"], b["worst"], b["gap"]), ("short", -31.02, -51.02, 99.05, None, -251.12))
        self.assertEqual({r["share"] for r in doc["active"]}, {"SIM-A", "SIM-B"})
        self.assertEqual(self.build(size=2000)["active"][0]["result"], 37.78)

    def test_completed_trades_and_their_totals(self):
        doc = self.book()
        c, = doc["completed"]
        self.assertEqual((c["share"], c["exit"], c["how"], c["closed"], c["gross"], c["costs"], c["result"], c["r"], c["sessions"]), ("SIM-C", 110, "Target", D[1], 100, 1.05, 98.95, 1.98, 1))
        rows = [dict(result=10.0, costs=1), dict(result=-4.5, costs=2), dict(result=0, costs=0.5)]
        self.assertEqual(tv.stats(rows), dict(trades=3, won=1, lost=1, total=5.5, costs=3.5, gains=10, losses=-4.5, best=10, worst=-4.5))
        self.assertEqual((tv.stats([])["best"], tv.stats([])["total"]), (None, 0))

    def test_opportunities_are_ranked_and_a_skip_stays_visible(self):
        doc = self.book()
        self.assertEqual([(w["share"], w["take"], w["full"], w["score"]) for w in doc["opportunities"]], [("SIM-B", True, False, 7), ("SIM-A", True, False, 4), ("SIM-C", False, False, 9), ("SIM-D", False, True, 8)])
        b, a = doc["opportunities"][:2]
        # Entry assumed at the last close: B 103, A 102. The stop of a long is 95, of a short 105.
        self.assertEqual((b["entry"], b["at_stop"], b["at_target"], b["worst"]), (103, round(1000*(95-103-.0005*198)/103, 2), round(1000*(110-103-.0005*213)/103, 2), -1000.5))
        self.assertEqual((a["worst"], a["at_stop"], a["gap"]), (None, round(1000*(102-105-.0005*207)/102, 2), -251.12))
        self.assertAlmostEqual(b["needs"], -b["at_stop"]/(b["at_target"]-b["at_stop"]), 3)
        self.assertIn("have not passed", doc["expected"])

    def test_a_close_outside_the_entry_zone_promises_nothing(self):
        self.begin()
        self.decide(0, [plan(D[0], "SIM-A", entry_low="98", entry_high="101", close="104"), plan(D[0], "SIM-B", entry_low="98", entry_high="101", close="100")])
        self.bars = {}
        b, a = sorted(self.build()["opportunities"], key=lambda w: w["entry"] is None)
        self.assertEqual((a["share"], a["entry"], a["at_target"], a["at_stop"], a["worst"], a["needs"]), ("SIM-A", None, None, None, None, None))
        self.assertEqual((b["entry"], b["low"], b["high"]), (100, 98, 101))
        self.assertIn("Outside", "".join(Words(tv.page(self.build())).words))

    def test_the_journal_and_the_view_must_agree(self):
        self.book()
        self.bars["SIM-A"].append(bar("SIM-A", D[2], 102, 103, 94, 96, carry="0.01"))
        self.bars["SIM-B"].append(bar("SIM-B", D[2], 103, 104, 101, 102))
        self.bars["SIM-C"].append(bar("SIM-C", D[2], 104, 105, 103, 104))
        self.bars["SIM-D"].append(bar("SIM-D", D[2], 101, 102, 100, 101))
        self.settle(0, [b for rows in self.bars.values() for b in rows])
        doc = self.build()
        self.assertEqual({r["share"]: r["how"] for r in doc["completed"] if r["decided"] == D[0]}, {"SIM-A": "Stop", "SIM-B": "Time limit", "SIM-C": "Target"})
        self.bars["SIM-A"][1] = bar("SIM-A", D[2], 102, 103, 96, 97)
        with self.assertRaisesRegex(ValueError, "differs from the result in the journal"):
            self.build()

    def test_unclear_and_unfilled_trades_are_in_no_total(self):
        self.begin()
        self.decide(0, [plan(D[0], "SIM-A"), plan(D[0], "SIM-B"), plan(D[0], "SIM-C"), plan(D[0], "SIM-D")])
        self.now = at(D[1])
        self.bars = {"SIM-A": [bar("SIM-A", D[1], 100, 111, 94, 100)], "SIM-B": [bar("SIM-B", D[1], 94, 96, 93, 95)], "SIM-D": [bar("SIM-D", D[1], 100, 111, 99, 100)]}
        doc = self.build(actions=[("SIM-D", D[1])])
        self.assertEqual({r["share"]: r["state"] for r in doc["other"]}, {"SIM-A": "Unclear", "SIM-B": "Not filled", "SIM-C": "Unclear", "SIM-D": "Unclear"})
        self.assertEqual((doc["active"], doc["completed"], doc["unclear"]), ([], [], 3))
        self.assertIn("3 trades have no clear result and are in no total", "".join(Words(tv.page(doc)).words))

    def test_an_uncertainty_the_journal_saved_never_disappears(self):
        """Found in review on 26 December 2026: the table showed a profit where the journal said unknown."""
        whole = [bar("SIM-A", D[1], 100, 111, 99, 109), bar("SIM-A", D[2], 109, 110, 108, 109)]
        for name, saved, actions in (("a split", whole, [("SIM-A", D[1])]), ("a missing price", [], [])):
            with self.subTest(name):
                self.setUp()
                self.begin()
                self.decide(0, [plan(D[0], "SIM-A")])
                self.settle(0, saved, actions=actions)
                self.bars = {"SIM-A": whole}
                doc = self.build()
                self.assertEqual((doc["completed"], doc["active"], doc["unclear"], doc["other"][0]["why"]), ([], [], 1, next(iter(self.j.records()[-1]["event"]["entered"].values()))["reason"]))
                self.assertIn("1 trade has no clear result", "".join(Words(tv.page(doc)).words))

    def test_a_saved_split_also_counts_for_a_trade_that_is_not_settled(self):
        self.begin()
        self.decide(0, [plan(D[0], "SIM-A")])
        self.decide(1, [plan(D[1], "SIM-A")])
        self.bars = {"SIM-A": [bar("SIM-A", D[1], 100, 103, 99, 101), bar("SIM-A", D[2], 100, 103, 99, 101)]}
        self.settle(0, self.bars["SIM-A"], actions=[("SIM-A", D[2])])
        doc = self.build()
        self.assertEqual((doc["active"], doc["completed"], doc["unclear"]), ([], [], 2))

    def test_no_later_price_and_no_real_journal(self):
        self.book()
        with self.assertRaisesRegex(ValueError, "later session"):
            tv.build(self.j, dict(self.bars, X=[bar("SIM-A", D[2], 1, 1, 1, 1)]), self.now)
        for size in (0, 1.5, "1000", 10**7):
            with self.subTest(size=size), self.assertRaisesRegex(ValueError, "whole US dollars"):
                self.build(size=size)
        records = self.j.records()
        records[0]["event"]["stage"] = "forward"
        with patch.object(self.j, "records", return_value=records), self.assertRaisesRegex(ValueError, "invented data only"):
            self.build()
        doc = self.build()
        for change in (dict(invented=False), dict(schema="other")):
            with self.assertRaisesRegex(ValueError, "Only an invented"):
                tv.page(dict(doc, **change))

    def test_the_page_only_shows(self):
        doc = self.book()
        doc["opportunities"][0]["reason"] = "<script>alert(1)</script>"
        text = tv.page(json.loads(json.dumps(doc)))
        page = Words(text)
        self.assertNotIn("<script>alert", text)
        self.assertEqual(sum(t == "script" for t, _ in page.tags), 1)
        self.assertFalse({t for t, _ in page.tags} & {"a", "form", "iframe", "img", "link", "input", "object"})
        self.assertFalse(re.search(r"https?:|fetch|XMLHttp|WebSocket|localStorage|import\(", text))
        self.assertIn("default-src 'none'", text)
        for word in (tv.LABEL, "Active (2)", "Completed", "Opportunities (4)", "Journal by date", "No limit", "−$1,000.50", "Skip", "No room", "Too late"):
            self.assertIn(word, "".join(page.words))
        self.assertNotIn("Score below the limit", text)                        # A trade that was skipped before today was never made.

    def test_every_filter_has_its_own_true_total(self):
        text = tv.page(self.book())
        shown = lambda side: re.search(rf'<dl class=facts data-sum=1 data-side="{side}"><div><dt>Open result now</dt><dd class="\w*">([^<]+)<', text)[1]
        self.assertEqual([shown(s) for s in ("both", "long", "short")], ["−$12.13", "+$18.89", "−$31.02"])

    def test_a_missed_session_is_said(self):
        self.begin()
        self.now, self.bars = tv.journal.next_open(sessions.DAYS[sessions.DAYS.index(tv.date.fromisoformat(D[0]))]), {}
        self.j.miss("Off")
        self.now += timedelta(hours=8)
        self.assertIn("No decision was saved on 3 Mar 2025", "".join(Words(tv.page(self.build())).words))

    def test_the_demo_shows_both_sides_and_replaces_nothing(self):
        out, path = io.StringIO(), self.base/"page.html"
        with redirect_stdout(out), redirect_stderr(out):
            self.assertEqual((tv.main(["--demo", str(path)]), tv.main(["--demo", str(path)])), (0, 1))
        self.assertIn("Nothing shown", out.getvalue())
        doc = tv.build(*tv.invented(self.base/"demo"))
        for rows in (doc["active"], [r for r in doc["completed"] if r["closed"] == doc["today"]], doc["opportunities"]):
            self.assertEqual({r["side"] for r in rows}, {"long", "short"})


if __name__ == "__main__":
    unittest.main()

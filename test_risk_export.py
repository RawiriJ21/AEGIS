"""Frozen decisions for a future risk engine: complete, dated, and never with a result inside. Invented journals only."""
import contextlib
from copy import deepcopy
from datetime import date, timedelta
from fractions import Fraction as F
from functools import lru_cache
import io
import json
from math import ceil, sqrt
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import risk_export as ex
import sessions
import shadow_journal as sj
import swing_adapter as swing
from test_shadow_journal import Case, D, UNIVERSE, at, bar, made, plan


def who(issuer="Invented A", **more):
    return dict(dict(issuer=issuer, currency="USD", source="Invented register", effective="2024-01-02", available="2024-01-03T00:00:00+00:00"), **more)


NAMES = {k: [who(f"Invented {k[-1]}")] for k in UNIVERSE}


@lru_cache(None)
def swings():
    with TemporaryDirectory() as folder:
        prices = swing.invented(3, "2025-02-03", 60)
        book = swing.rehearse(Path(folder), 3, bars=prices, labels={k: "Invented sector" for k in prices})
        before = [r["digest"] for r in book.records()]
        doc = ex.export(book, {k: [who(f"{k} invented")] for k in prices})
        return doc, prices, before == [r["digest"] for r in book.records()]


class Whole(unittest.TestCase):
    def test_every_verdict_of_every_session_is_there(self):
        doc, prices, same = swings()
        self.assertTrue(same)
        self.assertEqual((len(doc["days"]), doc["supported"], doc["stage"]), (60, True, "generated"))
        for d in doc["days"]:
            self.assertEqual(sorted([o["security"] for o in d["long"]+d["short"]]+[x["security"] for x in d["none"]]), sorted(prices))
            self.assertEqual({o["side"] for o in d["short"]} | {"short"}, {"short"})
            self.assertEqual(d["no_trade"], not any(o["verdict"] == "accepted" for o in d["long"]+d["short"]))
        self.assertTrue(any(d["no_trade"] for d in doc["days"]) and any(d["short"] for d in doc["days"]))

    def test_the_numbers_come_from_the_prices_of_that_evening(self):
        doc, prices, _ = swings()
        d, o = next((d, o) for d in doc["days"] for o in d["long"])
        rows = [b for b in prices[o["security"]] if b[0] <= d["session"]][-61:]
        money = sorted(F(b[4]*b[5], 100) for b in rows[1:])
        moves = [b[4]/a[4]-1 for a, b in zip(rows, rows[1:])][-20:]
        mean = sum(moves)/20
        wide = sum(max(b[2]-b[3], abs(b[2]-a[4]), abs(b[3]-a[4])) for a, b in zip(rows[-15:], rows[-14:]))/14/rows[-1][4]
        self.assertEqual((F(o["history"]["volume"]), o["history"]["vol_bp"]), ((money[29]+money[30])/2, ceil(10000*max(sqrt(sum((x-mean)**2 for x in moves)/19), wide))))
        self.assertEqual(o["history"]["closes"], [[b[0], b[4]] for b in rows])

    def test_nothing_known_later_reaches_a_decision(self):
        doc, _, _ = swings()
        for d in doc["days"]:
            self.assertLess(d["saved"], sj.next_open(date.fromisoformat(d["session"])).isoformat())
            for o in d["long"]+d["short"]:
                self.assertEqual(o["history"]["closes"][-1][0], d["session"])
                self.assertTrue(all(x["available"] <= o["plan"]["decided"] for x in (o["identity"], o["sector"], *d["available"])))
        self.assertFalse({"outcome", "result", "exit", "net"} & set(ex.encode(doc["days"]).replace('"', " ").split()))

    def test_only_accepted_longs_reach_an_account(self):
        doc, _, _ = swings()
        got = {d["session"]: ex.offers(doc, d["session"]) for d in doc["days"]}
        keys = {x["key"] for ready, _ in got.values() for x in ready}
        self.assertEqual(keys, {o["candidate"] for d in doc["days"] for o in d["long"] if o["verdict"] == "accepted"})
        self.assertGreater(len(keys), 5)
        self.assertEqual([r for _, r in got.values() if r], [])
        self.assertFalse(any(set(x) & {"outcome", "result", "reaction", "peers", "probability", "confidence", "shares"} for ready, _ in got.values() for x in ready))

    def test_a_result_counts_from_the_moment_it_was_saved(self):
        doc, _, _ = swings()
        first = next(r for r in doc["results"] if not r["hypothetical"])
        just = (ex._when(first["saved"], "x")-timedelta(seconds=1)).isoformat()
        self.assertEqual((ex.known_results(doc, just), first["candidate"] in ex.known_results(doc, first["saved"])), ({}, True))
        self.assertTrue({r["candidate"] for r in doc["results"] if r["hypothetical"]}.isdisjoint(ex.known_results(doc, "2030-01-01T00:00:00+00:00")))

    def test_a_changed_document_is_refused(self):
        doc = deepcopy(swings()[0])
        doc["days"][3]["regime"] = "falling"
        for bad in (doc, {k: v for k, v in swings()[0].items() if k != "results"}, dict(swings()[0], stage="real"), None, []):
            with self.assertRaisesRegex(ValueError, "unchanged export"):
                ex.check(bad)

    def test_the_demo_promises_nothing(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            ex.main(["--demo"])
        self.assertIn("INVENTED DATA", out.getvalue())
        self.assertIn("No size, probability or order", out.getvalue())


class Missing(Case):
    def one(self, names=NAMES, plans=None, **more):
        self.begin()
        self.decide(0, plans or [plan(D[0], "SIM-A")], **more)
        return ex.export(self.j, names)

    def test_what_is_not_known_is_named_and_blocks(self):
        doc = self.one({})
        o = doc["days"][0]["long"][0]
        self.assertEqual((o["identity"], o["sector"], o["history"]), (None, None, None))
        self.assertEqual(o["missing"], ["No issuer was known at the decision", "No sector was known at the decision", "The journal holds no daily prices for this decision", "No entry zone"])
        self.assertEqual(ex.offers(doc, D[0]), ([], [dict(candidate=o["candidate"], missing=o["missing"])]))
        with self.assertRaisesRegex(ValueError, "has no"):
            ex.offers(doc, D[1])

    def test_an_identity_counts_only_from_when_it_was_known(self):
        decided = at(D[0], 50)
        for name, versions, issuer, later in (("on time", [who(available=decided.isoformat())], "Invented A", 0), ("too late", [who(available=(decided+timedelta(seconds=1)).isoformat())], None, 1), ("not yet valid", [who(effective=D[1])], None, 0),
                                              ("corrected later", [who(), who("New name", effective=D[0], available=(decided+timedelta(days=9)).isoformat())], "Invented A", 1), ("renamed before", [who(), who("New name", effective=D[0])], "New name", 0)):
            with self.subTest(name):
                self.setUp()
                doc = self.one({"SIM-A": versions})
                got = doc["days"][0]["long"][0]["identity"]
                self.assertEqual((got and got["issuer"], len(doc["corrections"])), (issuer, later))

    def test_a_sector_keeps_the_day_and_moment_of_its_list(self):
        known = made(D[0])["available"]+[dict(source="Sector list", covers="2025-02-28", available="2025-03-01T09:00:00+00:00", sha256="c"*64)]
        doc = self.one(available=known, peers=dict(source="Sector list", labels={k: ["Chips", None] for k in UNIVERSE}))
        self.assertEqual(doc["days"][0]["long"][0]["sector"], dict(label="Chips", source="Sector list", covers="2025-02-28", available="2025-03-01T09:00:00+00:00"))

    def test_a_journal_that_does_not_repeat_is_not_exported(self):
        self.begin()
        with patch.object(sj.Journal, "verify", side_effect=ValueError("does not follow from its inputs")), self.assertRaisesRegex(ValueError, "does not follow"):
            ex.export(self.j, NAMES)

    def test_odd_identities_are_refused(self):
        self.begin()
        for names in ({"A": [who()], "B": [who("INVENTED A")]}, {"A": [who(" x")]}, {"A": [who(available="2024-01-03T00:00:00")]}, {"A": [who(), who("Other")]}, {"A": [dict(issuer="x")]}, {"A": [who(currency=None)]}):
            with self.assertRaises(ValueError):
                ex.export(self.j, names)
        self.assertEqual(ex.export(self.j, {"A": [who()], "B": [who()]})["days"], [])     # Two share classes of one issuer.

    def test_another_currency_and_another_score_block(self):
        doc = self.one({"SIM-A": [who(currency="NZD")]}, [plan(D[0], "SIM-A", score=5.5)])
        self.assertLessEqual({"Not in USD", "The score is not a whole number from 0 to 100"}, set(doc["days"][0]["long"][0]["missing"]))

    def test_a_missed_day_a_changed_list_and_a_split_are_not_supported_yet(self):
        self.month()
        kinds = lambda doc: [x["kind"] for x in doc["unsupported"]]
        doc = ex.export(self.j, NAMES)
        self.assertEqual((kinds(doc), [d["status"] for d in doc["days"]]), (["missed session"], ["decided", "decided", "missed", "decided", "decided"]))
        with self.assertRaisesRegex(ValueError, "missed session"):
            ex.offers(doc, D[0])
        self.setUp()
        self.begin()
        self.decide(0, [plan(D[0], "SIM-A")])
        rest = {k: ["no setup", "x"] for k in UNIVERSE[:3]}
        self.now = at(D[1])
        self.j.decide({}, lambda f, now: made(D[1], universe=UNIVERSE[:3], passed=rest, changes={"SIM-D": "Delisted"}))
        self.settle(0, [bar("SIM-A", D[1], 100, 104, 99, 103), bar("SIM-A", D[2], 50, 52, 49, 51)], actions=[("SIM-A", D[2])])
        self.assertEqual(kinds(ex.export(self.j, NAMES)), ["universe changed", "corporate action"])

    def test_corrections_keep_both_versions(self):
        self.begin()
        self.decide(0, [plan(D[0], "SIM-A", target="120"), plan(D[0], "SIM-B", "abstain", "short"), plan(D[0], "SIM-C", "capacity")])
        bars = [bar("SIM-A", D[1], 100, 104, 99, 103), bar("SIM-B", D[1], 100, 101, 89, 91), bar("SIM-B", D[2], 91, 92, 90, 91)]
        self.settle(0, bars)
        self.now += timedelta(hours=1)
        self.j.settle(D[0], [*bars, bar("SIM-A", D[2], 103, 105, 102, 104)], actions=[], evidence=dict(source="Invented daily bars", available=self.now.isoformat()))
        doc = ex.export(self.j, NAMES)
        fixed, = doc["corrections"]
        self.assertEqual((fixed["kind"], fixed["before"]["result"], fixed["after"]["result"]), ("result completed", "unknown", "traded"))
        day = doc["days"][0]
        self.assertEqual(([o["verdict"] for o in day["long"]], [o["verdict"] for o in day["short"]]), (["accepted", "no place"], ["rejected"]))
        self.assertEqual(ex.known_results(doc, doc["results"][0]["saved"])[fixed["candidate"]]["result"], "unknown")
        self.assertEqual(ex.known_results(doc, self.now.isoformat())[fixed["candidate"]]["result"], "traded")

    def test_prices_with_a_hole_or_a_jump_give_no_history(self):
        doc, prices, _ = swings()
        day = doc["days"][30]["session"]
        good = {"record": {"bars": {"AMD": [b for b in prices["AMD"] if b[0] <= day]}}}
        self.assertIsNone(ex._history(good, "AMD", day)[1])
        self.assertEqual(ex._history({"record": {"bars": {"AMD": prices["AMD"]}}}, "AMD", day), ex._history(good, "AMD", day))      # Later days are never looked at.
        rows = good["record"]["bars"]["AMD"]
        half = [b if n < len(rows)-9 else [b[0], *(x//2 for x in b[1:5]), b[5]] for n, b in enumerate(rows)]
        for name, bars, words in (("hole", rows[:-5]+rows[-4:], "complete sessions"), ("short", rows[-60:], "complete sessions"), ("split", half, "25%"), ("no volume", rows[:-1]+[[*rows[-1][:5], 0]], "missing"), ("none", [], "complete sessions")):
            with self.subTest(name):
                past, why = ex._history({"record": {"bars": {"AMD": bars}}}, "AMD", day)
                self.assertIsNone(past)
                self.assertIn(words, why)


if __name__ == "__main__":
    unittest.main()

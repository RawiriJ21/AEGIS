"""Sector and market reaction, frozen before any result, and one length for every trade. Hand examples on invented bars."""
from pathlib import Path
import random
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import peer_facts as pf
import sessions
import shadow_audit
import shadow_journal as sj
import swing_adapter as swing
from test_shadow_journal import Case, D, UNIVERSE, at, bar, made, plan
from test_swing_adapter import START, bars, facts

LABELS = {"SIM-A": ["Chips", 2.0], "SIM-B": ["Chips", 0.5], "SIM-C": ["Banks", 1.0], "SIM-D": [None, 1.0]}
SOURCE = "Invented daily bars"


def peers(**change):                                         # D reacts to the market in a known way, but nobody knows its sector.
    return dict(source=SOURCE, labels=dict(LABELS, **change))


class Saved(Case):
    def test_sectors_are_frozen_with_the_decision_and_repeat(self):
        self.begin()
        self.decide(0, [plan(D[0], "SIM-A")], peers=peers())
        self.decide(1)
        first, second = (r["event"] for r in self.j.records()[1:])
        self.assertEqual((first["peers"], "peers" in second), (peers(), False))      # A journal without sectors reads as before.
        self.assertEqual(self.j.verify()["records"], 3)

    def test_odd_labels_are_refused_and_nothing_is_saved(self):
        self.begin()
        without = {k: v for k, v in LABELS.items() if k != "SIM-B"}
        cases = [(dict(peers(), source="Another list"), "one of the inputs"), (dict(source=SOURCE), "one of the inputs"), (dict(peers(), more=1), "one of the inputs"), (None, "one of the inputs"),
                 (dict(source=SOURCE, labels=without), "every share"), (peers(OTHER=["Chips", 1.0]), "every share"), (peers(**{"SIM-C": ["chips", 1.0]}), "two ways"), (peers(**{"SIM-C": ["Banks"]}), "expected")]
        cases += [(peers(**{"SIM-C": [x, 1.0]}), "name of a sector") for x in ("", " Banks", "Two  spaces", "Unknown", "N/A", "Other", "x"*61, 5, "a\nb")]
        cases += [(peers(**{"SIM-C": ["Banks", x]}), "between -5 and 5") for x in (1, True, "1.0", 5.1, -5.1)]
        for n, (value, words) in enumerate(cases):
            self.now = at(D[0])
            with self.subTest(n), self.assertRaisesRegex(ValueError, words):
                self.j.decide({}, lambda f, now: made(D[0], [plan(D[0], "SIM-A")], peers=value))
        self.now = at(D[0])
        with self.assertRaisesRegex(ValueError, "next session to record"):
            self.j.decide({}, lambda f, now: made(D[0], [plan(D[0], "SIM-A")], other=1))
        self.assertEqual(len(self.j.records()), 1)


class Compared(Case):
    MARKET = {D[1]: ("400", "404"), D[2]: ("404", "408")}        # Up 2% from the first open to the last close.

    def two(self, **more):
        """A reaches its target on the first day and falls back. B is skipped and rises slowly. Both enter at 100."""
        self.begin()
        self.decide(0, [plan(D[0], "SIM-A", score=8), plan(D[0], "SIM-B", "abstain", score=3), plan(D[0], "SIM-C", side="short"), plan(D[0], "SIM-D")], **dict(dict(peers=peers()), **more))

    def bars(self):
        return [bar("SIM-A", D[1], 100, 111, 99, 108), bar("SIM-A", D[2], 108, 109, 103, 104), bar("SIM-B", D[1], 100, 102, 99, 101), bar("SIM-B", D[2], 101, 104, 100, 103),
                bar("SIM-C", D[1], 100, 101, 98, 99, carry="0.01"), bar("SIM-C", D[2], 99, 100, 96, 97, carry="0.02"), bar("SIM-D", D[1], 100, 111, 99, 108), bar("SIM-D", D[2], 108, 109, 107, 108)]

    def test_same_length_and_without_the_market_by_hand(self):
        self.two()
        self.settle(0, self.bars())
        rows, left = pf.rows(self.j, self.MARKET)
        got = {r["share"]: r for r in rows}
        # 5 bp on each leg at its own price. A rose 4%, not the 10% of its target. The market did 2%, so A owes it 400 bp and B 100.
        self.assertAlmostEqual(got["SIM-A"]["result"], 400-5*2.04-2*200)
        self.assertAlmostEqual(got["SIM-B"]["result"], 300-5*2.03-0.5*200)
        self.assertAlmostEqual(got["SIM-C"]["result"], 300-5*1.97-3+200)             # A short gains what the market cost it.
        self.assertEqual({k: got["SIM-A"][k] for k in ("day", "side", "sector", "score", "taken")}, dict(day=0, side="long", sector="Chips", score=8, taken=True))
        self.assertNotIn("SIM-D", got)
        self.assertEqual((got["SIM-B"]["taken"], got["SIM-C"]["side"], left), (False, "short", {"no sector": 1}))
        control = {r["security_id"]: r["cases"]["baseline"]["paired"]["control_net"] for r in shadow_audit.exits(self.j)[0]["rows"]}
        self.assertAlmostEqual(control["SIM-A"], got["SIM-A"]["result"]+400, places=5)     # The exit report calls the same path its control.

    def test_the_market_alone_moves_nothing(self):
        """Two shares that only follow the market. One leaves at its target on the first day, the other stays. Neither is better."""
        self.begin()
        self.decide(0, [plan(D[0], "SIM-A", score=8, target="105"), plan(D[0], "SIM-B", "abstain", score=3, target="130")], peers=peers(**{"SIM-A": ["Chips", 1.0], "SIM-B": ["Chips", 1.0]}))
        same = [(D[1], 100, 106, 100, 106), (D[2], 106, 112, 106, 112)]
        self.settle(0, [bar(k, *x) for k in ("SIM-A", "SIM-B") for x in same])
        rows, _ = pf.rows(self.j, {D[1]: ("500", "530"), D[2]: ("530", "560")})
        self.assertAlmostEqual(rows[0]["result"], rows[1]["result"])
        self.assertAlmostEqual(rows[0]["result"], -5*2.12)

    def test_both_levels_on_one_day_do_not_hide_the_full_length(self):
        self.two()
        found = self.bars()
        found[0] = bar("SIM-A", D[1], 100, 111, 94, 108)
        self.settle(0, found)
        self.assertEqual({r["decision"]["security_id"]: r["outcome"]["result"] for r in self.j.ledger()[0].rows() if r["decision"]["action"] == "enter"}["SIM-A"], "unknown")
        self.assertAlmostEqual({r["share"]: r["result"] for r in pf.rows(self.j, self.MARKET)[0]}["SIM-A"], -5*2.04)

    def test_only_a_proven_release_brings_a_large_move_in(self):
        for source, known in (("Another exchange feed", True), ("Inv\u00e9nted daily bars", False)):
            with self.subTest(ascii(source)):
                self.setUp()
                self.two()
                found = self.bars()
                self.settle(0, [found[0], bar("SIM-A", D[2], 135, 136, 134, 135), *found[2:]])
                seen = self.now.isoformat()
                with patch.object(sj, "unproven", lambda *a: None):                         # As an older version saved it.
                    self.j.release(dict(session=D[0], security_id="SIM-A", day=D[2], second=dict(source=source, previous_close="108", open="135", seen=seen), actions=dict(source="Company notices", covers=D[2], found="none", seen=seen), by="Rawiri"))
                self.assertEqual({r["share"]: r["result"] for r in pf.rows(self.j, self.MARKET)[0]}["SIM-A"] is not None, known)

    def test_what_is_not_known_stays_unknown(self):
        for name, change, actions in (("split after the exit", None, [("SIM-A", D[2])]), ("missing after the exit", [], []), ("jump after the exit", [bar("SIM-A", D[2], 135, 136, 134, 135)], [])):
            with self.subTest(name):
                self.setUp()
                self.two()
                found = self.bars()
                self.settle(0, found if change is None else [found[0], *change, *found[2:]], actions=actions)
                got = {r["share"]: r["result"] for r in pf.rows(self.j, self.MARKET)[0]}
                self.assertEqual((got["SIM-A"], got["SIM-B"] is None), (None, False))

    def test_everything_left_out_is_counted(self):
        self.begin()
        self.decide(0, [plan(D[0], "SIM-A"), plan(D[0], "SIM-B", "capacity"), plan(D[0], "SIM-C"), plan(D[0], "SIM-D")], peers=peers(**{"SIM-C": ["Banks", None]}))
        self.decide(1, [plan(D[1], "SIM-A")], peers=peers())
        found = [b for b in self.bars() if b.security_id != "SIM-B"]
        self.settle(0, [bar("SIM-A", D[1], 111, 112, 110, 111), *found[1:]])
        self.assertEqual(pf.rows(self.j, self.MARKET), ([], {"not entered": 1, "no place": 1, "no market reaction": 1, "no sector": 1, "still waiting": 1}))
        with self.assertRaisesRegex(ValueError, "empty"):
            pf.rows(sj.Journal(self.base/"new", self.base/"other", lambda: self.now), {})

    def test_without_sectors_or_market_there_is_no_comparison(self):
        self.two(peers=peers())
        self.settle(0, self.bars())
        for market in ({}, {D[1]: ("400", "404")}):
            with self.subTest(len(market)), self.assertRaisesRegex(ValueError, "missing"):
                pf.rows(self.j, market)
        self.setUp()
        self.begin()
        self.decide(0, [plan(D[0], "SIM-A")])
        self.settle(0, self.bars()[:2])
        self.assertEqual(pf.rows(self.j, self.MARKET), ([], {"no sector": 1}))


class Reaction(unittest.TestCase):
    def path(self, beta, n=200, noise=0.0, seed=1):
        rng, spy, share = random.Random(seed), [40000.0], [10000.0]
        for _ in range(n):
            m = rng.gauss(0, 0.01)
            spy.append(spy[-1]*(1+m))
            share.append(share[-1]*(1+beta*m+rng.gauss(0, noise)))
        days = [str(d) for d in sessions.DAYS[-600:-600+n+1]]
        return [[d, c] for d, c in zip(days, share)], [[d, c] for d, c in zip(days, spy)]

    def test_a_known_reaction_is_found(self):
        for beta in (-0.5, 0, 1, 1.7):
            with self.subTest(beta):
                self.assertAlmostEqual(pf.reaction(*self.path(beta)), beta, places=3)
        self.assertAlmostEqual(pf.reaction(*self.path(1.3, 500, 0.01)), 1.3, delta=0.15)

    def test_too_little_or_a_possible_split_gives_none(self):
        own, spy = self.path(1.0)
        self.assertEqual((pf.reaction(own[-121:], spy) is None, pf.reaction(own[-120:], spy), pf.reaction([], spy)), (False, None, None))
        self.assertIsNone(pf.reaction([[d, c if n < 100 else c/2] for n, (d, c) in enumerate(own)], spy))
        self.assertIsNone(pf.reaction(own, [[d, 40000] for d, _ in spy]))
        self.assertIsNone(pf.reaction([b for n, b in enumerate(own) if n % 2], spy))        # A day in between is missing, so no daily move is known.


class Adapter(unittest.TestCase):
    def test_a_change_in_these_facts_is_another_strategy(self):
        real, before = Path.read_bytes, swing.code()
        with patch.object(Path, "read_bytes", lambda path: real(path)+(b"#" if path.name == "peer_facts.py" else b"")):
            self.assertNotEqual(swing.code(), before)

    def given(self, n=20, **change):
        known, now = facts(bars(), n)
        day = known["session"]
        closes = {k: [[b[0], b[4]] for b in v if b[0] <= day][-swing.CLOSES:] for k, v in bars().items()}
        return known, now, dict(dict(source="Sector list, invented", covers=day, available=known["record"]["started"], labels={k: "Chips" for k in closes if k != "AAPL"}, closes=closes), **change)

    def test_sectors_change_no_decision_and_reactions_are_numbers(self):
        known, now, s = self.given()
        plain, rich = swing.adapter(known, now), swing.adapter(dict(known, sectors=s), now)
        self.assertEqual({k: v for k, v in rich.items() if k not in ("peers", "available")}, {k: v for k, v in plain.items() if k != "available"})
        self.assertEqual((rich["available"][:-1], rich["available"][-1]["source"], rich["peers"]["source"], "peers" in plain), (plain["available"], s["source"], s["source"], False))
        labels = rich["peers"]["labels"]
        self.assertEqual((set(labels), labels["AAPL"][0], labels["SPY"]), (set(plain["universe"]), None, ["Chips", 1.0]))
        for name, (_, beta) in labels.items():               # The invented shares all follow their market one for one.
            with self.subTest(name):
                self.assertAlmostEqual(beta, 1, delta=0.5)
        pf.check(rich["peers"], rich["universe"], {a["source"] for a in rich["available"]})

    def test_later_closes_are_refused_and_a_disagreement_says_nothing(self):
        known, now, s = self.given()
        later = dict(s["closes"], AMD=[*s["closes"]["AMD"], [str(sessions.DAYS[START+21]), 1]])
        with self.assertRaisesRegex(ValueError, "later session"):
            swing.adapter(dict(known, sectors=dict(s, closes=later)), now)
        split = dict(s["closes"], AMD=[[d, c//2] for d, c in s["closes"]["AMD"]], JPM=[])          # Adjusted for a split on one side only.
        labels = swing.adapter(dict(known, sectors=dict(s, closes=split)), now)["peers"]["labels"]
        self.assertEqual((labels["AMD"], labels["JPM"], labels["CLF"][1] is None), (["Chips", None], ["Chips", None], False))

    def test_from_the_first_decision_to_comparable_rows(self):
        with TemporaryDirectory() as folder:
            prices = swing.invented(3, "2025-02-03", 60)
            book = swing.rehearse(Path(folder), 3, bars=prices, labels={k: "One" for k in prices})
            swing.verify(book)
            rows, left = pf.rows(book, {b[0]: (swing.usd(b[1]), swing.usd(b[4])) for b in prices["SPY"]})
            entered = sum(r["outcome"]["result"] != "no_entry" for r in book.ledger()[0].rows() if r["decision"]["action"] == "enter")+sum(o["result"] != "no_entry" for o in book.ledger()[0].shadows().values())
            self.assertGreater(len(rows), 0)
            self.assertEqual((len(rows), set(left)), (entered, {"not entered"}))
            self.assertFalse(any(r["result"] is None for r in rows))


if __name__ == "__main__":
    unittest.main()

"""Stable IDs for shares. Every company, number and ticker here is invented."""
from contextlib import redirect_stdout
from datetime import datetime, timedelta, timezone
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import company_ids as ids
import paper_dryrun as dry
import paper_inputs as pi
import stock_list
from test_paper_dryrun import sec_file

NOW = datetime(2025, 12, 31, 23, tzinfo=timezone.utc)


def raw(*rows, **change):
    return json.dumps(dict(dict(fields=ids.FIELDS, data=[[*r, "Nasdaq"] for r in rows]), **change)).encode()


def listing(symbol, name, **change):
    return dict(dict(id="SYMBOL-"+symbol, symbol=symbol, name=name, issuer=stock_list.CLASS.sub("", name).strip(), kind="unknown",
                     likely=stock_list.classify(name, False)[0], evidence="", checked=None), **change)


def match(rows, *owners, captured=NOW, as_of=NOW):
    return ids.identify(rows, ids.read(raw(*owners), captured), as_of)


class Files(unittest.TestCase):
    def test_a_good_file(self):
        got = ids.read(raw((9000001, "Alpha Inc.", "AAA"), (9000001, "Alpha Inc.", "AAA-B")), NOW)
        self.assertEqual(got.owners, {"AAA": {(9000001, "Alpha Inc.")}, "AAA-B": {(9000001, "Alpha Inc.")}})

    def test_bad_files_are_refused_whole(self):
        good = (9000001, "Alpha Inc.", "AAA")
        for bad in (b"", b"{", b"[]", raw(), raw(good, fields=["cik", "ticker", "name", "exchange"]), raw(good, extra=1), raw(good, ("9000002", "B", "BBB")),
                    raw(good, (0, "B", "BBB")), raw(good, (True, "B", "BBB")), raw(good, (10**10, "B", "BBB")), raw(good, (9000002, " ", "BBB")),
                    raw(good, (9000002, "B\u0007", "BBB")), raw(good, (9000002, "B", "bbb")), raw(good, (9000002, "B", None)),
                    raw(good, data=[[9000002, "B", "BBB"]]), raw(good, data={"0": 1}), b"\xff"):
            with self.subTest(bad=bad), self.assertRaisesRegex(ValueError, "Nothing was used"):
                ids.read(bad, NOW)
        for when in (None, "2025-12-31", datetime(2025, 12, 31)):
            with self.subTest(when=when), self.assertRaisesRegex(ValueError, "exact time"):
                ids.read(raw(good), when)


class Matching(unittest.TestCase):
    def test_issuer_and_share_class_are_separate(self):
        rows, bad = match([listing("DUOA", "Duo Co. Class A Common Stock"), listing("DUOB", "Duo Co. Class B Common Stock"), listing("DUO.C", "Duo Co. Common Stock"),
                           listing("ONE", "One Corp. - Common Stock")],
                          (9000001, "DUO CO /DE/", "DUOA"), (9000001, "DUO CO /DE/", "DUOB"), (9000001, "DUO CO /DE/", "DUO-C"), (9000002, "One Corporation", "ONE"))
        self.assertEqual(([r["id"] for r in rows], bad), (["CIK-9000001-COMMON-A", "CIK-9000001-COMMON-B", "CIK-9000001-COMMON-C", "CIK-9000002-COMMON"], {}))
        self.assertEqual(len({r["issuer"] for r in rows[:3]}), 1)          # One company, so exposure can be added up.
        self.assertNotEqual(rows[0]["issuer"], rows[3]["issuer"])

    def test_names_match_only_on_the_words_that_matter(self):
        for ours, theirs, same in (("Alpha Beta Inc.", "ALPHA BETA CORP", True), ("O'Hara & Sons Co.", "OHARA AND SONS CO", True), ("The Gamma Company", "Gamma Co", True),
                                   ("U.S. Metals Inc.", "US METALS INC /NV", True), ("Alpha Beta Inc.", "Alpha Inc.", False), ("Alpha Inc.", "Alpha Beta Inc.", False),
                                   ("Beta Alpha Inc.", "Alpha Beta Inc.", False), ("The Company", "Co Inc", False)):
            with self.subTest(ours=ours, theirs=theirs):
                rows, bad = match([listing("AAA", ours+" Common Stock", issuer=ours)], (9000001, theirs, "AAA"))
                self.assertEqual((rows[0]["id"] == "CIK-9000001-COMMON", not bad), (same, same))

    def test_doubt_leaves_a_share_unidentified(self):
        one, alpha = listing("AAA", "Alpha Inc. Common Stock"), (9000001, "Alpha Inc.", "AAA")
        cases = (([one], [(9000001, "Alpha Inc.", "ZZZ")], {}, "no company"), ([one], [alpha, (9000002, "Alpha Inc.", "AAA")], {}, "more than one company"),
                 ([one], [(9000001, "Renamed Inc.", "AAA")], {}, "names differ"),
                 ([one], [alpha], dict(captured=NOW-timedelta(days=101)), "close enough"), ([one], [alpha], dict(captured=NOW+timedelta(hours=25)), "close enough"),
                 ([listing("AAA.B", "Alpha Inc. Class A Common Stock")], [(9000001, "Alpha Inc.", "AAA-B")], {}, "different share classes"),
                 ([dict(one, id="CIK-9000007-COMMON")], [alpha], {}, "another ID"),
                 ([dict(one, id="CIK-9000001-COMMON")], [(9000001, "Renamed Inc.", "AAA")], {}, "names differ"))
        for rows, owners, when, text in cases:
            with self.subTest(text=text):
                got, bad = match(rows, *owners, **when)
                self.assertIn(text, bad[rows[0]["symbol"]])
                self.assertEqual(got[0]["id"], "SYMBOL-"+rows[0]["symbol"])
        for when in (dict(captured=NOW-timedelta(days=100)), dict(captured=NOW+timedelta(hours=24))):
            self.assertEqual(match([one], alpha, **when)[1], {})
        for when in (None, NOW.date(), NOW.replace(tzinfo=None)):
            with self.assertRaisesRegex(ValueError, "exact time"):
                match([one], alpha, as_of=when)

    def test_two_listings_of_one_class_stay_unidentified(self):
        rows, bad = match([listing("AAA", "Alpha Inc. Common Stock"), listing("AAB", "Alpha Inc. Common Stock")], (9000001, "Alpha Inc.", "AAA"), (9000001, "Alpha Inc.", "AAB"))
        self.assertEqual(([r["id"] for r in rows], len(bad)), (["SYMBOL-AAA", "SYMBOL-AAB"], 2))

    def test_other_securities_never_get_a_common_id(self):
        names = ("Alpha Inc. Class A Preferred Stock", "Alpha Inc. Warrants", "Alpha Inc. Units", "Alpha Inc. American Depositary Shares", "Alpha Inc. Class A Shares")
        rows, bad = match([listing(f"AA{i}".translate(str.maketrans("01234", "VWXYZ")), n) for i, n in enumerate(names)],
                          *[(9000001, "Alpha Inc.", "AA"+c) for c in "VWXYZ"])
        self.assertEqual(({r["id"][:7] for r in rows}, bad), ({"SYMBOL-"}, {}))

    def test_an_id_is_not_proof_of_type(self):
        rows, _ = match([listing("AAA", "Alpha Inc. Common Stock")], (9000001, "Alpha Inc.", "AAA"))
        self.assertEqual((rows[0]["kind"], rows[0]["evidence"], pi.proven(rows[0], NOW)), ("unknown", "", "unknown"))
        typed = listing("AAA", "Alpha Inc. Common Stock", kind="common", evidence="invented type list", checked="2025-12-31")
        self.assertEqual(pi.proven(typed, NOW), "unknown")                  # Type without a company is not enough either.
        rows, _ = match([typed], (9000001, "Alpha Inc.", "AAA"), captured=NOW-timedelta(days=9))
        self.assertEqual((pi.proven(rows[0], NOW), rows[0]["checked"]), ("common", "2025-12-22"))
        self.assertIn("saved 2025-12-22", rows[0]["evidence"])

    def test_a_note_cannot_change_the_company(self):
        rows, _ = match([listing("AAA", "Alpha Inc. Common Stock")], (9000001, "Alpha Inc.", "AAA"))
        note = dict(kind="common", listed=None, evidence="invented", checked="2025-12-31", name="Alpha", id="CIK-9000001-COMMON")
        for key, kind in ((note["id"], "common"), (None, "common"), ("CIK-9000002-COMMON", "unknown")):
            got, _ = stock_list.apply_notes(rows, {"AAA": dict(note, id=key)}, NOW)
            self.assertEqual(got[0]["kind"], kind)


class Changes(unittest.TestCase):
    A, B = "CIK-1-COMMON", "CIK-2-COMMON"

    def test_new_ticker_reused_ticker_and_new_label(self):
        got = ids.compare({self.A: "AAA", self.B: "BBB", "CIK-3-COMMON-A": "CCC", "CIK-4-COMMON": "DDD"},
                          {self.A: "NEW", "CIK-9-COMMON": "AAA", self.B: "BBB", "CIK-3-COMMON": "CCC", "CIK-5-COMMON": "EEE"})
        self.assertEqual(got, dict(renamed={self.A: ("AAA", "NEW")}, reused={"AAA": (self.A, "CIK-9-COMMON")}, relabelled={"CCC": ("CIK-3-COMMON-A", "CIK-3-COMMON")},
                                   gone=["CIK-3-COMMON-A", "CIK-4-COMMON"], added=["CIK-3-COMMON", "CIK-5-COMMON", "CIK-9-COMMON"]))
        for bad in ({self.A: "AAA", self.B: "AAA"}, {"SYMBOL-AAA": "AAA"}):
            with self.assertRaises(ValueError):
                ids.compare(bad, {})

    def test_held_shares_follow_the_share_and_never_the_ticker(self):
        old = {self.A: "AAA", self.B: "BBB"}
        self.assertEqual(ids.renames([self.A, self.B], old, {self.A: "BBB", self.B: "AAA"}), {self.A: "BBB", self.B: "AAA"})      # They swapped.
        self.assertEqual(ids.renames([self.B], old, {self.A: "NEW", self.B: "BBB"}), {})
        with self.assertRaisesRegex(ValueError, "no longer listed"):
            ids.renames([self.A], old, {"CIK-9-COMMON": "AAA", self.B: "BBB"})       # The ticker lives on. The share does not.
        with self.assertRaisesRegex(ValueError, "never identified"):
            ids.renames(["CIK-7-COMMON"], old, old)

    def test_demo(self):
        with redirect_stdout(StringIO()) as out, patch("socket.socket", side_effect=AssertionError("offline")):
            self.assertEqual(ids.main(["--demo"]), 0)
        for text in ("OLDN is now NEWN", "PASS was CIK-9000003-COMMON, now CIK-9000004-COMMON", "Not identified · DIFF", "Not identified · LOST"):
            self.assertIn(text, out.getvalue())


class Together(unittest.TestCase):
    def test_ids_and_types_complete_the_strict_ranking(self):
        """The two missing pieces, both invented, let the dry run rank with nothing set aside."""
        world, one, two = dry.fake()
        listed, info = stock_list.build(one, two)
        common = [i for i in range(520) if i not in (3, 4, 5, 6)]
        companies = ids.read(raw(*[(9000000+i, f"INVENTED COMPANY {i} INC", world.symbol(i)) for i in common]), info["created"])
        with TemporaryDirectory() as folder:
            path = sec_file(folder, [(world.symbol(i), "Stock") for i in common])
            notes = Path(folder)/"notes.json"
            notes.write_text(json.dumps({world.symbol(5): dict(kind="foreign", listed=None, evidence="invented", checked="2025-12-31", name="Invented Ltd", id=None)}))
            for given, ranked in ((None, 0), (companies, 500)):
                rows, notice = dry.settle(listed, info, path, notes, given)
                got = dry.run(world, rows, lambda: datetime(2026, 12, 22, tzinfo=timezone.utc))["strict"]
                self.assertEqual((got["ranked"], len(got["stop"])), (ranked, 0 if ranked else 516))
        self.assertIn("0 common stocks could not be matched", " ".join(notice["remarks"]))


if __name__ == "__main__":
    unittest.main()

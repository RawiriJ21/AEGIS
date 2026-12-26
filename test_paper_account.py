"""The account on disk: nothing lost, nothing changed, and every evening calculated again."""
from contextlib import redirect_stdout
from dataclasses import replace
from fractions import Fraction as F
import io
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import capital_recovery as cr
from capital_scan import FIRST, GROUPS, NAMES, generated
import paper_account as pa
import risk_rehearsal as rr
import sessions

START = sessions.DAYS.index(FIRST)
DAYS = sessions.DAYS[START:START+40]


class Kept(unittest.TestCase):
    """One rehearsed folder. Each test works on its own copy."""
    COUNT = 20

    @classmethod
    def setUpClass(cls):
        cls.base = TemporaryDirectory()
        cls.addClassCleanup(cls.base.cleanup)
        cls.facts = cr.bars_of(generated(cls.COUNT+3))
        cls.book = pa.rehearse(Path(cls.base.name)/"a", cls.COUNT)

    def setUp(self):
        self.room = TemporaryDirectory()
        self.addCleanup(self.room.cleanup)
        self.folder = Path(self.room.name)/"copy"
        shutil.copytree(Path(self.base.name)/"a", self.folder)
        self.file = self.folder/"account.jsonl"

    def day(self, n):
        return [f for f in self.facts if f.session == DAYS[n]]

    def test_closing_and_opening_changes_nothing(self):
        whole = cr.Account()
        for n in range(self.COUNT):
            whole.learn([f for f in self.facts if f.session == DAYS[n] or not n and f.session < DAYS[0]]+(pa.roster() if not n else []))
            whole.evening(DAYS[n])
        again = pa.PaperAccount(self.folder)
        self.assertEqual(again.account.events[1:], whole.events[1:])
        self.assertEqual(again.report(), self.book.report())
        self.assertEqual(again.count, 1+2*self.COUNT)

    def test_every_share_has_one_line_on_every_evening_and_the_money_adds_up(self):
        records = [r["event"] for r in self.book.store.read()]
        evenings = [e for e in records if e["kind"] == "evening"]
        self.assertTrue(all(sorted(r["security"] for r in e["rows"]) == sorted(NAMES) for e in evenings))
        self.assertTrue(all(r["reasons"] or r["instruction"] != "pass" or r["action"] == "no setup" for e in evenings for r in e["rows"]))
        opened = {o["key"]: o for e in evenings for o in e["openings"]}
        exits = {o["key"]: o for e in evenings for o in e["worlds"][0]["exits"]}
        reserved = {r["key"]: r for e in evenings for r in e["rows"] if r["instruction"] == "reserve"}
        held = {h["key"]: h for h in evenings[-1]["worlds"][0]["held"]}
        self.assertEqual({k for k, o in opened.items() if o["shares"]}, exits.keys() | held.keys())
        self.assertLessEqual({k for k, o in opened.items() if o["shares"]}, reserved.keys())
        cash = F(10000)
        for o in opened.values():
            if o["shares"]:
                cash -= o["shares"]*F(o["opening"])*(1+F(5, 10000))
        for o in exits.values():
            cash += o["shares"]*F(o["exit"])*(1-F(5, 10000))
        w = evenings[-1]["worlds"][0]
        self.assertEqual(F(w["cash"])+F(w["settling"]), cash)
        self.assertGreater(len(exits), 1)
        out = self.book.report()
        self.assertEqual(sum(out["instructions"].values()), 10*self.COUNT)
        self.assertEqual(out["histories"][0]["equity"], 10000+out["histories"][0]["realised"]+out["histories"][0]["open"])
        self.assertFalse(any(e.get("orders_enabled") for e in records))

    def test_a_changed_removed_or_added_record_is_noticed(self):
        lines = self.file.read_text().splitlines(keepends=True)
        for text in ("".join(lines[:-1]), "".join(lines[1:]), "".join([*lines[:5], lines[6], lines[5], *lines[7:]]), "".join([*lines, lines[-1]]), "".join(lines).replace('"instruction":"pass"', '"instruction":"skip"', 1)):
            self.file.write_text(text)
            with self.assertRaises(ValueError):
                pa.PaperAccount(self.folder)

    def test_the_file_alone_shows_a_change(self):
        store, lines = pa.Store(self.folder), self.file.read_text().splitlines()
        record = json.loads(lines[4])
        self.file.write_text("\n".join([*lines[:4], pa.encode(dict(record, event=dict(record["event"], reason="x"))), *lines[5:]])+"\n")
        with self.assertRaisesRegex(ValueError, "Record 5 was changed"):
            store.read()
        body = dict({k: v for k, v in record.items() if k != "digest"}, before="0"*64)
        lines[4] = pa.encode(dict(body, digest=pa.digest(body)))                     # Whole in itself, but it follows another record.
        self.file.write_text("\n".join(lines[:5])+"\n")
        for p in sorted((self.folder/"receipts").iterdir())[5:]:
            p.unlink()
        (self.folder/"receipts"/"000005.txt").write_text(pa.digest(body))
        with self.assertRaisesRegex(ValueError, "Record 5 was changed"):
            store.read()

    def test_a_writer_must_have_seen_the_last_record(self):
        with self.assertRaisesRegex(ValueError, "changed since"):
            pa.Store(self.folder).append(dict(kind="missed"), 2*self.COUNT)
        self.assertEqual(len(pa.Store(self.folder).read()), 1+2*self.COUNT)

    def test_a_report_refuses_money_that_the_trades_do_not_explain(self):
        book = pa.PaperAccount(self.folder)
        e = book.account.events[-1]
        e["worlds"] = [replace(w, nav=w.nav+1) for w in e["worlds"]]
        with self.assertRaisesRegex(ValueError, "do not explain"):
            book.report()

    def rewritten(self, change):
        """Someone rebuilds every checksum and every receipt after a change."""
        records, before = [json.loads(x) for x in self.file.read_text().splitlines()], None
        change(records)
        with open(self.file, "w") as f:
            for r in records:
                body = dict({k: v for k, v in r.items() if k != "digest"}, before=before)
                before = pa.digest(body)
                f.write(pa.encode(dict(body, digest=before))+"\n")
                (self.folder/"receipts"/f"{r['number']:06}.txt").write_text(before)

    def test_a_rewritten_result_does_not_follow_from_its_inputs(self):
        def richer(records):
            next(w for r in records for w in r["event"].get("worlds", ()) if w["exits"])["exits"][0]["net"] = "500"
        def reserved(records):
            next(x for r in records for x in r["event"].get("rows", ()) if x["instruction"] == "reserve")["shares"] += 1
        for change in (richer, reserved):
            shutil.rmtree(self.folder)
            shutil.copytree(Path(self.base.name)/"a", self.folder)
            self.rewritten(change)
            with self.assertRaisesRegex(ValueError, "not what these rules give"):
                pa.PaperAccount(self.folder)

    def test_a_torn_record_is_set_aside_and_the_day_done_again(self):
        whole = self.file.read_bytes()
        with open(self.file, "ab") as f:
            f.write(b'{"schema":"aegis.paper')
        with self.assertRaises(pa.Interrupted):
            pa.PaperAccount(self.folder)
        aside = pa.Store(self.folder).recover()
        self.assertEqual((self.file.read_bytes(), aside.read_bytes()), (whole, b'{"schema":"aegis.paper'))
        with self.assertRaisesRegex(ValueError, "Nothing"):
            pa.Store(self.folder).recover()
        book = pa.PaperAccount(self.folder)
        book.learn(self.day(self.COUNT))
        self.assertEqual(book.evening(DAYS[self.COUNT])["session"], DAYS[self.COUNT])

    def test_a_torn_record_with_a_receipt_is_not_set_aside(self):
        self.file.write_bytes(self.file.read_bytes()[:-20])
        with self.assertRaisesRegex(ValueError, "already has a receipt"):
            pa.Store(self.folder).recover()

    def test_a_crash_before_the_receipt_is_repaired_and_shown(self):
        last = sorted((self.folder/"receipts").iterdir())[-1]
        last.unlink()
        book = pa.PaperAccount(self.folder)
        book.learn(self.day(self.COUNT))
        self.assertTrue(last.read_text().startswith("late "))
        self.assertEqual(pa.PaperAccount(self.folder).report()["late_receipts"], [int(last.stem)])
        sorted((self.folder/"receipts").iterdir())[3].unlink()
        with self.assertRaisesRegex(ValueError, "disagree"):
            pa.PaperAccount(self.folder)

    def test_two_writers_cannot_both_go_on(self):
        a, b = pa.PaperAccount(self.folder), pa.PaperAccount(self.folder)
        a.learn(self.day(self.COUNT))
        with self.assertRaisesRegex(ValueError, "changed since"):
            b.learn(self.day(self.COUNT))
        with a.store._alone(), self.assertRaisesRegex(ValueError, "Another program"):
            a.evening(DAYS[self.COUNT])
        a.evening(DAYS[self.COUNT])                          # The failed try left nothing behind in memory either.
        self.assertEqual(pa.PaperAccount(self.folder).account.events, a.account.events)

    def test_a_refused_or_failed_step_leaves_the_account_as_it_was(self):
        book = pa.PaperAccount(self.folder)
        before, raw = list(book.account.events), self.file.read_bytes()
        with self.assertRaises(ValueError):
            book.evening(DAYS[self.COUNT+1])
        with patch.object(pa.os, "fsync", side_effect=OSError("disk full")), self.assertRaises(OSError):
            pa.PaperAccount(self.folder).miss(DAYS[self.COUNT], "away")
        self.file.write_bytes(raw)                           # The line had been written before the disk refused. Take it back as recover() would.
        for p in sorted((self.folder/"receipts").iterdir())[len(raw.splitlines()):]:
            p.unlink()
        self.assertEqual(pa.PaperAccount(self.folder).account.events, before)

    def test_other_rules_do_not_open_an_old_account(self):
        with patch.object(pa, "code", return_value="other"), self.assertRaisesRegex(ValueError, "other rules"):
            pa.PaperAccount(self.folder)

    def test_a_missed_evening_reserves_nothing_and_loses_nothing(self):
        waiting = next(n for n in range(2, self.COUNT-3) if any(r["instruction"] == "reserve" for r in self.evening(n)["rows"]))
        with TemporaryDirectory() as folder:
            book = pa.PaperAccount(folder)
            for n in range(waiting+3):
                book.learn(self.day(n)+([f for f in self.facts if f.session < DAYS[0]]+pa.roster() if not n else []))
                book.miss(DAYS[n], "computer off") if n == waiting+1 else book.evening(DAYS[n])
            late = book.store.read()[-1]["event"]
            want = {o["key"]: (o["shares"], o["status"]) for o in self.evening(waiting+1)["openings"]}
            self.assertEqual({o["key"]: (o["shares"], o["status"]) for o in late["openings"]}, want)
            self.assertTrue(all(o["late"] for o in late["openings"]))
            self.assertEqual(book.report()["missed"], 1)

    def evening(self, n):
        return [r["event"] for r in self.book.store.read() if r["event"]["kind"] == "evening"][n]

    def test_only_the_demo_and_no_orders(self):
        for args in ([], ["--demo", "--live"]):
            with self.assertRaises(SystemExit), patch("sys.stderr", io.StringIO()):
                pa.main(args)
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(pa.main(["--demo", "--days", "12"]), 0)
        self.assertIn("no orders", out.getvalue())


class Journal(unittest.TestCase):
    """The document of the shadow journal, built here by hand. examples/check-paper-account.py uses the real one."""
    @classmethod
    def setUpClass(cls):
        cls.count = 12
        cls.facts = cr.bars_of(generated(cls.count))
        cls.plain = cr.Account()
        for n in range(cls.count):
            cls.plain.learn([f for f in cls.facts if f.session == DAYS[n] or not n and f.session < DAYS[0]]+(pa.roster() if not n else []))
            cls.plain.evening(DAYS[n])
        cls.evenings = [e for e in cls.plain.events if e["kind"] == "evening"]

    def export(self, e):
        view, day, i = cr.View(self.plain.evidence, e["decided"], e["session"]), e["session"], sessions.DAYS.index(e["session"])
        out, ready = dict(session=day, status="decided", regime=e["trend"], long=[], short=[]), []
        none, verdict = [], dict(enter="accepted", abstain="rejected")
        for r in e["rows"]:
            if r["action"] not in verdict:
                none.append(dict(security=r["security"], verdict="not eligible", reason="; ".join(r["reasons"]) or "x"))
                continue
            plan = dict(decided=r["decided"].isoformat(), hold=5, score=r["score"], regime=r["regime"], entry_low=str(r["low"]), entry_high=str(r["high"]), stop=str(r["stop"]), target=str(r["target"]))
            out[r["side"]].append(dict(security=r["security"], candidate=r["key"], side=r["side"], verdict=verdict[r["action"]], reason="; ".join(r["reasons"]) or "Passed every rule", plan=plan))
            if r["side"] == "long" and r["action"] == "enter":
                window = sessions.DAYS[i-60:i+1]
                signal = rr.Signal(r["key"], r["security"], r["decided"], r["low"], r["high"], r["stop"], r["target"], 5, r["score"], r["regime"])
                s = rr.trailing([{r["security"]: view.bar(r["security"], d)} for d in window], 60, rr.Asset(r["security"], *view.who(r["security"]), window[0], e["decided"], "x"), signal, ())
                ready.append(dict(key=r["key"], volume=str(s.volume), vol_bp=s.vol_bp, issuer=view.who(r["security"])[0], sector=view.who(r["security"])[1], closes=[[str(d), view.bars[r["security"], d][3]] for d in window]))
        return out, dict(session=day, ready=ready, refused=[], none=none)

    def run_with(self, change=lambda n, day, evening: None):
        with TemporaryDirectory() as folder:
            book = pa.PaperAccount(folder)
            for n in range(self.count):
                book.learn([f for f in self.facts if f.session == DAYS[n] or not n and f.session < DAYS[0]]+(pa.roster() if not n else []))
                day, evening = self.export(self.evenings[n])
                change(n, day, evening)
                book.evening(DAYS[n], pa.agreed(pa.from_export(day, evening), book.account.evidence, cr.decided_at(DAYS[n]), DAYS[n], NAMES))
            again = pa.PaperAccount(folder)
            self.assertEqual(again.account.events, book.account.events)
            return [e for e in again.account.events if e["kind"] == "evening"]

    def test_the_journal_and_the_own_scan_lead_to_the_same_account(self):
        mine = self.run_with()
        self.assertEqual([e["worlds"] for e in mine], [e["worlds"] for e in self.evenings])
        self.assertEqual([[(r["key"], r["instruction"], r["shares"]) for r in e["rows"] if "shares" in r] for e in mine], [[(r["key"], r["instruction"], r["shares"]) for r in e["rows"] if "shares" in r] for e in self.evenings])

    def test_a_disagreement_about_one_share_stops_that_share(self):
        n, key = next((n, r["key"]) for n, e in enumerate(self.evenings) for r in e["rows"] if r["instruction"] == "reserve")
        for field, value, why in (("volume", "1", "volume"), ("vol_bp", 1, "volatility"), ("issuer", "someone else", "company"), ("closes", [["2025-01-01", 1]], "closes")):
            def change(at, day, evening):
                for o in evening["ready"]:
                    if at == n and o["key"] == key:
                        o[field] = value
            r = next(r for r in self.run_with(change)[n]["rows"] if r.get("key") == key)
            self.assertEqual(r["instruction"], "unknown")
            self.assertIn(why, r["reasons"][0])

    def test_a_refused_setup_is_unknown_and_a_lost_one_is_an_error(self):
        n, key = next((n, r["key"]) for n, e in enumerate(self.evenings) for r in e["rows"] if r["instruction"] == "reserve")
        def refuse(at, day, evening):
            if at == n:
                evening["ready"] = [o for o in evening["ready"] if o["key"] != key]
                evening["refused"] = [dict(candidate=key, missing=["No sector"])]
        r = next(r for r in self.run_with(refuse)[n]["rows"] if r.get("key") == key)
        self.assertEqual((r["instruction"], r["reasons"]), ("unknown", ["No sector"]))
        def lose(at, day, evening):
            evening["ready"] = [o for o in evening["ready"] if o["key"] != key]
        with self.assertRaisesRegex(ValueError, "neither ready nor refused"):
            self.run_with(lose)


if __name__ == "__main__":
    unittest.main()

"""The readiness report, its limits and the recovery drill. Invented data and temporary folders only."""
from contextlib import closing, redirect_stderr, redirect_stdout
from datetime import date, datetime, timedelta, timezone
from io import StringIO
import json
from pathlib import Path
import shutil
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import forward_paper as v1
import identity_coverage
import paper_inputs
from paper_journal import Journal
import paper_rules as rules
import readiness as rd
import sessions
import stock_list
from sessions import decide_from
from test_paper_rules import Case as Months, DEC, JAN, FEB, MAR, APR

W = v1.schedule(DEC)
EMPTY = dict(records=[], history=[], error=None, receipt=None, unaudited=0, compared=None)
SAVED = dict(name="Backup", state=rd.READY, reason="invented", action="")


def states(doc):
    return {i["name"]: i["state"] for i in doc["requirements"]}


class Offline(unittest.TestCase):
    def setUp(self):
        for target in ("socket.socket", "feeds.download", "market.paper_credentials"):
            self.enterContext(patch(target, side_effect=AssertionError("offline only")))
        self.root = Path(self.enterContext(TemporaryDirectory())).resolve()/"AEGIS"

    def run_main(self, *args, now=W["ready"]):
        out, err = StringIO(), StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = rd.main(list(args), self.root, now)
        return code, out.getvalue()+err.getvalue()


class Report(Offline):
    def test_nothing_saved_is_never_ready_and_nothing_is_created(self):
        code, text = self.run_main()
        self.assertEqual(code, 1)
        self.assertFalse(self.root.exists())
        for part in ("NOT READY", "LOCKED", "READY · Journal", "Draft limits, not approved", "not run for this report", "Latest receipt · none"):
            self.assertIn(part, text)
        doc = json.loads(self.run_main("--format", "json")[1])
        self.assertTrue(all(i["reason"] and i["action"] for i in doc["requirements"] if i["state"] != rd.READY))
        self.assertEqual((doc["schema"], doc["ready"], doc["active"], doc["invented"]), (rd.SCHEMA, False, False, False))

    def test_a_perfect_rehearsal_approves_nothing(self):
        good = [("invented", True)]*16
        with_it, without = (rd.build(EMPTY, W["ready"], saved=SAVED, rehearsal=x) for x in (good, None))
        self.assertEqual((with_it["requirements"], with_it["ready"], with_it["active"]), (without["requirements"], False, False))
        self.assertFalse(paper_inputs.ACTIVE)
        self.assertEqual(rd.build(EMPTY, W["ready"], saved=SAVED, rehearsal=[("bad", False)])["rehearsal"], dict(passed=0, total=1, failed=["bad"]))

    def test_ready_needs_every_single_line(self):
        facts = dict(EMPTY, records=[1], receipt="r", compared="r")
        clean = dict(blocked=None, ranked=500, entries=[], counts={})
        with patch.object(rd, "DECISIONS", ()), patch.object(paper_inputs, "ACTIVE", True):
            self.assertTrue(rd.build(facts, W["ready"], saved=SAVED, coverage=clean)["ready"])
            for name, change in (("Journal", dict(facts=dict(facts, compared=None))), ("Journal", dict(facts=dict(facts, compared="older"))), ("Journal", dict(facts=dict(facts, error="bad", history=[]))),
                                 ("Audit trail", dict(facts=dict(facts, unaudited=1))), ("Identity coverage", dict(coverage=None)), ("Identity coverage", dict(coverage=dict(clean, blocked="x"))),
                                 ("Backup", dict(saved=dict(SAVED, state=rd.UNKNOWN))), ("Next deadline", dict(now=W["opening"]))):
                with self.subTest(name=name, change=list(change)):
                    args = dict(dict(facts=facts, now=W["ready"], saved=SAVED, coverage=clean), **change)
                    doc = rd.build(args.pop("facts"), args.pop("now"), **args)
                    self.assertFalse(doc["ready"])
                    self.assertNotEqual(states(doc)[name], rd.READY)
        self.assertEqual(states(rd.build(facts, W["ready"], saved=SAVED, coverage=clean))["Price provider"], rd.BLOCKED)

    def test_blocked_names_come_from_the_coverage_report(self):
        coverage, _ = identity_coverage.coverage(*identity_coverage.example())
        doc = rd.build(EMPTY, W["ready"], saved=SAVED, coverage=coverage)
        self.assertEqual([n["symbol"] for n in doc["blocked_names"]], ["AAC", "AAD", "AAE", "AAF", "AAH", "AAI"])
        self.assertEqual([n["size_unknown"] for n in doc["blocked_names"]], [False]*5+[True])
        self.assertIn("60 of 60", doc["blocked_names"][-1]["reason"])

    def test_damage_and_receipts(self):
        journal = Journal(self.root, lambda: W["ready"])
        digest = journal.decide(DEC, rules.fixtures(DEC), source="invented", captured=W["ready"])
        self.assertIn("no outside receipt was given", self.run_main()[1])
        self.assertIn("1 records match the outside receipt", self.run_main("--receipt", digest)[1])
        self.assertIn("not in this journal", self.run_main("--receipt", "f"*64)[1])
        code, text = self.run_main("--preview-receipt")
        self.assertEqual((code, digest in text), (0, True))
        before = journal.path.read_bytes()
        self.run_main()
        self.assertEqual(journal.path.read_bytes(), before)
        with patch.object(Journal, "_load", side_effect=ValueError("damaged")):
            self.assertIn("Stop. Keep the file", self.run_main()[1])
            self.assertEqual(self.run_main("--preview-receipt")[0], 1)

    def test_no_receipt_without_records(self):
        self.assertEqual(self.run_main("--preview-receipt")[0], 1)


class Deadlines(Months):
    def state(self, now):
        doc = rd.deadline(self.h, now)
        return doc.get("what"), doc["state"]

    def test_each_side_of_every_window(self):
        tick, first = timedelta(seconds=1), decide_from(DEC)
        self.assertGreater(first, W["ready"])
        for now, want in ((W["ready"], "ahead"), (first-tick, "ahead"), (first, "open now"), (W["opening"]-tick, "open now"), (W["opening"], "missed")):
            self.assertEqual(self.state(now), ("decision", want))
        self.decide(DEC)
        start, end = rules.marks_window(W)
        for now, want in ((start-tick, "ahead"), (start, "open now"), (end, "open now"), (end+tick, "missed")):
            self.assertEqual(self.state(now), ("opening prices", want))

    def test_every_screen_shows_the_time_that_the_real_command_uses(self):
        """Three screens once said 11 am while the command waited until 7 pm."""
        import paper_journal
        import paper_run
        import status
        out = StringIO()
        with redirect_stdout(out):
            rules.main(["--schedule", "--json"])
        listed = {m["day"]: datetime.fromisoformat(m["ready"]) for m in json.loads(out.getvalue())["months"]}
        for day in (DEC, JAN, FEB, MAR):
            real = paper_run.limits(day)[0]
            before = v1.schedule(day)["ready"]-timedelta(days=1)
            with self.subTest(day=day):
                self.assertEqual(listed[str(day)], real)
                self.assertEqual(datetime.fromisoformat(status.paper(before)["ready"]), real)
                self.assertGreaterEqual(real, sessions.volume_final(day))
        self.assertEqual(datetime.fromisoformat(rd.deadline([], W["ready"])["opens"]), paper_run.limits(DEC)[0])
        out = StringIO()
        with TemporaryDirectory() as folder, patch.object(paper_journal, "Journal", lambda *a, **k: Journal(Path(folder))), redirect_stdout(out):
            paper_journal.main(["--status"])
        self.assertIn("01 Jan 2027 19:00 to 05 Jan 2027 03:30 NZ", out.getvalue())

    def test_a_missed_decision_cannot_be_filled_in(self):
        late = W["opening"]
        self.assertIn("cannot be filled in", rd.deadline([], late)["detail"])
        with self.assertRaisesRegex(ValueError, "pre-open window"):
            rules.decide([], DEC, rules.fixtures(DEC), source="invented", captured=W["ready"], now=late)

    def test_the_protected_month_is_blocked_before_it_starts(self):
        for day in (DEC, JAN, FEB, MAR):
            self.run_month(day)
        doc = rd.deadline(self.h, v1.schedule(APR)["ready"]-timedelta(days=9))
        self.assertEqual((doc["month_end"], doc["state"]), (str(APR), "blocked"))
        self.assertIn("April 2026", doc["detail"])


class Limits(Months):
    """Both sides of each draft limit, using the rules themselves."""
    def without(self, count, day=DEC):
        picks = [k for k, _ in self.h[-1]["ranking"]]
        return {k: 10_000_000 for k in self.needed() if k not in picks[:count]}

    def test_the_report_shows_the_limits_in_force(self):
        shown = {n["name"]: (n["allowed"], n["refused"], n["status"]) for n in rd.build(EMPTY, W["ready"], saved=SAVED)["limits"]}
        self.assertEqual(shown["Names without an opening price"], ("5", "6", "draft"))
        self.assertEqual(shown["Age of evidence for a company or its identity"], ("100 days", "101 days", "draft"))
        self.assertEqual([shown[f"Age of evidence for a type, {x}"][0] for x in ("on its own", "with that proof")], ["100 days", "125 days"])
        self.assertEqual(shown["Days since a holding's last real price"][0], "60")

    def test_five_names_and_exactly_five_percent_pass_and_six_do_not(self):
        self.decide(DEC)
        with self.assertRaisesRegex(ValueError, "Too many"):
            self.execute(DEC, self.without(6))
        self.assertEqual(len(self.execute(DEC, self.without(5))["unpriced"]), 5)          # 5 of 100 names is exactly 5%.

    def test_five_names_worth_more_than_five_percent_do_not_pass(self):
        self.run_month(DEC)
        held = sorted(self.h[-1]["books"]["momentum.original"]["holdings"])[:5]
        self.decide(JAN)
        # At flat prices, fees alone lift five carried names just above 5%. So the weight limit usually stops five before the name limit does.
        for price, good in ((10_100_000, True), (10_000_000, False), (9_900_000, False)):
            opens = {k: price for k in self.needed() if k not in held}
            with self.subTest(price=price):
                if good:
                    book = rules.execute(self.h, JAN, opens, {}, observed=rules.marks_window(v1.schedule(JAN))[0], source="invented")
                    self.assertEqual(sorted(book["books"]["momentum.original"]["stuck"]), held)
                else:
                    with self.assertRaisesRegex(ValueError, "Withhold both books"):
                        rules.execute(self.h, JAN, opens, {}, observed=rules.marks_window(v1.schedule(JAN))[0], source="invented")

    def test_sixty_and_sixty_one_days(self):
        self.run_month(DEC)
        key = sorted(self.h[-1]["books"]["momentum.original"]["holdings"])[0]
        self.decide(JAN)
        self.execute(JAN, {k: 10_000_000 for k in self.needed() if k != key})
        for days, blocked in ((60, False), (61, True)):
            self.h[-1]["marked"][key] = str(FEB-timedelta(days=days))  # Counted to the decision date.
            self.assertEqual(bool(rules.overdue(self.h, FEB)), blocked)
            facts = dict(EMPTY, records=[1]*4, history=self.h, receipt="r", compared="r")
            doc = rd.build(facts, v1.schedule(FEB)["ready"], saved=SAVED)
            self.assertEqual("Holdings needing a review" in states(doc), blocked)
            self.assertEqual([s["last_price"] for s in doc["stale"]], [self.h[-1]["marked"][key]])
            self.assertAlmostEqual(doc["stale"][0]["weight"]["momentum"], .01, 3)         # Each book has its own weight.
            self.assertAlmostEqual(doc["stale"][0]["weight"]["benchmark"], .002, 4)

    def test_one_hundred_and_one_hundred_and_one_days(self):
        day = date(2026, 12, 31)
        self.assertEqual([stock_list.fresh(day-timedelta(days=n), day) for n in (100, 101)], [True, False])


class Interrupted(Offline):
    def test_a_crash_while_saving_needs_recovery_and_loses_nothing(self):
        import subprocess, sys
        import recovery_drill
        journal = Journal(self.root, lambda: W["ready"])
        self.assertFalse(journal.recover())                                               # Nothing there, and nothing made.
        self.assertFalse(self.root.exists())
        first = journal.decide(DEC, rules.fixtures(DEC), source="invented", captured=W["ready"])
        self.assertFalse(journal.recover())
        code = recovery_drill.CRASH.format(code=str(Path(rd.__file__).resolve().parent), root=str(self.root))
        self.assertEqual(subprocess.run([sys.executable, "-B", "-c", code], capture_output=True).returncode, 9)
        for call in (journal.records, journal.history, journal.verify, lambda: journal.audit(first)):
            with self.assertRaisesRegex(ValueError, "Complete records are safe"):
                call()
        self.assertIn("Next · Run paper_journal.py --recover", self.run_main()[1])
        self.assertTrue(journal.recover())
        self.assertFalse(journal.recover())
        self.assertEqual([r["digest"] for r in journal.records()], [first])

    def test_a_damaged_journal_is_not_called_interrupted(self):
        journal = Journal(self.root, lambda: W["ready"])
        journal.decide(DEC, rules.fixtures(DEC), source="invented", captured=W["ready"])
        with patch.object(Journal, "_load", side_effect=ValueError("damaged")), self.assertRaisesRegex(ValueError, "^damaged$"):
            journal.recover()


class Backups(Offline):
    def test_without_the_tool_it_is_unknown(self):
        with patch.object(rd, "backup", None):
            self.assertEqual(rd.backup_facts(self.root, W["ready"])["state"], rd.UNKNOWN)

    @unittest.skipUnless(rd.backup, "backup.py is on the status branch")
    def test_age_order_and_damage(self):
        self.root.mkdir(mode=0o700)
        self.assertEqual(rd.backup_facts(self.root, W["ready"])["state"], rd.BLOCKED)
        now, path, drive, name = W["ready"], self.root/rd.backup.RECEIPT, self.root.parent/"drive", Journal(self.root).path.relative_to(self.root).as_posix()
        drive.mkdir()
        def write(made, names=(name,)):
            """A receipt and the backup folder it names, with real but empty databases."""
            folder, stamp = drive/f"AEGIS-backup-{made.astimezone(timezone.utc):%Y%m%dT%H%M%SZ}", made.isoformat()
            shutil.rmtree(folder, ignore_errors=True)
            folder.mkdir(mode=0o700)
            for n in names:
                (folder/n).parent.mkdir(exist_ok=True)
                with closing(sqlite3.connect(folder/n)) as db, db:
                    db.execute("CREATE TABLE runs(id INTEGER)")
            facts = {n: dict(rows=0, bytes=(folder/n).stat().st_size, sha256="0"*64) for n in names}
            (folder/rd.backup.MANIFEST).write_text(json.dumps(dict(schema=rd.backup.SCHEMA, created=stamp, files=facts)))
            path.write_text(json.dumps(dict(schema=rd.backup.SCHEMA, created=stamp, folder=str(folder), files=len(names))))
        for made, saved, want in ((now, None, rd.READY), (now-timedelta(days=7), None, rd.READY), (now-timedelta(days=7, seconds=1), None, rd.BLOCKED),
                                  (now-timedelta(days=1), now, rd.BLOCKED), (now, now, rd.READY), (now+timedelta(seconds=1), None, rd.UNKNOWN), (now.replace(tzinfo=None), None, rd.UNKNOWN)):
            write(made)
            with self.subTest(made=made, saved=saved):
                self.assertEqual(rd.backup_facts(self.root, now, saved)["state"], want)
        write(now)
        good = json.loads(path.read_text())
        # Thena's check of 23 December. The first two have a good time and version, and used to be enough.
        for bad in (json.dumps({k: good[k] for k in ("schema", "created")}), json.dumps(dict(good, files=0, folder="")), json.dumps(dict(good, files=2)), "", "[]", "{}", json.dumps(dict(good, schema="other"))):
            path.write_text(bad)
            with self.subTest(bad=bad):
                self.assertEqual(rd.backup_facts(self.root, now)["state"], rd.UNKNOWN)
        write(now)                                                 # Thena's second check: links, and empty files whose sizes agree.
        folder = Path(good["folder"])
        ready = rd.backup_facts(self.root, now)
        self.assertEqual((ready["state"], "backup.py verify" in ready["reason"]), (rd.READY, True))
        moved = (folder/name).rename(self.root.parent/"moved")
        (folder/name).symlink_to(moved)
        self.assertIn("Links are not a backup", rd.backup_facts(self.root, now)["reason"])
        (folder/name).unlink()
        (folder/name).write_bytes(b"")
        self.assertEqual(rd.backup_facts(self.root, now)["state"], rd.UNKNOWN)
        write(now-timedelta(hours=1), ["daily.sqlite3"])
        self.assertEqual(rd.backup_facts(self.root, now)["state"], rd.READY)                       # No paper journal exists yet.
        journal = Journal(self.root, lambda: now)
        journal.decide(DEC, rules.fixtures(DEC), source="invented", captured=now)
        self.assertIn("does not hold the paper journal", rd.backup_facts(self.root, now)["reason"])
        write(now)
        self.assertEqual(rd.backup_facts(self.root, now, now)["state"], rd.READY)
        drive.rename(self.root.parent/"unplugged")
        away = rd.backup_facts(self.root, now, now)
        self.assertEqual((away["state"], away["action"]), (rd.UNKNOWN, "Connect the drive and run this again"))
        with patch.object(rd.backup, "receipt", None, create=True):
            del rd.backup.receipt
            self.assertIn("too old", rd.backup_facts(self.root, now)["reason"])

    @unittest.skipUnless(rd.backup, "backup.py is on the status branch")
    def test_the_recovery_drill(self):
        import recovery_drill
        checks = recovery_drill.drill()
        self.assertEqual([t for t, ok in checks if not ok], [])
        self.assertEqual(len(checks), 11)


if __name__ == "__main__":
    unittest.main()

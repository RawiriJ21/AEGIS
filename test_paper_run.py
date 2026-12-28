"""The monthly commands, the check that cannot save, the first month and a missing journal. Invented data and temporary folders only."""
from contextlib import ExitStack, closing, redirect_stderr, redirect_stdout
from datetime import date, datetime, timedelta, timezone
from fractions import Fraction
from io import StringIO
import json
from pathlib import Path
import shutil
import sqlite3
from statistics import median
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit
import zipfile

import backup
import book_match
import corporate_actions as ca
import dashboard
import feeds
import forward_paper as v1
import loss_review
import paper_inputs as pi
import paper_journal as pj
import paper_rules as rules
import paper_run as run
from paper_fakes import Files, Market, Notices
import readiness
from sessions import DAYS, volume_final
import universe_check

DEC, JAN, FEB, MAR, APR = rules._months()[:5]
UTC = timezone.utc


def proof(key, **change):
    """Invented evidence for a company ID given by hand."""
    return dict(dict(id=key, source="Invented exchange notice, read by hand", effective="2027-01-20", available="2027-01-20T09:00:00-05:00"), **change)


class Case(unittest.TestCase):
    def setUp(self):
        for target in ("socket.socket", "feeds.download", "market.paper_credentials"):
            self.enterContext(patch(target, side_effect=AssertionError("offline only")))
        self.base = Path(self.enterContext(TemporaryDirectory())).resolve()
        self.root, self.now = self.base/"AEGIS", volume_final(DEC)
        self.market, self.feed = Market(DEC), Notices()
        self.j = pj.Journal(self.root, lambda: self.now)

    def doc(self, day):
        files = Files(self.market, day)
        return run.stocks(day, files.listing, files.midas, files.companies, self.now, self.now)[0]

    def decide(self, day):
        self.market.today, self.now = day, volume_final(day)
        return run.decide(self.j, self.doc(day), self.market)

    def record(self, day, **more):
        w = v1.schedule(day)
        self.market.today, self.now = w["opening"].date(), rules.marks_window(w)[0]
        return run.record(self.j, self.market, self.feed, **more)

    def change(self, day, number=3):
        """A split, a dividend and a takeover for the first holdings, five sessions before this month's open."""
        opening = v1.schedule(day)["opening"].date()
        held = ca.positions(self.j.history())
        keys = sorted(held)[:number]
        names, event = [held[k]["symbols"][1] for k in keys], DAYS[DAYS.index(opening)-5]
        self.market.today = opening
        self.market.splits[names[0]], self.market.dividends[names[1]] = (event, 2), (event, Fraction(1, 100))
        self.feed.follow(self.market)
        return keys, names, event


class FirstMonth(Case):
    def test_starting_in_january_leaves_december_out(self):
        self.now = volume_final(JAN)-timedelta(hours=3)
        self.j.start(JAN)
        self.decide(JAN)
        self.record(JAN)
        history = self.j.history()
        self.assertEqual([(e["kind"], e["day"]) for e in history], [("start", "2027-01-29"), ("decision", "2027-01-29"), ("rebalance", "2027-01-29")])
        self.assertEqual(history[0]["not_started"], ["2026-12-31"])
        doc = rules.report(history)
        self.assertEqual((doc["missed"], doc["discretionary"], doc["started"], doc["next"]), ([], 0, "2027-01-29", "2027-02-26"))
        self.assertEqual(self.j.verify()["records"], 3)

    def test_without_a_choice_nothing_has_changed(self):
        """The first month is still December, and leaving it out later is still a miss."""
        self.assertEqual(rules._state([])[0], DEC)
        self.now = v1.schedule(DEC)["opening"]
        self.j.miss(DEC, rules.DISCRETIONARY)
        self.assertEqual(rules.report(self.j.history())["discretionary"], 1)
        with self.assertRaisesRegex(ValueError, "already begun"):                 # A miss cannot be wiped out by starting again.
            self.j.start(JAN)

    def test_a_month_that_is_left_out_after_the_start_is_a_miss(self):
        self.j.start(JAN)
        self.now = v1.schedule(JAN)["opening"]
        with self.assertRaisesRegex(ValueError, "next month to record is 2027-01-29"):
            self.j.miss(DEC, rules.DISCRETIONARY)
        self.j.miss(JAN, rules.DISCRETIONARY)
        self.assertEqual([m["day"] for m in rules.report(self.j.history())["missed"]], ["2027-01-29"])

    def test_what_cannot_be_a_first_month(self):
        for day, now, words in ((JAN, v1.schedule(JAN)["opening"], "Too late"), (date(2027, 1, 28), self.now, "last session of a month"), (date(2026, 11, 30), self.now, "last session"),
                                (APR, self.now, "protected April 2026")):
            self.now = now
            with self.subTest(day=day), self.assertRaisesRegex(ValueError, words):
                self.j.start(day)
        self.now = v1.schedule(JAN)["opening"]-timedelta(seconds=1)
        self.j.start(JAN)
        with self.assertRaisesRegex(ValueError, "already begun"):
            self.j.start(FEB)

    def test_a_start_that_is_not_first_or_is_edited(self):
        self.j.start(JAN)
        event = self.j.history()[0]
        for history in ([event, event], [dict(event, day="2027-01-28")], [dict(event, rule="other")]):
            with self.assertRaisesRegex(ValueError, "starting month is wrong"):
                rules._state(history)
        real = rules.begin
        with patch.object(rules, "begin", lambda *a: dict(real(*a), not_started=[])), self.assertRaisesRegex(ValueError, "cannot be reproduced"):
            self.j.verify()

    def test_nothing_is_decided_before_the_first_month_is_chosen(self):
        with self.assertRaisesRegex(ValueError, "Choose the first month"):
            run.decide(self.j, self.doc(DEC), self.market)
        self.assertEqual((self.market.log, self.root.exists()), ([], False))


class EmptyOrMissing(Case):
    def begun(self):
        self.j.start(DEC)
        self.decide(DEC)

    def test_a_real_first_time(self):
        self.assertEqual((self.j.records(), self.j.verify()), ([], dict(records=0, receipt=None)))
        self.assertEqual(readiness.journal_facts(self.j)["error"], None)
        doc = readiness.build(readiness.journal_facts(self.j), self.now, saved=readiness._item("Backup", readiness.READY, ""))
        self.assertEqual(next(i["state"] for i in doc["requirements"] if i["name"] == "Journal"), readiness.READY)
        self.assertFalse(self.root.exists())

    def test_a_journal_that_was_deleted_is_not_a_new_one(self):
        self.begun()
        receipt = self.j.records()[-1]["digest"]
        ways = dict(file=lambda: self.j.path.unlink(), folder=lambda: shutil.rmtree(self.j.folder), emptied=lambda: (shutil.rmtree(self.j.folder), self.j.folder.mkdir(0o700)))
        saved = self.base/"copy"
        shutil.copytree(self.root, saved)
        for name, damage in ways.items():
            with self.subTest(name):
                shutil.rmtree(self.root)
                shutil.copytree(saved, self.root)
                damage()
                for call in (self.j.records, self.j.verify, self.j.recover, lambda: self.j.start(JAN), lambda: self.j.miss(DEC, "deadline passed"), lambda: run.due(self.j), lambda: self.decide(DEC)):
                    with self.assertRaisesRegex(pj.Missing, "missing. It had 2 records, latest receipt "+receipt):
                        call()
                self.assertFalse(self.j.path.exists())                   # And no new one was made in its place.
                self.assertIn("missing", readiness.journal_facts(self.j)["error"])

    def test_only_leftovers_remain(self):
        self.begun()
        self.record(DEC)                                                 # Leaves its lock file behind.
        self.j.marker.unlink()
        self.j.path.unlink()
        with self.assertRaisesRegex(pj.Missing, "still holds opening.lock"):
            self.j.records()

    def test_shorter_replaced_or_with_an_unreadable_note(self):
        self.begun()
        with closing(sqlite3.connect(self.j.path)) as db:
            db.executescript("DROP TRIGGER events_delete; DELETE FROM events WHERE seq=2")
        for call in (self.j.verify, lambda: run.due(self.j), lambda: self.j.miss(DEC, "deadline passed")):
            with self.assertRaisesRegex(pj.Missing, "shorter than before"):
                call()
        self.j.path.unlink()
        self.j.marker.rename(self.base/"note")
        shutil.rmtree(self.j.folder)
        self.now = volume_final(DEC)-timedelta(hours=1)
        self.j.start(DEC)                                                # Someone begins again and puts the old note back.
        self.decide(DEC)
        shutil.move(self.base/"note", self.j.marker)
        with self.assertRaisesRegex(pj.Missing, "was replaced"):
            self.j.verify()
        self.j.marker.write_text("{}")
        with self.assertRaisesRegex(pj.Missing, "cannot be read"):
            self.j.verify()

    def test_an_emptied_journal(self):
        self.begun()
        with closing(sqlite3.connect(self.j.path)) as db:
            db.executescript("DROP TRIGGER events_delete; DELETE FROM events")
        for call in (self.j.verify, lambda: run.due(self.j), lambda: self.j.start(JAN)):
            with self.assertRaises(pj.Missing):
                call()

    def test_a_first_save_that_was_cut_short_is_still_a_first_time(self):
        with patch.object(rules, "begin", side_effect=ValueError("cut short")), self.assertRaises(ValueError):
            self.j.start(DEC)
        self.assertTrue(self.j.path.exists())
        self.assertEqual((self.j.records(), self.j.marker.exists()), ([], False))
        self.begun()

    def test_a_lost_note_does_no_harm_and_comes_back(self):
        self.begun()
        self.j.marker.unlink()
        self.assertEqual(self.j.verify()["records"], 2)
        self.record(DEC)
        self.assertEqual(json.loads(self.j.marker.read_text()), dict(records=3, receipt=self.j.records()[-1]["digest"]))
        self.assertEqual(self.j.marker.stat().st_mode & 0o777, 0o600)

    def test_a_lost_journal_is_not_started_again_while_a_backup_holds_it(self):
        """Thena's T50. Only `readiness.py` looked at the backup. The command that starts a journal did not."""
        drive, more = self.base/"drive", self.base/"other"
        for folder in (drive, more):
            folder.mkdir()
        self.begun()
        self.root.chmod(0o700)
        saved, _ = backup.create(drive, self.root, self.now)
        shutil.rmtree(self.j.folder)
        self.j.marker.unlink()                                          # Every trace here is gone, and only the backup knows.
        (self.root/"other").mkdir(mode=0o700)
        with closing(sqlite3.connect(self.root/"other"/"daily.sqlite3")) as db:
            db.execute("CREATE TABLE x(y)")
        (self.root/"other"/"daily.sqlite3").chmod(0o600)
        calls = (lambda: self.j.start(JAN), self.j.records, self.j.verify, self.j.recover, lambda: run.due(self.j), lambda: self.j.miss(DEC, "deadline passed"))
        for call in calls:
            with self.assertRaisesRegex(pj.Missing, "the last backup holds one"):
                call()
        with self.assertRaisesRegex(ValueError, "would replace the only note"):     # Nor may a new backup wipe out that evidence.
            backup.create(more, self.root, self.now+timedelta(hours=1))
        self.assertEqual((list(more.iterdir()), self.j.folder.exists()), ([], False))
        away = self.base/"away"
        saved.rename(away)                                               # The drive is not connected, so nobody can tell.
        self.assertEqual(self.j.records(), [])
        with self.assertRaisesRegex(pj.Missing, "could not be read.*not connected.*Nothing was started"):
            self.j.start(JAN)
        built = readiness.build(readiness.journal_facts(self.j), self.now, saved=readiness.backup_facts(self.root, self.now+timedelta(days=1)))
        self.assertEqual({i["name"]: i["state"] for i in built["requirements"] if i["name"] in ("Journal", "Backup")}, dict(Journal=readiness.UNKNOWN, Backup=readiness.UNKNOWN))
        away.rename(saved)
        receipt = self.root/backup.RECEIPT
        good = receipt.read_text()
        receipt.write_text("{}")
        with self.assertRaisesRegex(pj.Missing, "could not be read.*damaged"):
            self.j.start(JAN)
        self.assertFalse(self.j.folder.exists())
        receipt.write_text(good)
        (self.base/"new").mkdir()
        backup.restore(saved, self.base/"new"/"AEGIS")
        self.assertEqual(pj.Journal(self.base/"new"/"AEGIS", lambda: self.now).verify()["records"], 2)

    def test_a_journal_that_was_emptied_is_not_started_again_either(self):
        self.begun()
        self.root.chmod(0o700)
        (self.base/"drive").mkdir()
        backup.create(self.base/"drive", self.root, self.now)
        with closing(sqlite3.connect(self.j.path)) as db:
            db.executescript("DROP TRIGGER events_delete; DELETE FROM events")
        self.j.marker.unlink()
        for call in (self.j.verify, lambda: run.due(self.j), lambda: self.j.start(JAN)):
            with self.assertRaisesRegex(pj.Missing, "the last backup holds one"):
                call()

    def test_a_backup_from_before_the_first_journal_is_no_obstacle(self):
        (self.root/"other").mkdir(parents=True, mode=0o700)
        self.root.chmod(0o700)
        with closing(sqlite3.connect(self.root/"other"/"daily.sqlite3")) as db:
            db.execute("CREATE TABLE x(y)")
        (self.root/"other"/"daily.sqlite3").chmod(0o600)
        (self.base/"drive").mkdir()
        backup.create(self.base/"drive", self.root, self.now)
        self.begun()
        self.assertEqual(self.j.verify()["records"], 2)

    def test_a_backup_or_receipt_shows_there_was_one(self):
        with patch.object(readiness.backup, "receipt", lambda *_: dict(files={"paper-journal-v1/daily.sqlite3": {}})):
            self.assertTrue(readiness.backed_up(self.root, self.now))
        self.assertFalse(readiness.backed_up(self.root, self.now))
        self.assertIn("backup holds one", readiness.journal_facts(self.j, earlier=True)["error"])
        self.assertIn("not in this journal", readiness.journal_facts(self.j, "0"*64)["error"])


class CheckMode(Case):
    """It must be impossible to save, rank or measure anything."""
    def test_it_reaches_no_journal_no_file_and_no_result(self):
        doc = self.doc(DEC)
        with self.sealed():
            got = run.check(DEC, doc, self.market, lambda: self.now)
        self.assertTrue(got["complete"] and got["check_only"])
        self.assertEqual(set(got), {"check_only", "day", "complete", "enough", "settled", "blocking", "refused", "rejected", "outside", "requests"})
        text = json.dumps(got)
        for word in ("CIK-", "score", "ranking", "price", "return", "value"):
            self.assertNotIn(word, text)
        self.assertFalse(self.root.exists())

    def sealed(self):
        stack = ExitStack()
        for target in ("sqlite3.connect", "snapshots.database", "os.open", "pathlib.Path.open", "builtins.open"):
            stack.enter_context(patch(target, side_effect=AssertionError(target)))
        for name in ("rank", "decide", "execute", "report", "orders", "_rebalance"):
            stack.enter_context(patch.object(rules, name, side_effect=AssertionError(name)))
        for name in ("__init__", "_append", "_write", "records"):
            stack.enter_context(patch.object(pj.Journal, name, side_effect=AssertionError(name)))
        return stack

    def test_no_price_of_a_bar_set_aside_is_shown(self):
        """Thena's T50. The bar itself was in the result."""
        def add(page):
            if len(rows := page["bars"].get("AAA", [])) > 1:
                rows.append(dict(t="2026-12-06T00:00:00-05:00", o=9876, h=9877, l=9875, c=9876, v=43210))
        self.market.edit = add
        got = run.check(DEC, self.doc(DEC), self.market, lambda: self.now)
        self.assertEqual(got["outside"], [dict(symbol="AAA", date="2026-12-06", day="Sunday", expected=True, adjustment="raw")])
        out = StringIO()
        with redirect_stdout(out):
            run.say_check(got)
        self.assertIn("2026-12-06 is a Sunday", out.getvalue())
        self.assertNotRegex(json.dumps(got)+out.getvalue(), "987[567]|43210")

    def test_answers_that_come_too_late_do_not_complete_it(self):
        """Thena's T50. The clock was read before each request, but not after the last answer."""
        doc = self.doc(DEC)
        run.check(DEC, doc, self.market, lambda: self.now)
        pages, left = len(self.market.log), []
        opening, start = v1.schedule(DEC)["opening"], self.now
        for end, types_to, words in ((opening, None, "the US market opens"), (opening-timedelta(seconds=1), None, None), (opening-timedelta(seconds=1), date(2026, 9, 23), "more than 100 days old")):
            self.now, left[:] = start, range(pages)
            def slow(request, symbols, token):
                raw = self.market(request, symbols, token)
                left.pop()
                if not left:                                             # The very last page.
                    self.now = end
                return raw
            with self.subTest(end=end, types_to=types_to):
                if words is None:
                    self.assertTrue(run.check(DEC, doc, slow, lambda: self.now)["complete"])
                else:
                    with self.assertRaisesRegex(ValueError, words):
                        run.check(DEC, doc, slow, lambda: self.now, types_to=types_to)

    def test_it_says_what_is_missing(self):
        gone = [s for s in (self.market.symbol(i) for i in range(20, 60))]
        for s in gone:
            self.market.halted[s] = {DAYS[DAYS.index(DEC)-3]}
        got = run.check(DEC, self.doc(DEC), self.market, lambda: self.now)
        self.assertEqual((got["complete"], got["enough"], got["settled"]), (False, False, 477))
        self.assertEqual({s for s, _ in got["blocking"]}, set(gone))
        out = StringIO()
        with redirect_stdout(out):
            run.say_check(got)
        self.assertIn("NOT COMPLETE · 477 stocks", out.getvalue())

    def test_its_provider_can_never_lead_to_a_record(self):
        with patch.object(run, "CHECK", str(DEC)):
            send = run.CheckOnly(DEC, ("made-up", "made-up"), pause=lambda s: None)
        self.j.start(DEC)
        before = self.j.path.read_bytes()
        for call in (lambda: pj.take_decision(self.j, DEC, self.doc(DEC), send), lambda: run.decide(self.j, self.doc(DEC), send), lambda: pj.take_opening(self.j, DEC, send, source="x")):
            with self.assertRaisesRegex(ValueError, "for a check only"):
                call()
        self.assertEqual(self.j.path.read_bytes(), before)
        for bad in (pi.Request("raw", DAYS[-300], DAYS[-300]), *pi.ranking_plan(JAN)):
            with self.assertRaisesRegex(ValueError, "not in the approved plan"):
                send(bad, ["AAA"], None)
        self.assertEqual(send.calls, 0)

    def test_it_is_locked_and_opens_for_one_month_only(self):
        self.assertIsNone(run.CHECK)
        for approved, day in ((None, DEC), (str(JAN), DEC), ("2026-12-3", DEC), (True, DEC)):
            with patch.object(run, "CHECK", approved), self.assertRaisesRegex(ValueError, "Locked"):
                run.CheckOnly(day, ("made-up", "made-up"))
        with patch.object(run, "CHECK", str(APR)), self.assertRaisesRegex(ValueError, "April 2026"):
            run.CheckOnly(APR, ("made-up", "made-up"))


class Limits(unittest.TestCase):
    """Thena: the checklist gave 8 January for the check, but the stock list is refused after 5 January."""
    def test_the_window_closes_before_the_file_is_too_old(self):
        first, ends = run.limits(DEC, date(2026, 9, 30))
        self.assertEqual(run.nz(first), "Fri 01 Jan 2027 19:00 NZ")
        self.assertEqual([run.nz(t) for t, _ in ends], ["Tue 05 Jan 2027 03:30 NZ", "Sat 09 Jan 2027 18:00 NZ"])   # The end of 8 January in New York.
        self.assertIn("window closes", ends[0][1])
        run.in_time(DEC, ends[0][0]-timedelta(seconds=1), date(2026, 9, 30))
        for now, words in ((ends[0][0], "Too late since Tue 05 Jan 2027 03:30 NZ, because the US market opens"), (first-timedelta(seconds=1), "Too early")):
            with self.assertRaisesRegex(ValueError, words):
                run.in_time(DEC, now, date(2026, 9, 30))

    def test_the_file_can_be_the_earlier_limit(self):
        first, ends = run.limits(JAN, date(2026, 9, 30))
        self.assertIn("type file", ends[0][1])
        self.assertLess(ends[0][0], first)                               # Too old before the month can be decided at all.
        with self.assertRaisesRegex(ValueError, "ends on 2026-09-30, is more than 100 days old"):
            run.in_time(JAN, first, date(2026, 9, 30))
        run.in_time(JAN, first, date(2026, 12, 31))

    def test_both_limits_agree_with_the_code_that_enforces_them(self):
        first, ends = run.limits(DEC, date(2026, 9, 30))
        doc = lambda now: dict(schema=1, source="invented", captured=now.isoformat(), rows=[])
        self.assertEqual(pi.roster(doc(ends[0][0]-timedelta(seconds=1)), DEC, ends[0][0]-timedelta(seconds=1)), [])
        with self.assertRaisesRegex(ValueError, "not captured inside the decision window"):
            pi.roster(doc(ends[0][0]), DEC, ends[0][0])
        self.assertTrue(run.stock_list.fresh(date(2026, 9, 30), ends[1][0]-timedelta(seconds=1)))
        self.assertFalse(run.stock_list.fresh(date(2026, 9, 30), ends[1][0]))


class Month(Case):
    def test_the_list_is_still_the_top_100_of_the_500(self):
        """Worked out here from the invented prices alone: median price times volume over 60 sessions, then the 252 to 21 session return."""
        self.j.start(DEC)
        self.decide(DEC)
        plan, i = self.j.history()[1], DAYS.index(DEC)
        price = lambda s, d: round(1.01*round(float(self.market.price(s, d)), 6), 6)    # A close as the provider quotes it.
        volume = lambda s: 1_000_000+7*sum(map(ord, s))*ord(s[-1])
        names = {r["symbol"] for r in self.market.listings() if r["kind"] == "common"}
        traded = {s: median(Fraction(str(price(s, d)))*volume(s) for d in DAYS[i-59:i+1]) for s in names}
        ids = {r["symbol"]: r["id"] for r in self.market.listings()}                      # Equal scores go by company ID.
        pool = sorted(names, key=lambda s: (-traded[s], ids[s]))[:500]
        score = {s: Fraction(str(price(s, DAYS[i-21])))/Fraction(str(price(s, DAYS[i-252]))) for s in pool}
        got = [plan["symbols"][k] for k, _ in plan["ranking"]]
        self.assertEqual((set(got), got[:100]), (set(pool), sorted(pool, key=lambda s: (-score[s], ids[s]))[:100]))
        self.assertEqual((rules.RULE, rules.POOL, rules.PICKS, rules.BOOKS), ("monthly-252-21.draft4", 500, 100, {"momentum": 100, "benchmark": 500}))
        self.record(DEC)
        book = self.j.history()[2]["books"]
        self.assertEqual((len(book["momentum.original"]["holdings"]), len(book["benchmark.original"]["holdings"])), (100, 500))

    def test_two_months_with_corporate_actions(self):
        self.j.start(DEC)
        self.decide(DEC)
        self.record(DEC)
        self.decide(JAN)
        (split, paid, _), *_ = self.change(JAN)
        digest, _, result = self.record(JAN)
        done = self.j.history()[-1]
        self.assertEqual((done["actions"][split]["ratio"], done["actions"][split]["cash"], sorted(result["events"])), ([2, 1], 0, sorted([split, paid])))
        self.assertGreater(done["actions"][paid]["cash"], 0)
        self.assertEqual({b["holding"] for b in run.counted(self.j).values()}, {split, paid})
        self.assertGreater(book_match.match(self.j.history())["counts"]["cash"], 0)    # The separate ledger finds the same shares and cash.
        self.decide(FEB)
        self.record(FEB)                                                  # The same records are still shown, and are not counted again.
        self.assertEqual((self.j.history()[-1]["actions"], self.j.verify()["unaudited"]), ({}, 0))

    def test_the_other_reports_read_a_test_that_began_in_january(self):
        self.now = volume_final(DEC)
        self.j.start(JAN)
        for day in (JAN, FEB):
            self.decide(day)
            self.record(day)
        history = self.j.history()
        got = book_match.match(history)                                    # Raises if the separate ledger differs.
        self.assertGreater(got["compared"], 1000)
        self.assertEqual(len(loss_review.explain(history)["periods"]), 1)
        built = readiness.build(readiness.journal_facts(self.j), self.now, saved=readiness._item("Backup", readiness.READY, ""), invented=True)
        self.assertEqual((built["deadline"]["month_end"], len(dashboard.report(history, built)["path"])), ("2027-03-31", 2))
        self.assertEqual(dashboard.report(history[:1], built)["issues"], [])
        out = StringIO()
        with redirect_stdout(out):
            rules.terminal(history)
        self.assertNotIn("Missed", out.getvalue())
        self.assertNotIn("DISCRETIONARY", out.getvalue())

    def test_a_withheld_holding_stops_before_any_price_is_asked(self):
        self.j.start(DEC)
        self.decide(DEC)
        self.record(DEC)
        self.decide(JAN)
        _, names, event = self.change(JAN)
        copy = self.feed.add("forward_split", names[0], str(event), old_rate=1, new_rate=2)     # Listed twice under two IDs.
        asked, records = len(self.market.log), len(self.j.records())
        with self.assertRaisesRegex(ValueError, "1 holdings withheld.*one event recorded twice"):
            self.record(JAN)
        self.assertEqual((len(self.market.log), len(self.j.records())), (asked, records))
        r = next(r for r in run.actions(self.j, self.feed)[1]["capture"]["records"] if r["id"] == copy["id"])
        self.record(JAN, settled=[dict(id=r["id"], of=ca.stamp(r), finding=ca.LEAVE, evidence="The company announced one split, read by hand")])
        self.assertEqual(self.j.verify()["unaudited"], 0)

    def test_a_record_that_changes_later_withholds_the_next_month(self):
        self.test_two_months_with_corporate_actions()
        self.decide(MAR)
        next(r for k, r in self.feed.rows if k == "cash_dividend")["rate"] = 9
        with self.assertRaisesRegex(ValueError, "changed after it was counted"):
            self.record(MAR)

    def january(self):
        """Ready to record January: (a holding, a listed company we do not hold, and a merger of the holding into NEWCO)."""
        self.j.start(DEC)
        self.decide(DEC)
        self.record(DEC)
        self.decide(JAN)
        self.now = rules.marks_window(v1.schedule(JAN))[0]
        rows, held = self.j.audit(self.j.records()[-1]["digest"])["roster"]["rows"], ca.positions(self.j.history())
        key = sorted(held)[0]
        buyer = next(r for r in rows if r["kind"] == "common" and r["id"] not in held)
        merger = self.feed.add("stock_merger", held[key]["symbols"][1], "2027-01-22", acquirer_symbol="NEWCO", acquirer_rate=1, acquiree_rate=1)
        return key, buyer, merger

    def test_a_company_id_given_by_hand_cannot_replace_a_checked_one(self):
        """Thena's T50. A merger could be booked into the wrong company."""
        key, buyer, _ = self.january()
        self.feed.log.clear()                                              # The first month read the names of its new shares.
        for extra, words in (({buyer["symbol"]: proof("CIK-9999999-COMMON")}, "cannot replace it"), ({"NEWCO": proof("CIK-WRONG")}, "must look like"), ({"NEWCO": proof(5)}, "must look like"), (["NEWCO"], "given as")):
            with self.subTest(extra=extra), self.assertRaisesRegex(ValueError, words):
                run.actions(self.j, self.feed, extra=extra)
        self.assertEqual(self.feed.log, [])                                # Refused before anything was asked.
        self.assertIn("NEWCO is not in the stock list", str(run.actions(self.j, self.feed)[0]["withheld"]))
        with self.assertRaisesRegex(ValueError, f"company ID of {buyer['symbol']}, and no dated rename"):
            run.actions(self.j, self.feed, extra={"NEWCO": proof(buyer["id"])})
        with self.assertRaisesRegex(ValueError, "no dated rename"):          # Nor one new ID for two shares.
            run.actions(self.j, self.feed, extra={"NEWCO": proof("CIK-9999999-COMMON"), "OTHER": proof("CIK-9999999-COMMON")})
        self.assertEqual(run.actions(self.j, self.feed, extra={"NEWCO": proof("CIK-9999999-COMMON")})[0]["withheld"], {})
        self.feed.add("name_change", buyer["symbol"], "2027-01-20", new_symbol="NEWCO")    # A dated rename explains the second symbol.
        result, trail = run.actions(self.j, self.feed, extra={"NEWCO": proof(buyer["id"])})
        self.assertEqual((result["withheld"], result["events"][key][0]["into"], trail["ids"]["NEWCO"], trail["given"]["NEWCO"]), ({}, buyer["id"], buyer["id"], proof(buyer["id"])))
        with self.assertRaisesRegex(ValueError, f"say NEWCO was {buyer['symbol']}"):       # And then another ID contradicts it.
            run.actions(self.j, self.feed, extra={"NEWCO": proof("CIK-9999999-COMMON")})

    def test_only_a_complete_rename_that_had_happened_proves_an_id(self):
        """Thena's second look at T50: a later, undated, damaged or backwards rename had counted as proof."""
        key, buyer, merger = self.january()
        old, extra = buyer["symbol"], {"NEWCO": proof(buyer["id"])}
        good = lambda **k: dict(dict(symbol=old, day="2027-01-20", new_symbol="NEWCO"), **k)
        mid = lambda first, second, **k: (good(day=first, new_symbol="MID"), good(symbol="MID", day=second, **k))
        cases = (("plain", (good(),), True), ("on the day of the merger", (good(day="2027-01-22"),), True), ("two steps", mid("2027-01-11", "2027-01-20"), True),
                 ("after the merger", (good(day="2027-01-25"),), False), ("after the open", (good(day="2027-03-29"),), False), ("undated", (good(day=None),), False),
                 ("new CUSIP damaged", (good(new_cusip="BAD"),), False), ("old CUSIP missing", (good(old_cusip=None),), False),
                 ("steps the wrong way round", mid("2027-01-20", "2027-01-11"), False), ("two steps on one day", mid("2027-01-20", "2027-01-20"), False),
                 ("the CUSIP does not carry on", mid("2027-01-11", "2027-01-20", old_cusip="000000XYZ"), False), ("another CUSIP than the merger", (good(new_cusip="000000XYZ"),), False),
                 ("the other way round", (good(symbol="NEWCO", new_symbol=old, day="2027-01-25"),), True), ("renamed away before the merger", (good(symbol="NEWCO", new_symbol=old),), False))
        for name, renames, fine in cases:
            rows = [self.feed.add("name_change", r.pop("symbol"), r.pop("day"), **r) for r in map(dict, renames)]
            with self.subTest(name=name):
                if fine:
                    self.assertEqual(run.actions(self.j, self.feed, extra=extra)[0]["events"][key][0]["into"], buyer["id"])
                else:
                    with self.assertRaisesRegex(ValueError, "no dated rename that had happened"):
                        run.actions(self.j, self.feed, extra=extra)
            for r in rows:
                self.feed.drop(r)
        self.feed.add("name_change", old, "2027-01-11", new_symbol="NEWCO")                # A split under the new name changes the CUSIP once more.
        merger["acquirer_cusip"] = "000NEWCO9"
        with self.assertRaisesRegex(ValueError, "no dated rename"):
            run.actions(self.j, self.feed, extra=extra)
        self.feed.add("reverse_split", "NEWCO", "2027-01-15", old_rate=2, new_rate=1, new_cusip="000NEWCO9")
        self.assertEqual(run.actions(self.j, self.feed, extra=extra)[0]["withheld"], {})

    def test_the_symbol_at_the_open_follows_the_renames(self):
        ids, move = {"AAA": "CIK-1", "NEWCO": "CIK-1", "ZZZ": "CIK-2"}, lambda day, old, new: dict(id=old+day, kind="name_change", day=day, symbol=old, new_symbol=new)
        for renames, want in (([move("2027-01-20", "AAA", "NEWCO")], "NEWCO"), ([move("2027-01-20", "NEWCO", "AAA")], "AAA"), ([], None), ([move("2027-02-02", "AAA", "NEWCO")], None),
                              ([move("2027-01-11", "AAA", "MID"), move("2027-01-20", "MID", "NEWCO")], "NEWCO"), ([move("2027-01-11", "AAA", "NEWCO"), move("2027-01-20", "NEWCO", "LAST")], "LAST"),
                              ([dict(move("2027-01-20", "AAA", "NEWCO"), day=None)], None)):
            with self.subTest(renames=renames):
                self.assertEqual(ca.current("CIK-1", ids, renames, "2027-02-01"), want)
        self.assertEqual(ca.current("CIK-2", ids, [move("2027-01-20", "ZZZ", "YYY")], "2027-02-01"), "ZZZ")     # The checked list alone decides.

    def test_a_company_id_needs_dated_evidence(self):
        key, buyer, _ = self.january()
        self.feed.log.clear()                                              # The first month read the names of its new shares.
        fine = proof("CIK-9999999-COMMON")
        for change, words in ((None, "needs available, effective, id, source"), ("CIK-9999999-COMMON", "needs available"), ({k: v for k, v in fine.items() if k != "source"}, "needs available"), (dict(fine, extra=1), "needs available"),
                              (dict(fine, source=" "*20), "written source"), (dict(fine, source=5), "written source"), (dict(fine, effective="soon"), "effective day"), (dict(fine, effective="20270120"), "effective day"),
                              (dict(fine, effective=None), "effective day"), (dict(fine, available="2027-01-20"), "exact time"), (dict(fine, available="2027-01-20T09:00:00"), "exact time"),
                              (dict(fine, available=(self.now+timedelta(seconds=1)).isoformat()), "after it was used"), (dict(fine, effective="2027-02-02"), "in force only from")):
            with self.subTest(change=change), self.assertRaisesRegex(ValueError, words):
                run.actions(self.j, self.feed, extra={"NEWCO": change})
        self.assertEqual(self.feed.log, [])
        with self.assertRaisesRegex(ValueError, "in force only from 2027-01-25, after 2027-01-22"):     # Before the open, but after the merger that needs it.
            run.actions(self.j, self.feed, extra={"NEWCO": dict(fine, effective="2027-01-25")})
        self.assertEqual(run.actions(self.j, self.feed, extra={"NEWCO": dict(fine, available=self.now.isoformat(), effective="2027-01-22")})[0]["withheld"], {})

    def test_the_evidence_is_saved_and_checked_again(self):
        key, buyer, _ = self.january()
        self.feed.add("name_change", buyer["symbol"], "2027-01-20", new_symbol="NEWCO")
        self.market.today = v1.schedule(JAN)["opening"].date()
        real = run.actions
        for change, words in ((lambda t: t.pop("given"), "neither in the stock list nor given"), (lambda t: t["given"]["NEWCO"].update(available="2027-02-20T09:00:00-05:00"), "after it was used"),
                              (lambda t: t["given"]["NEWCO"].update(effective="2027-01-25"), "in force only from"), (lambda t: t["given"]["NEWCO"].update(source=""), "written source"),
                              (lambda t: next(r for r in t["capture"]["records"] if r["kind"] == "name_change").update(day="2027-01-29"), "no dated rename that had happened")):
            def altered(*a, **k):
                result, trail = real(*a, **k)
                trail = json.loads(json.dumps(trail))
                change(trail)
                return result, trail
            with self.subTest(words=words), patch.object(run, "actions", altered), patch.object(pj, "check_trail"), self.assertRaisesRegex(ValueError, words):
                run.record(self.j, self.other(buyer), self.feed, extra={"NEWCO": proof(buyer["id"])})
            self.now += timedelta(seconds=1)
        with patch.object(run, "actions", altered), patch.object(pj, "check_trail"), patch.object(pj, "trail_ids"):
            run.record(self.j, self.other(buyer), self.feed, extra={"NEWCO": proof(buyer["id"])})
        with patch.object(pj, "check_trail"), self.assertRaisesRegex(ValueError, "no dated rename that had happened"):
            self.j.verify()

    def test_a_supported_rename_is_recorded_and_verified(self):
        key, buyer, _ = self.january()
        self.feed.add("name_change", buyer["symbol"], "2027-01-20", new_symbol="NEWCO")
        self.market.today = v1.schedule(JAN)["opening"].date()
        digest, *_ = run.record(self.j, self.other(buyer), self.feed, extra={"NEWCO": proof(buyer["id"])})
        audit = self.j.audit(digest)
        self.assertEqual((audit["trail"]["given"], audit["renamed"][buyer["id"]]), ({"NEWCO": proof(buyer["id"])}, "NEWCO"))     # Its price is asked for under the new symbol.
        self.assertEqual(self.j.verify()["unaudited"], 0)

    def other(self, buyer):
        """The invented market, which also knows the listed company by its new symbol."""
        def send(request, symbols, token):
            return self.market(request, [buyer["symbol"] if s == "NEWCO" else s for s in symbols], token).replace(f'"{buyer["symbol"]}"'.encode(), b'"NEWCO"')
        return send

    def test_a_note_needs_evidence_for_the_id_it_adds_to_a_decision(self):
        files = Files(self.market, DEC)
        rows = {r["symbol"]: r for r in self.doc(DEC)["rows"]}
        symbol = next(s for s, r in rows.items() if r["kind"] == "common")
        lost = json.loads(files.companies)
        at = lost["fields"].index("ticker")
        lost["data"] = [r for r in lost["data"] if r[at] != symbol]                         # The SEC list lacks it, so only a note can name it.
        key, companies = rows[symbol]["id"], json.dumps(lost).encode()
        note = dict(kind="common", listed=None, evidence="Invented annual report", checked=self.now.isoformat(), name="Invented", id=key)
        build = lambda **k: run.stocks(DEC, files.listing, files.midas, companies, self.now, self.now, {symbol: dict(note, **k)})[0]
        for change, words in (({}, "needs available"), (dict(identity=proof("CIK-9999999-COMMON", available=self.now.isoformat(), effective="2026-12-31")), "its evidence is for"),
                              (dict(identity=proof(key)), "after it was used"), (dict(identity=proof(key, available=self.now.isoformat(), effective="2027-01-04")), "in force only from")):
            with self.subTest(words=words), self.assertRaisesRegex(ValueError, words):
                build(**change)
        item = proof(key, available=self.now.isoformat(), effective="2026-12-31")
        doc = build(identity=item)
        self.assertEqual((doc["given"], next(r["id"] for r in doc["rows"] if r["symbol"] == symbol)), ({symbol: item}, key))
        self.assertNotIn("given", self.doc(DEC))                            # A note without an ID, or no note, needs nothing.
        self.assertNotIn("given", build(id=None))
        self.j.start(DEC)
        for bad in ({symbol: dict(item, source="")}, {symbol: dict(item, id="CIK-9999999-COMMON")}, {"NOTLISTED": item}, [], {symbol: proof(key)}):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                run.decide(self.j, dict(doc, given=bad), self.market)
        self.assertEqual(self.market.log, [])
        run.decide(self.j, doc, self.market)
        self.assertEqual(self.j.verify()["unaudited"], 0)

    def test_a_saved_company_id_is_compared_with_the_stock_list_again(self):
        self.j.start(DEC)
        self.decide(DEC)
        self.record(DEC)
        self.decide(JAN)
        self.change(JAN)
        real, day = run.actions, JAN
        def swapped(*a, **k):
            result, trail = real(*a, **k)
            symbol = sorted(trail["ids"])[-1]
            return result, dict(trail, ids={**trail["ids"], "OTHER": trail["ids"][symbol]})
        with patch.object(run, "actions", swapped), self.assertRaisesRegex(ValueError, "nor given with evidence"):
            self.record(day)
        with patch.object(run, "actions", swapped), patch.object(pj, "trail_ids", lambda *a: None):
            self.record(day)
        with self.assertRaisesRegex(ValueError, "nor given with evidence"):  # And once more when the journal is verified.
            self.j.verify()

    def test_an_edited_trail_is_noticed(self):
        self.j.start(DEC)
        self.decide(DEC)
        self.record(DEC)
        self.decide(JAN)
        self.change(JAN)
        self.record(JAN)
        records = self.j.records()
        past, event, audit = self.j._history(records[:-1]), records[-1]["event"], self.j.audit(records[-1]["digest"])
        with self.j._read() as db:
            data = json.loads(self.j._stored(db)[records[-1]["inputs"]])
        pj.check_audit(past, event, data, audit)
        t = audit["trail"]
        capture = t["capture"]
        for name, change in dict(record=dict(t, capture=dict(capture, records=capture["records"][1:])), symbols=dict(t, capture=dict(capture, symbols=capture["symbols"][1:])),
                                 late=dict(t, capture=dict(capture, finished="2027-03-01T00:00:00+00:00")), using=dict(t, using={})).items():
            with self.subTest(name), self.assertRaisesRegex(ValueError, "corporate action records"):
                pj.check_audit(past, event, data, dict(audit, trail=change))
        with self.assertRaisesRegex(ValueError, "do not continue"):
            pj.counted_after({"x": {}}, event, audit)

    def test_early_late_and_out_of_order(self):
        self.now = v1.schedule(DEC)["ready"]
        self.j.start(DEC)
        with self.assertRaisesRegex(ValueError, "Too early. The day's volume"):
            run.decide(self.j, None, self.market)
        with self.assertRaisesRegex(ValueError, "not decided yet"):
            run.record(self.j, self.market, self.feed)
        self.decide(DEC)
        with self.assertRaisesRegex(ValueError, "already decided"):
            self.decide(DEC)
        with self.assertRaisesRegex(ValueError, "Nothing was requested"):
            run.record(self.j, self.market, self.feed)
        self.assertEqual(self.feed.log, [])


class Lists(Case):
    def test_the_stock_list(self):
        files = Files(self.market, DEC)
        make = lambda **c: run.stocks(**{**dict(day=DEC, listing=files.listing, midas=files.midas, companies=files.companies, saved=self.now, now=self.now), **c})
        doc, problems = make()
        kinds = {r["symbol"]: r["kind"] for r in doc["rows"]}
        self.assertEqual((problems, sum(k == "common" for k in kinds.values()), kinds["AAD"]), ({}, 517, "fund"))
        self.assertTrue(all(r["id"].startswith("CIK-") for r in doc["rows"] if r["kind"] == "common"))
        self.assertIn("sha256", doc["source"])
        for ahead in (timedelta(seconds=1), timedelta(hours=6), timedelta(hours=24)):    # Thena's T50. Up to a day ahead was accepted.
            with self.assertRaisesRegex(ValueError, "still to come"):
                make(saved=self.now+ahead)
        old = Files(self.market, DAYS[DAYS.index(DEC)-1])
        for change in (dict(listing=old.listing), dict(now=v1.schedule(DEC)["ready"]-timedelta(hours=1))):
            with self.assertRaisesRegex(ValueError, "must be from 2026-12-31 US or later"):
                make(**change)

    def test_a_type_file_from_2026_opens_only_here(self):
        text = lambda *days: "Date,Security,Ticker,TradeVolForOddLots('000)\n"+"".join(f"{d},Stock,AAA,5\n" for d in days)
        with self.assertRaisesRegex(ValueError, "2026 data stays closed"):
            universe_check.read_midas(text("2026-09-30"))
        def file(*days):
            with zipfile.ZipFile(self.base/"types.zip", "w") as z:
                z.writestr("data.csv", text(*days))
            return self.base/"types.zip"
        self.assertEqual(run.types(file("2026-07-01", "2026-09-30"), DEC)[1], date(2026, 9, 30))
        for days, words in ((("2026-04-01", "2026-06-30"), "starts before 2026-07-01"), (("2026-10-01", "2027-01-04"), "after 2026-12-31")):
            with self.assertRaisesRegex(ValueError, words):
                run.types(file(*days), DEC)


class Commands(Case):
    """The command line itself, with an invented provider behind the real request addresses."""
    def setUp(self):
        super().setUp()
        self.prompts = 0

    def download(self, host, path, *, paper=None, sec_contact=None):
        if host == feeds.LISTING_HOST:
            return Files(self.market, self.market.today).listing[feeds.LISTING_PATHS.index(path)]
        self.assertEqual((host, paper), (feeds.ALPACA_HOST, ("made-up", "made-up")))
        url = urlsplit(path)
        q = {k: v[0] for k, v in parse_qs(url.query).items()}
        token = q.pop("page_token", None)
        if url.path == "/v1/corporate-actions":
            return self.feed(q, token)
        self.assertEqual((url.path, q["feed"], q["timeframe"]), ("/v2/stocks/bars", "sip", "1Day"))
        return self.market(pi.Request(q["adjustment"], date.fromisoformat(q["start"][:10]), date.fromisoformat(q["end"][:10]), date.fromisoformat(q["asof"])), q["symbols"].split(","), token)

    def keys(self):
        self.prompts += 1
        return "made-up", "made-up"

    def files(self, day):
        files, folder = Files(self.market, day), self.base
        with zipfile.ZipFile(folder/"types.zip", "w") as z:
            z.writestr("data.csv", "Date,Security,Ticker,TradeVolForOddLots('000)\n"+"".join(f"{d},{k},{s},5\n" for d in files.midas[0]["AAA"] for s, k in files.types.items()))
        (folder/"companies.json").write_bytes(files.companies)
        return ["--types", str(folder/"types.zip"), "--companies", str(folder/"companies.json"), "--companies-saved", self.now.isoformat()]

    def run_main(self, *args, price=True, actions=True, check=None):
        out, err = StringIO(), StringIO()
        with (patch.object(pi, "ACTIVE", price), patch.object(ca, "ACTIVE", actions), patch.object(run, "CHECK", check), patch.object(pi, "PAUSE", 0), patch("feeds.download", self.download),
              patch("market.paper_credentials", self.keys), redirect_stdout(out), redirect_stderr(err)):
            code = run.main(list(args), self.root, lambda: self.now)
        return code, out.getvalue()+err.getvalue()

    def test_locked_means_nothing_is_read_asked_or_made(self):
        nothing = ["--types", "/none", "--companies", "/none", "--companies-saved", "now"]
        for args in (["--start", str(JAN)], ["--decide", *nothing], ["--record", "--settled", "/none"], ["--miss", "deadline passed"], ["--review", "a", "b", "c"], ["--check", str(DEC), *nothing]):
            with self.subTest(args=args[0]):
                code, text = self.run_main(*args, price=False, actions=False)
                self.assertEqual((code, "Locked" in text, "none" in text), (1, True, False))
        self.assertEqual((self.prompts, self.market.log, self.feed.log, self.root.exists()), (0, [], [], False))
        code, text = self.run_main("--status", price=False, actions=False)
        self.assertEqual(code, 0)
        self.assertIn("2027-01-29 · decide Sat 30 Jan 2027 19:00 NZ to Tue 02 Feb 2027 03:30 NZ", text)
        self.assertFalse(self.root.exists())

    def test_the_switches_in_this_version(self):
        self.assertEqual((pi.ACTIVE, ca.ACTIVE, run.CHECK), (False, False, None))

    def test_a_whole_month_from_the_command_line(self):
        self.market.today, self.now = JAN, volume_final(JAN)
        code, text = self.run_main("--decide", *self.files(JAN))
        self.assertEqual((code, self.prompts), (1, 0))
        self.assertIn("Choose the first month", text)
        self.assertEqual(self.run_main("--start", str(JAN))[0], 0)
        code, text = self.run_main("--decide", *self.files(JAN))
        self.assertEqual(code, 0, text)
        for words in ("First limit Tue 02 Feb 2027 03:30 NZ", "0 common stocks not matched", "Decided 2027-01-29", "Keep that receipt outside"):
            self.assertIn(words, text)
        self.now = rules.marks_window(v1.schedule(JAN))[0]
        self.market.today = self.now.date()
        code, text = self.run_main("--record", actions=False)
        self.assertEqual((code, self.prompts), (1, 1))
        self.assertIn("not approved corporate action records", text)
        code, text = self.run_main("--record")
        self.assertEqual(code, 0, text)
        self.market.today, self.now = FEB, volume_final(FEB)
        self.assertEqual(self.run_main("--decide", *self.files(FEB))[0], 0)
        self.change(FEB)
        self.now = rules.marks_window(v1.schedule(FEB))[0]
        code, text = self.run_main("--record")
        self.assertEqual(code, 0, text)
        self.assertIn("2 holdings with corporate actions", text)
        self.assertEqual((self.j.verify()["records"], self.j.verify()["unaudited"], rules.report(self.j.history())["missed"]), (5, 0, []))
        code, text = self.run_main("--status")
        self.assertIn("First month 2027-01-29", text)
        self.now = v1.schedule(MAR)["opening"]
        code, text = self.run_main("--miss", rules.DISCRETIONARY)
        self.assertEqual((code, self.j.history()[-1]["kind"]), (0, "missed"))

    def test_the_check_from_the_command_line_leaves_the_journal_alone(self):
        self.j.start(DEC)
        before = {p: (p.read_bytes(), p.stat().st_mtime_ns) for p in self.root.rglob("*") if p.is_file()}
        code, text = self.run_main("--check", str(DEC), *self.files(DEC), price=False, actions=False, check=str(DEC))
        self.assertEqual(code, 0, text)
        self.assertIn("COMPLETE · 517 stocks", text)
        self.assertEqual({p: (p.read_bytes(), p.stat().st_mtime_ns) for p in self.root.rglob("*") if p.is_file()}, before)
        self.assertEqual({tuple(r) for r, _, _ in self.market.log}, {tuple(r) for r in pi.ranking_plan(DEC)})
        self.market.edit = lambda page: page.update(bars={})
        code, text = self.run_main("--check", str(DEC), *self.files(DEC), price=False, actions=False, check=str(DEC))
        self.assertEqual((code, "NOT COMPLETE" in text), (3, True))        # Thena's T50. It ended as if all was well.
        self.market.edit, self.prompts = None, 1
        self.now = v1.schedule(DEC)["opening"]
        code, text = self.run_main("--check", str(DEC), *self.files(DEC), price=False, actions=False, check=str(DEC))
        self.assertEqual((code, self.prompts), (1, 1))                    # Too late, and noticed before the keys are asked for.
        self.assertIn("Too late since Tue 05 Jan 2027 03:30 NZ", text)

    def test_the_real_journal_is_closed_and_takes_real_prices_only(self):
        with patch.object(pj.snapshots, "ROOT", self.root):
            self.assertTrue(self.j.live)
            with self.assertRaisesRegex(ValueError, "stays closed"):
                self.j.start(DEC)
            self.assertFalse(self.root.exists())
            with patch.object(pi, "ACTIVE", True):
                self.j.start(DEC)
                with self.assertRaisesRegex(ValueError, "only takes prices from the real provider"):
                    self.decide(DEC)
        self.assertFalse(self.j.live)

    def test_the_demo(self):
        out = StringIO()
        with redirect_stdout(out):
            self.assertEqual(run.main(["--demo"], self.root), 0)
        self.assertIn("5 records recalculated and correct · 0 missed months · 0 without an audit trail", out.getvalue())
        self.assertFalse(self.root.exists())


if __name__ == "__main__":
    unittest.main()

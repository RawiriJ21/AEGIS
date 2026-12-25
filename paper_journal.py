"""Permanent private journal for paper trading, and a full rehearsal in an invented market. Places no orders."""
import argparse
from contextlib import closing, contextmanager
from datetime import datetime, timedelta, timezone
import fcntl
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import sqlite3
import sys
from tempfile import TemporaryDirectory
import zlib

from aegis import NZ
import backup
import forward_paper as v1
import corporate_actions
import paper_inputs as inputs
import paper_rules as rules
from sessions import DAYS, no_session, volume_final
import snapshots

FOLDER = "paper-journal-v1"
REGIME = 220  # The daily closes our regime definition needs.


COMPANY = re.compile(r"CIK-[1-9]\d{0,9}-COMMON(?:-[A-Z])?")


def regime_note(day):
    """Descriptive only. It never changes a decision."""
    i = DAYS.index(day)
    if any((d.year, d.month) == inputs.RESERVE for d in DAYS[i-REGIME+1:i+1]):
        return "unknown, needs protected April 2026 prices"
    return "unknown, not supplied"


class Missing(ValueError):
    """There was a paper journal here, and it is gone or shorter. An empty one is only accepted when nothing says otherwise."""


class Interrupted(ValueError):
    """A crash left a half-saved record. The complete ones are unharmed."""


class Journal:
    """Append only. Every record names the one before it and can be recalculated from its saved inputs."""
    def __init__(self, root=snapshots.ROOT, clock=lambda: datetime.now(timezone.utc)):
        self.folder, self.clock = Path(root)/FOLDER, clock

    @property
    def path(self):
        return self.folder/"daily.sqlite3"

    @property
    def live(self):
        """Whether this is the real journal, and not a copy, a rehearsal or a test."""
        return self.folder.resolve() == (snapshots.ROOT/FOLDER).resolve()

    @property
    def marker(self):
        """A small note beside the journal's folder: how many records it had last, and the latest digest."""
        return self.folder.with_name(FOLDER+".json")

    def _expected(self):
        try:
            doc = json.loads(self.marker.read_text())
        except FileNotFoundError:
            return None
        except (OSError, ValueError):
            doc = None
        if not isinstance(doc, dict) or set(doc) != {"records", "receipt"} or type(doc["records"]) is not int or doc["records"] < 1:
            raise Missing(f"The note {self.marker.name} about the paper journal cannot be read. Compare the journal with your outside receipt")
        return doc

    def _backed_up(self, new):
        """Refuse if the last backup holds a journal. Before a `new` one is made, that backup must also be readable, or nobody knows."""
        try:
            files = backup.receipt(self.folder.parent, backup.EVER)["files"]   # A wrong clock must not hide it.
        except FileNotFoundError:                            # No backup was ever recorded.
            return
        except (OSError, ValueError, KeyError, TypeError) as exc:
            files, why = None, str(exc)
        else:
            why = "Its drive is not connected, or its folder was moved"
        if files is None:
            if new:
                raise Missing(f"There is no paper journal here, and the last backup could not be read to see whether there was one. {why}. Nothing was started")
        elif any(name.startswith("paper-journal") for name in files):
            raise Missing("The paper journal is missing, but the last backup holds one. Do not start a new one. Restore a checked backup")

    def _present(self, new=False):
        """Refuse to treat a journal that was deleted or moved as a new one. False means nothing says there ever was one here."""
        if self.path.exists():
            return True
        doc = self._expected()
        left = sorted(p.name for p in self.folder.iterdir()) if self.folder.is_dir() else []
        if doc or left:
            had = f"It had {doc['records']} records, latest receipt {doc['receipt']}" if doc else f"Its folder still holds {', '.join(left[:3])}"
            raise Missing(f"The paper journal is missing. {had}. Do not start a new one. Restore a checked backup")
        self._backed_up(new)
        return False

    def _whole(self, records, new=False):
        """The journal must still hold what the note says it held. It may be longer, if a crash came just after a save.

        One without any record is compared with the last backup too. `new` says its first record is about to be made.
        """
        if not records and self.path.exists():
            self._backed_up(new)
        doc = self._expected()
        if doc and (len(records) < doc["records"] or records[doc["records"]-1]["digest"] != doc["receipt"]):
            raise Missing(f"The paper journal is shorter than before, or was replaced. It had {doc['records']} records, latest receipt {doc['receipt']}. Restore a checked backup")
        return records

    def _mark(self, count, digest):
        """Written after the record is safe. If this fails the record still counts, and the next save writes it again."""
        part = self.marker.with_suffix(".part")
        try:
            with os.fdopen(os.open(part, os.O_CREAT | os.O_TRUNC | os.O_WRONLY | os.O_NOFOLLOW, 0o600), "w") as f:
                json.dump(dict(records=count, receipt=digest), f)
                f.flush()
                os.fsync(f.fileno())
            os.replace(part, self.marker)
        except OSError:
            pass

    @contextmanager
    def _read(self):
        try:
            with snapshots.database(self.folder, False) as db:
                yield db
        except sqlite3.OperationalError as exc:
            if exc.sqlite_errorcode != sqlite3.SQLITE_READONLY_ROLLBACK:
                raise
            raise Interrupted("The last save was interrupted. Complete records are safe. Run paper_journal.py --recover") from None

    def recover(self):
        """Undo a save that a crash cut short, so the journal can be read again. Complete records never change.

        SQLite does this itself when a file is opened for writing. True means there was something to undo.
        """
        try:
            self.records()
            return False
        except Interrupted:
            with snapshots.database(self.folder, True):
                pass
        self.records()
        return True

    @staticmethod
    def _load(db):
        records, previous = [], ""
        for number, (seq, payload, digest) in enumerate(db.execute("SELECT seq, payload, digest FROM events ORDER BY seq"), 1):
            if seq != number or sha256(payload.encode()).hexdigest() != digest:
                raise ValueError("The paper journal is damaged or edited. Stop and restore a backup")
            body = json.loads(payload)
            if body["previous"] != previous:
                raise ValueError("The paper journal is damaged or edited. Stop and restore a backup")
            records.append(dict(body, digest=digest))
            previous = digest
        return records, previous

    def records(self):
        if not self._present():
            return []
        with self._read() as db:
            return self._load(db)[0]

    @staticmethod
    def _sent(db):
        """{digest: note} for every try at opening prices, in order. Each note was saved just before the first request left."""
        if not db.execute("SELECT 1 FROM sqlite_master WHERE name='sent'").fetchone():
            return {}
        found = {}
        for number, (seq, payload, digest) in enumerate(db.execute("SELECT seq, payload, digest FROM sent ORDER BY seq"), 1):
            if seq != number or sha256(payload.encode()).hexdigest() != digest:
                raise ValueError("The paper journal is damaged or edited. Stop and restore a backup")
            found[digest] = json.loads(payload)
        return found

    @staticmethod
    def _history(records):
        return [r["event"] for r in records if r["event"]["kind"] != "note"]

    def history(self):
        return self._history(self.records())

    @contextmanager
    def _write(self):
        """The only write lock. Everything inside is saved together or not at all."""
        if self.live and not inputs.ACTIVE:
            raise ValueError("The real paper journal stays closed. Paper trading is not switched on")
        self._present(new=True)
        with snapshots.database(self.folder, True) as db:
            db.isolation_level = None
            db.execute("PRAGMA synchronous=FULL")
            for table in ("events", "sent"):
                db.execute(f"CREATE TABLE IF NOT EXISTS {table}(seq INTEGER PRIMARY KEY, payload TEXT NOT NULL, digest TEXT NOT NULL UNIQUE)")
            db.execute("CREATE TABLE IF NOT EXISTS inputs(content TEXT PRIMARY KEY, payload BLOB NOT NULL, digest TEXT NOT NULL)")
            for table in ("events", "inputs", "sent"):
                for action in ("UPDATE", "DELETE"):
                    db.execute(f"""CREATE TRIGGER IF NOT EXISTS {table}_{action.lower()} BEFORE {action} ON {table}
                                   BEGIN SELECT RAISE(ABORT, 'The paper journal is append only'); END""")
            db.execute("BEGIN IMMEDIATE")
            try:
                yield db
                db.execute("COMMIT")
            except BaseException:
                db.execute("ROLLBACK")
                raise

    @contextmanager
    def alone(self):
        """Only one try at opening prices may run at a time. The system lets go of the lock by itself if the program stops or crashes."""
        if not self.folder.exists():                         # No journal yet, so there is nothing to protect.
            yield
            return
        handle = os.open(self.folder/"opening.lock", os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
        try:
            try:
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                raise ValueError("Another try at opening prices is still running. Wait for it to finish. No request was made") from None
            yield
        finally:
            os.close(handle)

    def begin(self, day, started, first):
        """Note a try at opening prices just before its first request leaves, so an unfinished one is never forgotten.

        Used by `take_opening`. `first` is that request, with its time. The note names the frozen decision it is for.
        """
        with self._write() as db:
            records, sent = self._load(db)[0], self._sent(db)
            w, plan, _ = rules._due(self._history(records), day)
            if plan is None:
                raise ValueError("No frozen decision")
            if not rules.marks_window(w)[0] <= started <= v1.check_time(datetime.fromisoformat(first[-1])) < rules.marks_window(w)[1]:
                raise ValueError("Outside the window for recording opening prices. No request was made")
            if any(started < datetime.fromisoformat(n["started"]) for n in sent.values()):
                raise ValueError("The computer's clock has moved back. Fix it before trying again. No request was made")
            payload = v1.encode(dict(number=len(sent)+1, day=str(day), decision=decided(records, str(day)), started=started.isoformat(), first=first))
            digest = sha256(payload.encode()).hexdigest()
            db.execute("INSERT INTO sent VALUES (?,?,?)", (len(sent)+1, payload, digest))
        return digest

    def _append(self, make, saved_inputs=None, late=None, audit=None, sent=None):
        """Work out the record while holding the only write lock. `late(time)` is checked again just before saving.

        `sent` is the note `begin` made for this try. New notes are listed in the next record, so a missing one is noticed.
        """
        with self._write() as db:
            records, previous = self._load(db)
            self._whole(records, new=True)
            notes = self._sent(db)
            now = v1.check_time(self.clock())
            if records and now < datetime.fromisoformat(records[-1]["saved"]):
                raise ValueError("The computer's clock has moved back. Fix it before saving")
            history = self._history(records)
            event = make(history, now)
            check_try(records, notes, event, sent, audit, now)
            if audit is not None:  # An incomplete trail is never saved.
                check_audit(history, event, *(json.loads(v1.encode(x)) for x in (saved_inputs, audit)))
                if audit.get("trail") and (listed := next((r["audit"] for r in reversed(records) if r["event"]["kind"] == "decision"), None)):
                    check_ids(audit["trail"]["ids"], json.loads(self._stored(db)[listed])["roster"]["rows"], audit["trail"]["capture"]["records"])
            content = {"inputs": None, "audit": None}
            for name, value in (("inputs", saved_inputs), ("audit", audit)):
                if value is not None:
                    raw = v1.encode(value).encode()
                    content[name], packed = sha256(raw).hexdigest(), zlib.compress(raw, 9)
                    db.execute("INSERT OR IGNORE INTO inputs VALUES (?,?,?)", (content[name], packed, sha256(packed).hexdigest()))
            body = dict(event=event, **content, previous=previous, saved=now.isoformat())
            listed = {d for r in records for d in r.get("sent", ())}
            body.update({k: v for k, v in (("sent", [d for d in notes if d not in listed]), ("try", sent)) if v})
            if event["kind"] == "decision":
                body["regime"] = regime_note(datetime.fromisoformat(event["day"]).date())
            payload = v1.encode(body)
            digest = sha256(payload.encode()).hexdigest()
            db.execute("INSERT INTO events VALUES (?,?,?)", (len(records)+1, payload, digest))
            if late is not None and late(v1.check_time(self.clock())):
                raise ValueError("The deadline passed before the record was saved. Nothing was saved")
        self._mark(len(records)+1, digest)
        return digest

    def start(self, day):
        """Choose the first month, before anything else is recorded. See `paper_rules.begin`."""
        return self._append(lambda h, now: rules.begin(h, day, now), late=lambda t: t >= v1.schedule(day)["opening"])

    def decide(self, day, rows, *, source, captured, audit=None):
        opening = v1.schedule(day)["opening"]
        return self._append(lambda h, now: rules.decide(h, day, rows, source=source, captured=captured, now=now), rows,
                            lambda t: t >= opening, audit)

    def execute(self, day, opens, actions, *, source, audit=None, sent=None):
        final = rules.marks_window(v1.schedule(day))[1]
        return self._append(lambda h, now: rules.execute(h, day, opens, actions, observed=now, source=source),
                            dict(opens=opens, actions=actions), lambda t: t > final, audit, sent)

    def miss(self, day, reason):
        """Close a month without a rebalance. Refused while a try at opening prices is still open. See `check_try`."""
        return self._append(lambda h, now: rules.miss(h, day, reason, now))

    def attempt(self, day, error, requests, started, *, cause=rules.OURS, audit=None, sent=None):
        """Used by `take_opening`, which passes what was really asked for. Nobody can enter one by hand."""
        def make(h, now):
            event = rules.attempt(h, day, error, requests, started, now, cause)
            if audit is None or sent is None:
                raise ValueError("Only a real try at opening prices is recorded, with what was asked for. A person cannot add one")
            return event
        return self._append(make, audit=audit, sent=sent)

    def review(self, holding, finding, evidence):
        """Required before a decision when a holding has had no real price for more than 60 days."""
        return self._append(lambda h, now: rules.review(h, holding, finding, evidence, now))

    def note(self, about, text):
        """A correction or comment. It never changes the record it refers to."""
        if not isinstance(text, str) or not text.strip() or len(text) > 2000:
            raise ValueError("A note needs 1 to 2,000 characters")
        if about not in {r["digest"] for r in self.records()}:
            raise ValueError("No such record")
        return self._append(lambda h, now: dict(rule=rules.RULE, kind="note", about=about, text=text))

    def audit(self, digest):
        """The saved facts behind one record: stock list, evidence, requests, refused symbols and rejected bars."""
        found = [r for r in self.records() if r["digest"] == digest]
        if not found or not found[0]["audit"]:
            raise ValueError("No audit trail for that record")
        with self._read() as db:
            return json.loads(self._stored(db)[found[0]["audit"]])

    @staticmethod
    def _stored(db):
        stored = {}
        for content, packed, digest in db.execute("SELECT content, payload, digest FROM inputs"):
            raw = zlib.decompress(packed) if sha256(packed).hexdigest() == digest else b""
            if sha256(raw).hexdigest() != content:
                raise ValueError("Saved inputs are damaged or edited")
            stored[content] = raw
        return stored

    def verify(self, receipt=None):
        """Recalculate every record from its saved inputs, and check those inputs against the audit trail.

        A receipt noted earlier must still be in the chain.
        """
        records = self.records()
        if not records:
            self._whole(records)
        if receipt is not None and receipt not in {r["digest"] for r in records}:
            raise ValueError("That receipt is not in this journal. Records were removed or replaced")
        if not records:
            return dict(records=0, receipt=None)
        with self._read() as db:
            stored, notes = self._stored(db), self._sent(db)
        past, unaudited, known, counted, listed = [], 0, {}, {}, None
        for n, r in enumerate(records):
            for digest in r.get("sent", ()):
                if digest not in notes or notes[digest]["number"] != len(known)+1:
                    raise ValueError("The note of a try at opening prices was removed or replaced")
                known[digest] = notes[digest]
            e, day = r["event"], None
            if e["kind"] == "note":
                continue
            day, now = datetime.fromisoformat(e["day"]).date(), datetime.fromisoformat(r["saved"])
            if e["kind"] in ("decision", "rebalance") and r["inputs"] not in stored or r["audit"] and r["audit"] not in stored:
                raise ValueError("Saved inputs are missing")
            data = json.loads(stored[r["inputs"]]) if r["inputs"] else None
            if e["kind"] == "decision":
                again = rules.decide(past, day, data, source=e["source"], captured=datetime.fromisoformat(e["captured"]), now=now)
            elif e["kind"] == "rebalance":
                again = rules.execute(past, day, data["opens"], data["actions"], observed=now, source=e["source"])
            elif e["kind"] == "attempt":
                again = rules.attempt(past, day, e["error"], e["requests"], datetime.fromisoformat(e["started"]), now, e["cause"])
            elif e["kind"] == "start":
                again = rules.begin(past, day, now)
            elif e["kind"] == "review":
                again = rules.review(past, e["about"], e["finding"], e["evidence"], now)
            else:
                again = rules.miss(past, day, e["reason"], now)
            if v1.encode(again) != v1.encode(e):
                raise ValueError(f"The {e['kind']} for {day} cannot be reproduced from its inputs")
            check_try(records[:n], known, e, r.get("try"), json.loads(stored[r["audit"]]) if r["audit"] else None, now)
            if r["audit"]:
                audit = json.loads(stored[r["audit"]])
                check_audit(past, e, data, audit)
                if e["kind"] == "decision":
                    listed = audit["roster"]["rows"]
                elif audit.get("trail") and listed is not None:
                    check_ids(audit["trail"]["ids"], listed, audit["trail"]["capture"]["records"])
            elif e["kind"] in ("decision", "rebalance", "attempt"):
                unaudited += 1
            if e["kind"] == "rebalance" and r["audit"]:
                counted = counted_after(counted, e, json.loads(stored[r["audit"]]))
            past.append(e)
        self._whole(records)                                 # Last, so a more exact reason is given first.
        return dict(records=len(records), receipt=records[-1]["digest"], unaudited=unaudited)


def check_ids(ids, listed, records=None):
    """{symbol: company ID} must agree with the checked stock list of the decision. A person can add an ID it lacks, never change one.

    One ID means one share. A second symbol for it needs a dated rename in `records`. Without `records` that is left for later.
    """
    known = {r["symbol"]: r["id"] for r in listed if not r["id"].startswith("SYMBOL-")}
    if not isinstance(ids, dict):
        raise ValueError("Company IDs are given as {symbol: ID}")
    for symbol, key in ids.items():
        if known.get(symbol, key) != key:
            raise ValueError(f"{symbol} is {known[symbol]} in the checked stock list, not {key}. A company ID given by hand cannot replace it")
        if symbol not in known and not (isinstance(key, str) and COMPANY.fullmatch(key)):
            raise ValueError(f"The company ID for {symbol} must look like CIK-1234567-COMMON or CIK-1234567-COMMON-A")
    if records is None:
        return
    links = [(r["symbol"], r["new_symbol"]) for r in records if r["kind"] in ("name_change", "reverse_split") and r.get("new_symbol")]
    owners = {}
    for symbol, key in {**known, **ids}.items():
        owners.setdefault(key, []).append(symbol)
    for key, symbols in owners.items():
        same = {symbols[0]}                                  # Follow the renames from one symbol to every other one.
        while more := {s for pair in links if same & set(pair) for s in pair}-same:
            same |= more
        if odd := sorted(set(symbols)-same):
            raise ValueError(f"{key} is the company ID of {symbols[0]}, and no dated rename leads from there to {odd[0]}")


def counted_after(counted, event, audit):
    """The corporate action records that are in the books after one rebalance. The next month must start from exactly these.

    A holding that still waits for a price has had nothing added yet, so its records are not counted.
    """
    if not (trail := audit.get("trail")):
        return counted
    if trail["booked"] != counted:
        raise ValueError("The corporate action records do not continue from the month before")
    return {**counted, **{k: b for k, b in trail["using"].items() if b["holding"] not in event["carried"]}}


def check_trail(past, day, audit):
    """The dated events must follow from the saved corporate action records, worked out again."""
    t, opening = audit["trail"], v1.schedule(day)["opening"].date()
    held, capture = corporate_actions.positions(past), t["capture"]
    if not capture["finished"] <= audit["started"] or not {s for p in held.values() for s in p["symbols"]} <= set(capture["symbols"]):
        raise ValueError("The corporate action records do not cover every holding, or were read after the prices")
    got = json.loads(v1.encode(corporate_actions.collect(capture, held, opening, t["ids"], booked=t["booked"], used=rules.counted(past), settled=t["settled"])))
    if got["withheld"] or (got["events"], got["renamed"], got["booked"]) != (audit["events"], audit["renamed"], t["using"]):
        raise ValueError("The dated events do not follow from the saved corporate action records")


def decided(records, day):
    """The digest of the frozen decision for one month."""
    return next((r["digest"] for r in reversed(records) if r["event"]["kind"] == "decision" and r["event"]["day"] == day), None)


def check_try(records, notes, event, key, audit, now):
    """One record against the notes made before each first request. `records` are the earlier ones and `notes` those known by then.

    A result needs its own unused note, made for the same frozen decision. A month cannot be closed while a try is open. After the last
    moment a result could be saved, an open try is a crash or a stopped program. It counts as our failure, unless a later try shows
    more. One that was never sent, or was only refused a connection, does not.
    """
    if event["kind"] not in ("attempt", "rebalance", "missed"):
        return
    day, used = event["day"], {r["try"] for r in records if "try" in r}
    if key is not None:
        note = notes.get(key)
        if (note is None or key in used or note["day"] != day or note["decision"] != decided(records, day) or audit is None
                or note["started"] != audit["started"] or note["first"] != audit["asked"][0][:-1]):
            raise ValueError("That try at opening prices was never started, or is already recorded")
        if event["kind"] == "rebalance" and not inputs.replay(datetime.fromisoformat(day).date(), Journal._history(records), audit)[1]:
            raise ValueError("The rebalance was saved before every request was answered")
    elif event["kind"] == "attempt" or event["kind"] == "rebalance" and audit is not None:
        raise ValueError("Only a try that was noted before its first request can be recorded")
    if event["kind"] != "missed" or event["planned"]:
        return
    mine = [d for d, note in notes.items() if note["day"] == day]
    until = rules.marks_window(v1.schedule(datetime.fromisoformat(day).date()))[1]+rules.SLACK
    if (left := [d for d in mine if d not in used]) and now <= until:
        raise ValueError(f"A try at opening prices has not finished yet. Wait for it, or until {until.astimezone(NZ):%d %b %Y %H:%M} NZ")
    causes = {r["try"]: r["event"].get("cause") for r in records if "try" in r}
    decides = [d for d in mine if causes.get(d) not in (rules.NOT_SENT, rules.UNCLEAR)]   # A crash does, until a later try shows more.
    if decides and decides[-1] in left and event["reason"] == rules.WITHHELD:
        raise ValueError(f"The last try for {day} never said how it ended, so it counts as a failure on our side. Log it as {rules.DISCRETIONARY}")


def check_audit(past, event, data, audit):
    """The saved evidence must lead to the saved inputs. `past` is the history before this event."""
    day = datetime.fromisoformat(event["day"]).date()
    if event["kind"] == "attempt":
        same = (sum(a[-1] != inputs.UNSENT for a in audit["asked"]) == event["requests"] and audit["started"] == event["started"] and datetime.fromisoformat(audit["finished"]) <= datetime.fromisoformat(event["logged"])
                and event["cause"] == inputs.cause(day, past, event["error"], audit))
    elif event["kind"] == "decision":
        listed = {r["id"]: r for r in inputs.roster(audit["roster"], day, datetime.fromisoformat(event["captured"]))}
        same = len(listed) == len(data) and all(
            r["id"] in listed and all(r[k] == listed[r["id"]][k] for k in ("symbol", "issuer", "sector", "kind", "listed")) for r in data)
        bars = {r["symbol"]: r["raw"] for r in data}
        for found in audit["halts"].values():
            for why in found.values():
                inputs.notice(why, lambda: datetime.fromisoformat(event["captured"]))
        same = same and all(bars[s].get(d) == [0, 0] for s, found in audit["halts"].items() for d in found)
        # The other way round too: a day without trading needs a halt notice or the provider's own zero-volume bar.
        shown = {(s, d) for s, found in audit["halts"].items() for d in found} | {
            (b["symbol"], b["session"]) for b in audit["rejected"] if b["adjustment"] == "raw" and b["reason"] == "no volume"}
        same = same and all((s, d) in shown for s, found in bars.items() for d, bar in found.items() if bar == [0, 0])
        same = same and not any(bars[s] for s in audit["refused"])
        same = same and all(bars[b["symbol"]].get(b["session"], [0, 0]) == [0, 0] for b in audit["rejected"] if b["adjustment"] == "raw")
        # Bars dated on a day without a session were kept apart. None may hide a regular session, or have found its way into the inputs.
        same = same and all((b["day"], b["expected"]) == no_session(datetime.fromisoformat(b["date"]).date()) and b["date"] not in bars.get(b["symbol"], {})
                            for b in audit.get("outside", ()))
        if "volume_final" in audit and (audit["volume_final"] != volume_final(day).isoformat() or datetime.fromisoformat(audit["started"]) < volume_final(day)):
            raise ValueError("The ranking was made before the day's volume was final")
    else:
        opening = v1.schedule(day)["opening"].date()
        days, opens = inputs.mark_days(past), data["opens"]
        again = inputs.actions_from(audit["prices"], audit["events"], days, opening, opens, rules.counted(past))
        # Every holding must have been compared with its last price, or carry the reason why it could not be.
        skipped = inputs.unchecked(days, opens, again)
        compared = set(days)-set(skipped)
        inputs.one_each(opens, {**rules._labels(past, "symbols"), **audit["renamed"]})
        marks = next((e["marks"] for e in reversed(past) if e["kind"] == "rebalance"), {})
        revised = {k for k, p in audit["prices"].items() if p["raw"][0] != marks[k]}
        if audit.get("trail"):
            check_trail(past, day, audit)
        same = (v1.encode(again) == v1.encode(data["actions"]) and set(audit["revised"]) == revised and set(audit["prices"]) == compared and audit.get("unchecked") == skipped
                and all(p["raw"][1] == opens[k] for k, p in audit["prices"].items()))
    if not same:
        raise ValueError(f"The audit trail for the {event['kind']} of {day} does not lead to its saved inputs")


def _allowed(journal, send):
    """A provider made for a check can never lead to a record, and the real journal only takes prices from the real provider."""
    if getattr(send, "check_only", False):
        raise ValueError("This provider is for a check only. Nothing can be recorded with it")
    if journal.live and not isinstance(send, inputs.Alpaca):
        raise ValueError("The real paper journal only takes prices from the real provider")


def take_decision(journal, day, stock_list, send, halts=None, *, settled=False):
    """Check the stock list, fetch only the planned dates and freeze the ranking. `send` is the price provider.

    With `settled` nothing is asked before the day's volume is final, see `sessions.volume_final`. The real provider always waits for that.
    """
    journal.recover()
    _allowed(journal, send)
    w, started = v1.schedule(day), journal.clock()
    listings, final = inputs.roster(stock_list, day, started), volume_final(day) if settled or isinstance(send, inputs.Alpaca) else None
    if final and started < final:
        raise ValueError(f"Too early. The day's volume can still grow until {final.astimezone(NZ):%d %b %Y %H:%M} NZ. No request was made")
    reader = inputs.Reader(inputs.ranking_plan(day), send, w["ready"], journal.clock, w["opening"])
    rows, finished = inputs.ranking_rows(day, listings, reader, halts=halts), journal.clock()
    audit = dict(reader.facts(), roster=stock_list, halts=halts or {}, started=started.isoformat(), finished=finished.isoformat(), **({"volume_final": final.isoformat()} if final else {}))
    return journal.decide(day, rows, source=stock_list["source"], captured=finished, audit=audit), reader.rejected


def take_opening(journal, day, send, *, source, events=None, renamed=None, trail=None):
    """Fetch the opening prices for the frozen decision and rebalance both books. Nothing is asked for outside the window, and only one try runs at a time.

    `trail` holds the corporate action records that `events` and `renamed` came from. It is saved with the result and checked again.
    """
    _allowed(journal, send)
    if not isinstance(source, str) or not source.strip():  # Our own settings come first. A mistake here is not a failed try.
        raise ValueError("Missing source. No request was made")
    try:                                                     # So the saved try can be followed again from exactly these.
        events, renamed, trail = json.loads(v1.encode([events or {}, renamed or {}, trail]))
    except (TypeError, ValueError):
        raise ValueError("Events and renames must be plain text and whole numbers. No request was made") from None
    with journal.alone():
        return _take_opening(journal, day, send, source, events, renamed, trail)


def _take_opening(journal, day, send, source, events, renamed, trail):
    journal.recover()
    history, started = journal.history(), v1.check_time(journal.clock())
    first, final = rules.marks_window(v1.schedule(day))
    if rules._due(history, day)[1] is None:
        raise ValueError("No frozen decision")
    if not first <= started <= final:
        raise ValueError("Outside the window for recording opening prices. No request was made")
    sent, opens, actions = None, None, None

    def announce(request):
        nonlocal sent
        sent = journal.begin(day, started, request)

    reader = inputs.Reader(inputs.opening_plan(day, inputs.mark_days(history).values()), send, first, journal.clock, final, announce)
    try:
        opens, actions, found = inputs.opening_rows(day, history, reader, events, renamed)
        audit = dict(reader.facts(), **found, **({"trail": trail} if trail else {}), fetches=reader.fetches, started=started.isoformat(), finished=journal.clock().isoformat())
        return journal.execute(day, opens, actions, source=source, audit=audit, sent=sent), found["revised"]
    except (ValueError, OSError) as exc:  # Kept whether or not it is retried. The month stays open.
        if reader.asked:
            short = dict(parts=exc.parts, limit=exc.limit) if isinstance(exc, rules.Withheld) else None
            audit = dict(reader.facts(), fetches=reader.fetches, fault=reader.fault, missing=short is not None, short=short, opens=opens, actions=actions, events=events, renamed=renamed,
                         started=started.isoformat(), finished=journal.clock().isoformat())
            try:
                audit, error = json.loads(v1.encode(audit)), inputs.told(exc)
                journal.attempt(day, error, sum(a[-1] != inputs.UNSENT for a in reader.asked), started, cause=inputs.cause(day, history, error, audit), audit=audit, sent=sent)
            except (ValueError, OSError, sqlite3.Error) as second:
                exc.add_note(f"The failed attempt could not be saved either: {second}")
        raise


def rehearse(market=None):
    """Six invented months with everything that commonly goes wrong. Returns (checks, history).

    Pass a `Market` to keep it, for example to value the books on other days.
    """
    import company_ids
    from paper_fakes import Market
    checks = []
    clock = {"now": None}

    def refused(text, call):
        try:
            call()
        except ValueError:
            checks.append((text, True))
        else:
            checks.append((text, False))

    with TemporaryDirectory() as folder:
        root = Path(folder).resolve()/"AEGIS"
        months = rules._months()[:6]
        market = market or Market(months[0])
        journal = Journal(root, lambda: clock["now"])

        def stock_list():
            """Every common share gets its ID from an invented company list, never from its ticker."""
            listed = [dict(r, name=r["issuer"]) for r in market.listings()]
            raw = json.dumps(dict(fields=["cik", "name", "ticker", "exchange"], data=[[9_000_000+int(r["issuer"][1:]), r["issuer"], r["symbol"], "NYSE"] for r in listed]))
            rows, unknown = company_ids.identify(listed, company_ids.read(raw.encode(), clock["now"]), clock["now"])
            if unknown:
                raise ValueError("An invented company could not be identified")
            return dict(schema=1, source="invented", captured=clock["now"].isoformat(), rows=[{k: v for k, v in r.items() if k != "name"} for r in rows])

        def decide(day, halts=None):
            market.today, clock["now"] = day, v1.schedule(day)["ready"]
            return take_decision(journal, day, stock_list(), market, halts)

        def opening(day, events=None):
            w = v1.schedule(day)
            market.today, clock["now"] = w["opening"].date(), rules.marks_window(w)[0]
            return take_opening(journal, day, market, source="invented", events=events)

        dec, jan, feb, mar, apr, may = months
        w, times = v1.schedule(dec), []

        def slow():
            """The bell rings between writing the record and committing it."""
            times.append(w["opening"] if times else w["ready"])
            return times[-1]

        clock["now"] = w["ready"]
        rows = inputs.ranking_rows(dec, stock_list()["rows"], inputs.Reader(inputs.ranking_plan(dec), market, w["ready"], lambda: clock["now"]))
        late = Journal(root, slow)
        refused("A save that runs past the opening bell is undone", lambda: late.decide(dec, rows, source="invented", captured=w["ready"]))
        checks[-1] = (checks[-1][0], len(times) == 2 and checks[-1][1] and journal.records() == [])
        first = decide(dec)[0]
        refused("A second decision for the same month is refused", lambda: decide(dec))
        size, asked = len(journal.records()), len(market.log)
        clock["now"] = rules.marks_window(w)[1]+timedelta(hours=1)
        refused("Late opening prices are refused before any request", lambda: take_opening(journal, dec, market, source="invented"))
        checks[-1] = (checks[-1][0], checks[-1][1] and len(market.log) == asked)
        clock["now"] = w["ready"]
        journal = Journal(root, lambda: clock["now"])
        opening(dec)
        checks.append(("Work continues after a restart", len(journal.records()) == size+1))

        held = sorted(journal.history()[-1]["books"]["momentum.original"]["holdings"])
        names = journal.history()[0]["symbols"]
        checks.append(("Common shares are known by company, not ticker", all(k.startswith("CIK-") for k in names)))
        session = v1.schedule(jan)["opening"].date()
        event = DAYS[DAYS.index(session)-5]
        market.splits[names[held[0]]], market.dividends[names[held[1]]] = (event, 4), (event, v1.Fraction(1, 100))
        market.gone[names[held[2]]], market.halted[names[held[3]]] = session, {session}
        decide(jan)
        refused("A split or dividend without a dated record is refused", lambda: opening(jan))
        opening(jan, {**{k: market.events(names[k]) for k in held[:2]}, held[2]: [
            dict(kind="takeover", ex=str(session), ratio=[0, 1], cash=30_000_000, into=None, evidence="invented takeover")]})
        book = journal.history()[-1]["books"]["momentum.original"]
        checks.append(("A split, dividend, takeover and halt are all handled", held[2] not in book["holdings"] and book["stuck"] == [held[3]]))

        clock["now"] = v1.schedule(feb)["opening"]
        refused("A late decision is refused, not backfilled", lambda: take_decision(journal, feb, stock_list(), market))
        journal.miss(feb, "deadline passed")
        refused("A holding with no real price for over 60 days needs a written review", lambda: decide(mar))
        journal.review(held[3], "Still halted. No date has been given for trading to resume", "Invented exchange notice, read on the day")
        refused("A large stock with one unexplained gap stops the ranking", lambda: decide(mar))
        decide(mar, {names[held[3]]: {str(session): dict(kind="full-day halt", source="invented halt notice", published=v1.schedule(jan)["opening"].isoformat())}})
        opening(mar)
        checks.append(("Holdings carry through a missed month", len(journal.history()) == 9))
        checks.append(("A failed try at opening prices stays on the record", [e["day"] for e in journal.history() if e["kind"] == "attempt"] == [str(jan)]))

        clock["now"], asked = v1.schedule(apr)["ready"], len(market.log)
        refused("The April 2027 ranking is refused before any request", lambda: take_decision(journal, apr, stock_list(), market))
        checks[-1] = (checks[-1][0], checks[-1][1] and len(market.log) == asked)
        journal.miss(apr, "")
        decide(may)
        opening(may)
        checks.append(("No request ever covered April 2026", not any(
            (d.year, d.month) == inputs.RESERVE for r, _, _ in market.log for d in DAYS if r.first <= d <= r.last)))
        checks.append(("Every result can be recalculated from saved inputs", journal.verify(first)["records"] == len(journal.records())))
        checks.append(("Every decision and rebalance has an audit trail that leads to its inputs", journal.verify()["unaudited"] == 0))

        restored = Journal(root/"restored", lambda: clock["now"])
        with snapshots.database(restored.folder, True) as target, closing(sqlite3.connect(journal.path)) as source:
            source.backup(target)
        checks.append(("A restored copy matches the original", restored.verify(first) == journal.verify(first)))
        with closing(sqlite3.connect(restored.path)) as db:
            db.executescript("DROP TRIGGER events_delete; DELETE FROM events WHERE seq = (SELECT max(seq) FROM events)")
        latest = journal.records()[-1]["digest"]
        refused("A record removed from the end is noticed with its receipt", lambda: restored.verify(latest))
        return checks, journal.history()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--rehearse", action="store_true", help="Run six invented months in a temporary folder")
    mode.add_argument("--status", action="store_true", help="What is saved and what is due next")
    mode.add_argument("--report", action="store_true", help="Results so far")
    mode.add_argument("--recover", action="store_true", help="Undo a save that was cut short by a crash")
    mode.add_argument("--verify", nargs="?", const="", metavar="RECEIPT", help="Recalculate every saved record")
    args = parser.parse_args(argv)
    journal = Journal()
    try:
        if args.rehearse:
            checks, history = rehearse()
            print("AEGIS · Paper trading rehearsal · INVENTED MARKET · nothing saved, no orders\n")
            for text, ok in checks:
                print(f"{'PASS' if ok else 'FAIL'} · {text}")
            print()
            rules.terminal(history, symbols=5)
            return 0 if all(ok for _, ok in checks) else 2
        if args.recover:
            print("The interrupted save was undone. Run --verify, then record it again if its deadline is still open" if journal.recover() else "Nothing to recover")
        elif args.verify is not None:
            result = journal.verify(args.verify or None)
            print(f"{result['records']} records recalculated and correct" if result["records"] else "The paper journal is empty")
            if result.get("unaudited"):
                print(f"{result['unaudited']} records have no audit trail")
            if result["receipt"]:
                print(f"Latest receipt · {result['receipt']}")
        elif args.status:
            history = journal._history(journal._whole(journal.records()))
            due, plan, _ = rules._state(history)
            w = v1.schedule(due)
            print(f"{len(journal.records())} records · provider {'open' if inputs.ACTIVE else 'LOCKED, paper trading is not switched on'}")
            start, end = (w["ready"], w["opening"]) if plan is None else rules.marks_window(w)
            print(f"Next · {'record opening prices for' if plan else 'decision for'} {due} · {start.astimezone(NZ):%d %b %Y %H:%M} to {end.astimezone(NZ):%d %b %Y %H:%M} NZ")
        else:
            history = journal._history(journal._whole(journal.records()))
            if not any(e["kind"] == "decision" for e in history):
                raise ValueError("No paper decisions yet")
            rules.terminal(history)
            if latest := next((r["digest"] for r in reversed(journal.records()) if r["event"]["kind"] == "decision" and r["audit"]), None):
                for line in inputs.outside_lines(journal.audit(latest).get("outside", ())):
                    print(line)
    except (ValueError, OSError, sqlite3.Error) as exc:
        print(f"Paper journal stopped · {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

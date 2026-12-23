"""Permanent private journal for paper trading, and a full rehearsal in an invented market. Places no orders."""
import argparse
from contextlib import closing, contextmanager
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
import sys
from tempfile import TemporaryDirectory
import zlib

from aegis import NZ
import forward_paper as v1
import paper_inputs as inputs
import paper_rules as rules
from sessions import DAYS
import snapshots

FOLDER = "paper-journal-v1"
REGIME = 220  # The daily closes our regime definition needs.


def regime_note(day):
    """Descriptive only. It never changes a decision."""
    i = DAYS.index(day)
    if any((d.year, d.month) == inputs.RESERVE for d in DAYS[i-REGIME+1:i+1]):
        return "unknown, needs protected April 2026 prices"
    return "unknown, not supplied"


class Interrupted(ValueError):
    """A crash left a half-saved record. The complete ones are unharmed."""


class Journal:
    """Append only. Every record names the one before it and can be recalculated from its saved inputs."""
    def __init__(self, root=snapshots.ROOT, clock=lambda: datetime.now(timezone.utc)):
        self.folder, self.clock = Path(root)/FOLDER, clock

    @property
    def path(self):
        return self.folder/"daily.sqlite3"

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
        if not self.path.exists():
            return []
        with self._read() as db:
            return self._load(db)[0]

    @staticmethod
    def _history(records):
        return [r["event"] for r in records if r["event"]["kind"] != "note"]

    def history(self):
        return self._history(self.records())

    def _append(self, make, saved_inputs=None, late=None, audit=None):
        """Work out the record while holding the only write lock. `late(time)` is checked again just before saving."""
        with snapshots.database(self.folder, True) as db:
            db.isolation_level = None
            db.execute("PRAGMA synchronous=FULL")
            db.execute("CREATE TABLE IF NOT EXISTS events(seq INTEGER PRIMARY KEY, payload TEXT NOT NULL, digest TEXT NOT NULL UNIQUE)")
            db.execute("CREATE TABLE IF NOT EXISTS inputs(content TEXT PRIMARY KEY, payload BLOB NOT NULL, digest TEXT NOT NULL)")
            for table in ("events", "inputs"):
                for action in ("UPDATE", "DELETE"):
                    db.execute(f"""CREATE TRIGGER IF NOT EXISTS {table}_{action.lower()} BEFORE {action} ON {table}
                                   BEGIN SELECT RAISE(ABORT, 'The paper journal is append only'); END""")
            db.execute("BEGIN IMMEDIATE")
            try:
                records, previous = self._load(db)
                now = v1.check_time(self.clock())
                if records and now < datetime.fromisoformat(records[-1]["saved"]):
                    raise ValueError("The computer's clock has moved back. Fix it before saving")
                history = self._history(records)
                event = make(history, now)
                if audit is not None:  # An incomplete trail is never saved.
                    check_audit(history, event, *(json.loads(v1.encode(x)) for x in (saved_inputs, audit)))
                content = {"inputs": None, "audit": None}
                for name, value in (("inputs", saved_inputs), ("audit", audit)):
                    if value is not None:
                        raw = v1.encode(value).encode()
                        content[name], packed = sha256(raw).hexdigest(), zlib.compress(raw, 9)
                        db.execute("INSERT OR IGNORE INTO inputs VALUES (?,?,?)", (content[name], packed, sha256(packed).hexdigest()))
                body = dict(event=event, **content, previous=previous, saved=now.isoformat())
                if event["kind"] == "decision":
                    body["regime"] = regime_note(datetime.fromisoformat(event["day"]).date())
                payload = v1.encode(body)
                digest = sha256(payload.encode()).hexdigest()
                db.execute("INSERT INTO events VALUES (?,?,?)", (len(records)+1, payload, digest))
                if late is not None and late(v1.check_time(self.clock())):
                    raise ValueError("The deadline passed before the record was saved. Nothing was saved")
                db.execute("COMMIT")
            except BaseException:
                db.execute("ROLLBACK")
                raise
        return digest

    def decide(self, day, rows, *, source, captured, audit=None):
        opening = v1.schedule(day)["opening"]
        return self._append(lambda h, now: rules.decide(h, day, rows, source=source, captured=captured, now=now), rows,
                            lambda t: t >= opening, audit)

    def execute(self, day, opens, actions, *, source, audit=None):
        final = rules.marks_window(v1.schedule(day))[1]
        return self._append(lambda h, now: rules.execute(h, day, opens, actions, observed=now, source=source),
                            dict(opens=opens, actions=actions), lambda t: t > final, audit)

    def miss(self, day, reason):
        return self._append(lambda h, now: rules.miss(h, day, reason, now))

    def attempt(self, day, error, requests, started, *, cause=rules.OURS, audit=None):
        """Used by `take_opening`, which passes what was really asked for. Nobody can enter one by hand."""
        def make(h, now):
            event = rules.attempt(h, day, error, requests, started, now, cause)
            if audit is None:
                raise ValueError("Only a real try at opening prices is recorded, with what was asked for. A person cannot add one")
            return event
        return self._append(make, audit=audit)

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
        if receipt is not None and receipt not in {r["digest"] for r in records}:
            raise ValueError("That receipt is not in this journal. Records were removed or replaced")
        if not records:
            return dict(records=0, receipt=None)
        with self._read() as db:
            stored = self._stored(db)
        past, unaudited = [], 0
        for r in records:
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
            elif e["kind"] == "review":
                again = rules.review(past, e["about"], e["finding"], e["evidence"], now)
            else:
                again = rules.miss(past, day, e["reason"], now)
            if v1.encode(again) != v1.encode(e):
                raise ValueError(f"The {e['kind']} for {day} cannot be reproduced from its inputs")
            if r["audit"]:
                check_audit(past, e, data, json.loads(stored[r["audit"]]))
            elif e["kind"] in ("decision", "rebalance", "attempt"):
                unaudited += 1
            past.append(e)
        return dict(records=len(records), receipt=records[-1]["digest"], unaudited=unaudited)


def check_audit(past, event, data, audit):
    """The saved evidence must lead to the saved inputs. `past` is the history before this event."""
    day = datetime.fromisoformat(event["day"]).date()
    if event["kind"] == "attempt":
        plan = {(r.adjustment, str(r.first), str(r.last)) for r in inputs.opening_plan(day, inputs.mark_days(past).values())}
        same = (len(audit["asked"]) == event["requests"] and all(tuple(a[:3]) in plan for a in audit["asked"]) and audit["started"] == event["started"]
                and event["cause"] == (audit["fault"] or (rules.MISSING if audit["missing"] else rules.OURS))
                and datetime.fromisoformat(audit["started"]) <= datetime.fromisoformat(audit["finished"]) <= datetime.fromisoformat(event["logged"]))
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
        same = (v1.encode(again) == v1.encode(data["actions"]) and set(audit["revised"]) == revised and set(audit["prices"]) == compared and audit.get("unchecked") == skipped
                and all(p["raw"][1] == opens[k] for k, p in audit["prices"].items()))
    if not same:
        raise ValueError(f"The audit trail for the {event['kind']} of {day} does not lead to its saved inputs")


def take_decision(journal, day, stock_list, send, halts=None):
    """Check the stock list, fetch only the planned dates and freeze the ranking. `send` is the price provider."""
    journal.recover()
    w, started = v1.schedule(day), journal.clock()
    listings = inputs.roster(stock_list, day, started)
    reader = inputs.Reader(inputs.ranking_plan(day), send, w["ready"], journal.clock, w["opening"])
    rows, finished = inputs.ranking_rows(day, listings, reader, halts=halts), journal.clock()
    audit = dict(reader.facts(), roster=stock_list, halts=halts or {}, started=started.isoformat(), finished=finished.isoformat())
    return journal.decide(day, rows, source=stock_list["source"], captured=finished, audit=audit), reader.rejected


def take_opening(journal, day, send, *, source, events=None, renamed=None):
    """Fetch the opening prices for the frozen decision and rebalance both books. Nothing is asked for outside the window."""
    if not isinstance(source, str) or not source.strip():  # Our own settings come first. A mistake here is not a failed try.
        raise ValueError("Missing source. No request was made")
    journal.recover()
    history, started = journal.history(), v1.check_time(journal.clock())
    first, final = rules.marks_window(v1.schedule(day))
    if rules._due(history, day)[1] is None:
        raise ValueError("No frozen decision")
    if not first <= started <= final:
        raise ValueError("Outside the window for recording opening prices. No request was made")
    reader = inputs.Reader(inputs.opening_plan(day, inputs.mark_days(history).values()), send, first, journal.clock, final)
    try:
        opens, actions, found = inputs.opening_rows(day, history, reader, events, renamed)
        audit = dict(reader.facts(), **found, started=started.isoformat(), finished=journal.clock().isoformat())
        return journal.execute(day, opens, actions, source=source, audit=audit), found["revised"]
    except (ValueError, OSError) as exc:  # Kept whether or not it is retried. The month stays open.
        if reader.asked:
            missing = isinstance(exc, rules.Withheld)
            cause = reader.fault or (rules.MISSING if missing else rules.OURS)
            audit = dict(reader.facts(), fault=reader.fault, missing=missing, given=repr(dict(events=events, renamed=renamed))[:20_000],
                         started=started.isoformat(), finished=journal.clock().isoformat())
            try:
                journal.attempt(day, f"{type(exc).__name__}: {exc}", len(reader.asked), started, cause=cause, audit=audit)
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
            history = journal.history()
            due, plan, _ = rules._state(history)
            w = v1.schedule(due)
            print(f"{len(journal.records())} records · provider {'open' if inputs.ACTIVE else 'LOCKED, paper trading is not switched on'}")
            start, end = (w["ready"], w["opening"]) if plan is None else rules.marks_window(w)
            print(f"Next · {'record opening prices for' if plan else 'decision for'} {due} · {start.astimezone(NZ):%d %b %Y %H:%M} to {end.astimezone(NZ):%d %b %Y %H:%M} NZ")
        else:
            history = journal.history()
            if not history:
                raise ValueError("No paper decisions yet")
            rules.terminal(history)
    except (ValueError, OSError, sqlite3.Error) as exc:
        print(f"Paper journal stopped · {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

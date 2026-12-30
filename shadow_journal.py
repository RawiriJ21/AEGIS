"""Append-only research journal: every opportunity is saved before its outcome exists. Invented data only, separate from paper trading.

One journal holds one frozen strategy. Each US session gets exactly one record: a decision for every instrument in the universe, or a
missed session. The decision time is the journal's own clock, never the caller's word.
"""
import argparse
from contextlib import closing, contextmanager
from dataclasses import asdict
from datetime import date, datetime, time, timedelta, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import sqlite3
import sys
from tempfile import TemporaryDirectory
from unicodedata import name as unicode_name, normalize
import zlib

from aegis import NY
import abstention
import confidence
import opportunity_value
import payoffs
import peer_facts
import sessions
import shadow_setup as setup
import snapshots
from trade_ledger import Ledger, candidate_id, price

FOLDER, SCHEMA = "shadow-journal-v1", "aegis.shadow-journal.v1"
STRATEGY = {"experiment", "rule", "adapter", "code", "score_version", "universe", "hold", "first"}
AVAILABLE, EVIDENCE = {"source", "covers", "available", "sha256"}, {"source", "available"}
NO_SETUP, INELIGIBLE, UNKNOWN = "no setup", "not eligible", "unknown"
PASSED = (NO_SETUP, INELIGIBLE, UNKNOWN)
HEX = re.compile(r"[0-9a-f]{64}")


class Missing(ValueError):
    """A receipt exists for a record that is not in the journal."""


class Interrupted(ValueError):
    """A crash cut a save short. Complete records are unharmed."""


def encode(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def digest_of(value):
    return sha256(encode(value).encode()).hexdigest()


def _text(value, name, most=500):
    if not isinstance(value, str) or not value.strip() or not value.isprintable() or len(value) > most:
        raise ValueError(f"Expected short text for {name}")
    return value


def _time(value, name):
    when = datetime.fromisoformat(value) if isinstance(value, str) else None
    if when is None or when.utcoffset() is None:
        raise ValueError(f"{name} needs an exact time with offset")
    return when


def next_open(day):
    return datetime.combine(sessions.DAYS[sessions.DAYS.index(day)+1], time(9, 30), NY).astimezone(timezone.utc)


def _strategy(s, now):
    if not isinstance(s, dict) or set(s) != STRATEGY:
        raise ValueError(f"A strategy needs {', '.join(sorted(STRATEGY))}")
    for name in ("experiment", "rule", "adapter", "score_version", "universe"):
        _text(s[name], name)
    first = date.fromisoformat(s["first"])
    if type(s["hold"]) is not int or not 1 <= s["hold"] <= 20 or not isinstance(s["code"], str) or not HEX.fullmatch(s["code"]):
        raise ValueError("A strategy needs a hold of 1 to 20 sessions and the sha256 of its code")
    if first not in sessions.DAY_SET or now >= sessions.close(first):
        raise ValueError("Start before the close of the first session. Nothing may be known of it yet")
    return dict(kind="start", schema=SCHEMA, stage="generated", strategy=dict(s), costs=dict(payoffs.COSTS), entry=setup.MODEL, regime_definition=abstention.DEFINITION)


def _due(history):
    if not history:
        raise ValueError("Start the journal with a frozen strategy first")
    done = [e for e in history if e["kind"] in ("session", "missed")]
    return sessions.DAYS[sessions.DAYS.index(date.fromisoformat(done[-1]["session"]))+1] if done else date.fromisoformat(history[0]["strategy"]["first"])


def _session(history, facts, made, now):
    """One session, checked in full. `made` = {available, universe, changes, regime, plans, passed}, and `peers` when sectors are known. See peer_facts.py."""
    day, start = _due(history), history[0]
    s = start["strategy"]
    if not isinstance(made, dict) or set(made)-{"peers"} != {"session", "available", "universe", "changes", "regime", "plans", "passed"} or made["session"] != str(day):
        raise ValueError(f"The next session to record is {day}. It needs available, universe, changes, regime, plans and passed")
    if (start["costs"], start["entry"]) != (payoffs.COSTS, setup.MODEL):
        raise ValueError("The costs or the fill model changed since the start. That is another experiment")
    close = sessions.close(day)
    if not close <= now < next_open(day):
        raise ValueError(f"{day} can only be decided after its close and before the next open. Log it as missed")
    known = []
    for a in made["available"]:
        if not isinstance(a, dict) or set(a) != AVAILABLE or not HEX.fullmatch(str(a["sha256"])):
            raise ValueError(f"Every input needs {', '.join(sorted(AVAILABLE))}")
        _text(a["source"], "source")
        covers, when = date.fromisoformat(a["covers"]), _time(a["available"], "available")
        if when > now or when < sessions.close(covers):   # So it cannot cover a later session either.
            raise ValueError(f"The input {a['source']} covers {covers} and was available {a['available']}. It could not have been used then")
        known.append((covers, when))
    if day not in [covers for covers, _ in known]:
        raise ValueError(f"No input covers {day}")
    universe, passed, plans = made["universe"], made["passed"], made["plans"]
    if not universe or universe != sorted(set(universe)):
        raise ValueError("The universe must be a sorted list without repeats")
    before = next((e["universe"] for e in reversed(history) if e["kind"] == "session"), universe)
    if set(made["changes"]) != set(before) ^ set(universe):
        raise ValueError("Explain every instrument that joined or left the universe: "+", ".join(sorted(set(made["changes"]) ^ (set(before) ^ set(universe)))[:5]))
    for key, why in made["changes"].items():
        _text(why, f"the change of {key}")
    if made["regime"] not in abstention.TRENDS:
        raise ValueError("Unknown SPY state")
    for p in plans:
        when = _time(p.decided, "decided")
        if (p.experiment, p.rule, p.score_version, p.session, p.regime) != (s["experiment"], s["rule"], s["score_version"], str(day), made["regime"]) or p.hold > s["hold"]:
            raise ValueError(f"The plan for {p.security_id} does not belong to this strategy and session")
        if not max(w for _, w in known) <= when <= now:
            raise ValueError(f"The plan for {p.security_id} was decided before its inputs were available, or later than now")
    ids = [p.security_id for p in plans]
    if len(set(ids)) != len(ids) or set(ids) & set(passed) or set(ids) | set(passed) != set(universe):
        raise ValueError("Every instrument in the universe needs exactly one verdict: a plan, or a reason why there is none")
    for key, v in passed.items():
        if not isinstance(v, list) or len(v) != 2 or v[0] not in PASSED:
            raise ValueError(f"The verdict for {key} must be [{' or '.join(PASSED)}, reason]")
        _text(v[1], "reason")
    rows = [setup.row(p) for p in sorted(plans, key=lambda p: p.security_id)]
    extra = dict(peers=peer_facts.check(made["peers"], universe, {a["source"] for a in made["available"]})) if "peers" in made else {}
    return dict(extra, kind="session", session=str(day), as_of=close.isoformat(), decided=now.isoformat(), available=made["available"], universe=universe, changes=made["changes"], regime=made["regime"],
                plans=rows, passed=passed, frozen=setup.freeze(plans) if plans else None, candidates={p.security_id: candidate_id(p.decision()) for p in plans}, facts=digest_of(facts))


def _missed(history, reason, now):
    day = _due(history)
    if now < next_open(day):
        raise ValueError(f"{day} can still be decided")
    return dict(kind="missed", session=str(day), reason=_text(reason, "reason"))


def ready(plans):
    """When every trade of a batch is over and its last daily bar can be final."""
    return max(sessions.close(p.days()[-1]) for p in plans)+sessions.BUFFER


def _settled(history, inputs, day, found, now):
    """Results for one session, worked out from the bars. `found` = {bars, actions, evidence}. A known result never changes.

    An unknown one becomes known only by adding evidence. What was saved before, a split above all, may not be left out or changed.
    """
    event = next((e for e in history if e["kind"] == "session" and e["session"] == day), None)
    if event is None or not event["plans"]:
        raise ValueError(f"{day} has no plans to settle")
    if not isinstance(found, dict) or set(found) != {"bars", "actions", "evidence"} or not isinstance(found["evidence"], dict) or set(found["evidence"]) != EVIDENCE:
        raise ValueError("Results need bars, actions (also when there are none) and evidence with its source and time")
    plans = [setup.Plan(**p) for p in event["plans"]]
    _text(found["evidence"]["source"], "source")
    if not ready(plans) <= _time(found["evidence"]["available"], "available") <= now:
        raise ValueError(f"The bars of {day} can only be used once they are final, from {ready(plans).isoformat()}")
    ledger, why = setup.replay(plans, event["frozen"], [setup.Bar(**b) for b in found["bars"]], recorded=now.isoformat(), actions=[tuple(a) for a in found["actions"]])
    entered, hypothetical = {}, ledger.shadows()
    for r in ledger.rows():
        if r["decision"]["action"] == "enter":
            entered[r["id"]] = r["outcome"]
    earlier = {}
    for e in history:
        if e["kind"] == "results" and e["session"] == day:
            earlier.update({**e["entered"], **e["hypothetical"]})
    if earlier and all(o["result"] != "unknown" for o in earlier.values()):
        raise ValueError(f"The results of {day} are already complete")
    if any(now <= _time(o["recorded"], "recorded") for o in earlier.values()):
        raise ValueError(f"The results of {day} were saved at this same moment. Later results need a later time")   # The ledger could not be read again.
    same = lambda o: {k: v for k, v in o.items() if k != "recorded"}
    for group in (entered, hypothetical):
        for key in list(group):
            old = earlier.get(key)
            if old and old["result"] != "unknown" and same(old) != same(group[key]):
                raise ValueError(f"A known result of {day} would change. The first one stands")
            if old and (old["result"] != "unknown" or same(old) == same(group[key])):
                del group[key]
    for old in (inputs[e["inputs"]] for e in history if e["kind"] in ("results", "late") and e["session"] == day):
        if any(b not in found["bars"] for b in old["bars"]) or any(a not in found["actions"] for a in old["actions"]):
            raise ValueError(f"A price or corporate action saved for {day} is missing or changed. Give everything saved before as well. Until then it stays unknown")
    if earlier and not entered and not hypothetical:
        raise ValueError(f"Nothing new is known about {day}")
    return dict(kind="results", session=day, evidence=found["evidence"], entered=entered, hypothetical=hypothetical, reasons=why, inputs=digest_of(found))


def _late(history, inputs, day, found, now):
    """Bars that arrived after every result was known. They serve comparisons only: no result is added, and none may change."""
    event = next((e for e in history if e["kind"] == "session" and e["session"] == day), None)
    before = [e for e in history if e["kind"] in ("results", "late") and e["session"] == day]
    if event is None or not before:
        raise ValueError(f"{day} has no results yet. Settle it first")
    if not isinstance(found, dict) or set(found) != {"bars", "actions", "evidence"} or not isinstance(found["evidence"], dict) or set(found["evidence"]) != EVIDENCE:
        raise ValueError("Late prices need bars, actions (also when there are none) and evidence with its source and time")
    _text(found["evidence"]["source"], "source")
    plans, old = [setup.Plan(**p) for p in event["plans"]], inputs[before[-1]["inputs"]]
    if not ready(plans) <= _time(found["evidence"]["available"], "available") <= now:
        raise ValueError("Late prices can only be used once they are final")
    added = [[b["security_id"], b["day"]] for b in found["bars"] if b not in old["bars"]]
    if not added or any(b not in found["bars"] for b in old["bars"]) or any(a not in found["actions"] for a in old["actions"]):
        raise ValueError("Late prices may only add to what was saved before. Nothing saved may be left out or changed")
    known = {}
    for e in before:
        if e["kind"] == "results":
            known.update({**e["entered"], **e["hypothetical"]})
    ledger, _ = setup.replay(plans, event["frozen"], [setup.Bar(**b) for b in found["bars"]], recorded=now.isoformat(), actions=[tuple(a) for a in found["actions"]])
    again = {r["id"]: r["outcome"] for r in ledger.rows() if r["decision"]["action"] == "enter"} | ledger.shadows()
    same = lambda o: {k: v for k, v in o.items() if k != "recorded"}
    if {k: same(o) for k, o in again.items()} != {k: same(o) for k, o in known.items()}:
        raise ValueError(f"These prices would change a result of {day}. Use settle for one that is still unknown. A known one stands")
    return dict(kind="late", session=day, evidence=found["evidence"], added=sorted(added), inputs=digest_of(found))


def _letters(name):
    """The letters and digits of a source, so that capitals, spaces, points, accents or another width make no new source."""
    return "".join(c for c in normalize("NFKD", normalize("NFKC", _text(name, "source")).casefold()) if c.isalnum())


# Cyrillic and Greek letters, and digits, that look like a Latin letter in one of their cases. Only for comparing two names.
_ALIKE = str.maketrans("авсеніјкморѕтухԁԛԝ"+"αβεζηικμνορτυχ"+"01l", "abcehijkmopstyxdqw"+"abezhikmnoptyx"+"oii")


def alike(name):
    """How a source looks to a person. Two names that look the same are one source."""
    return _letters(name).translate(_ALIKE)


def unproven(history, facts):
    """Why the names in a release prove nothing, or None. `history` is what was saved before it."""
    from risk_export import NOBODY                           # It imports this module.
    saved = [e["evidence"]["source"] for e in history if e["kind"] in ("results", "late") and e["session"] == facts["session"]]
    first = set(map(_letters, saved))
    other = _letters(facts["second"]["source"])
    sources = first | {other, _letters(facts["actions"]["source"])}
    if not first or sources & NOBODY or _letters(facts["by"]) in NOBODY:
        return "Name both sources and the person. Unknown is no name"
    # Hold ambiguous labels for review. Never treat a mixed spelling as independent proof.
    for key in sources:
        scripts = {unicode_name(c, "").split(" ", 1)[0] for c in key if c.isalpha()}
        if len(scripts & {"LATIN", "GREEK", "CYRILLIC"}) > 1:
            return "A source mixes alphabets. Check its name before releasing the move"
    same = lambda a, b: a in b or b in a
    if any(same(other, _letters(f)) or same(alike(facts["second"]["source"]), alike(f)) for f in saved):
        return "The second price must come from another source than the saved one"


def releases(history):
    """(releases that count, releases that an earlier version accepted and that prove nothing). The old records stay as they are."""
    good, bad = [], []
    for i, e in enumerate(history):
        if e["kind"] == "release":
            (bad if unproven(history[:i], e) else good).append(e)
    return good, bad


def _release(history, inputs, facts, now, again=False):
    """A move of 25% or more after an exit may be real, or a split in disguise. It joins the comparison only when two things agree.

    A second price source shows the same two prices, and a list or notice of corporate actions shows none that day. No result changes.
    `again` works an old record out again. Its names are then judged by `releases`, so a stricter rule does not make an old journal look damaged.
    """
    if not isinstance(facts, dict) or set(facts) != {"session", "security_id", "day", "second", "actions", "by"} or not isinstance(facts["second"], dict) or set(facts["second"]) != {"source", "previous_close", "open", "seen"} \
            or not isinstance(facts["actions"], dict) or set(facts["actions"]) != {"source", "covers", "found", "seen"}:
        raise ValueError("A release needs the trade, the day, a second price source, a corporate actions check and who decided it")
    session, name, day, second, check = (facts[k] for k in ("session", "security_id", "day", "second", "actions"))
    _text(facts["by"], "name")
    event = next((e for e in history if e["kind"] == "session" and e["session"] == session), None)
    before = [e for e in history if e["kind"] in ("results", "late") and e["session"] == session]
    plan = next((setup.Plan(**p) for p in event["plans"] if p["security_id"] == name), None) if event else None
    if plan is None or not before:
        raise ValueError(f"{name} of {session} has no result yet")
    known = {k: v for e in before if e["kind"] == "results" for k, v in (e["entered"] | e["hypothetical"]).items()}.get(candidate_id(plan.decision()))
    if not known or known["result"] != "traded" or str(datetime.fromisoformat(known["exited"]).astimezone(NY).date()) >= day:
        raise ValueError("Only a move after a known exit can be released. One before it decides the result, and stays unknown")
    saved, days = inputs[before[-1]["inputs"]], [str(d) for d in plan.days()]
    bars = {b["day"]: b for b in saved["bars"] if b["security_id"] == name}
    if day not in days or day not in bars or days.index(day) == 0 or days[days.index(day)-1] not in bars:
        raise ValueError(f"The saved prices do not show {name} on {day} and the session before")
    old, new = price(bars[days[days.index(day)-1]]["close"], "close"), price(bars[day]["opening"], "open")
    if 4*abs(new-old) < old:
        raise ValueError("That move is below 25%. Nothing is withheld")
    if any((e["session"], e["security_id"], e["day"]) == (session, name, day) for e in releases(history)[0]):
        raise ValueError("Already released")
    if any(a == [name, day] for a in saved["actions"]) or check["found"] != "none":
        raise ValueError("A corporate action on that day explains the move. It stays withheld")
    if check["covers"] != day:
        raise ValueError("The corporate actions check must cover that very day")
    if (why := unproven(history, facts)) and not again:
        raise ValueError(why)
    if any(abs(price(second[k], k)-have)*100 > have for k, have in (("previous_close", old), ("open", new))):
        raise ValueError("The two sources differ by more than 1%. It stays withheld")
    _text(check["source"], "source")
    if any(not sessions.close(date.fromisoformat(day)) <= _time(x["seen"], "seen") <= now for x in (second, check)):
        raise ValueError("Both checks must be made after that session has closed, and not in the future")
    return dict(kind="release", **facts, saved=dict(previous_close=bars[days[days.index(day)-1]]["close"], open=bars[day]["opening"]))


class Journal:
    """`receipts` should be on another drive. One small file per record shows later that nothing was removed or rewritten."""
    schema = SCHEMA

    def __init__(self, root, receipts=None, clock=lambda: datetime.now(timezone.utc)):
        root = Path(root).resolve()
        if root == snapshots.ROOT.resolve() or snapshots.ROOT.resolve() in root.parents:
            raise ValueError("Invented data only. This journal may not be kept with your private data")
        self.folder, self.receipts, self.clock = root/FOLDER, Path(receipts).resolve() if receipts else root/"shadow-receipts", clock

    def _now(self):
        now = self.clock()
        if now.utcoffset() is None:
            raise ValueError("The clock needs an offset")
        return now.astimezone(timezone.utc)

    @contextmanager
    def _write(self):
        with snapshots.database(self.folder, True) as db:
            db.isolation_level = None
            db.execute("PRAGMA synchronous=FULL")
            db.execute("CREATE TABLE IF NOT EXISTS events(seq INTEGER PRIMARY KEY, payload TEXT NOT NULL, digest TEXT NOT NULL UNIQUE)")
            db.execute("CREATE TABLE IF NOT EXISTS inputs(content TEXT PRIMARY KEY, payload BLOB NOT NULL)")
            for table in ("events", "inputs"):
                for action in ("UPDATE", "DELETE"):
                    db.execute(f"CREATE TRIGGER IF NOT EXISTS {table}_{action.lower()} BEFORE {action} ON {table} BEGIN SELECT RAISE(ABORT, 'The shadow journal is append only'); END")
            db.execute("BEGIN IMMEDIATE")
            try:
                yield db
                db.execute("COMMIT")
            except BaseException:
                db.execute("ROLLBACK")
                raise

    @staticmethod
    def _load(db):
        records, previous = [], ""
        for number, (seq, payload, digest) in enumerate(db.execute("SELECT seq, payload, digest FROM events ORDER BY seq"), 1):
            if seq != number or sha256(payload.encode()).hexdigest() != digest or (body := json.loads(payload))["previous"] != previous:
                raise ValueError("The shadow journal is damaged or edited. Go back to a copy")
            records.append(dict(body, digest=digest))
            previous = digest
        return records

    def _slips(self):
        """{record number: digest} from the receipt files."""
        found = {}
        for path in sorted(self.receipts.glob("*.json")) if self.receipts.is_dir() else ():
            try:
                slip = json.loads(path.read_text())
                number, digest = slip["record"], slip["digest"]
            except (ValueError, KeyError, TypeError):
                raise ValueError(f"The receipt {path.name} is damaged") from None
            if path.name != f"{number:06}-{digest[:12]}.json" or found.setdefault(number, digest) != digest:
                raise ValueError(f"The receipt {path.name} is damaged, or two receipts disagree")
        return found

    def _whole(self, records):
        """Every receipt must have its record. A journal may be one save ahead, if the program stopped before the receipt was written."""
        for number, digest in self._slips().items():
            if number > len(records):
                raise Missing(f"There is a receipt for record {number}, but the journal has {len(records)}. Records were lost, or this is an old copy")
            if records[number-1]["digest"] != digest:
                raise ValueError(f"Record {number} is not the one its receipt names. The journal was rewritten")
        return records

    def records(self):
        if not (self.folder/"daily.sqlite3").exists():
            return self._whole([])
        try:
            with snapshots.database(self.folder, False) as db:
                return self._whole(self._load(db))
        except sqlite3.OperationalError as exc:
            if exc.sqlite_errorcode != sqlite3.SQLITE_READONLY_ROLLBACK:
                raise
            raise Interrupted("The last save was interrupted. Complete records are safe. Call recover") from None

    def recover(self):
        """Undo a half-finished save and write receipts that a crash prevented. Returns (undone, receipts written). Records never change."""
        undone = False
        try:
            records = self.records()
        except Interrupted:
            with snapshots.database(self.folder, True):
                undone = True
            records = self.records()
        have = self._slips()
        late = [n for n in range(1, len(records)+1) if n not in have]
        for n in late:
            self._slip(n, records[n-1], late=True)
        return undone, late

    def _slip(self, number, record, late=False):
        self.receipts.mkdir(mode=0o700, parents=True, exist_ok=True)
        text = json.dumps(dict(journal=self.schema, record=number, kind=record["event"]["kind"], session=record["event"].get("session"), saved=record["saved"], digest=record["digest"], late=late), indent=1)+"\n"
        path = self.receipts/f"{number:06}-{record['digest'][:12]}.json"
        if path.exists() or path.is_symlink():
            raise FileExistsError(f"The receipt {path.name} is already there")
        part = self.receipts/f"{path.stem}-{os.getpid()}.part"                       # It gets its name when it is complete. A stop on the way leaves no damaged receipt.
        try:
            with open(os.open(part, os.O_CREAT | os.O_TRUNC | os.O_WRONLY | os.O_NOFOLLOW, 0o600), "w") as f:
                f.write(text)
                f.flush()
                os.fsync(f.fileno())
            os.rename(part, path)
        except BaseException:
            part.unlink(missing_ok=True)
            raise
        handle = os.open(self.receipts, os.O_RDONLY)
        try:
            os.fsync(handle)
        finally:
            os.close(handle)
        return path

    def _append(self, make, inputs=None, until=None):
        """Everything is worked out and saved under one lock. `until(event)` is the last moment it may be saved."""
        with self._write() as db:
            records = self._whole(self._load(db))
            if set(range(1, len(records)+1)) != set(self._slips()):
                raise ValueError("Receipts are missing. Call recover first")
            now = self._now()
            if records and now < datetime.fromisoformat(records[-1]["saved"]):
                raise ValueError("The computer's clock has moved back")
            event = make([r["event"] for r in records], now)
            if inputs is not None:
                db.execute("INSERT OR IGNORE INTO inputs VALUES (?,?)", (digest_of(inputs), zlib.compress(encode(inputs).encode(), 9)))
            body = dict(event=event, previous=records[-1]["digest"] if records else "", saved=now.isoformat())
            payload = encode(body)
            record = dict(json.loads(payload), digest=sha256(payload.encode()).hexdigest())
            db.execute("INSERT INTO events VALUES (?,?,?)", (len(records)+1, payload, record["digest"]))
            if until and self._now() >= until(event):
                raise ValueError("The next session opened before the record was saved. Nothing was saved")
        self._slip(len(records)+1, record)
        return record["digest"]

    def start(self, strategy):
        def make(history, now):
            if history:
                raise ValueError("This journal has already started. Another strategy or version needs its own journal")
            return _strategy(strategy, now)
        return self._append(make, until=lambda e: sessions.close(date.fromisoformat(e["strategy"]["first"])))

    def decide(self, facts, adapter):
        """Run the adapter on facts known by the close and freeze its verdict on every instrument. `adapter(facts, now)` returns `made`."""
        facts = json.loads(encode(facts))
        return self._append(lambda h, now: _session(h, facts, adapter(json.loads(encode(facts)), now), now), facts, lambda e: next_open(date.fromisoformat(e["session"])))

    def miss(self, reason):
        return self._append(lambda h, now: _missed(h, reason, now))

    def settle(self, day, bars, *, actions, evidence):
        """Add results after the longest trade of that session is over. Skipped setups are kept apart as hypothetical."""
        found = json.loads(encode(dict(bars=[asdict(b) for b in bars], actions=sorted(map(list, actions)), evidence=evidence)))
        saved = self._inputs()
        return self._append(lambda h, now: _settled(h, saved, str(day), found, now), found)

    def late(self, day, bars, *, actions, evidence):
        """Add prices that were missing after an exit, for comparisons only. Give everything saved before as well."""
        found, saved = json.loads(encode(dict(bars=[asdict(b) for b in bars], actions=sorted(map(list, actions)), evidence=evidence))), self._inputs()
        return self._append(lambda h, now: _late(h, saved, str(day), found, now), found)

    def release(self, facts):
        """Let a proven large move after an exit into the comparisons. The trade's own result stays as it is."""
        facts, saved = json.loads(encode(facts)), self._inputs()
        return self._append(lambda h, now: _release(h, saved, facts, now))

    def releases(self):
        """(releases that count, old ones that prove nothing). Every comparison asks here."""
        return releases([r["event"] for r in self.records()])

    def _inputs(self):
        with snapshots.database(self.folder, False) as db:
            found = {}
            for content, packed in db.execute("SELECT content, payload FROM inputs"):
                raw = zlib.decompress(packed)
                if sha256(raw).hexdigest() != content:
                    raise ValueError("Saved inputs are damaged or edited. Go back to a copy")
                found[content] = json.loads(raw)
            return found

    def verify(self, adapter=None, code=None):
        """Work every record out again from its saved inputs. With the adapter, its decisions are repeated as well.

        `code` is the checksum of the adapter that is given. It must be the frozen one.
        """
        records, history, repeated = self.records(), [], 0
        inputs = self._inputs() if records else {}
        if adapter and records and records[0]["event"]["strategy"]["code"] != code:
            raise ValueError("This is not the frozen adapter. Its code has changed")
        for r in records:
            e, now = r["event"], datetime.fromisoformat(r["saved"])
            if e["kind"] == "start":
                again = _strategy(e["strategy"], now)
            elif e["kind"] == "missed":
                again = _missed(history, e["reason"], now)
            elif e["kind"] == "session":
                made = {k: e[k] for k in ("session", "available", "universe", "changes", "regime", "passed", "peers") if k in e}
                again = _session(history, inputs[e["facts"]], dict(made, plans=[setup.Plan(**p) for p in e["plans"]]), now)
                if adapter:
                    if encode(_session(history, inputs[e["facts"]], adapter(json.loads(encode(inputs[e["facts"]])), now), now)) != encode(e):
                        raise ValueError(f"The adapter does not repeat its decisions of {e['session']}")
                    repeated += 1
            elif e["kind"] == "late":
                again = _late(history, inputs, e["session"], inputs[e["inputs"]], now)
            elif e["kind"] == "release":
                again = _release(history, inputs, {k: v for k, v in e.items() if k not in ("kind", "saved")}, now, again=True)
            else:
                again = _settled(history, inputs, e["session"], inputs[e["inputs"]], now)
            if encode(again) != encode(e):
                raise ValueError(f"The {e['kind']} record of {e.get('session', 'the strategy')} does not follow from its inputs")
            history.append(e)
        return dict(records=len(records), repeated=repeated, receipt=records[-1]["digest"] if records else None, without_receipt=len(records)-len(self._slips()), **(dict(set_aside=len(bad)) if (bad := releases(history)[1]) else {}))

    def ledger(self, through=None):
        """(M1 ledger, frozen candidate IDs) for every session up to `through`, or up to the last one before an unsettled session."""
        history = [r["event"] for r in self.records()]
        last, events, roster = through or self.through(), [], []
        ledger = Ledger()
        for e in history:
            if e["kind"] == "session" and last and e["session"] <= last:
                for p in e["plans"]:
                    roster.append(ledger.decide(**setup.Plan(**p).decision()))
                events.append(e["session"])
            elif e["kind"] == "results" and last and e["session"] <= last:
                for key, o in e["entered"].items():
                    ledger.resolve(key, **o)
                for key, o in e["hypothetical"].items():
                    ledger.shadow(key, **o)
        return ledger, roster

    def through(self):
        """The last session before the first one that still waits for results. Later results are left out, so quick exits get no head start."""
        history, last = [r["event"] for r in self.records()], None
        settled = {e["session"] for e in history if e["kind"] == "results"}
        for e in history:
            if e["kind"] == "session" and any(p["action"] != "capacity" for p in e["plans"]) and e["session"] not in settled:
                break
            last = e.get("session") if e["kind"] in ("session", "missed") else last
        return last

    def report(self):
        """Counts, then M1, M3 and the opportunity comparison on exactly the frozen candidates. Descriptive only."""
        history, last = [r["event"] for r in self.records()], self.through()
        done = [e for e in history if e["kind"] == "session"]
        ledger, roster = self.ledger()
        states = {}
        for e in done:
            for p in e["plans"]:
                states[p["action"]] = states.get(p["action"], 0)+1
            for v in e["passed"].values():
                states[v[0]] = states.get(v[0], 0)+1
        first = date.fromisoformat(history[0]["strategy"]["first"])
        counts = dict(sessions=len(done), empty=sum(not e["plans"] for e in done), missed=[e["session"] for e in history if e["kind"] == "missed"], waiting=sum(e["session"] > (last or "") for e in done),
                      verdicts=states, late_receipts=sum(json.loads(p.read_text())["late"] for p in self.receipts.glob("*.json")))
        doc = dict(schema=SCHEMA, stage="generated", through=last, counts=counts, probability="No calibrated probability", promotion=False, m1=None, m3=None, opportunity=None)
        if roster:
            end = date.fromisoformat(last)
            plan = confidence.plan(first, end, history[0]["strategy"]["hold"]+1, 82)
            costs = history[0]["costs"]
            doc.update(m1=payoffs.plain(payoffs.measure(ledger, first, end, costs)), m3=abstention.report(ledger, plan, costs), opportunity=opportunity_value.report(ledger, costs, roster))
        return doc

    def copy(self, target):
        """A complete copy in a new folder, checked against the same receipts before it counts."""
        records, target = self.records(), Path(target).resolve()
        if (target/FOLDER).exists():
            raise ValueError("There is already a journal in that folder. Nothing was replaced")
        copy = Journal(target, self.receipts, self.clock)
        with snapshots.database(self.folder, False) as db, snapshots.database(copy.folder, True) as new:
            db.backup(new)
        if [r["digest"] for r in copy.records()] != [r["digest"] for r in records]:
            raise ValueError("The copy differs from the journal")
        copy.verify()
        return copy


def demo():
    """An invented week: a winner, a skipped winner, an empty session, a missed one and an unknown."""
    days = [str(d) for d in sessions.DAYS if date(2025, 3, 3) <= d <= date(2025, 3, 10)]
    close, clock = lambda n: sessions.close(date.fromisoformat(days[n])), [None]
    universe = ["SIM-A", "SIM-B", "SIM-C"]

    def adapter(facts, now):
        plans = [setup.Plan("INVENTED", "demo.v1", key, facts["day"], facts["close"], now.isoformat(), side, action, why, "mixed", points, "demo.score.v1", stop, target, 2)
                 for key, side, action, points, stop, target, why in facts["table"]]
        return dict(session=facts["day"], available=[dict(source="Invented bars", covers=facts["day"], available=facts["close"], sha256=digest_of(facts["table"]))], universe=universe, changes={},
                    regime="mixed", plans=plans, passed={k: [NO_SETUP, "Nothing near its level"] for k in universe if k not in {p.security_id for p in plans}})

    with TemporaryDirectory() as folder:
        base = Path(folder).resolve()
        journal = Journal(base/"journal", base/"another-drive", lambda: clock[0])
        clock[0] = close(0)-timedelta(hours=1)
        journal.start(dict(experiment="INVENTED", rule="demo.v1", adapter="demo.v1", code=digest_of("demo"), score_version="demo.score.v1", universe="Three invented shares", hold=2, first=days[0]))

        def decide(n, *table):
            clock[0] = close(n)+timedelta(hours=1)
            journal.decide(dict(day=days[n], close=close(n).isoformat(), table=[list(t) for t in table]), adapter)

        def settle(n, *bars):
            journal.settle(days[n], [setup.Bar(*b, "0") for b in bars], actions=[], evidence=dict(source="Invented bars", available=clock[0].isoformat()))

        decide(0, ("SIM-A", "long", "enter", 7, "95", "110", "Near its level"), ("SIM-B", "short", "abstain", 2, "105", "90", "Score below the frozen limit"))
        decide(1)
        clock[0] = next_open(date.fromisoformat(days[2]))
        journal.miss("The computer was off")
        settle(0, ("SIM-A", days[1], "100", "111", "99", "108"), ("SIM-B", days[1], "100", "101", "89", "91"))
        decide(3, ("SIM-C", "long", "enter", 6, "95", "110", "Near its level"))
        clock[0] = close(5)+timedelta(hours=2)
        settle(3, ("SIM-C", days[4], "100", "111", "94", "100"))
        return journal.report(), journal.verify(adapter, digest_of("demo")), [r["event"] for r in journal.records()]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--demo", action="store_true", required=True, help="Invented data in a temporary folder")
    parser.parse_args(argv)
    doc, checked, events = demo()
    print("AEGIS · Shadow journal · INVENTED DATA · nothing is kept\n")
    for e in events:
        if e["kind"] == "session":
            print(f"{e['session']}  {len(e['plans'])} plans, {len(e['passed'])} without a setup"+"".join(f"\n            {p['action']:8} {p['side']:5} {p['security_id']} · score {p['score']} · stop {p['stop']} · target {p['target']} · {p['reason']}" for p in e["plans"]))
        elif e["kind"] == "results":
            for name, group in (("entered", e["entered"]), ("hypothetical", e["hypothetical"])):
                print("".join(f"{e['session']}  result, {name:12} {o['result']} {o.get('exit', o.get('reason', ''))}\n" for o in group.values()), end="")
        else:
            print(f"{e.get('session', 'start')}  {e['kind']}{' · '+e['reason'] if 'reason' in e else ''}")
    print(f"\n{checked['records']} records repeated from their inputs, {checked['repeated']} by the adapter as well")
    print(f"Opportunity comparison · {doc['opportunity']['sections']['all']['status']} · roster {doc['opportunity']['roster']} · {doc['probability']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

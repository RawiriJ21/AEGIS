"""A small append-only log for things that must be written down before anyone knows how they end. It never opens the private data folder.

Every record names the one before it. A note beside the file says how many there were, so that a log cut short is noticed too.
"""
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path

import snapshots


def encode(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def digest_of(value):
    return sha256(encode(value).encode()).hexdigest()


class Log:
    def __init__(self, root, name, clock=lambda: datetime.now(timezone.utc)):
        root = Path(root).resolve()
        private = snapshots.ROOT.resolve()
        if root == private or private in root.parents or root in private.parents:
            raise ValueError("Rehearsal only. This log may not be kept with your private data")
        self.folder, self.clock = root/name, clock
        self.note = root/(name+".json")

    def _now(self):
        now = self.clock()
        if not isinstance(now, datetime) or now.utcoffset() is None:
            raise ValueError("The clock needs an offset")
        return now.astimezone(timezone.utc)

    def _expected(self):
        try:
            doc = json.loads(self.note.read_text())
            return doc["records"], doc["digest"]
        except FileNotFoundError:
            return 0, ""
        except (OSError, ValueError, KeyError, TypeError):
            raise ValueError("The note beside the log cannot be read. Compare the log with a copy") from None

    @staticmethod
    def _rows(db):
        found, before = [], ""
        if not db.execute("SELECT 1 FROM sqlite_master WHERE name='events'").fetchone():
            return found
        for n, (seq, payload, digest) in enumerate(db.execute("SELECT seq, payload, digest FROM events ORDER BY seq"), 1):
            if seq != n or sha256(payload.encode()).hexdigest() != digest or (body := json.loads(payload))["before"] != before:
                raise ValueError("The log is damaged or edited. Go back to a copy")
            found.append(dict(body, digest=digest))
            before = digest
        return found

    def _whole(self, rows):
        count, digest = self._expected()
        if count > len(rows) or count and rows[count-1]["digest"] != digest:
            raise ValueError(f"The log is shorter than before, or was replaced. It had {count} records")
        return rows

    def records(self):
        if not self.folder.exists():
            return self._whole([])
        with snapshots.database(self.folder, False) as db:
            return self._whole(self._rows(db))

    def events(self):
        return [r["event"] for r in self.records()]

    def append(self, make, *, deadline=None):
        """`make(events, now)` returns the new event. It runs while this program alone may write, so nothing can slip in between."""
        with snapshots.database(self.folder, True) as db:
            db.isolation_level = None
            db.execute("PRAGMA synchronous=FULL")
            db.execute("CREATE TABLE IF NOT EXISTS events(seq INTEGER PRIMARY KEY, payload TEXT NOT NULL, digest TEXT NOT NULL UNIQUE)")
            for action in ("UPDATE", "DELETE"):
                db.execute(f"CREATE TRIGGER IF NOT EXISTS events_{action.lower()} BEFORE {action} ON events BEGIN SELECT RAISE(ABORT, 'The log is append only'); END")
            db.execute("BEGIN IMMEDIATE")
            try:
                rows, now = self._whole(self._rows(db)), self._now()
                if rows and now < datetime.fromisoformat(rows[-1]["saved"]):
                    raise ValueError("The computer's clock has moved back. Fix it before saving")
                event = make([r["event"] for r in rows], now)
                payload = encode(dict(before=rows[-1]["digest"] if rows else "", saved=now.isoformat(), event=event))
                digest = sha256(payload.encode()).hexdigest()
                db.execute("INSERT INTO events VALUES (?,?,?)", (len(rows)+1, payload, digest))
                # Recheck after calculation, encoding and insert, while rollback is still possible.
                finished = self._now()
                if finished < now:
                    raise ValueError("The computer's clock has moved back during the save")
                if deadline is not None and finished >= deadline:
                    raise ValueError("The deadline passed during the save. Record the missed window")
                db.execute("COMMIT")
            except BaseException:
                if db.in_transaction:
                    db.execute("ROLLBACK")
                raise
        part = self.note.with_suffix(".part")                # After the record. If this fails, the record counts and the next one writes the note.
        try:
            with os.fdopen(os.open(part, os.O_CREAT | os.O_TRUNC | os.O_WRONLY | os.O_NOFOLLOW, 0o600), "w") as f:
                json.dump(dict(records=len(rows)+1, digest=digest), f)
                f.flush()
                os.fsync(f.fileno())
            os.replace(part, self.note)
        except OSError:
            pass
        return dict(event)

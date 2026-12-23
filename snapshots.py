"""Local, versioned snapshots. Use a separate private folder outside the checkout."""
import hashlib
import json
import os
from pathlib import Path
import sqlite3
from contextlib import closing, contextmanager

ROOT = Path.home() / "Library" / "Application Support" / "AEGIS"
LIMIT = 256 * 1024
HISTORY_LIMIT = 2 * 1024 * 1024
SEC_LIMIT = 8 * 1024 * 1024


@contextmanager
def database(root, write, *, news=False, sec=False, history=False, splits=False, premarket=False, intraday=False):
    files = (("intraday", intraday), ("premarket", premarket), ("splits", splits),
             ("history", history), ("sec", sec), ("news", news))
    name = next((key for key, enabled in files if enabled), "daily")
    path = root / (name + ".sqlite3")
    if write:
        root.mkdir(mode=0o700, parents=True, exist_ok=True)
    if not root.is_dir():
        raise ValueError("No snapshots. Run refresh first.")
    if root.is_symlink() or root.stat().st_uid != os.getuid() or root.stat().st_mode & 0o077:
        raise ValueError("Expected an owner-only AEGIS data directory")
    if write and not path.exists():
        os.close(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600))
    if path.is_symlink() or not path.is_file():
        raise ValueError("Missing or unsafe cache file")
    if path.stat().st_uid != os.getuid() or path.stat().st_mode & 0o077:
        raise ValueError("Expected an owner-only cache file")
    uri = path.as_uri() + ("?mode=rw" if write else "?mode=ro")
    with closing(sqlite3.connect(uri, uri=True, timeout=3)) as db:
        db.execute("PRAGMA trusted_schema=OFF")
        if write:
            db.execute("""CREATE TABLE IF NOT EXISTS runs (
                id INTEGER PRIMARY KEY, source TEXT NOT NULL,
                payload BLOB NOT NULL, digest TEXT NOT NULL)""")
        yield db


def _storage(source):
    flags = dict(sec=source == "sec-edgar", history=source in ("alpaca-history", "alpaca-pairs-v1"),
                 splits=source.startswith("alpaca-splits:"), premarket=source.startswith("alpaca-premarket:"),
                 intraday=source.startswith("alpaca-intraday:"))
    limit = HISTORY_LIMIT if flags["history"] or flags["intraday"] else SEC_LIMIT if flags["sec"] else LIMIT
    return flags, limit


def save(record, root=ROOT):
    raw = json.dumps(record, allow_nan=False, separators=(",", ":")).encode()
    flags, limit = _storage(record["source"])
    if len(raw) > limit:
        raise ValueError("Snapshot exceeds limit")
    digest = hashlib.sha256(raw).hexdigest()
    with database(root, True, **flags) as db, db:
        return db.execute("INSERT INTO runs(source,payload,digest) VALUES (?,?,?)",
                          (record["source"], raw, digest)).lastrowid


def save_once(record, root):
    """Save only if this source has no copy yet, checked and written in one transaction. None if it has."""
    raw = json.dumps(record, allow_nan=False, separators=(",", ":")).encode()
    flags, limit = _storage(record["source"])
    if len(raw) > limit:
        raise ValueError("Snapshot exceeds limit")
    with database(root, True, **flags) as db, db:
        db.execute("BEGIN IMMEDIATE")
        if db.execute("SELECT 1 FROM runs WHERE source=? LIMIT 1", (record["source"],)).fetchone():
            return None
        return db.execute("INSERT INTO runs(source,payload,digest) VALUES (?,?,?)",
                          (record["source"], raw, hashlib.sha256(raw).hexdigest())).lastrowid


def load(source, run_id=None, root=ROOT):
    flags, limit = _storage(source)
    with database(root, False, **flags) as db:
        row = db.execute("""SELECT id, substr(payload,1,?), digest FROM runs
                         WHERE source=? AND (? IS NULL OR id=?) ORDER BY id DESC LIMIT 1""",
                         (limit+1, source, run_id, run_id)).fetchone()
    if row is None:
        raise ValueError("No matching snapshot. Check source and run number.")
    num, raw, digest = row
    if not isinstance(raw, bytes) or len(raw) > limit or hashlib.sha256(raw).hexdigest() != digest:
        raise ValueError("Snapshot integrity check failed")
    obj = json.loads(raw)
    if obj["source"] != source or obj["schema"] != 1:
        raise ValueError("Snapshot source or schema mismatch")
    return num, obj


def unique_id(source, root, *, initialize=False):
    """Look up one pinned input in an isolated study directory."""
    flags, _ = _storage(source)
    with database(root, initialize, **flags) as db:
        rows = db.execute("SELECT id FROM runs WHERE source=? LIMIT 2", (source,)).fetchall()
    if len(rows) > 1:
        raise ValueError("Multiple snapshots for a fixed study input")
    return rows[0][0] if rows else None

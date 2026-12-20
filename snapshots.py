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
def database(root, write, *, news=False, sec=False, history=False, splits=False, premarket=False):
    path = root / ("premarket.sqlite3" if premarket else "splits.sqlite3" if splits else "history.sqlite3" if history else "sec.sqlite3" if sec else
                   "news.sqlite3" if news else "daily.sqlite3")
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


def save(record, root=ROOT):
    raw = json.dumps(record, allow_nan=False, separators=(",", ":")).encode()
    sec = record["source"] == "sec-edgar"
    history = record["source"] == "alpaca-history"
    if len(raw) > (HISTORY_LIMIT if history else SEC_LIMIT if sec else LIMIT):
        raise ValueError("Snapshot exceeds limit")
    digest = hashlib.sha256(raw).hexdigest()
    with database(root, True, sec=sec, history=history, splits=record["source"].startswith("alpaca-splits:"),
                  premarket=record["source"].startswith("alpaca-premarket:")) as db, db:
        return db.execute("INSERT INTO runs(source,payload,digest) VALUES (?,?,?)",
                          (record["source"], raw, digest)).lastrowid


def load(source, run_id=None, root=ROOT):
    sec = source == "sec-edgar"
    history = source == "alpaca-history"
    limit = HISTORY_LIMIT if history else SEC_LIMIT if sec else LIMIT
    with database(root, False, sec=sec, history=history, splits=source.startswith("alpaca-splits:"),
                  premarket=source.startswith("alpaca-premarket:")) as db:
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

"""Back up, check and restore the private AEGIS data folder. Offline. Never overwrites or deletes live data."""
import argparse
from contextlib import closing
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import shutil
import sqlite3
import sys

import snapshots

SCHEMA = "aegis.backup.v1"
RECEIPT, MANIFEST = "last-backup.json", "manifest.json"
SYNCED = ("mobile documents", "cloudstorage", "dropbox", "google drive", "onedrive")


def _private(folder):
    if folder.is_symlink() or not folder.is_dir():
        raise ValueError(f"No such folder · {folder}")
    if folder.stat().st_uid != os.getuid() or folder.stat().st_mode & 0o077:
        raise ValueError(f"Expected a folder only you can open · {folder}")


def stores(root):
    """Every private database below the data folder, as relative paths. Links are refused, not followed."""
    _private(root)
    found = []
    for path in sorted(root.rglob("*")):
        if path.is_symlink():
            raise ValueError(f"Unexpected link in the data folder · {path.name}")
        if path.is_file() and path.suffix == ".sqlite3":
            found.append(path.relative_to(root).as_posix())
    if not found:
        raise ValueError("No AEGIS databases to back up")
    return found


def inspect(path):
    """Rows in one database, after checking the file and every stored checksum."""
    with closing(sqlite3.connect(path.absolute().as_uri()+"?mode=ro", uri=True, timeout=3)) as db:
        db.execute("PRAGMA trusted_schema=OFF")
        try:
            if db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
                raise ValueError(f"Damaged database · {path.name}")
            rows = 0
            for (table,) in db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'").fetchall():
                name = '"'+table.replace('"', '""')+'"'
                columns = {r[1] for r in db.execute(f"PRAGMA table_info({name})")}
                rows += db.execute(f"SELECT count(*) FROM {name}").fetchone()[0]
                if {"payload", "digest"} <= columns:
                    for payload, digest in db.execute(f"SELECT payload, digest FROM {name}"):
                        raw = payload if isinstance(payload, bytes) else str(payload).encode()
                        if hashlib.sha256(raw).hexdigest() != digest:
                            raise ValueError(f"A stored record fails its checksum · {path.name}")
            return rows
        except sqlite3.DatabaseError:
            raise ValueError(f"Damaged database · {path.name}") from None


def _hash(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def _write(path, doc):
    with os.fdopen(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "w") as f:
        json.dump(doc, f, indent=1, sort_keys=True)


def _destination(folder, root):
    folder = folder.expanduser()
    if not folder.is_dir():
        raise ValueError(f"The destination must already exist · {folder}")
    folder, root = folder.resolve(), root.resolve()
    if folder == root or root in folder.parents:
        raise ValueError("Keep the backup outside the AEGIS data folder")
    if any((p/".git").exists() for p in (folder, *folder.parents)):
        raise ValueError("Keep private data out of Git folders")
    if any(name in part.lower() for part in folder.parts for name in SYNCED):
        raise ValueError("That folder syncs to a cloud service. Choose a local or external drive")
    return folder


def create(to, root=snapshots.ROOT, now=None):
    now = now or datetime.now(timezone.utc)
    names, to = stores(root), _destination(Path(to), root)
    final = to/f"AEGIS-backup-{now.astimezone(timezone.utc):%Y%m%dT%H%M%SZ}"
    partial = to/(final.name+".partial")
    if final.exists() or partial.exists():
        raise ValueError("A backup with this time already exists")
    partial.mkdir(mode=0o700)
    try:
        files = {}
        for name in names:
            target = partial/name
            target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            os.close(os.open(target, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600))
            # SQLite's own backup gives a consistent copy even if AEGIS is running.
            with closing(sqlite3.connect((root/name).absolute().as_uri()+"?mode=ro", uri=True, timeout=3)) as source, \
                    closing(sqlite3.connect(target)) as copy:
                source.backup(copy)
            files[name] = dict(rows=inspect(target), bytes=target.stat().st_size, sha256=_hash(target))
        _write(partial/MANIFEST, dict(schema=SCHEMA, created=now.isoformat(), files=files))
        verify(partial)
        partial.rename(final)
    except BaseException:
        shutil.rmtree(partial, ignore_errors=True)  # Only the unfinished folder made above.
        raise
    receipt = root/RECEIPT
    fresh = root/(RECEIPT+".new")
    fresh.unlink(missing_ok=True)
    _write(fresh, dict(schema=SCHEMA, created=now.isoformat(), folder=str(final), files=len(files)))
    fresh.replace(receipt)
    return final, files


def verify(folder):
    """Every file listed is present, unchanged and readable, and nothing extra is there."""
    folder = Path(folder).expanduser()
    _private(folder)
    try:
        doc = json.loads((folder/MANIFEST).read_text())
        files = doc["files"]
        if doc["schema"] != SCHEMA or not files or not isinstance(files, dict):
            raise ValueError
    except (OSError, ValueError, KeyError, TypeError):
        raise ValueError("Not a complete AEGIS backup") from None
    present = {p.relative_to(folder).as_posix() for p in folder.rglob("*") if p.is_symlink() or p.is_file()}
    if present != {*files, MANIFEST}:
        raise ValueError("Files are missing from the backup, or extra files were added")
    for name, facts in files.items():
        path = folder/name
        if path.is_symlink() or _hash(path) != facts["sha256"] or path.stat().st_size != facts["bytes"]:
            raise ValueError(f"Backup file has changed · {name}")
        if inspect(path) != facts["rows"]:
            raise ValueError(f"Backup row count differs · {name}")
    return doc


def restore(folder, into):
    """Copy a checked backup into a new folder. Live data is never replaced."""
    folder, into = Path(folder).expanduser(), Path(into).expanduser()
    doc = verify(folder)
    if into.exists() or into.is_symlink():
        raise ValueError("Restore into a new folder. That one already exists")
    if not into.parent.is_dir():
        raise ValueError("The folder above the new one must exist")
    if any((p/".git").exists() for p in into.absolute().parents):
        raise ValueError("Keep private data out of Git folders")
    into.mkdir(mode=0o700)
    for name, facts in doc["files"].items():
        target = into/name
        target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        with (folder/name).open("rb") as source, os.fdopen(
                os.open(target, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "wb") as copy:
            shutil.copyfileobj(source, copy)
        if _hash(target) != facts["sha256"] or inspect(target) != facts["rows"]:
            raise ValueError(f"The restored copy does not match · {name}")
    return doc


def main(argv=None, root=snapshots.ROOT):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    commands = parser.add_subparsers(dest="command", required=True)
    make = commands.add_parser("create", help="Copy every private database into a new dated folder and check it")
    make.add_argument("--to", required=True, help="Existing folder on an encrypted drive")
    check = commands.add_parser("verify", help="Check an existing backup")
    check.add_argument("folder")
    back = commands.add_parser("restore", help="Copy a backup into a new folder and check it")
    back.add_argument("folder")
    back.add_argument("--into", required=True, help="New folder. It must not exist")
    args = parser.parse_args(argv)
    try:
        if args.command == "create":
            folder, files = create(args.to, root)
            print(f"Backed up and checked {len(files)} databases · {sum(f['rows'] for f in files.values())} records\n{folder}")
            if folder.stat().st_dev == root.stat().st_dev:
                print("This is the same disk as the original. It guards against mistakes, not a lost or failed Mac.")
            print("The copy is not encrypted by AEGIS. Keep it on an encrypted drive.")
        elif args.command == "verify":
            doc = verify(args.folder)
            print(f"Backup is complete and unchanged · {len(doc['files'])} databases · made {doc['created'][:16]} UTC")
        else:
            doc = restore(args.folder, args.into)
            print(f"Restored and checked {len(doc['files'])} databases\n{args.into}")
            print("Your live data was not touched.")
    except (ValueError, OSError, sqlite3.Error) as exc:
        print(f"Backup command stopped · {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

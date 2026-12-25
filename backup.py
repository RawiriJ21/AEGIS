"""Back up, check and restore the private AEGIS data folder. Offline. Never overwrites or deletes live data."""
import argparse
from contextlib import closing
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import sqlite3
import stat
import sys

import snapshots

SCHEMA = "aegis.backup.v1"
RECEIPT, MANIFEST = "last-backup.json", "manifest.json"
EVER = datetime.max.replace(tzinfo=timezone.utc)
FIELDS = {"schema", "created", "folder", "files"}
FACTS = {"rows", "bytes", "sha256"}
HEADER, SMALLEST = b"SQLite format 3\0", 512  # How every SQLite database starts, and the least it can hold.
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


def _name(now):
    return f"AEGIS-backup-{now.astimezone(timezone.utc):%Y%m%dT%H%M%SZ}"


def _listed(name, facts):
    """One line of a backup's own list: a plain path inside the backup, and facts that a real database could have."""
    path = PurePosixPath(name)
    return (path.as_posix() == name and not path.is_absolute() and ".." not in path.parts and path.suffix == ".sqlite3"
            and isinstance(facts, dict) and set(facts) == FACTS and all(type(facts[k]) is int for k in ("rows", "bytes")) and facts["rows"] >= 0
            and facts["bytes"] >= SMALLEST and isinstance(facts["sha256"], str) and re.fullmatch("[0-9a-f]{64}", facts["sha256"]) is not None)


def inventory(folder):
    """A backup's own list, once the folder holds exactly those files. The quick look: names, sizes and the first bytes only.

    It cannot see a change inside a file of the same size. `verify` starts here and then reads everything.
    """
    _private(folder)
    # A hard link can alias the live database even when its name, contents and size all check out.
    # Inspect the manifest and all other entries before opening anything, including a possible FIFO.
    for path in folder.rglob("*"):
        info = path.lstat()
        if stat.S_ISDIR(info.st_mode):
            continue
        if stat.S_ISLNK(info.st_mode) or info.st_nlink != 1:
            raise ValueError(f"Links are not a backup · {path.name}")
        if not stat.S_ISREG(info.st_mode):
            raise ValueError(f"Expected a regular file · {path.name}")
    try:
        doc = json.loads((folder/MANIFEST).read_text())
        files = doc["files"]
        if doc["schema"] != SCHEMA or not files or not all(_listed(*item) for item in files.items()):
            raise ValueError
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        raise ValueError("Not a complete AEGIS backup") from None
    present = {p.relative_to(folder).as_posix() for p in folder.rglob("*") if not p.is_dir()}
    if odd := sorted(present ^ {*files, MANIFEST}):
        raise ValueError(f"Files are missing from the backup, or extra files were added · {odd[0]}")
    for name, facts in files.items():
        with (folder/name).open("rb") as f:
            if f.read(len(HEADER)) != HEADER or (folder/name).stat().st_size != facts["bytes"]:
                raise ValueError(f"Backup file has changed · {name}")
    return doc


def receipt(root, now):
    """What the last backup says it saved: {made, folder, files}, with `files` None if its drive is not connected.

    A receipt is only a note, so it is compared with the backup itself when that can be seen. This is the quick look in
    `inventory`. Only `verify` reads the copied databases again. FileNotFoundError means no backup has been recorded.
    """
    doc = json.loads((root/RECEIPT).read_text())
    if not isinstance(doc, dict) or set(doc) != FIELDS or doc["schema"] != SCHEMA:
        raise ValueError("The backup receipt is damaged")
    made = datetime.fromisoformat(doc["created"]) if isinstance(doc["created"], str) else None
    if made is None or made.utcoffset() is None or made > now:
        raise ValueError("The backup receipt has no exact time, or is dated in the future")
    if type(doc["files"]) is not int or doc["files"] < 1:
        raise ValueError("The backup receipt says nothing was saved")
    folder = Path(doc["folder"]) if isinstance(doc["folder"], str) else Path()
    if not folder.is_absolute() or folder.name != _name(made) or root.resolve() in folder.parents:
        raise ValueError("The backup receipt does not name a backup folder made at that time")
    if folder.resolve() != folder:                           # `create` saves the real path. Anything else has "..", or a link on the way.
        raise ValueError("The backup receipt leads through a link or an indirect path")
    if not folder.exists():
        return dict(made=made, folder=folder, files=None)
    try:
        saved = inventory(folder)
        if saved.get("created") != doc["created"] or len(saved["files"]) != doc["files"]:
            raise ValueError("another time or number of files")
    except (OSError, ValueError) as exc:
        raise ValueError(f"The backup does not match its receipt · {exc}. Run backup.py verify on it") from None
    return dict(made=made, folder=folder, files=sorted(saved["files"]))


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


def _journal(name):
    return name.startswith("paper-journal")


def _held_journal(root):
    try:                                                     # A wrong clock must not hide it, so every date counts here.
        return any(map(_journal, receipt(root, EVER)["files"] or ()))
    except (OSError, ValueError, KeyError, TypeError):       # No backup yet, or one that cannot be read.
        return False


def create(to, root=snapshots.ROOT, now=None):
    now = now or datetime.now(timezone.utc)
    names, to = stores(root), _destination(Path(to), root)
    final = to/_name(now)
    partial = to/(final.name+".partial")
    if final.exists() or partial.exists():
        raise ValueError("A backup with this time already exists")
    if not any(map(_journal, names)) and _held_journal(root):
        raise ValueError("The last backup holds a paper journal, and this data folder has none. A new backup would replace the only note of it. Restore that journal first")
    if empty := [n for n in names if (root/n).stat().st_size < SMALLEST]:   # SQLite would copy it as a valid database with nothing in it.
        raise ValueError(f"Empty file where a database should be · {empty[0]}. Find out why before relying on any backup")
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
    fresh = root/(RECEIPT+".new")
    fresh.unlink(missing_ok=True)
    _write(fresh, dict(schema=SCHEMA, created=now.isoformat(), folder=str(final), files=len(files)))
    fresh.replace(root/RECEIPT)
    return final, files


def verify(folder):
    """The full check. Every file listed is present, unchanged and readable down to each record, and nothing extra is there."""
    folder = Path(folder).expanduser()
    doc = inventory(folder)
    for name, facts in doc["files"].items():
        path = folder/name
        if _hash(path) != facts["sha256"]:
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

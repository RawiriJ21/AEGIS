"""Practise losing and restoring an invented paper journal. Temporary folders only. Your real journal and backups are never opened."""
import argparse
from contextlib import closing
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory

import forward_paper as v1
from paper_journal import Journal
import paper_rules as rules
import readiness

DAY = rules.FIRST
# Run by a second process, which dies while a record is half saved. A tiny cache makes SQLite write to the file early.
CRASH = """
import os, sys
sys.path[:0] = [{code!r}]
from datetime import datetime
from paper_journal import Journal
import paper_rules as rules, snapshots, forward_paper as v1
from contextlib import contextmanager
real = snapshots.database
@contextmanager
def small(*args, **more):
    with real(*args, **more) as db:
        db.execute("PRAGMA cache_size=1")
        yield db
snapshots.database = small
now = rules.marks_window(v1.schedule(rules.FIRST))[0]
journal = Journal({root!r}, lambda: now)
opens = {{k: 10_000_000 for k, _ in journal.history()[0]["ranking"]}}
journal._append(lambda h, t: rules.execute(h, rules.FIRST, opens, {{}}, observed=t, source="invented"), dict(opens=opens, filler=os.urandom(400_000).hex()),
                lambda t: os._exit(9))
"""


def drill():
    """[(what was tried, whether it went as it should)]."""
    backup, checks = readiness.backup, []
    if backup is None:
        raise ValueError("The drill needs backup.py, which is on the status branch")

    def refused(call):
        try:
            call()
        except ValueError:
            return True
        return False

    with TemporaryDirectory() as folder:
        base = Path(folder).resolve()
        root, drive = base/"AEGIS", base/"drive"
        root.mkdir(mode=0o700)
        drive.mkdir(mode=0o700)
        w = v1.schedule(DAY)
        now = [w["ready"]]
        journal = Journal(root, lambda: now[0])
        first = journal.decide(DAY, rules.fixtures(DAY), source="invented", captured=w["ready"])
        early, _ = backup.create(drive, root, now=w["ready"])

        # A crash in the middle of saving.
        died = subprocess.run([sys.executable, "-B", "-c", CRASH.format(code=str(Path(__file__).resolve().parent), root=str(root))], capture_output=True).returncode
        checks.append(("A crash while saving is reported, not read as damage", died == 9 and refused(journal.records)))
        checks.append(("Recovery keeps every complete record", journal.recover() and not journal.recover() and [r["digest"] for r in journal.records()] == [first] and journal.verify(first)["records"] == 1))

        now[0] = rules.marks_window(w)[0]
        last = journal.execute(DAY, {k: 10_000_000 for k, _ in journal.history()[0]["ranking"]}, {}, source="invented")
        checks.append(("Saving works again after the crash", len(journal.records()) == 2))
        state = lambda j, receipt: readiness.journal_facts(j, receipt)
        old = readiness.build(state(journal, first), now[0], saved=readiness.backup_facts(root, now[0], now[0]))
        said = {i["name"]: i for i in old["requirements"]}
        checks.append(("An old receipt is not accepted as the latest", "not the latest" in said["Journal"]["reason"]))
        checks.append(("A backup older than the newest record is reported", "newer record" in said["Backup"]["reason"]))

        backup.restore(early, base/"from-early")
        stale = Journal(base/"from-early", lambda: now[0])
        checks.append(("An older backup looks complete by itself, but not beside the latest receipt", stale.verify()["records"] == 1 and refused(lambda: stale.verify(last))))

        full, _ = backup.create(drive, root, now=now[0])
        backup.restore(full, base/"from-full")
        good = Journal(base/"from-full", lambda: now[0])
        checks.append(("A full restore matches the original and the receipt", good.verify(last) == journal.verify(last)))
        checks.append(("A restore never replaces a folder that exists", refused(lambda: backup.restore(full, base/"from-full"))))

        with closing(sqlite3.connect(good.path)) as db, db:
            db.execute("DROP TRIGGER events_delete")
            db.execute("DELETE FROM events WHERE seq = (SELECT max(seq) FROM events)")
        checks.append(("A missing last record is only noticed with the receipt", good.verify()["records"] == 1 and refused(lambda: good.verify(last))))

        half = drive/"AEGIS-backup-half.partial"
        shutil.copytree(full, half)
        (half/backup.MANIFEST).unlink()
        checks.append(("An unfinished backup is refused", refused(lambda: backup.restore(half, base/"from-half")) and not (base/"from-half").exists()))
        preview, event = readiness.receipt_preview(journal.records()), journal.history()[0]
        checks.append(("The receipt text shows no holdings", last in preview and not any(k in preview for k, _ in event["ranking"])))
    return checks


def main(argv=None):
    argparse.ArgumentParser(description=__doc__, allow_abbrev=False).parse_args(argv)
    try:
        checks = drill()
    except (ValueError, OSError, sqlite3.Error) as exc:
        print(f"Drill stopped · {exc}", file=sys.stderr)
        return 1
    print("AEGIS · Recovery drill · INVENTED JOURNAL · temporary folders only\n")
    for text, ok in checks:
        print(f"{'PASS' if ok else 'FAIL'} · {text}")
    print("\nThis does not count as a practised restore of your real data.")
    return 0 if all(ok for _, ok in checks) else 2


if __name__ == "__main__":
    sys.exit(main())

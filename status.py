"""One offline look at data age, backups and the next paper trading deadline. Changes nothing."""
import argparse
from datetime import date, datetime, time, timedelta, timezone
import json
import sqlite3
import sys

from aegis import NY, NZ
import backup
import news
import sessions
import snapshots

SCHEMA = "aegis.status.v1"
# Label, source, folder, rule. Pinned study inputs should not change, so they have no age limit.
SOURCES = (
    ("Daily prices", "market-history", "", "session"),
    ("Daily prices, IEX", "alpaca-iex", "", "session"),
    ("News", "alpaca-news", "", "session"),
    ("Company filings", "sec-edgar", "", 7),
)
STUDIES = (("Backtest history", "alpaca-history", "", "pinned"), ("Pairs study", "alpaca-pairs-v1", "pairs-v1", "pinned"),
           ("Long history", "french-long-history-v1", "long-history-v1", "pinned"))
BACKUP_DAYS = 7
# First month-end in the paper trading draft (PR #21).
PAPER_FIRST = date(2026, 12, 31)


def _news(root, now):
    """News has its own store and loader. Its age is the end of the period searched, not the time of the search."""
    with snapshots.database(root, False, news=True) as db:
        if not db.execute("SELECT 1 FROM runs LIMIT 1").fetchone():
            raise ValueError("No matching snapshot")
    return dict(captured=news.load(root, "latest", now)["end"])


def _when(record):
    for key in ("captured", "started", "fetched", "requested"):
        if key in record:
            moment = datetime.fromisoformat(record[key])
            if moment.utcoffset() is None:
                raise ValueError("Saved time has no offset")
            return moment
    raise ValueError("No saved time")


def _behind(saved, now):
    """Completed US sessions since the data was saved."""
    return sessions.DAYS.index(sessions.expected(now))-sessions.DAYS.index(sessions.expected(saved))


def source(label, name, folder, rule, root, now):
    row = dict(label=label, source=name, updated=None, state="none saved", detail="")
    try:
        record = _news(root, now) if name == news.SOURCE else snapshots.load(name, root=root/folder)[1]
        saved = _when(record)
    except (ValueError, KeyError, TypeError, OSError, sqlite3.Error) as exc:
        if not str(exc).startswith(("No matching", "No snapshots", "Missing or unsafe")):
            row.update(state="CHECK", detail=str(exc) or type(exc).__name__)
        return row
    row["updated"] = saved.isoformat()
    if saved > now:
        return dict(row, state="CHECK", detail="Saved time is in the future")
    if rule == "pinned":
        return dict(row, state="pinned", detail="Fixed study input. Do not refresh")
    if rule == "session":
        behind = _behind(saved, now)
        return dict(row, state="current" if not behind else "OLD",
                    detail="" if not behind else f"{behind} US session{'s' * (behind > 1)} behind")
    old = now-saved > timedelta(days=rule)
    return dict(row, state="OLD" if old else "current", detail=f"Checked every {rule} days")


def backups(root, now):
    try:
        doc = backup.receipt(root, now)
        made = doc["made"]
        live = backup.stores(root)
        changed = sum((root/name).stat().st_mtime > made.timestamp() for name in live)
        absent = len(set(live)-set(doc["files"])) if doc["files"] else 0
    except FileNotFoundError:
        return dict(updated=None, state="NEVER", detail="No backup recorded. See backup.py create")
    except (OSError, ValueError, KeyError, TypeError) as exc:
        return dict(updated=None, state="CHECK", detail=str(exc))
    old = now-made > timedelta(days=BACKUP_DAYS)
    notes = [f"{changed} database{'s' * (changed != 1)} changed since"] if changed else []
    if absent:                                               # A database can be copied in with an old date.
        notes.append(f"{absent} database{'s' * (absent != 1)} not in the backup")
    if doc["files"] is None:
        notes.append("Not looked at. Its drive is not connected, or the folder was moved")
    if not (notes or old):
        notes.append("Names and sizes only. backup.py verify reads every record")
    return dict(updated=made.isoformat(), state="OLD" if old or changed or absent else "current" if doc["files"] else "CHECK", detail=". ".join(notes))


def paper(now):
    """The next month-end whose decision window is still open or ahead. It does not check whether trading is active."""
    for i in range(sessions.DAYS.index(PAPER_FIRST), len(sessions.DAYS)-1):
        day, following = sessions.DAYS[i], sessions.DAYS[i+1]
        deadline = datetime.combine(following, time(9, 30), NY)
        if day.month == following.month or deadline <= now:
            continue
        ready = sessions.close(day)+sessions.BUFFER
        blocked = any((sessions.DAYS[j].year, sessions.DAYS[j].month) == (2026, 4) for j in (i-252, i-21))
        return dict(month_end=str(day), ready=ready.isoformat(), deadline=deadline.isoformat(),
                    state="BLOCKED" if blocked else "open now" if ready <= now else "ahead",
                    detail="Needs a protected April 2026 price" if blocked else "Rehearsal only. Not activated")
    return None


def report(root=snapshots.ROOT, now=None):
    now = now or datetime.now(timezone.utc)
    doc = dict(schema=SCHEMA, now=now.isoformat(), last_session=str(sessions.expected(now)),
               data=[source(*row, root, now) for row in SOURCES], studies=[source(*row, root, now) for row in STUDIES],
               backup=backups(root, now), paper=paper(now))
    rows = [*doc["data"], *doc["studies"], doc["backup"]]
    doc["attention"] = sum(r["state"] in ("OLD", "CHECK", "NEVER") for r in rows)
    doc["damaged"] = sum(r["state"] == "CHECK" for r in rows)
    return doc


def _nz(stamp):
    return "—" if stamp is None else f"{datetime.fromisoformat(stamp).astimezone(NZ):%a %d %b %Y %H:%M}"


def terminal(doc):
    print(f"AEGIS · Status · {_nz(doc['now'])} NZ · last completed US session {doc['last_session']}\n")
    rows = [("Data", "Up to, NZ", "State", "Note")]
    rows += [(r["label"], _nz(r["updated"]), r["state"], r["detail"]) for r in (*doc["data"], *doc["studies"])]
    rows.append(("Backup", _nz(doc["backup"]["updated"]), doc["backup"]["state"], doc["backup"]["detail"]))
    widths = [max(len(r[i]) for r in rows) for i in range(3)]
    for r in rows:
        print("  ".join((*(r[i].ljust(widths[i]) for i in range(3)), r[3])).rstrip())
    p = doc["paper"]
    if p:
        left = datetime.fromisoformat(p["deadline"])-datetime.fromisoformat(doc["now"])
        print(f"\nPaper trading · US month-end {p['month_end']} · {p['state']} · {p['detail']}")
        print(f"Decide from {_nz(p['ready'])} until {_nz(p['deadline'])} NZ · {left.days} days {left.seconds//3600} hours left")
    print(f"\n{doc['attention']} item{'s' * (doc['attention'] != 1)} need attention." if doc["attention"] else "\nNothing needs attention.")
    print("Offline. Nothing was refreshed or changed.")


def main(argv=None, root=snapshots.ROOT):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--format", choices=("text", "json"), default="text")
    args = parser.parse_args(argv)
    doc = report(root)
    if args.format == "json":
        print(json.dumps(doc, allow_nan=False, separators=(",", ":")))
    else:
        terminal(doc)
    return 1 if doc["damaged"] else 0


if __name__ == "__main__":
    sys.exit(main())

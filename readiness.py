"""What still stands between AEGIS and its first paper decision, with a reason and a next step for each. Offline and read only.

This report cannot switch anything on. A passed rehearsal is shown apart from approval, because one never leads to the other.
"""
import argparse
from datetime import date, datetime, timedelta, timezone
import json
import sqlite3
import sys

from aegis import NZ
import forward_paper as v1
import paper_inputs as inputs
import paper_rules as rules
from sessions import decide_from
import snapshots
import stock_list
try:
    import backup
except ImportError:  # It is on the status branch until that is merged.
    backup = None

SCHEMA = "aegis.readiness.v1"
READY, BLOCKED, UNKNOWN = "ready", "blocked", "unknown"
BACKUP_DAYS = 7
# Open on 23 December 2026. Each line is removed by a person when it is settled, never by a test result.
DECISIONS = (
    ("Paper rules approved", f"{rules.RULE} is a draft", "Thena finishes the review, then Rawiri approves or changes it"),
    ("Ranking prices", "Using 2026 daily prices to rank has not been approved", "Rawiri decides before the first deadline"),
    ("Company identities", "No source has been chosen", "Rawiri approves a source. Then run identity_coverage.py on it"),
    ("Corporate actions", "No source has been chosen", "Rawiri and Thena choose one that gives dates and evidence"),
    ("Trading costs", "The assumed 5 bp has not been checked against a broker's fee page", "Rawiri sends the fee page"),
    ("Receipts kept elsewhere", "No outside place has been chosen", "Rawiri chooses one"),
    ("Practised restore", "No restore of real data has been recorded", "Restore a real backup into a new folder, then run verify there"),
)
# (what, allowed, refused). Draft values, tested on both sides.
LIMITS = (
    ("Names without an opening price", f"{rules.GAPS}", f"{rules.GAPS+1}"),
    ("Weight without an opening price", f"{rules.WEIGHT:.0%} of either book", f"anything above {rules.WEIGHT:.0%}"),
    ("Days since a holding's last real price", f"{rules.AGE}", f"{rules.AGE+1}, until a review is written"),
    ("Age of evidence for a company or its identity", f"{stock_list.RECENT} days", f"{stock_list.RECENT+1} days"),
    ("Age of evidence for a type, on its own", f"{stock_list.RECENT} days", f"{stock_list.RECENT+1} days, without proof that the share is unchanged"),
    ("Age of evidence for a type, with that proof", f"{stock_list.MAX_AGE} days", f"{stock_list.MAX_AGE+1} days"),
)


def _item(name, state, reason, action=""):
    return dict(name=name, state=state, reason=reason, action=action)


def deadline(history, now):
    """The next thing to record and its window. A missed decision can only be logged as missed."""
    try:
        due, plan, _ = rules._state(history)
    except ValueError as exc:
        return dict(state=BLOCKED, detail=str(exc))
    if due is None:
        return dict(state=BLOCKED, detail="The supported US calendar has ended")
    w = v1.schedule(due)
    start, end = (decide_from(due), w["opening"]) if plan is None else rules.marks_window(w)
    doc = dict(month_end=str(due), what="decision" if plan is None else "opening prices", opens=start.isoformat(), closes=end.isoformat())
    if plan is None and v1.protected(w):
        return dict(doc, state=BLOCKED, detail="It needs a protected April 2026 price. Log it as a planned miss after the close")
    if now > end or plan is None and now == end:
        return dict(doc, state="missed", detail="Too late, and it cannot be filled in afterwards. Log the month as missed")
    return dict(doc, state="open now" if now >= start else "ahead", detail="")


def backed_up(root, now):
    """Whether the last backup holds a paper journal. Then an empty one here is not a new one."""
    try:
        files = backup.receipt(root, now)["files"]
    except (AttributeError, OSError, ValueError, KeyError, TypeError):
        return False
    return any(name.startswith("paper-journal") for name in files or ())


def journal_facts(journal, receipt=None, earlier=False):
    """Recalculate the saved journal. Reads only. `error` means it cannot be trusted. `earlier` says a backup of one exists."""
    try:
        records = journal.records()
        checked = journal.verify(receipt)
        if earlier and not records:
            raise ValueError("The paper journal is empty, but the last backup holds one. Do not start a new one. Restore a checked backup")
    except (ValueError, KeyError, TypeError, OSError, sqlite3.Error) as exc:
        return dict(records=None, history=[], error=str(exc) or type(exc).__name__, interrupted=type(exc).__name__ == "Interrupted")
    return dict(records=records, history=journal._history(records), error=None, receipt=checked["receipt"], unaudited=checked.get("unaudited", 0), compared=receipt)


def backup_facts(root, now, saved=None):
    """The last recorded backup, whether it is really there, and whether it is older than the newest journal record."""
    if not hasattr(backup, "receipt"):
        return _item("Backup", UNKNOWN, "The backup tool is not in this copy, or is too old to check a receipt", "Use a copy with the newest backup.py")
    from paper_journal import Journal
    try:
        doc = backup.receipt(root, now)
        made, journal = doc["made"], Journal(root).path
    except FileNotFoundError:
        return _item("Backup", BLOCKED, "No backup has been recorded", "Run backup.py create to an encrypted drive")
    except (OSError, ValueError, KeyError, TypeError) as exc:
        return _item("Backup", UNKNOWN, str(exc), "Run backup.py verify on the backup folder")
    if saved and made < saved:
        return _item("Backup", BLOCKED, "The journal has a newer record than the backup", "Run backup.py create again")
    if now-made > timedelta(days=BACKUP_DAYS):
        return _item("Backup", BLOCKED, f"The last backup is more than {BACKUP_DAYS} days old", "Run backup.py create again")
    if doc["files"] is None:
        return _item("Backup", UNKNOWN, "The backup was not looked at. Its drive is not connected, or the folder was moved", "Connect the drive and run this again")
    if (saved or journal.exists()) and journal.relative_to(root).as_posix() not in doc["files"]:
        return _item("Backup", BLOCKED, "The last backup does not hold the paper journal", "Run backup.py create again")
    return _item("Backup", READY, f"Made {made.astimezone(NZ):%d %b %Y %H:%M} NZ, after the newest record. Names and sizes only. Run backup.py verify to read every record")


def build(facts, now, *, saved, coverage=None, rehearsal=None, invented=False):
    """The whole report from facts already gathered. It makes no requests and opens no files."""
    history, items = facts["history"], [_item(name, BLOCKED, why, action) for name, why, action in DECISIONS]
    items.append(_item("Price provider", READY, "Switched on in the code") if inputs.ACTIVE else
                 _item("Price provider", BLOCKED, "Locked in the code", "Stays locked until everything above is settled and Rawiri says so"))
    if facts["error"]:
        items.append(_item("Journal", BLOCKED, facts["error"], "Run paper_journal.py --recover" if facts.get("interrupted") else "Stop. Keep the file and restore a checked backup into a new folder"))
    elif not facts["records"] and saved["state"] == UNKNOWN:
        items.append(_item("Journal", UNKNOWN, "It is empty, and the last backup could not be read to see whether there was one before", "Settle the backup first. Until then no journal can be started"))
    elif not facts["records"]:
        items.append(_item("Journal", READY, "Nothing recorded yet, and no note, leftover file or backup says there ever was. The first record creates it"))
    elif not facts["compared"]:
        items.append(_item("Journal", UNKNOWN, "It recalculates correctly, but no outside receipt was given. Records removed from the end would not show", "Run again with --receipt"))
    elif facts["compared"] != facts["receipt"]:
        items.append(_item("Journal", BLOCKED, "The receipt given is not the latest one. Later records exist that it does not cover", "Compare with the newest outside receipt"))
    else:
        items.append(_item("Journal", READY, f"{len(facts['records'])} records match the outside receipt"))
    if facts.get("unaudited"):  # On its own line, so it cannot hide a receipt that does not match.
        items.append(_item("Audit trail", BLOCKED, f"{facts['unaudited']} records have none", "Find out why before relying on them"))
    items.append(saved)
    if coverage is None:
        items.append(_item("Identity coverage", UNKNOWN, "No coverage report was given", "Needs a chosen source first"))
    elif coverage["blocked"]:
        items.append(_item("Identity coverage", BLOCKED, coverage["blocked"], "Settle each listing below with dated evidence"))
    else:
        items.append(_item("Identity coverage", READY, f"No gap could change the 500 · {coverage['ranked']} stocks ranked"))
    due, stale, old = deadline(history, now), [], {}
    if history and not facts["error"]:
        stale = [dict(symbol=c["symbol"], last_price=c["last_price"], weight=c["weight"]) for c in rules.report(history).get("carried", ())]
        if due.get("what") == "decision":
            old = rules.overdue(history, date.fromisoformat(due["month_end"]))
    names = rules._labels(history, "symbols")
    if old:
        items.append(_item("Holdings needing a review", BLOCKED, ", ".join(f"{names.get(k, k)} · no real price since {d}" for k, d in sorted(old.items())), "Write a dated review for each before the decision"))
    if due["state"] in (BLOCKED, "missed"):
        items.append(_item("Next deadline", BLOCKED, due["detail"], "Log the month. Never fill it in later"))
    stops = [dict(symbol=e["symbol"], reason=e["reason"] if e["status"] != "resolved" else e["gap"], size_unknown=e["without_limit"])
             for e in (coverage or {}).get("entries", ()) if e["changes_rank"]]
    passed = None if rehearsal is None else sum(ok for _, ok in rehearsal)
    return dict(schema=SCHEMA, invented=invented, now=now.isoformat(), rule=rules.RULE, active=inputs.ACTIVE, ready=all(i["state"] == READY for i in items), requirements=items,
                deadline=due, receipt=facts.get("receipt"), stale=stale, blocked_names=stops, coverage=coverage and coverage["counts"],
                limits=[dict(name=n, allowed=a, refused=r, status="draft") for n, a, r in LIMITS],
                rehearsal=None if rehearsal is None else dict(passed=passed, total=len(rehearsal), failed=[t for t, ok in rehearsal if not ok]))


def receipt_preview(records):
    """The text that could be kept somewhere else. It shows no holdings, prices or keys. Nothing is sent."""
    if not records:
        raise ValueError("The journal is empty, so there is no receipt")
    last = records[-1]
    return f"AEGIS paper journal · {len(records)} records · latest {last['event']['kind']} · saved {last['saved']} · receipt {last['digest']}"


def _nz(stamp):
    return f"{datetime.fromisoformat(stamp).astimezone(NZ):%a %d %b %Y %H:%M}"


def terminal(doc, names=8):
    print(f"AEGIS · Paper test readiness · {_nz(doc['now'])} NZ"+(" · INVENTED DATA" if doc["invented"] else ""))
    print(f"Rule {doc['rule']} · provider {'open' if doc['active'] else 'LOCKED'}\n")
    left = [i for i in doc["requirements"] if i["state"] != READY]
    print("READY" if doc["ready"] else f"NOT READY · {len(left)} of {len(doc['requirements'])} still open")
    for i in sorted(doc["requirements"], key=lambda i: (BLOCKED, UNKNOWN, READY).index(i["state"])):
        print(f"\n{i['state'].upper()} · {i['name']}\n  {i['reason']}"+(f"\n  Next · {i['action']}" if i["action"] else ""))
    d = doc["deadline"]
    print(f"\nNext deadline · {d.get('what', 'none')}"+(f" for {d['month_end']} · {d['state']}\n  {_nz(d['opens'])} to {_nz(d['closes'])} NZ" if "opens" in d else "")+(f"\n  {d['detail']}" if d["detail"] else ""))
    if doc["blocked_names"]:
        print(f"\n{len(doc['blocked_names'])} listings block the ranking")
        for n in doc["blocked_names"][:names]:
            print(f"  {n['symbol']} · {n['reason']}"+(" · size unknown" if n["size_unknown"] else ""))
        if len(doc["blocked_names"]) > names:
            print(f"  and {len(doc['blocked_names'])-names} more")
    print("\nHoldings at old prices · "+("none" if not doc["stale"] else ""))
    for s in doc["stale"]:
        print(f"  {s['symbol']} · last real price {s['last_price']} · "+", ".join(f"{b} {w:.2%}" for b, w in s["weight"].items()))
    print("\nDraft limits, not approved")
    for limit in doc["limits"]:
        print(f"  {limit['name']} · allowed {limit['allowed']} · refused {limit['refused']}")
    r = doc["rehearsal"]
    print("\nRehearsal · "+("not run for this report" if r is None else f"{r['passed']} of {r['total']} checks passed in an invented market. This approves nothing"))
    for text in (r or {}).get("failed", ()):
        print(f"  FAILED · {text}")
    print(f"Latest receipt · {doc['receipt'] or 'none'}\nNothing was requested, changed or switched on.")


def demo():
    """The rehearsal's six invented months and an invented stock list with gaps."""
    import identity_coverage
    import paper_journal
    checks, history = paper_journal.rehearse()
    coverage, _ = identity_coverage.coverage(*identity_coverage.example())
    now = rules.marks_window(v1.schedule(date.fromisoformat(history[-1]["day"])))[1]
    facts = dict(records=[None]*len(history), history=history, error=None, receipt="invented-receipt", unaudited=0, compared="invented-receipt")
    return build(facts, now, saved=_item("Backup", UNKNOWN, "The invented journal is not backed up", ""), coverage=coverage, rehearsal=checks, invented=True)


def main(argv=None, root=snapshots.ROOT, now=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False, formatter_class=argparse.RawDescriptionHelpFormatter)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--demo", action="store_true", help="An invented journal and stock list")
    mode.add_argument("--preview-receipt", action="store_true", help="Show the text you could keep elsewhere. Nothing is sent")
    parser.add_argument("--receipt", help="The newest receipt you kept outside this computer")
    parser.add_argument("--format", choices=("text", "json"), default="text")
    args = parser.parse_args(argv)
    now = now or datetime.now(timezone.utc)
    if args.demo:
        doc = demo()
    else:
        from paper_journal import Journal
        facts = journal_facts(Journal(root), args.receipt, backed_up(root, now))
        if args.preview_receipt:
            try:
                if facts["error"]:
                    raise ValueError(facts["error"])
                print(receipt_preview(facts["records"]))
            except ValueError as exc:
                print(f"No receipt · {exc}", file=sys.stderr)
                return 1
            return 0
        latest = facts["records"] and datetime.fromisoformat(facts["records"][-1]["saved"])
        doc = build(facts, now, saved=backup_facts(root, now, latest or None))
    if args.format == "json":
        print(json.dumps(doc, allow_nan=False, separators=(",", ":")))
    else:
        terminal(doc)
    return 0 if doc["ready"] else 1


if __name__ == "__main__":
    sys.exit(main())

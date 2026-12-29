"""Run the whole forward validation on invented data, look at the dates, or check whether it could start. Real prices are switched off."""
import argparse
from collections import Counter
from datetime import date, datetime, timedelta, timezone
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from time import monotonic

import forward_invented as invented
import forward_journal as journal
import forward_page
import forward_report
import forward_rules as rules


def seed(book, bars, actions, first, clock, second=True):
    """Everything from before the first session: one batch for each past session, and one look at the notices."""
    days = [d for d in rules.between(rules.FLOOR, rules.after(first, -1)) if d in bars[rules.BENCHMARK]]
    now, names = clock[0], list(bars)
    for d in days:
        book.add(invented.price_batch(bars, d, now))
    if second:
        for d in days[-2:]:
            book.add(invented.price_batch(bars, d, now, "Invented bars, second"))
    book.add(invented.action_batch(actions, days[0], rules.after(first, 5), now, names))


def evening(book, bars, actions, day, clock, *, second=None, primary=None, decide=True):
    """One evening in New Zealand: save the answers, decide, then settle whatever is complete."""
    clock[0] = max(clock[0], rules.window(day)[0]+timedelta(minutes=5))
    names = list(bars)
    book.add(invented.price_batch(primary or bars, day, clock[0]))
    book.add(invented.price_batch(second or bars, day, clock[0], "Invented bars, second"))
    clock[0] += timedelta(minutes=1)
    book.add(invented.action_batch(actions, rules.after(day, -5), rules.after(day, 5), clock[0], names))
    clock[0] += timedelta(minutes=1)
    if decide:
        book.decide()
    for old in book.waiting(clock[0]):
        book.settle(old)


def rehearse(folder, seed_number=1, companies=250, practice=5, counted=14, with_events=True, stop=None, say=lambda text: None):
    """Practice and counted runs, one after the other, each in its own journal. `stop` ends the counted run after that many evenings.

    Returns ({run: journal}, clock, invented bars).
    """
    base, bars = Path(folder).resolve(), invented.market(seed_number, companies)
    chosen = invented.universe(bars, rules.window(rules.CUTOFF)[0]+timedelta(minutes=5))
    actions, clock, books = invented.events(bars) if with_events else [], [None], {}
    for run, first, count in ((journal.PRACTICE, rules.PRACTICE[0], practice), (journal.COUNTED, rules.COUNTED, counted)):
        if not count:
            continue
        last = rules.after(first, count-1)
        book = books[run] = journal.Journal(base/"journals", run, base/"another-drive", lambda: clock[0])
        clock[0] = rules.opening(first)-timedelta(hours=3)
        book.start(chosen, invented.SOURCES, first, last)
        seed(book, bars, actions, first, clock)
        evenings = rules.between(first, rules.matures(last))
        for day in evenings[:stop] if run == journal.COUNTED else evenings:
            evening(book, bars, actions, day, clock, decide=day <= last)
            say(f"{run} {day}")
        book.backup(base/f"copy-of-{run}")
    return books, clock, bars


def readiness():
    """What stands between today and a real start: [(done, what, who)]. None of it can be switched from here."""
    return [(rules.code() is not None, "The strategy files are the frozen ones", "checked now"), (journal.SPECIFICATION.exists(), "The experiment is written down", "checked now"),
            (False, "Thena has reviewed the specification and the code", "Thena"), (False, "The approved branches are merged", "Rawiri"), (False, "Real daily prices and corporate actions are approved for this experiment", "Rawiri"),
            (False, "A complete list of US securities with stable IDs is approved", "Rawiri"), (False, "The real universe is chosen from closes up to the cutoff", "after the approvals"), (rules.ACTIVE, "The switch in forward_rules.py is on", "Rawiri, in a change of its own")]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    choice = parser.add_mutually_exclusive_group(required=True)
    choice.add_argument("--schedule", action="store_true", help="The proposed sessions in New Zealand time")
    choice.add_argument("--readiness", action="store_true", help="What is still missing before a real start")
    choice.add_argument("--rehearse", action="store_true", help="January with 250 invented companies in a temporary folder")
    choice.add_argument("--page", type=Path, metavar="FILE", help="The daily page of an invented run, as a new file")
    parser.add_argument("--companies", type=int, default=rules.SIZE, help="With --rehearse or --page: 100 to 250")
    args = parser.parse_args(argv)
    if args.schedule:
        for r in rules.schedule():
            print(f"{r['kind']:9} {r['session']}  decide {rules.nz(r['decide'])} to {rules.nz(r['end'])}  trades over after {r['matures']}")
        print(f"First possible market label for reports: {rules.first_label()}")
        return 0
    if args.readiness:
        rows = readiness()
        for ok, what, who in rows:
            print(f"{'yes' if ok else 'NO ':4} {what} · {who}")
        return 0 if all(r[0] for r in rows) else 1
    began = monotonic()
    try:
        with TemporaryDirectory() as folder:
            books, clock, _ = rehearse(Path(folder), companies=args.companies, practice=5 if args.rehearse else 0, stop=None if args.rehearse else 11)
            book = books[journal.COUNTED]
            if args.page:
                text = forward_page.page(forward_page.build(book, clock[0]))
                with open(args.page.expanduser(), "x", opener=lambda p, flags: os.open(p, flags, 0o600)) as f:
                    f.write(text)
                print(f"{args.page}\nInvented companies and prices. The page works offline and cannot trade.")
                return 0
            print(f"AEGIS forward swing · INVENTED DATA · {args.companies} companies · nothing here is a result\n")
            for run, b in books.items():
                checked, history = b.verify(), b.history()
                results = Counter(o["result"] for o in journal.outcomes(history).values())
                print(f"{run:9} {checked['sessions']} sessions · {checked['records']} records worked out again · "+", ".join(f"{k} {n}" for k, n in sorted(results.items())))
            for name, state, detail in forward_report.acceptance(book):
                print(f"  {state:9} {name} · {detail}")
    except (OSError, ValueError) as exc:
        print(f"Stopped · {exc}", file=sys.stderr)
        return 1
    print(f"\nFinished in {monotonic()-began:.0f} seconds. Real prices are {'ON' if rules.ACTIVE else 'off'} and orders do not exist.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

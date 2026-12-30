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
import forward_prices as prices
import forward_report as report
import forward_rules as rules


def save(book, source, kind, first, last):
    """Every answer, invented or real, comes through the one gate and is saved as it came."""
    for answer in prices.ask(source, kind, first, last):
        book.add(answer)


def seed(book, bars, actions, first, clock, second=True):
    """Everything from before the first session: one batch for each past session, and one look at the notices."""
    before = rules.after(first, -1)
    save(book, invented.Source("Invented bars", bars, clock), "prices", rules.FLOOR, before)
    if second:
        save(book, invented.Source("Invented bars, second", bars, clock), "prices", rules.after(before, -1), before)
    save(book, invented.Source("Invented actions", actions, clock, list(bars)), "actions", rules.FLOOR, rules.after(first, 5))


def evening(book, bars, actions, day, clock, *, second=None, primary=None, decide=True):
    """One evening in New Zealand: save the answers, decide, then settle whatever is complete."""
    clock[0] = max(clock[0], rules.window(day)[0]+timedelta(minutes=5))
    save(book, invented.Source("Invented bars", primary or bars, clock), "prices", day, day)
    save(book, invented.Source("Invented bars, second", second or bars, clock), "prices", day, day)
    clock[0] += timedelta(minutes=1)
    save(book, invented.Source("Invented actions", actions, clock, list(bars)), "actions", rules.after(day, -5), rules.after(day, 5))
    clock[0] += timedelta(minutes=1)
    if decide:
        book.decide()
    for old in book.waiting(clock[0]):
        book.settle(old)


def practise(book, bars, actions, first, clock, target, most=15, say=lambda text: None):
    """Evening after evening, until every check of the practice has passed. Nobody chooses the length."""
    for day in rules.between(first, rules.after(first, most-1)):
        evening(book, bars, actions, day, clock)
        say(f"practice {day}")
        rows = report.readiness(book, clock[0])[0]
        if not target.exists() and all(state == "passed" or "backup" in k.lower() for k, state, _ in rows):
            book.backup(target)
            rows = report.readiness(book, clock[0])[0]
        if all(state == "passed" for _, state, _ in rows):
            return
    raise ValueError("Practice did not pass. "+"; ".join(f"{k}: {why}" for k, state, why in rows if state != "passed"))


def rehearse(folder, seed_number=1, companies=250, counted=14, with_events=True, stop=None, first=invented.EXAMPLE, say=lambda text: None):
    """Practice until it has passed, then the counted run from the next session on. `stop` ends the counted run after that many evenings.

    Returns ({run: journal}, clock, invented bars).
    """
    base, expected = Path(folder).resolve(), rules.earliest(first)
    bars = invented.market(seed_number, companies, last=rules.after(rules.matures(rules.after(expected, counted-1)), 10))
    chosen = invented.universe(bars, rules.window(rules.cutoff(first))[0]+timedelta(minutes=5), cutoff=rules.cutoff(first))
    actions, clock = invented.events(bars, rules.after(expected, -4)) if with_events else [], [rules.opening(first)-timedelta(hours=3)]
    practice, book = (journal.Journal(base/"journals", run, base/"another-drive", lambda: clock[0]) for run in (journal.PRACTICE, journal.COUNTED))
    practice.start(chosen, invented.SOURCES, first)
    seed(practice, bars, actions, first, clock)
    practise(practice, bars, actions, first, clock, base/"copy-of-practice", say=say)
    begin = rules.upcoming(clock[0])
    clock[0] = max(clock[0]+timedelta(minutes=1), rules.opening(begin)-timedelta(hours=3))
    last = rules.after(begin, counted-1)
    book.start(chosen, invented.SOURCES, begin, last, practice=practice)
    seed(book, bars, actions, begin, clock)
    for day in rules.between(begin, rules.matures(last))[:stop]:
        evening(book, bars, actions, day, clock, decide=day <= last)
        say(f"counted {day}")
    book.backup(base/"copy-of-counted")
    return {journal.PRACTICE: practice, journal.COUNTED: book}, clock, bars


def readiness():
    """What stands between today and a real start: [(done, what, who)]. None of it can be switched from here."""
    return [(rules.code() is not None, "The strategy files are the frozen ones", "checked now"), (journal.SPECIFICATION.exists(), "The experiment is written down", "checked now"),
            (False, "Thena has reviewed the specification and the code", "Thena"), (False, "The approved branches are merged", "Rawiri"), (False, "Real daily prices and corporate actions are approved for this experiment", "Rawiri"),
            (False, "A complete list of US securities with stable IDs is approved", "Rawiri"), (False, "The real universe is chosen from closes up to the cutoff", "after the approvals"), (rules.ACTIVE, "The switch in forward_rules.py is on", "Rawiri, in a change of its own"),
            (False, "Practice has passed every check", "the program reads it from the practice journal"), (False, "The counted run has its own approval, given after practice", "Rawiri")]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    choice = parser.add_mutually_exclusive_group(required=True)
    choice.add_argument("--schedule", nargs="?", const="next", metavar="FIRST", help="An example in New Zealand time: practice from this US session, or from the next one")
    choice.add_argument("--readiness", action="store_true", help="What is still missing before a real start")
    choice.add_argument("--rehearse", action="store_true", help="Practice and 14 counted sessions with 250 invented companies in a temporary folder")
    choice.add_argument("--page", type=Path, metavar="FILE", help="The daily page of an invented run, as a new file")
    parser.add_argument("--companies", type=int, default=rules.SIZE, help="With --rehearse or --page: 100 to 250")
    args = parser.parse_args(argv)
    if args.schedule:
        try:
            first = rules.upcoming(datetime.now(timezone.utc)) if args.schedule == "next" else rules.session(args.schedule)
            rows, start = rules.schedule(first), rules.earliest(first)
        except ValueError as exc:
            print(f"Stopped · {exc}", file=sys.stderr)
            return 1
        print(f"An example. No date is set. If practice began on {first} and passed at once, {start} would be the first session that can count.\n")
        for r in rows:
            print(f"{r['kind']:9} {r['session']}  decide {rules.nz(r['decide'])} to {rules.nz(r['end'])}  trades over after {r['matures']}")
        print(f"\nThe companies would be chosen from closes up to {rules.cutoff(first)}. First possible market label for reports: {rules.first_label()}")
        i = rules.index(start)+rules.EVALUATION-1
        print(f"Eight complete blocks for a claim would end on {rules.sessions.DAYS[i]}" if i < len(rules.sessions.DAYS) else f"Eight complete blocks would go past {rules.sessions.LAST}, where the calendar ends. Extend it before the start, because the calendar is part of the frozen code")
        return 0
    if args.readiness:
        rows = readiness()
        for ok, what, who in rows:
            print(f"{'yes' if ok else 'NO ':4} {what} · {who}")
        return 0 if all(r[0] for r in rows) else 1
    began = monotonic()
    try:
        with TemporaryDirectory() as folder:
            books, clock, _ = rehearse(Path(folder), companies=args.companies, stop=None if args.rehearse else 11)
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
            for name, state, detail in report.acceptance(book):
                print(f"  {state:9} {name} · {detail}")
    except (OSError, ValueError) as exc:
        print(f"Stopped · {exc}", file=sys.stderr)
        return 1
    print(f"\nFinished in {monotonic()-began:.0f} seconds. Real prices are {'ON' if rules.ACTIVE else 'off'} and orders do not exist.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

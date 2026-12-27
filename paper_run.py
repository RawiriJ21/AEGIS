"""The monthly paper test, one step at a time: check, choose the first month, decide, record. Places no orders.

  paper_run.py --demo                      two whole months in an invented market, in a temporary folder
  paper_run.py --status                    what is saved and what is due. Reads only
  paper_run.py --check 2026-12-31 ...      real inputs for one month, checked only. It cannot save, rank or measure anything
  paper_run.py --start 2027-01-29          the first month of the test, before anything else is recorded
  paper_run.py --decide ...                freeze the monthly list
  paper_run.py --record ...                corporate actions, opening prices and the rebalance

Every step that asks for real data or writes to the real journal is locked until Rawiri approves it.
"""
import argparse
from datetime import date, datetime, time, timedelta, timezone
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
import sys
from tempfile import TemporaryDirectory

from aegis import NY, NZ
import company_ids
import corporate_actions as ca
import feeds
import forward_paper as v1
import market
import paper_identity
import paper_inputs as inputs
from paper_journal import Journal, counted_after, take_decision, take_opening
import paper_rules as rules
from sessions import DAYS, volume_final
import snapshots
import stock_list
import universe_check

# The month-end whose real inputs may be checked, as text such as "2026-12-31". Set only after Rawiri approves that one check. It never opens
# the journal, and the main switch in paper_inputs stays as it is.
CHECK = None
INCOMPLETE = 3  # Exit code of a check that ran to its end and found something missing. 1 means it stopped.
EARLIEST = date(2026, 7, 1)  # Nothing older is needed from a type file, and the April 2026 reserve stays closed.


class CheckOnly(inputs.Alpaca):
    """The real provider for one check of one month. It answers nothing outside that month's plan, and no record can come from it."""
    check_only = True

    def __init__(self, day, paper, pause=None):
        if CHECK is None or CHECK != str(day):
            raise ValueError(f"Locked. Rawiri has not approved a check with real inputs for {day}")
        if not paper:
            raise ValueError("Paper credentials are needed")
        self.plan, self.paper, self.calls = frozenset(inputs.ranking_plan(day)), paper, 0
        self.pause = pause or inputs.time.sleep

    def __call__(self, request, symbols, token):
        if request not in self.plan:
            raise ValueError("Refused. That request is not in the approved plan")
        self.calls += 1
        return super().__call__(request, symbols, token)


def nz(stamp):
    return f"{stamp.astimezone(NZ):%a %d %b %Y %H:%M} NZ"


def limits(day, types_to=None):
    """When one month can be decided or checked: (earliest, [(limit, reason)]), the first limit first.

    Two limits apply, and the earlier one counts. The stock list must be made inside the decision window, and the type file may be no more
    than 100 days old on that day. For 31 December the window closes on 5 January NZ, before the file is too old.
    """
    w = v1.schedule(day)
    found = [(w["opening"].astimezone(timezone.utc), "the US market opens, and the decision window closes")]
    if types_to:
        old = types_to+timedelta(days=stock_list.RECENT+1)
        found.append((datetime.combine(old, time(0), NY).astimezone(timezone.utc), f"the type file, which ends on {types_to}, is more than {stock_list.RECENT} days old"))
    return max(w["ready"], volume_final(day)), sorted(found)


def in_time(day, now, types_to=None):
    first, ends = limits(day, types_to)
    if now < first:
        raise ValueError(f"Too early. The day's volume can still grow until {nz(first)}")
    if now >= ends[0][0]:
        raise ValueError(f"Too late since {nz(ends[0][0])}, because {ends[0][1]}")


def types(path, day):
    """The SEC's quarterly list of stocks and funds: ({ticker: days}, last day, checksum). Its volumes are not used."""
    text, about = universe_check.read_member(path)
    found, _ = universe_check.read_midas(text, day)
    days = {d for seen in found.values() for d in seen}
    if min(days) < EARLIEST:
        raise ValueError(f"The type file starts before {EARLIEST}. Use the newest one")
    return found, max(days), about["sha256"]


def stocks(day, listing, midas, companies, saved, now, notes=None):
    """The dated stock list, built from the day's files. Returns (list for the journal, {symbol: what is not settled}).

    listing    the two public Nasdaq files, as bytes
    midas      from `types`
    companies  the SEC company list, as bytes, and `saved`, the exact time it was downloaded
    """
    listed, info = stock_list.build(*listing)
    if not day <= info["created"].astimezone(NY).date() or info["created"] > now:
        raise ValueError(f"The Nasdaq files were made {nz(info['created'])}. They must be from {day} US or later")
    if v1.check_time(saved) > now:                           # `company_ids` allows a day, for lists that are put together afterwards.
        raise ValueError(f"The SEC company list is said to be saved {nz(saved)}, which is still to come. Give the time it was really downloaded")
    found, last, digest = midas
    listed = stock_list.settle(listed, found, now)
    listed, problems = company_ids.identify(listed, company_ids.read(companies, saved), now)
    given = {}
    if notes:
        before = listed
        listed, unused = stock_list.apply_notes(listed, notes, now)
        given = paper_identity.from_notes(before, listed, notes, now, day)
        problems.update({p.split()[0] if not p.startswith("the note for ") else p.split()[3]: "note not used, "+p for p in unused})
    source = (f"Nasdaq files made {info['created'].isoformat()}, sha256 {sha256(b''.join(listing)).hexdigest()} · SEC types to {last}, sha256 {digest} · "
              f"SEC companies saved {saved.isoformat()}, sha256 {sha256(companies).hexdigest()}"+(f" · notes, sha256 {sha256(v1.encode(notes).encode()).hexdigest()}" if notes else ""))
    return dict(schema=1, source=source, captured=now.isoformat(), rows=[{k: r[k] for k in inputs.ROSTER} for r in listed], **({"given": given} if given else {})), problems


def check(day, doc, send, clock, halts=None, types_to=None):
    """Whether one month's real inputs are complete. It cannot save, rank or measure anything.

    It is given no journal and opens no file. Scores are never compared, and no name that would be picked, score, price or return is in the result.
    The clock is read again at the end. A decision with these answers would come too late, so the check may not call them complete.
    """
    in_time(day, v1.check_time(clock()), types_to)
    w = v1.schedule(day)
    listings = inputs.roster(doc, day, clock())
    reader = inputs.Reader(inputs.ranking_plan(day), send, w["ready"], clock, w["opening"])
    full, unresolved, _ = rules.screen(w, inputs.ranking_rows(day, listings, reader, halts=halts))
    stop = rules.blocking(full, unresolved)
    in_time(day, v1.check_time(clock()), types_to)
    return dict(check_only=True, day=str(day), complete=len(full) >= rules.POOL and not stop, enough=len(full) >= rules.POOL, settled=len(full),
                blocking=[(symbol, reason) for _, symbol, reason, _ in stop], refused=sorted(reader.refused), rejected=len(reader.rejected), outside=[{k: v for k, v in b.items() if k != "bar"} for b in reader.outside],
                requests=[(a[0], a[1], a[2]) for a in reader.asked])


def due(journal):
    """(month, frozen decision or None). An empty journal needs its first month chosen first, so December is never logged as missed by accident."""
    history = journal._history(journal._whole(journal.records()))
    if not history:
        raise ValueError("Nothing is recorded yet. Choose the first month with --start. Months before it are then not part of the test, and not missed")
    day, plan, _ = rules._state(history)
    if day is None:
        raise ValueError("Past the supported US calendar")
    return day, plan


def decide(journal, doc, send, halts=None):
    """Freeze the month that is due. Returns (receipt, bars left out, bars set aside)."""
    day, plan = due(journal)
    if plan is not None:
        raise ValueError(f"{day} is already decided. Record its opening prices next")
    in_time(day, v1.check_time(journal.clock()))
    digest, rejected = take_decision(journal, day, doc, send, halts, settled=True)
    return digest, rejected, journal.audit(digest)["outside"]


def counted(journal):
    """The corporate action records already in the books, {record ID: {holding, record}}."""
    found = {}
    for r in journal.records():
        if r["event"]["kind"] == "rebalance" and r["audit"]:
            found = counted_after(found, r["event"], journal.audit(r["digest"]))
    return found


def actions(journal, feed, settled=(), extra=None):
    """Read and judge the corporate actions for every holding, and the renames of every share about to be bought. Returns (result, trail). Nothing is saved.

    `extra` gives the company ID of a new share that the stock list did not have yet, {symbol: {id, source, effective, available}}. It can never
    replace one from that list. See `paper_identity`.
    """
    day, plan = due(journal)
    if plan is None:
        raise ValueError(f"{day} is not decided yet")
    first, final = rules.marks_window(v1.schedule(day))
    now = v1.check_time(journal.clock())
    if not first <= now <= final:
        raise ValueError(f"Opening prices for {day} are recorded from {nz(first)} to {nz(final)}. Nothing was requested")
    records = journal.records()
    history, opening, booked = journal._history(records), v1.schedule(day)["opening"].date(), counted(journal)
    held, (fresh, named) = ca.positions(history), ca.picks(history)
    listed = journal.audit(next(r["digest"] for r in reversed(records) if r["event"]["kind"] == "decision"))["roster"]["rows"]
    extra = extra or {}
    paper_identity.check_ids(extra, listed, now, until=opening)   # Before anything is requested.
    ids = {**{r["symbol"]: r["id"] for r in listed if not r["id"].startswith("SYMBOL-")}, **{s: item["id"] for s, item in extra.items()}}
    marked = [date.fromisoformat(p["marked"]) for p in held.values()]
    inputs.held_plan(day, history, marked)
    if {k: p["marked"] for k, p in held.items()} != {k: str(d) for k, d in inputs.mark_days(history).items()}:
        raise ValueError("The last price days of the holdings do not agree with the journal. No request was made")
    since, until = ca.span([*marked, day], now.astimezone(NY).date())
    symbols = {s for p in held.values() for s in p["symbols"]} | set(fresh.values()) | {b["record"]["symbol"] for b in booked.values() if (b["record"]["process"] or "") >= str(since)}
    capture = ca.read(feed, symbols, since, until, journal.clock)
    paper_identity.check_ids(extra, listed, datetime.fromisoformat(capture["started"]), capture, opening)
    result = ca.collect(capture, held, opening, ids, booked=booked, used=rules.counted(history), settled=settled, fresh=fresh, dates=ca.dates(ids, extra, named))
    seen = {s for r in capture["records"] for s in (r["symbol"], r.get("new_symbol"), r.get("acquirer_symbol"))} | symbols
    return result, dict(plan=ca.PLAN, capture=capture, ids={s: k for s, k in ids.items() if s in seen}, given={s: item for s, item in extra.items() if s in seen}, settled=list(settled), booked=booked, using=result["booked"])


def record(journal, send, feed, settled=(), extra=None):
    """Corporate actions first, then the opening prices and the rebalance. A withheld holding stops it before any price is requested."""
    result, trail = actions(journal, feed, settled, extra)
    events, renamed = ca.require(result)
    digest, revised = take_opening(journal, due(journal)[0], send, source="Alpaca daily bars, consolidated feed", events=events, renamed=renamed, trail=trail)
    return digest, revised, result


def say_unsure(result, history):
    """The shares that were not bought because the records cannot say which company has their symbol at the open."""
    for key, why in sorted(result["unsure"].items()):
        print(f"NOT BOUGHT, its place stays in cash · {rules._labels(history, 'symbols')[key]} · {key} · {why}")


def earlier(journal):
    """What the source changed since the month before, in plain words."""
    trails = [t for r in journal.records() if r["event"]["kind"] == "rebalance" and r["audit"] and (t := journal.audit(r["digest"]).get("trail"))]
    return ca.changes(trails[-2]["capture"], trails[-1]["capture"]) if len(trails) > 1 else []


def say_check(result):
    print(f"CHECK ONLY · {result['day']} · nothing saved, ranked or measured\n")
    print(f"{'COMPLETE' if result['complete'] else 'NOT COMPLETE'} · {result['settled']:,} stocks have everything they need · 500 are needed")
    if result["blocking"]:
        print(f"{len(result['blocking'])} could still change the 500")
        for symbol, reason in result["blocking"]:
            print(f"  {symbol} · {reason}")
    print(f"{result['rejected']:,} bars left out · {len(result['refused'])} symbols unknown to the provider · {len(result['requests'])} requests")
    for line in inputs.outside_lines(result["outside"]):
        print(line)


def status(journal, now):
    records = journal._whole(journal.records())
    history = journal._history(records)
    print(f"{len(records)} records · price provider {'open' if inputs.ACTIVE else 'LOCKED'} · corporate actions {'open' if ca.ACTIVE else 'LOCKED'} · check {CHECK or 'LOCKED'}")
    if not records:
        print("Nothing is recorded yet, and nothing says there ever was. Choose the first month with --start")
        shown = [d for d in rules._months() if v1.schedule(d)["opening"] > now][:3]
    else:
        day, plan = due(journal)
        print(f"First month {history[0]['day']}"+(" · chosen before anything was recorded" if history[0]["kind"] == "start" else ""))
        if plan is not None:
            first, final = rules.marks_window(v1.schedule(day))
            print(f"Next · record opening prices for {day} · {nz(first)} to {nz(final)}")
            return
        shown = [day]
    for day in shown:
        first, ends = limits(day)
        print(f"Next · decide {day} · {nz(first)} to {nz(ends[0][0])}" if len(shown) == 1 else f"  {day} · decide {nz(first)} to {nz(ends[0][0])}")


def demo():
    """Two invented months through the same steps as the real ones. January is the first month, and December is not a miss."""
    from paper_fakes import Files, Market, Notices
    clock = {"now": None}
    with TemporaryDirectory() as folder:
        journal = Journal(Path(folder).resolve()/"AEGIS", lambda: clock["now"])
        dec, jan, feb = rules._months()[:3]
        world, feed = Market(jan), Notices()
        clock["now"] = v1.schedule(dec)["opening"]+timedelta(days=3)
        journal.start(jan)
        print("INVENTED MARKET · temporary folder · nothing requested, saved or ordered\n")
        for day in (jan, feb):
            w = v1.schedule(day)
            world.today, clock["now"] = day, volume_final(day)
            files = Files(world, day)
            doc, _ = stocks(day, files.listing, files.midas, files.companies, clock["now"], clock["now"])
            say_check(check(day, doc, world, lambda: clock["now"]))
            digest, _, _ = decide(journal, doc, world)
            print(f"Decided {day} · receipt {digest}")
            world.today, clock["now"] = w["opening"].date(), rules.marks_window(w)[0]
            if day == feb:
                held = ca.positions(journal.history())
                names, event = [held[k]["symbols"][0] for k in sorted(held)[:2]], DAYS[DAYS.index(w["opening"].date())-5]
                world.splits[names[0]], world.dividends[names[1]] = (event, 2), (event, v1.Fraction(1, 100))
                feed.follow(world)
            digest, _, result = record(journal, world, feed)
            print(f"Recorded {day} · {len(result['events'])} holdings with corporate actions · receipt {digest}\n")
            say_unsure(result, journal.history())
        checked = journal.verify(digest)
        missed = sum(e["kind"] == "missed" for e in journal.history())
        print(f"{checked['records']} records recalculated and correct · {missed} missed months · {checked['unaudited']} without an audit trail")
        return checked


def _file(path):
    return Path(path).read_bytes() if path else None


def _plain(path):
    """A small file written by a person. Repeated keys are refused."""
    return feeds.decode(_file(path)) if path else None


def _stock_files(args, day, now):
    if not (args.types and args.companies and args.companies_saved):
        raise ValueError("The stock list needs --types, --companies and --companies-saved")
    saved = stock_list.moment(args.companies_saved)
    if not isinstance(saved, datetime):
        raise ValueError("--companies-saved needs the exact time with its offset, such as 2027-01-30T09:15:00+13:00")
    midas, companies, notes = types(args.types, day), _file(args.companies), _plain(args.notes)
    first, ends = limits(day, midas[1])
    print(f"Decide {day} from {nz(first)}. First limit {nz(ends[0][0])}, when {ends[0][1]}")
    in_time(day, now, midas[1])
    return midas, companies, saved, notes


def _stock_list(args, day, clock):
    midas, companies, saved, notes = _stock_files(args, day, clock())
    paper = market.paper_credentials()
    listing = [feeds.download(feeds.LISTING_HOST, path) for path in feeds.LISTING_PATHS]
    doc, problems = stocks(day, listing, midas, companies, saved, clock(), notes)
    print(f"{len(doc['rows']):,} listings · {len(problems):,} common stocks not matched to a company")
    return doc, paper, midas[1]


def main(argv=None, root=snapshots.ROOT, clock=lambda: datetime.now(timezone.utc)):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False, formatter_class=argparse.RawDescriptionHelpFormatter)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--demo", action="store_true", help="Two invented months. Offline")
    mode.add_argument("--status", action="store_true", help="What is saved and due")
    mode.add_argument("--check", metavar="YYYY-MM-DD", type=date.fromisoformat, help="Check one month's real inputs. Saves nothing")
    mode.add_argument("--start", metavar="YYYY-MM-DD", type=date.fromisoformat, help="Choose the first month")
    mode.add_argument("--decide", action="store_true", help="Freeze the month that is due")
    mode.add_argument("--record", action="store_true", help="Record its opening prices")
    mode.add_argument("--miss", metavar="REASON", help="Log the month that is due as missed, once it can no longer be completed")
    mode.add_argument("--review", nargs=3, metavar=("HOLDING", "FINDING", "EVIDENCE"), help="A holding without a price for over 60 days")
    parser.add_argument("--types", metavar="FILE", help="Newest SEC file of stocks and funds, individual_security_....zip")
    parser.add_argument("--companies", metavar="FILE", help="SEC file company_tickers_exchange.json")
    parser.add_argument("--companies-saved", metavar="TIME", help="When that file was downloaded, with its offset")
    parser.add_argument("--notes", metavar="FILE", help="Types and IDs settled by hand")
    parser.add_argument("--halts", metavar="FILE", help="Full-day halts, with their notices")
    parser.add_argument("--settled", metavar="FILE", help="Corporate action records settled by hand: {\"settled\": [...], \"ids\": {...}}")
    args = parser.parse_args(argv)
    journal = Journal(root, clock)
    try:
        if args.demo:
            demo()
        elif args.status:
            status(journal, v1.check_time(clock()))
        elif args.check:                                         # Before the journal is touched, and it never is.
            if CHECK != str(args.check):
                raise ValueError(f"Locked. Rawiri has not approved a check with real inputs for {args.check}")
            doc, paper, last = _stock_list(args, args.check, clock)
            result = check(args.check, doc, CheckOnly(args.check, paper), clock, _plain(args.halts), last)
            say_check(result)
            return 0 if result["complete"] else INCOMPLETE
        elif not inputs.ACTIVE:
            raise ValueError("Locked. Paper trading is not switched on. Nothing was read, requested or saved")
        elif args.start:
            print(f"The test begins with {args.start} · receipt {journal.start(args.start)}")
        elif args.miss is not None:
            print(f"Logged as missed · receipt {journal.miss(due(journal)[0], args.miss)}")
        elif args.review:
            print(f"Review saved · receipt {journal.review(*args.review)}")
        elif args.decide:
            day, plan = due(journal)
            if plan is not None:
                raise ValueError(f"{day} is already decided. Record its opening prices next")
            doc, paper, _ = _stock_list(args, day, clock)
            digest, rejected, outside = decide(journal, doc, inputs.Alpaca(paper), _plain(args.halts))
            print(f"Decided {day} · {len(rejected):,} bars left out\nReceipt {digest}\nKeep that receipt outside this computer before the US market opens")
            for line in inputs.outside_lines(outside):
                print(line)
        else:
            if not ca.ACTIVE:
                raise ValueError("Locked. Rawiri has not approved corporate action records. Nothing was requested")
            given = _plain(args.settled) or {}
            if not isinstance(given, dict) or set(given)-{"settled", "ids"}:
                raise ValueError("Expected a file with settled and ids")
            due(journal)
            paper = market.paper_credentials()
            digest, revised, result = record(journal, inputs.Alpaca(paper), ca.Alpaca(paper), given.get("settled", ()), given.get("ids"))
            print(f"Recorded · {len(result['events'])} holdings with corporate actions · {len(revised)} earlier prices were changed by the provider\nReceipt {digest}")
            say_unsure(result, journal.history())
            for change, number, symbol, words in earlier(journal):
                if change not in ("new", "details"):
                    print(f"  {change.upper()} since last month · {symbol} · {words} · {number}")
    except KeyboardInterrupt:
        print("Interrupted. Run --status to see what was saved", file=sys.stderr)
        return 1
    except (ValueError, OSError, sqlite3.Error) as exc:
        print(f"Paper run stopped · {exc}", file=sys.stderr)
        for note in getattr(exc, "__notes__", ()):
            print(note, file=sys.stderr)
        for symbol, reason in getattr(exc, "listings", ()):   # All of them. The decision window is short, and every new try takes minutes of it.
            print(f"  {symbol} · {reason}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

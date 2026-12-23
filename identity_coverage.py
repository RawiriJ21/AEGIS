"""Which listings can be tied to one known share on one day, and which gaps could change the ranking. Offline, invented records only.

A record says: this share, of this company, had this ticker on this exchange between two dates. It also says when that
became public and where it came from. Only records public at the time being checked are used. Nothing is matched on a similar name.
"""
import argparse
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
import json
import re
import sys
from typing import NamedTuple

import forward_paper as v1
import paper_rules as rules
import stock_list
from company_ids import words
from study_output import aligned

SCHEMA = "aegis.identities.v1"
STATUSES = ("resolved", "ambiguous", "stale", "missing", "excluded")
SECURITY, ISSUER = re.compile(r"[A-Z0-9][A-Z0-9-]{2,40}"), re.compile(r"CIK-\d{1,10}")


class Record(NamedTuple):
    security: str       # One class of one company's shares. Never changes.
    issuer: str | None  # The company. None means the source did not say.
    symbol: str         # The ticker over these dates only.
    exchange: str
    name: str
    first: date         # First and last US day it was true. No last day means it still is.
    last: date | None
    available: datetime  # When it became public.
    source: str


def plain(symbol):
    """One spelling for a ticker. Sources write a share class as X.A, X-A, X/A or X A."""
    return re.sub(r"[ ./-]", ".", symbol.strip().upper())


def read(doc):
    """Check a whole file of records. One bad record refuses the file."""
    try:
        if set(doc) != {"schema", "records"} or doc["schema"] != SCHEMA or not doc["records"]:
            raise ValueError
        records = []
        for r in doc["records"]:
            if set(r) != set(Record._fields) or not all(isinstance(r[k], str) and r[k].strip() == r[k] != "" for k in ("security", "symbol", "exchange", "name", "source")):
                raise ValueError
            first, last, seen = date.fromisoformat(r["first"]), r["last"] and date.fromisoformat(r["last"]), datetime.fromisoformat(r["available"])
            if not SECURITY.fullmatch(r["security"]) or r["issuer"] is not None and not ISSUER.fullmatch(r["issuer"]) or seen.utcoffset() is None:
                raise ValueError
            if last is not None and (not last or last < first):
                raise ValueError
            records.append(Record(**dict(r, symbol=plain(r["symbol"]), first=first, last=last, available=seen)))
    except (TypeError, ValueError, KeyError, AttributeError):
        raise ValueError("Unexpected identity records. Nothing was used") from None
    return records


def known(records, as_of):
    """What had been published by `as_of`. A later version of a record replaces the earlier one.

    Returns (records, IDs whose records contradict each other).
    """
    latest, clash = {}, set()
    for r in sorted((r for r in records if r.available <= v1.check_time(as_of)), key=lambda r: r.available):
        key = (r.security, r.symbol, r.first)
        old = latest.get(key)
        if old and old.available == r.available and old._replace(source="") != r._replace(source=""):
            clash.add(r.security)
        latest[key] = r
    found = list(latest.values())
    issuers, spans = defaultdict(set), defaultdict(list)
    for r in found:
        issuers[r.security].add(r.issuer)
        spans[r.security].append(r)
    clash |= {k for k, ids in issuers.items() if len(ids-{None}) > 1}
    for key, own in spans.items():  # One share cannot have two tickers on one day.
        own.sort(key=lambda r: r.first)
        if any(a.last is None or a.last >= b.first for a, b in zip(own, own[1:])):
            clash.add(key)
    return found, clash


def _on(record, day):
    return record.first <= day and (record.last is None or day <= record.last)


def resolve(listing, records, clash, as_of):
    """(status, reason, record) for one listing."""
    day, symbol = as_of.astimezone(stock_list.NY).date(), plain(listing["symbol"])
    mine = [r for r in records if r.symbol == symbol]
    live = [r for r in mine if _on(r, day)]
    if not mine:
        return "missing", "no record uses this ticker", None
    if not live:
        ended = [r.last for r in mine if r.last and r.last < day]
        return ("stale", f"the last record for this ticker ended on {max(ended)}", None) if ended else ("missing", "its first record starts later", None)
    if len({r.security for r in live}) > 1:
        return "ambiguous", f"{len(live)} shares claim this ticker on {day}", None
    r = live[0]
    if r.security in clash:
        return "ambiguous", f"the records for {r.security} contradict each other", None
    if r.issuer is None:
        return "missing", "the record names no company", None
    if listing["id"] not in (listing["symbol"], "SYMBOL-"+listing["symbol"], r.security):
        return "ambiguous", f"the listing says {listing['id']}, the record says {r.security}", None
    if listing.get("exchange") and listing["exchange"] != r.exchange:
        return "ambiguous", f"the listing trades on {listing['exchange']}, the record says {r.exchange}", None
    if words(listing["issuer"]) != words(r.name) or not words(r.name):
        return "ambiguous", f"the names differ: {listing['issuer']} and {r.name}", None
    if not stock_list.fresh(r.available, as_of):
        return "stale", f"last confirmed more than {stock_list.RECENT} days ago", None
    return "resolved", r.source, r


def coverage(window, rows, records, as_of):
    """Put every listing in exactly one group and find the gaps that could change the 500.

    `rows` are in the form `paper_rules.screen` takes, with an optional exchange. Returns (report, rows ready to rank).
    A listing without a resolved identity is ranked as an unknown type, so it blocks the month if it could be large enough.
    """
    if not isinstance(as_of, datetime) or as_of.utcoffset() is None or not as_of < window["opening"]:  # The bell itself is too late.
        raise ValueError("Identities need an exact time before the opening")
    records, clash = known(records, as_of)
    names = {r.issuer: r.name for r in sorted(records, key=lambda r: (r.available, r.security)) if r.issuer}
    found = [resolve(row, records, clash, as_of) for row in rows]
    twice = {s for s, n in Counter(plain(row["symbol"]) for row in rows).items() if n > 1}
    ready, entries = [], []
    for row, (status, why, record) in zip(rows, found, strict=True):
        if plain(row["symbol"]) in twice:
            status, why, record = "ambiguous", "two listings spell the same ticker differently", None
        changed = {k: v for k, v in row.items() if k != "exchange"}
        if record:
            changed.update(id=record.security, issuer=f"{names[record.issuer]} ({record.issuer})")
        else:
            changed.update(id="SYMBOL-"+row["symbol"], kind="unknown" if row["kind"] == "common" else row["kind"])
        ready.append(changed)
        entries.append(dict(symbol=row["symbol"], status=status, reason=why, security=record and record.security, issuer=record and record.issuer, row=row))
    full, unresolved, out = rules.screen(window, ready)
    reach = {key: most for key, _, _, most in unresolved}
    block = {u[0]: u[2] for u in rules.blocking(full, unresolved)}
    for entry, row in zip(entries, ready, strict=True):
        key = row["id"]
        if key in out:
            entry.update(status="excluded", reason=out[key])
        entry.update(changes_rank=key in block, gap=block.get(key), limit=str(reach[key]) if reach.get(key) is not None else None,
                     without_limit=key in reach and reach[key] is None)
    counts = Counter(e["status"] for e in entries)
    if sum(counts.values()) != len(rows) or set(counts)-set(STATUSES):
        raise ValueError("A listing was lost or counted twice")
    try:
        ranked, blocked = len(rules.rank(window, ready)[0]), None
    except ValueError as exc:
        ranked, blocked = 0, str(exc)
    return dict(as_of=as_of.isoformat(), listings=len(rows), counts={s: counts[s] for s in STATUSES}, complete=len(full), ranked=ranked, blocked=blocked,
                entries=entries), ready


def tickers(records, security, days, as_of):
    """{day: ticker} for one share, through every rename. A day no record covers is left out, never filled."""
    found, clash = known(records, as_of)
    if security in clash:
        raise ValueError(f"The records for {security} contradict each other")
    own = [r for r in found if r.security == security]
    return {d: r.symbol for d in days for r in own if _on(r, d)}


def follow(prices, path):
    """One share's prices, read from whichever ticker it had that day. `prices` is {ticker: {day: price}}.

    The ticker's other owners, before or after, are never read. Two spellings of one ticker, such as X.A and X-A, must
    hold the same history. If they differ in any price or any day, neither is used.
    """
    clean, spelt = {}, {}
    for s, found in sorted(prices.items()):
        key = plain(s)
        if key in clean and clean[key] != found:
            raise ValueError(f"{spelt[key]} and {s} are the same ticker with different price histories. Settle which one is right")
        clean[key], spelt[key] = found, s
    return {d: clean[s][d] for d, s in path.items() if d in clean.get(s, {})}


def example():
    """520 invented listings with one of each common problem. Returns (window, listings, records, time)."""
    from paper_fakes import Market
    day = rules.FIRST
    w, symbol = v1.schedule(day), Market.symbol
    as_of, seen = w["ready"], (w["ready"]-timedelta(days=30)).isoformat()
    row = lambda i, **c: dict(dict(id="SYMBOL-"+symbol(i), symbol=symbol(i), issuer=f"Invented {i} Inc", sector="Demo", kind="common", listed="2010-01-04",
        raw={str(d): [10_000_000, 1000-i] for d in w["liquid"]}, adjusted={str(w["start"]): 10_000_000, str(w["end"]): 10_000_000}), **c)
    record = lambda i, **c: dict(dict(security=f"CIK-{9000000+i}-COMMON", issuer=f"CIK-{9000000+i}", symbol=symbol(i), exchange="XNAS", name=f"Invented {i} Corp.",
        first="2010-01-04", last=None, available=seen, source=f"invented record {i}"), **c)
    rows, records = [row(i) for i in range(520)], [record(i) for i in range(520)]
    rows[1]["issuer"], records[1] = "Invented 0 Inc", record(1, security="CIK-9000000-COMMON-B", issuer="CIK-9000000", name="Invented 0 Corp.")
    records[2]["last"] = "2026-11-30"                                                     # Ended, and nothing newer.
    records[3]["available"] = (as_of-timedelta(days=200)).isoformat()
    records[4]["issuer"] = None
    records.append(record(600, symbol=symbol(5)))                                         # Two owners at once.
    rows[6].update(kind="fund")
    records[7]["first"] = "2027-01-04"
    rows[8].update(raw={}, adjusted={})                                                   # Identified, but no prices at all.
    records = [r for r in records if r["symbol"] != symbol(519)]                          # Unidentified, and too small to matter.
    return w, rows, read(dict(schema=SCHEMA, records=records)), as_of


def terminal(doc, limit=20):
    """Rank-changing gaps first. A long list is cut only after them."""
    print(f"Identity coverage · {doc['listings']:,} listings, each counted once\n")
    changing = Counter(e["status"] for e in doc["entries"] if e["changes_rank"])
    aligned([("Group", "Listings", "Could change the 500")]+[(s, f"{n:,}", f"{changing[s]:,}") for s, n in doc["counts"].items()])
    print(f"\n{'RANKED · '+str(doc['ranked'])+' stocks' if doc['ranked'] else 'BLOCKED · no ranking'}")
    stops = [e for e in doc["entries"] if e["changes_rank"]]
    for e in stops[:limit]:
        size = "no usable size limit, so it cannot be called small" if e["without_limit"] else "could be large enough"
        print(f"  {e['symbol']} · {e['reason'] if e['status'] != 'resolved' else e['gap']} · {size}")
    if len(stops) > limit:
        print(f"  and {len(stops)-limit:,} more")
    if doc["blocked"] and not stops:
        print("  "+doc["blocked"])


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--demo", action="store_true", required=True, help="Invented listings and records. Offline")
    parser.add_argument("--format", choices=("text", "json"), default="text")
    args = parser.parse_args(argv)
    doc, _ = coverage(*example())
    if args.format == "json":
        print(json.dumps(doc, allow_nan=False, separators=(",", ":")))
    else:
        print("INVENTED COMPANIES · offline · no identity source has been chosen\n")
        terminal(doc)
    return 1 if doc["blocked"] else 0


if __name__ == "__main__":
    sys.exit(main())

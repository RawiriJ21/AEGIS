"""Company IDs given by a person: what they need as evidence, and which renames can prove them. Offline. Nothing is guessed.

The checked stock list always wins. A person can only fill a gap in it, with a written source, the day from which the symbol
meant that company, and the exact time that evidence could be read.
"""
from datetime import date, datetime
import re

GIVEN = {"id", "source", "effective", "available"}
COMMON, COMPANY = re.compile(r"CIK-[1-9]\d{0,9}-COMMON(?:-[A-Z])?"), re.compile(r"CIK-[1-9]\d{0,9}(?:-COMMON(?:-[A-Z])?)?")
RENAMES, NEW_SHARES = ("name_change", "reverse_split"), {"spin_off": ("new_symbol", "new_cusip"), "stock_merger": ("acquirer_symbol", "acquirer_cusip"),
                                                          "stock_and_cash_merger": ("acquirer_symbol", "acquirer_cusip")}


def check_evidence(symbol, item, at, day, pattern=COMMON):
    """`item` = {id, source, effective, available}. It must have been readable by `at`, and in force on `day`."""
    if not isinstance(item, dict) or set(item) != GIVEN:
        raise ValueError(f"The company ID for {symbol} needs {', '.join(sorted(GIVEN))}")
    if not isinstance(item["id"], str) or not pattern.fullmatch(item["id"]):
        raise ValueError(f"The company ID for {symbol} must look like CIK-1234567-COMMON or CIK-1234567-COMMON-A")
    if not isinstance(item["source"], str) or not 10 <= len(item["source"].strip()) <= 2000:
        raise ValueError(f"The company ID for {symbol} needs a written source of 10 to 2,000 characters")
    try:
        effective, available = date.fromisoformat(item["effective"]), datetime.fromisoformat(item["available"])
        exact = str(effective) == item["effective"] and available.utcoffset() is not None
    except (TypeError, ValueError):
        exact = False
    if not exact:
        raise ValueError(f"The company ID for {symbol} needs its effective day, such as 2027-01-20, and the exact time with offset when its evidence was available")
    if available > at:
        raise ValueError(f"The evidence for the company ID of {symbol} was available only at {item['available']}, after it was used")
    if effective > day:
        raise ValueError(f"The company ID of {symbol} is in force only from {effective}, after {day}, the day it is needed for")


def _steps(records):
    """Complete renames, and splits that change the CUSIP. A record with a gap in it proves nothing."""
    found = [(r["day"], r["symbol"], r["cusip"], r.get("new_symbol") or r["symbol"], r["new_cusip"]) for r in records
             if r["kind"] in RENAMES and not r["missing"] and r["day"] and r["cusip"] and r["new_cusip"]]
    return sorted(set(found))


def leads(steps, start, goal, *, last, first="", held=None, ends=None):
    """Whether dated renames lead from one symbol to another between two days, each one later than the one before.

    The CUSIP must carry on from step to step. `held` is the one it must begin with and `ends` the one it must end with, when they are known.
    """
    todo, seen = [(start, held, "")], set()
    while todo:
        name, cusip, before = todo.pop()
        if (name, cusip, before) in seen:
            continue
        seen.add((name, cusip, before))
        if name == goal != start and (ends is None or cusip == ends):
            return True
        for day, old, was, new, now in steps:
            if old == name and max(first, before) <= day <= last and (new == old or day > before) and cusip in (None, was) and (new, now) != (old, was):
                todo.append((new, now, day))
    return False


def _same(steps, other, symbol, uses, until):
    """Whether `symbol` was the same share as `other` on every day it is used, by renames that had happened by then."""
    if not uses:
        return leads(steps, other, symbol, last=until) or leads(steps, symbol, other, last=until)
    return all(leads(steps, other, symbol, last=day, ends=cusip) or leads(steps, symbol, other, first=day, last=until, held=cusip) for day, cusip in uses)


def check_ids(given, listed, at, capture=None, until=None, ids=None):
    """Check every company ID a person gave against the stock list of the decision and the dated renames.

    given    {symbol: {id, source, effective, available}}
    at       when they are used. Later evidence is refused
    capture  the corporate action records. Without them only the form, the evidence and the stock list are checked
    until    the session of the open being recorded
    ids      the {symbol: ID} that was saved. Each one must come from the stock list or from `given`

    One ID means one share. A second symbol for it needs complete renames with a day and both CUSIPs, in the right order, that had
    happened when the symbol was used.
    """
    known = {r["symbol"]: r["id"] for r in listed if not r["id"].startswith("SYMBOL-")}
    if not isinstance(given, dict):
        raise ValueError("Company IDs are given as {symbol: {id, source, effective, available}}")
    for symbol, item in given.items():
        check_evidence(symbol, item, at, until or date.max)
        if known.get(symbol, item["id"]) != item["id"]:
            raise ValueError(f"{symbol} is {known[symbol]} in the checked stock list, not {item['id']}. A company ID given by hand cannot replace it")
    every = {**known, **{s: item["id"] for s, item in given.items()}}
    if odd := sorted(s for s, key in (ids or {}).items() if every.get(s) != key):
        raise ValueError(f"The company ID saved for {odd[0]} is neither in the stock list nor given with evidence")
    if capture is None:
        return
    records, last = capture["records"], str(until)
    steps, owners = _steps(records), {}
    for symbol, key in every.items():
        owners.setdefault(key, []).append(symbol)
    for symbol, item in given.items():
        uses = sorted({(r["day"], r[NEW_SHARES[r["kind"]][1]]) for r in records if r["kind"] in NEW_SHARES and r[NEW_SHARES[r["kind"]][0]] == symbol and r["day"] and r["day"] <= last},
                      key=lambda u: (u[0], u[1] or ""))
        if uses:
            check_evidence(symbol, item, at, date.fromisoformat(uses[0][0]))
        if symbol in known:
            continue
        for other in owners[item["id"]]:
            if other != symbol and not _same(steps, other, symbol, uses, last):
                raise ValueError(f"{item['id']} is the company ID of {other}, and no dated rename that had happened leads from there to {symbol}")
        for other in known if uses else ():
            if known[other] != item["id"] and any(leads(steps, other, symbol, last=day, ends=cusip) for day, cusip in uses if cusip):
                raise ValueError(f"The dated renames say {symbol} was {other}, which is {known[other]} in the stock list, not {item['id']}")


def from_notes(before, after, notes, at, day):
    """The IDs that a person's notes added to a stock list, each with its evidence. A note may not add one without it."""
    was, found = {r["symbol"]: r["id"] for r in before}, {}
    for r in after:
        if r["id"] != was[r["symbol"]]:
            item = notes[r["symbol"]].get("identity")
            check_evidence(r["symbol"], item, at, day, COMMON if r["kind"] == "common" else COMPANY)
            if item["id"] != r["id"]:
                raise ValueError(f"The note for {r['symbol']} gives {r['id']}, but its evidence is for {item['id']}")
            found[r["symbol"]] = item
    return found


def check_roster(given, rows, at, day):
    """The same evidence, read again from a saved stock list."""
    kept = {r["symbol"]: r for r in rows}
    if not isinstance(given, dict) or not given.keys() <= kept.keys():
        raise ValueError("Company IDs given by hand for symbols that are not listed")
    for symbol, item in given.items():
        check_evidence(symbol, item, at, day, COMMON if kept[symbol]["kind"] == "common" else COMPANY)
        if item["id"] != kept[symbol]["id"]:
            raise ValueError(f"The stock list has {kept[symbol]['id']} for {symbol}, but the evidence is for {item['id']}")

"""Give each US share a stable ID from the SEC's company list. Offline, and tested with invented companies only.

Three things are kept apart:
  issuer    the company, by its SEC number          CIK-1234567
  security  one class of its shares                 CIK-1234567-COMMON-A
  ticker    what that share is called today         never part of an ID

An ID says who issued a share. It does not prove what type of security it is.
"""
import argparse
from collections import defaultdict
from datetime import date, datetime, timedelta
import re
import sys
from typing import NamedTuple

import feeds
import stock_list
from study_output import aligned

FIELDS = ["cik", "name", "ticker", "exchange"]
TICKER = re.compile(r"[A-Z0-9]{1,6}(?:-[A-Z0-9]{1,4})?")
# Words that differ between two spellings of one company's name. Anything else must match exactly.
FILLER = {"inc", "incorporated", "corp", "corporation", "co", "company", "companies", "ltd", "limited", "plc", "llc", "lp", "the", "and", "new"}
STATE = re.compile(r"\s*/[A-Za-z]{2,3}/?\s*$")
LETTER = re.compile(r"\b(?:class|series) ([a-z])\b")
SUFFIX = re.compile(r"[A-Z]{1,5}[.-]([A-Z])")


class Snapshot(NamedTuple):
    captured: datetime
    owners: dict   # ticker -> {(cik, name)}


def read(raw, captured):
    """One company list. The file has no date of its own, so the time it was saved must be supplied."""
    if not isinstance(captured, datetime) or captured.utcoffset() is None:
        raise ValueError("The company list needs the exact time it was saved")
    try:
        doc = feeds.decode(raw)
        if set(doc) != {"fields", "data"} or doc["fields"] != FIELDS or not doc["data"]:
            raise ValueError
        owners = defaultdict(set)
        for cik, name, ticker, _ in doc["data"]:
            if type(cik) is not int or not 0 < cik < 10**10 or not isinstance(name, str) or not name.strip() or not name.isprintable():
                raise ValueError
            if not isinstance(ticker, str) or not TICKER.fullmatch(ticker):
                raise ValueError
            owners[ticker].add((cik, name.strip()))
    except (feeds.FeedError, TypeError, ValueError, KeyError, AttributeError):
        raise ValueError("Unexpected company list format. Nothing was used") from None
    return Snapshot(captured, dict(owners))


def words(name):
    """A company name reduced to the words that matter."""
    text = STATE.sub("", name).lower().replace("&", " and ").replace("'", "").replace(".", "")
    return tuple(w for w in re.findall(r"[a-z0-9]+", text) if w not in FILLER)


def share_class(symbol, name):
    """The class letter, or "" for a company's only common stock. The name and the ticker must not disagree."""
    said = set(LETTER.findall(name.lower()))
    ending = {m[1].lower() for m in [SUFFIX.fullmatch(symbol)] if m}
    found = said | ending
    if len(found) > 1:
        raise ValueError("the name and the ticker give different share classes")
    return found.pop().upper() if found else ""


def identify(listings, snapshot, as_of):
    """Add issuer and security IDs. Returns (listings, {symbol: reason it stays unidentified}).

    Only common shares get a security ID. Any doubt leaves the symbol-only ID, which the paper journal refuses.
    """
    rows, problems, used = [], {}, defaultdict(list)
    if not isinstance(as_of, datetime) or as_of.utcoffset() is None:
        raise ValueError("Matching needs the exact time the stock list was made")
    saved = snapshot.captured.astimezone(stock_list.NY).date()
    current = snapshot.captured-as_of <= timedelta(days=1) and (as_of-snapshot.captured).days <= stock_list.MAX_AGE
    for row in listings:
        row = dict(row)
        rows.append(row)
        if row.get("likely", row["kind"]) != "common" and row["kind"] != "common":
            continue
        symbol, owners = row["symbol"], snapshot.owners.get(row["symbol"].replace(".", "-"), set())
        try:
            if not current:
                raise ValueError("the company list was not saved close enough to the stock list")
            if not owners:
                raise ValueError("no company in the list uses this ticker")
            if len({cik for cik, _ in owners}) > 1:
                raise ValueError("more than one company in the list uses this ticker")
            cik = min(owners)[0]
            if words(row["issuer"]) not in {words(name) for _, name in owners} or not words(row["issuer"]):
                raise ValueError(f"the names differ: {row['issuer']} and {min(owners)[1]}")
            letter = share_class(symbol, row["name"])
        except ValueError as exc:
            problems[symbol] = str(exc)
            row.update(id="SYMBOL-"+symbol)
            continue
        new = f"CIK-{cik}-COMMON"+(f"-{letter}" if letter else "")
        if row["id"].startswith("CIK-") and row["id"] != new:
            problems[symbol] = f"it already has another ID, {row['id']}"
            row.update(id="SYMBOL-"+symbol)
            continue
        used[new].append(row)
        row.update(id=new, issuer=f"{min(owners)[1]} (CIK {cik})")
        if row.get("evidence") and row.get("checked"):  # The weaker of the two dates counts.
            row.update(evidence=f"{row['evidence']}. Company from the SEC list saved {saved}", checked=stock_list.older(row["checked"], str(saved)))
    for key, same in used.items():
        if len(same) > 1:  # Two listings that look like one class. The list cannot say which is which.
            for row in same:
                problems[row["symbol"]] = f"{len(same)} listings look like the same share class"
                row.update(id="SYMBOL-"+row["symbol"])
    return rows, problems


def compare(old, new):
    """What changed between two identified stock lists, each {security ID: symbol}, saved at different times.

    renamed   {ID: (old ticker, new ticker)}   the same share under a new ticker
    reused    {ticker: (old ID, new ID)}       the ticker now belongs to another company. Never the same holding
    relabelled  the same, inside one company   perhaps one share with a new class name. A person must decide
    gone      IDs no longer listed             each needs a dated event before a holding can move on
    """
    for ids in (old, new):
        if len(set(ids.values())) != len(ids) or any(not k.startswith("CIK-") for k in ids):
            raise ValueError("Expected one ticker for each identified share")
    before, after = ({v: k for k, v in ids.items()} for ids in (old, new))
    moved = {s: (before[s], after[s]) for s in sorted(set(before) & set(after)) if before[s] != after[s]}
    issuer = lambda key: key.split("-COMMON")[0]
    return dict(renamed={k: (old[k], new[k]) for k in sorted(set(old) & set(new)) if old[k] != new[k]},
                reused={s: p for s, p in moved.items() if issuer(p[0]) != issuer(p[1])},
                relabelled={s: p for s, p in moved.items() if issuer(p[0]) == issuer(p[1])},
                gone=sorted(set(old)-set(new)), added=sorted(set(new)-set(old)))


def identified(rows):
    return {r["id"]: r["symbol"] for r in rows if r["id"].startswith("CIK-")}


def renames(holdings, old, new):
    """New tickers for held shares, in the form `paper_inputs.opening_rows` takes.

    Stops if a held share has vanished. Its old ticker may already belong to someone else.
    """
    change = compare(old, new)
    if lost := sorted(set(holdings) & set(change["gone"])):
        raise ValueError("Held shares are no longer listed under any ticker. Find the dated event · "+", ".join(lost[:5]))
    if unknown := sorted(set(holdings)-set(old)):
        raise ValueError("Held shares were never identified · "+", ".join(unknown[:5]))
    return {k: pair[1] for k, pair in change["renamed"].items() if k in holdings}


def example():
    """Two invented months. Returns (first list, second list, both sets of problems)."""
    from aegis import NY
    def month(day, entries):
        made = datetime.combine(day, datetime.min.time(), NY).replace(hour=17)
        rows = [dict(id="SYMBOL-"+s, symbol=s, name=n, issuer=stock_list.CLASS.sub("", n).strip(), kind="unknown", likely=stock_list.classify(n, False)[0])
                for s, n, _, _ in entries]
        data = [[cik, title, s.replace(".", "-"), "Nasdaq"] for s, _, cik, title in entries if cik]
        return identify(rows, read(feeds.json.dumps(dict(fields=FIELDS, data=data)).encode(), made), made)
    first, bad1 = month(date(2025, 3, 31), (
        ("TWOA", "Two Class Co. Class A Common Stock", 9000001, "TWO CLASS CO"), ("TWOB", "Two Class Co. Class B Common Stock", 9000001, "TWO CLASS CO"),
        ("OLDN", "Moving Name Inc. Common Stock", 9000002, "MOVING NAME INC /DE/"), ("PASS", "First Owner Corp. Common Stock", 9000003, "First Owner Corporation"),
        ("LOST", "Nobody Knows Inc. Common Stock", None, "")))
    second, bad2 = month(date(2025, 4, 30), (
        ("TWOA", "Two Class Co. Class A Common Stock", 9000001, "TWO CLASS CO"), ("TWOB", "Two Class Co. Class B Common Stock", 9000001, "TWO CLASS CO"),
        ("NEWN", "Moving Name Inc. Common Stock", 9000002, "MOVING NAME INC /DE/"), ("PASS", "Second Owner Corp. Common Stock", 9000004, "Second Owner Corporation"),
        ("DIFF", "Listed Name Inc. Common Stock", 9000005, "Another Name Inc.")))
    return first, second, {**bad1, **bad2}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--demo", action="store_true", required=True, help="Two invented months. Offline")
    parser.parse_args(argv)
    first, second, problems = example()
    print("INVENTED COMPANIES · offline · no SEC file was read\n")
    aligned([("Ticker", "Security ID", "Company")]+[(r["symbol"], r["id"], r["issuer"]) for r in second])
    change = compare(identified(first), identified(second))
    for key, (a, b) in change["renamed"].items():
        print(f"\nSame share, new ticker · {a} is now {b} · {key}")
    for ticker, (a, b) in change["reused"].items():
        print(f"Same ticker, different share · {ticker} was {a}, now {b}")
    for key in change["gone"]:
        print(f"No longer listed · {key} · a holding needs a dated event")
    for symbol, why in problems.items():
        print(f"Not identified · {symbol} · {why}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

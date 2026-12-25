"""Offline feasibility check for a historical stock list. Reads two SEC files. Saves nothing.

Exit codes: 0 every requirement met, 1 a file could not be used, 2 finished with open requirements.
"""
import argparse
from bisect import bisect_right
from collections import Counter, defaultdict
import csv
from datetime import date
from decimal import Decimal, InvalidOperation
import hashlib
import io
import re
from statistics import median
import sys
from typing import NamedTuple
import zipfile

import sessions
from study_output import aligned
import wide_history as wide

READY, FAILED, OPEN = 0, 1, 2
MAX_MEMBER = 512 * 1024 * 1024
SIZE = 500
KNOWN = ("SIVB", "FRC", "ATVI")
FAILS_HEADER = ["SETTLEMENT DATE", "CUSIP", "SYMBOL", "QUANTITY (FAILS)", "DESCRIPTION", "PRICE"]
TICKER = re.compile(r"[A-Z0-9][A-Z0-9.$/ -]{0,15}")
# The SEC file adds exactly four letters to a ticker while a CUSIP is being replaced. VXXXXXX is VXX, not V.
PLACEHOLDER = re.compile(r"(XXXX|ZZZZ)$")
HINTS = (("fund or note", r"\b(ETF|ETN|FUND|FD|INDEX)\b"), ("depositary receipt", r"\b(ADR|ADS|SPONSORED)\b|SPONS? AD"),
         ("preferred or debt", r"\b(PFD|PREF|PREFERRED|NOTES?|DEP SHS)\b"), ("unit, warrant or right", r"\b(UNITS?|WARRANTS?|WTS?|RIGHTS?)\b"),
         ("real estate trust", r"\b(REIT|RLTY|REALTY|PPTYS|PROPERTIES)\b"), ("partnership", r"\b(L ?P|LTD PARTNERSHIP)\b"))


class FileProblem(ValueError):
    """Safe local message. Never includes file text."""


class Fail(NamedTuple):
    day: date
    cusip: str
    ticker: str
    name: str
    price: Decimal | None


def read_member(path):
    """Return the one data file inside a zip without unpacking it to disk. A README may sit beside it."""
    try:
        with open(path, "rb") as f:
            digest = hashlib.file_digest(f, "sha256").hexdigest()
        with zipfile.ZipFile(path) as z:
            items = [i for i in z.infolist() if not i.is_dir() and i.filename.lower() != "readme.txt"]
            if len(items) != 1 or items[0].flag_bits & 1:
                raise FileProblem("expected one unencrypted data file inside the zip")
            if items[0].file_size > MAX_MEMBER:
                raise FileProblem("file inside the zip is too large")
            text = z.read(items[0]).decode("utf-8", errors="replace")
            return text, dict(sha256=digest, written=date(*items[0].date_time[:3]))
    except (OSError, zipfile.BadZipFile, NotImplementedError, EOFError) as exc:
        raise FileProblem(f"cannot read the zip ({type(exc).__name__})") from None


def parse_day(text, end=wide.END):
    try:
        day = date.fromisoformat(text)
    except ValueError:
        raise FileProblem("invalid date") from None
    if day not in sessions.DAY_SET:
        raise FileProblem("date is not a trading session")
    if day > end:
        raise FileProblem("2026 data stays closed" if end == wide.END else f"the file has a date after {end}")
    return day


def read_midas(text, end=wide.END):
    """{ticker: {day: (type, thousands of shares)}} plus rows repeated with the same type and volume.

    Every date after `end` is refused. Only `paper_run.types` passes a later one, once that is approved.

    The SEC README says TradeVolForOddLots is all on-exchange trade volume in the quarterly file.
    """
    rows = csv.reader(io.StringIO(text.lstrip("\ufeff")))
    header = [h.strip() for h in next(rows, [])]
    volume = [i for i, h in enumerate(header) if h.startswith("TradeVolForOddLots")]
    if not {"Date", "Security", "Ticker"} <= set(header) or len(volume) != 1 or len(set(header)) != len(header):
        raise FileProblem("unknown MIDAS columns")
    at = [header.index(k) for k in ("Date", "Security", "Ticker")] + volume
    found, repeated, days = defaultdict(dict), [], {}
    for row in rows:
        if not row:
            continue
        if len(row) != len(header):
            raise FileProblem("MIDAS row has the wrong number of columns")
        when, kind, ticker, vol = (row[i].strip() for i in at)
        day = days.get(when) or days.setdefault(when, parse_day(when, end))
        if not TICKER.fullmatch(ticker) or kind not in ("Stock", "ETF"):
            raise FileProblem("unknown MIDAS ticker or type")
        if not re.fullmatch(r"\d+(\.\d+)?(E[+-]?\d+)?", vol):
            raise FileProblem("invalid MIDAS volume")
        value = (kind, float(vol))
        if day in found[ticker]:
            if found[ticker][day] != value:
                raise FileProblem("MIDAS lists a ticker twice on one day with different values")
            repeated.append((ticker, day))
        found[ticker][day] = value
    if not found:
        raise FileProblem("MIDAS file has no rows")
    return dict(found), repeated


def check_digit(cusip):
    """True when the ninth character agrees with the first eight."""
    if not re.fullmatch(r"[0-9A-Z*@#]{8}[0-9]", cusip):
        return False
    total = 0
    for i, ch in enumerate(cusip[:8]):
        value = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ*@#".index(ch) * (1 + i % 2)
        total += value // 10 + value % 10
    return (10 - total % 10) % 10 == int(cusip[8])


def read_fails(text):
    """Parse settlement records and require the file's own totals to agree."""
    lines = text.splitlines()
    if not lines or lines[0].split("|") != FAILS_HEADER or len(lines) < 3:
        raise FileProblem("unknown fails-to-deliver columns")
    ends = [re.fullmatch(p, line.strip()) for p, line in
            zip((r"Trailer record count (\d+)", r"Trailer total quantity of shares (\d+)"), lines[-2:])]
    if not all(ends):
        raise FileProblem("fails-to-deliver file is cut short")
    result, shares, seen = [], 0, set()
    for line in lines[1:-2]:
        parts = line.split("|")
        if len(parts) != 6 or not re.fullmatch(r"\d{8}", parts[0]) or not re.fullmatch(r"\d+", parts[3]):
            raise FileProblem("invalid fails-to-deliver row")
        day, cusip, ticker = parse_day(parts[0]), parts[1].strip(), parts[2].strip()
        if (day, cusip, ticker) in seen:
            raise FileProblem("fails-to-deliver file repeats a record")
        seen.add((day, cusip, ticker))
        try:
            price = Decimal(parts[5]) if parts[5] != "." else None
        except InvalidOperation:
            price = None
        result.append(Fail(day, cusip, ticker, parts[4].strip(), price if price and price.is_finite() else None))
        shares += int(parts[3])
    if (len(result), shares) != tuple(int(m[1]) for m in ends):
        raise FileProblem("fails-to-deliver totals do not agree")
    return result


def identify(tickers, fails):
    """One status per ticker. Only a single valid CUSIP used by no other ticker counts as matched.

    A missing record means no failed trades that day. It says nothing about the company.
    """
    by_ticker, by_cusip = defaultdict(set), defaultdict(set)
    for f in fails:
        plain = PLACEHOLDER.sub("", f.ticker) or f.ticker
        by_ticker[f.ticker].add(f.cusip)
        if plain != f.ticker and plain in tickers:
            by_ticker[plain].add(f.cusip)
        by_cusip[f.cusip].add(f.ticker)
    squeezed = defaultdict(set)
    for t in by_ticker:
        squeezed[re.sub(r"[^A-Z0-9]", "", t)].add(t)
    result = {}
    for ticker in tickers:
        cusips = by_ticker.get(ticker, set())
        if not cusips:
            near = squeezed.get(re.sub(r"[^A-Z0-9]", "", ticker), set())
            result[ticker] = "spelling" if near else "unknown"
        elif len(cusips) > 1:
            result[ticker] = "several CUSIPs"
        elif not check_digit(*cusips):
            result[ticker] = "bad CUSIP"
        elif len(by_cusip[next(iter(cusips))]) > 1:
            result[ticker] = "shared CUSIP"
        else:
            result[ticker] = "matched"
    return result


def can_change(values, unresolved, size=SIZE):
    """Unresolved names that could enter the top list.

    values: {name: dollar volume} for resolved names. unresolved: {name: proven upper limit or None}.
    With no proven limit the answer is always yes. Resolved names alone give the lowest possible cutoff.
    """
    if size < 1 or values.keys() & unresolved.keys():
        raise ValueError("invalid ranking input")
    ranked = sorted(values.values(), reverse=True)
    cutoff = ranked[size-1] if len(ranked) >= size else None
    return sorted(n for n, limit in unresolved.items() if cutoff is None or limit is None or limit >= cutoff)


def split_bars(rows, final):
    """Usable bars, and every other row kept aside. Nothing is dropped, repaired or used as an exit."""
    usable = {d: b for d, b in rows.items() if d <= final and d in sessions.DAY_SET and not isinstance(b, wide.Invalid)}
    return usable, {d: b for d, b in rows.items() if d not in usable}


def coverage(midas, window):
    """Tickers that start late, stop early or skip sessions inside the MIDAS file."""
    late = [t for t, d in midas.items() if min(d) > window[0]]
    early = [t for t, d in midas.items() if max(d) < window[-1]]
    gaps = [t for t, d in midas.items() if len(d) < bisect_right(window, max(d)) - bisect_right(window, min(d)) + 1]
    return sorted(late), sorted(early), sorted(gaps)


def known(symbol, midas, fails, window):
    """Listed and traded sessions for a company with a sourced final trading date.

    A listed row without trades is not trading. After the final date it is kept aside and shown.
    """
    final = wide.NAMES[symbol].final
    days = midas.get(symbol, {})
    traded = sorted(d for d, (_, volume) in days.items() if volume > 0)
    records = [f for f in fails if f.ticker == symbol]
    return dict(kinds=sorted({k for k, _ in days.values()}), listed=max(days, default=None), traded=max(traded, default=None),
                missing=[d for d in window if d <= final and d not in traded],
                quiet=sorted(d for d in days if d > final and d not in traded), after=[d for d in traded if d > final],
                cusips=sorted({f.cusip for f in records}), names=sorted({f.name for f in records}),
                fail_days=len({f.day for f in records}))


def staleness(midas, window, size=SIZE):
    """How far the first session's list has drifted by the last one, for all stocks and the busiest."""
    def ranked(day):
        there = {t: d[day][1] for t, d in midas.items() if day in d and d[day][1] > 0}
        return set(there), set(sorted(there, key=lambda t: (-there[t], t))[:size])
    (first, first_top), (last, last_top) = ranked(window[0]), ranked(window[-1])
    return dict(start=len(first), gone=len(first-last), new=len(last-first), top_gone=sorted(first_top-last), top_new=sorted(last_top-first))


def reach(active, fails, days):
    """Share of stocks with any record after 1, 2, 3... settlement days."""
    seen, result = set(), []
    for day in days:
        seen |= {f.ticker for f in fails if f.day == day}
        result.append(len(active & seen))
    return result


def safe(text, limit=30):
    return re.sub(r"[^A-Za-z0-9 .,&/$-]", "?", text)[:limit]


def dated_by(midas, fails, cutoff):
    """Only facts dated on or before the cutoff, so later listings, exits or identities cannot leak in."""
    kept = {t: {d: v for d, v in days.items() if d <= cutoff} for t, days in midas.items()}
    return {t: days for t, days in kept.items() if days}, [f for f in fails if f.day <= cutoff]


def study(midas, fails):
    window = sorted({d for days in midas.values() for d in days})
    scheduled = [d for d in sessions.DAYS if window[0] <= d <= window[-1]]
    fail_days = sorted({f.day for f in fails})
    if not fail_days or not set(fail_days) & set(window):
        raise FileProblem("the two files cover different dates")
    kinds = {t: {k for k, _ in days.values()} for t, days in midas.items()}
    stocks = {t for t, k in kinds.items() if "Stock" in k}
    overlap = [d for d in window if fail_days[0] <= d <= fail_days[-1]]
    # Traded at least once in the shared dates. Listed rows without trades are counted separately.
    active = {t for t in stocks if any(midas[t].get(d, ('', 0))[1] > 0 for d in overlap)}
    status = identify(active, fails)
    names, prices = defaultdict(set), defaultdict(list)
    cusips = defaultdict(set)
    for f in fails:
        if f.ticker in active:
            names[f.ticker].add(f.name)
            cusips[f.ticker].add(f.cusip)
            if f.price is not None:
                prices[f.ticker].append(f.price)
    hints = Counter()
    examples = defaultdict(list)
    for t in sorted(names):
        for label, pattern in HINTS:
            if any(re.search(pattern, n) for n in names[t]):
                hints[label] += 1
                examples[label].append(t)
        if any(c[:1].isalpha() for c in cusips[t]):
            hints["non-US CUSIP"] += 1
            examples["non-US CUSIP"].append(t)
    # Rough size only. Exchange volume leaves out off-exchange trades, so it is never a proven upper limit.
    volume = {}
    for t in active:
        volume[t] = median(midas[t][d][1] for d in overlap if d in midas[t])
    dollars = {t: volume[t] * float(median(prices[t])) for t in active if status[t] == "matched" and prices[t]}
    unresolved = {t: None for t in active if t not in dollars}
    order = sorted(active, key=lambda t: (-volume[t], t))
    listed = {t: midas[t] for t in stocks}
    late, early, gaps = coverage(listed, window)
    return dict(window=window, missing_sessions=[d for d in scheduled if d not in window],
                daily=[sum(d in midas[t] for t in stocks) for d in window], kinds=Counter("/".join(sorted(k)) for k in kinds.values()),
                stocks=stocks, active=active, overlap=overlap, fail_days=fail_days, status=status,
                late=late, early=early, gaps=gaps, hints=hints, examples=examples, volume=volume, dollars=dollars,
                blockers=can_change(dollars, unresolved, SIZE), busiest={t: status[t] for t in order[:SIZE]},
                quiet_rows=sum(v == 0 for d in listed.values() for _, v in d.values()),
                stale=staleness(listed, window, SIZE), reach=reach(active, fails, fail_days),
                no_price=sum(s == "matched" and not prices[t] for t, s in status.items()),
                known={s: known(s, midas, fails, window) for s in KNOWN})


def few(items, limit=8):
    items = [safe(str(i)) for i in items]
    return ", ".join(items[:limit]) + (f" and {len(items)-limit} more" if len(items) > limit else "") or "none"


def report(r, info, repeated=(), cutoff=None):
    print("AEGIS · Historical universe check · offline · nothing saved")
    end = cutoff or r["window"][-1]
    if cutoff:
        print(f"Only facts dated by {cutoff} are used")
    for label, meta in info.items():
        late = (meta["written"] - end).days
        print(f"{label} · file written {meta['written']}, {late} days after {end} · sha256 {meta['sha256'][:16]}")
    w = r["window"]
    print(f"\n1. MIDAS coverage · {w[0]} to {w[-1]} · {len(w)} sessions")
    print("Types · " + " · ".join(f"{k} {n}" for k, n in r["kinds"].most_common()))
    print(f"Stocks each day · {min(r['daily'])} to {max(r['daily'])} · missing sessions {len(r['missing_sessions'])}")
    print(f"Stocks starting late {len(r['late'])} · {few(r['late'])}")
    print(f"Stocks ending early {len(r['early'])} · {few(r['early'])}")
    print(f"Stocks with skipped sessions {len(r['gaps'])} · {few(r['gaps'])}")

    print(f"Listed rows without a trade {r['quiet_rows']}. Being listed is not proof of trading.")
    if repeated:
        print(f"Rows repeated with the same type and volume {len(repeated)} · {few([f'{t} {d}' for t, d in repeated])}")
    s = r["stale"]
    print(f"First list against the last day · {s['gone']} of {s['start']} no longer trading · {s['new']} new")
    print(f"Busiest {SIZE} by shares on the first day, gone by the last · {few(s['top_gone'])}")
    print(f"Busiest {SIZE} on the last day, absent on the first · {few(s['top_new'])}")

    print("\n2. Known names")
    table = [("Name", "Type", "Last trade", "Expected", "Missing", "Traded after", "Last listed", "Zero volume after", "CUSIP", "Fail days")]
    good = True
    for s, k in r["known"].items():
        expected = max((d for d in w if d <= wide.NAMES[s].final), default=None)
        good &= k["traded"] == expected and not k["missing"] and not k["after"] and k["kinds"] == ["Stock"] and r["status"].get(s) == "matched"
        table.append((s, "/".join(k["kinds"]) or "absent", k["traded"] or "—", expected or "—", len(k["missing"]), len(k["after"]),
                      k["listed"] or "—", len(k["quiet"]), "/".join(k["cusips"]) or "unknown", k["fail_days"]))
    aligned(table)
    for s, k in r["known"].items():
        print(f"{s} · SEC name {few(k['names'])}" + (f" · listed without trades after the final date {few(k['quiet'])}" if k["quiet"] else ""))

    total = len(r["active"])
    counts = Counter(r["status"].values())
    print(f"\n3. Identity · {total} stocks · {r['overlap'][0]} to {r['overlap'][-1]}")
    for label in ("matched", "unknown", "spelling", "several CUSIPs", "shared CUSIP", "bad CUSIP"):
        members = sorted((t for t, s in r["status"].items() if s == label), key=lambda t: (-r["volume"][t], t))
        print(f"{label} {counts[label]} ({counts[label]/total:.1%})" + ("" if label == "matched" else f" · {few(members)}"))
    print("Any record after 1, 2, 3... settlement days · " + " ".join(f"{n/total:.0%}" for n in r["reach"]))
    print("Unknown means no failed trades were recorded. It is never treated as absent or dropped.")
    print(f"Among the {SIZE} busiest by exchange shares · " + " · ".join(
        f"{k} {n}" for k, n in Counter(r["busiest"].values()).most_common()))

    print("\n4. Marked Stock, but the SEC name suggests otherwise")
    for label, n in r["hints"].most_common():
        print(f"{label} {n} · {few(r['examples'][label])}")
    print("Name hints only. They do not decide eligibility.")

    print("\nRequirements")
    checks = (("MIDAS has every session", not r["missing_sessions"]), ("SIVB, FRC and ATVI listed and identified correctly", good),
              (f"No unresolved identity can change the top {SIZE}", not r["blockers"]))
    for label, ok in checks:
        print(f"{'PASS' if ok else 'OPEN'} · {label}")
    print(f"Names that could still change it · {len(r['blockers'])} of {total}")
    return READY if all(ok for _, ok in checks) else OPEN


def main(argv=None):
    parser = wide.Parser(description=__doc__, allow_abbrev=False, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--midas", required=True, help="SEC MIDAS metrics by individual security, one quarter, as downloaded")
    parser.add_argument("--fails", required=True, help="SEC fails-to-deliver, one half month, as downloaded")
    parser.add_argument("--cutoff", type=date.fromisoformat, help="Ignore every fact dated after YYYY-MM-DD")
    args = parser.parse_args(argv)
    try:
        text, midas_info = read_member(args.midas)
        midas, repeated = read_midas(text)
        text, fails_info = read_member(args.fails)
        fails = read_fails(text)
        if args.cutoff:
            midas, fails = dated_by(midas, fails, args.cutoff)
            repeated = [(t, d) for t, d in repeated if d <= args.cutoff]
            if not midas or not fails:
                raise FileProblem("no facts dated by the cutoff")
        return report(study(midas, fails), {"MIDAS": midas_info, "Fails": fails_info}, repeated, args.cutoff)
    except FileProblem as exc:
        print("Check stopped. Nothing was saved.", exc, file=sys.stderr)
        return FAILED


if __name__ == "__main__":
    sys.exit(main())

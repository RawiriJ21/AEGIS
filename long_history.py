"""Step A of WIDE_SAMPLE.md: did recent winners beat the US market, 1927-2025? Fixed rules, run once."""
import argparse
from datetime import date, datetime, timezone
import hashlib
import io
from itertools import groupby
from math import prod, sqrt
import os
import re
import sqlite3
from statistics import fmean, stdev
import sys
import zipfile

import feasibility
import feeds
from regimes import TRENDS, quantile
import snapshots
from study_output import aligned

HOST = "mba.tuck.dartmouth.edu"
FOLDER = "/pages/faculty/ken.french/ftp/"
FILES = {"momentum": "10_Portfolios_Prior_12_2_CSV.zip", "factors": "F-F_Research_Data_Factors_CSV.zip"}
SOURCE = "french-long-history-v1"
TITLE = "Value Weight Returns -- Monthly"
GROUPS = ["Lo PRIOR", *(f"PRIOR {n}" for n in range(2, 10)), "Hi PRIOR"]
FACTORS = ["Mkt-RF", "SMB", "HML", "RF"]
# Factors start earlier. The extra months only feed the market state.
FACTOR_START, START, END = (1926, 7), (1927, 1), (2025, 12)
RECENT, MODERN, AVERAGE = 1994, 2000, 10
MAX_MEMBER = 8 * 1024 * 1024
VALUE = re.compile(r"-?\d{1,3}\.\d{1,4}")


def months(first, last):
    return [(y, m) for y in range(first[0], last[0]+1) for m in range(1, 13) if first <= (y, m) <= last]


def member(raw):
    """Read the only file inside a downloaded zip, in memory."""
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            items = z.infolist()
            if len(items) != 1 or items[0].flag_bits & 1 or items[0].file_size > MAX_MEMBER:
                raise ValueError("Unexpected zip contents")
            return z.read(items[0]).decode("ascii", errors="replace"), str(date(*items[0].date_time[:3]))
    except (zipfile.BadZipFile, NotImplementedError, EOFError, RuntimeError):
        raise ValueError("Damaged zip file") from None


def table(text, columns, first, title=None):
    """Read one monthly table up to December 2025. Later rows are discarded without being parsed."""
    lines = [line.strip() for line in text.splitlines()]
    if title is not None:
        if lines.count(title) != 1:
            raise ValueError("Expected one table with the fixed title")
        lines = lines[lines.index(title)+1:]
    at = next((i for i, line in enumerate(lines) if line.startswith(",")), None)
    if at is None or [c.strip() for c in lines[at].split(",")] != ["", *columns]:
        raise ValueError("Unexpected table columns")
    rows = {}
    for line in lines[at+1:]:
        cells = [c.strip() for c in line.split(",")]
        if not re.fullmatch(r"\d{6}", cells[0]):
            break
        month = int(cells[0][:4]), int(cells[0][4:])
        if month > END:
            break
        if month in rows or len(cells) != len(columns)+1 or not all(VALUE.fullmatch(c) for c in cells[1:]):
            raise ValueError("Invalid monthly row")
        rows[month] = dict(zip(columns, cells[1:]))
    if list(rows) != months(first, END):
        raise ValueError("Months are missing, repeated or out of order")
    return rows


def collect(now):
    """Download both files and keep only the columns this test uses."""
    text, files = {}, {}
    for key, name in FILES.items():
        raw = feeds.download(HOST, FOLDER + name)
        text[key], written = member(raw)
        files[key] = dict(name=name, bytes=len(raw), written=written, sha256=hashlib.sha256(raw).hexdigest())
    top = table(text["momentum"], GROUPS, START, TITLE)
    factors = table(text["factors"], FACTORS, FACTOR_START)
    rows = [[*m, top[m]["Hi PRIOR"] if m in top else None, f["Mkt-RF"], f["RF"]] for m, f in factors.items()]
    return dict(schema=1, source=SOURCE, fetched=now.isoformat(), files=files, rows=rows)


def private(root, refresh):
    folder = root / "long-history-v1"
    for directory in (root, folder):
        if refresh:
            directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        if not directory.is_dir():
            raise ValueError("Missing data. Run long_history.py --refresh first.")
        info = directory.stat()
        if directory.is_symlink() or info.st_uid != os.getuid() or info.st_mode & 0o077:
            raise ValueError("Expected an owner-only study directory")
    return folder


def refresh(root, now):
    """Pin one usable copy. A second refresh never replaces it, and unusable data is never pinned."""
    folder = private(root, True)
    if snapshots.unique_id(SOURCE, folder, initialize=True) is not None:
        return False
    record = collect(now)
    returns(record)
    return snapshots.save_once(record, folder) is not None


def returns(record):
    """Check and convert every value the study needs. Used before saving and again on reading."""
    top, market = {}, {}
    for y, m, high, excess, rf in record["rows"]:
        market[y, m] = growth(excess, rf)
        if high is not None:
            top[y, m] = growth(high)
    if list(market) != months(FACTOR_START, END) or list(top) != months(START, END):
        raise ValueError("Unexpected saved months")
    return top, market


def load(root):
    folder = private(root, False)
    number = snapshots.unique_id(SOURCE, folder)
    if number is None:
        raise ValueError("Missing data. Run long_history.py --refresh first.")
    record = snapshots.load(SOURCE, number, folder)[1]
    return record, *returns(record)


def growth(*parts):
    """Percent returns to a decimal return. -99.99 and -999 mean missing in the source."""
    values = [float(p) for p in parts]
    if min(values) <= -99:
        raise ValueError("A required month is missing")
    return sum(values)/100


def yearly(values):
    return {y: [values[k] for k in g] for y, g in groupby(sorted(values), key=lambda k: k[0])}


def block_range(values):
    """Average monthly value with a 95% range. Each calendar year of 12 months is one observation."""
    years = yearly(values)
    if len(years) < 2 or any(len(v) != 12 for v in years.values()):
        raise ValueError("Use at least two complete years")
    means = [fmean(v) for v in years.values()]
    mean, half = fmean(means), quantile(len(means)-1)*stdev(means)/sqrt(len(means))
    return dict(mean=mean, low=mean-half, high=mean+half, half=half, blocks=len(means))


def states(market):
    """Label each month from the market index at the prior month-end only."""
    keys, level, index = sorted(market), 1.0, [1.0]
    for k in keys:
        level *= 1+market[k]
        index.append(level)
    # index[i] is the level at the end of the month before keys[i].
    result = {}
    for i, k in enumerate(keys):
        if i < AVERAGE:
            continue
        now, before = fmean(index[i-AVERAGE+1:i+1]), fmean(index[i-AVERAGE:i])
        result[k] = ("falling" if index[i] < now < before else "rising" if index[i] > now > before else "mixed")
    return result


def worst_fall(returns):
    """Largest fall from a month-end peak, with its peak and low. The starting value counts as a peak."""
    level = peak = 1.0
    at, found = None, dict(fall=0.0, peak=None, low=None)
    for k in sorted(returns):
        level *= 1+returns[k]
        if level > peak:
            peak, at = level, k
        elif level/peak-1 < found["fall"]:
            found = dict(fall=level/peak-1, peak=at, low=k)
    return found


def analyse(top, market):
    edge = {k: top[k]-market[k] for k in top}
    recent = {k: v for k, v in edge.items() if k[0] >= RECENT}
    full, since = block_range(edge), block_range(recent)
    label = states(market)
    by_state = {s: [k for k in edge if label.get(k) == s] for s in TRENDS}
    decades = {d: list(g) for d, g in groupby(sorted(edge), key=lambda k: k[0]//10*10)}
    def compound(values):
        return prod(1+v for v in values)-1
    years = {y: (compound(t), compound(m)) for (y, t), m in
             zip(yearly(top).items(), yearly({k: market[k] for k in top}).values(), strict=True)}
    worst = min(years, key=lambda y: years[y][0]-years[y][1])
    def row(keys):
        return dict(months=len(keys), top=fmean(top[k] for k in keys), market=fmean(market[k] for k in keys),
                    edge=fmean(edge[k] for k in keys)) if keys else dict(months=0)
    return dict(full=full, recent=since, passed=full["low"] > 0 and since["mean"] > 0,
                smallest=feasibility.detectable(full["half"], full["blocks"]) if full["half"] > 0 else None,
                removes=full["mean"], fails_at=min(full["low"], since["mean"]),
                modern=block_range({k: v for k, v in edge.items() if k[0] >= MODERN}),
                decades={d: row(k) for d, k in decades.items()}, states={s: row(k) for s, k in by_state.items()},
                unlabelled=sum(k not in label for k in edge), worst_year=(worst, *years[worst]),
                falls={"Top group": worst_fall(top), "Market": worst_fall({k: market[k] for k in top}),
                       "Top group / market": worst_fall({k: (1+top[k])/(1+market[k])-1 for k in top})})


def pct(value):
    """Average monthly decimal as simple percent a year."""
    return f"{value*1200:+.2f}%"


def report(record, r):
    def span(e):
        return f"{pct(e['mean'])} a year · 95% range {pct(e['low'])} to {pct(e['high'])} · {e['blocks']} years"
    def month(k):
        return f"{k[0]}-{k[1]:02d}" if k else "the start"
    print("AEGIS · Step A · long history · gross of all costs")
    print("Highest tenth of US stocks by return from 12 to 2 months earlier, rebuilt monthly, value weighted, less the US market")
    print(f"Source · Kenneth R. French Data Library · fetched {record['fetched'][:10]} · months to 2025-12 only")
    for f in record["files"].values():
        print(f"{f['name']} · sha256 {f['sha256']}")
    print("\nMain measure · January 1927 to December 2025")
    print(span(r["full"]))
    print(f"\n{'PASS' if r['full']['low'] > 0 else 'FAIL'} · full-period range is above zero")
    print(f"{'PASS' if r['recent']['mean'] > 0 else 'FAIL'} · average since {RECENT} is positive · {pct(r['recent']['mean'])} a year")
    print(f"Step A · {'PASS' if r['passed'] else 'FAIL'}")
    print("\nSmallest edge the full-period range alone could show, at about 80% power · "
          + ("unavailable, the range has zero width" if r["smallest"] is None else f"{pct(r['smallest'])} a year"))
    print(f"The average since {RECENT} is a separate condition and is not covered by that figure.")
    if r["removes"] > 0:
        print(f"Yearly cost that removes the full-period average · {r['removes']*1200:.2f}%")
    else:
        print("The average is not positive before any cost")
    if r["passed"]:
        print(f"Yearly cost at which the pass mark is missed · {r['fails_at']*1200:.2f}%")

    print("\nDescription only. These do not change the result.")
    print(f"Since {RECENT} · {span(r['recent'])}")
    print(f"Since {MODERN} · {span(r['modern'])}")
    rows = [("Period or state", "Months", "Top group", "Market", "Difference")]
    names = {d: f"{max(d, START[0])}-{min(d+9, END[0])}" for d in r["decades"]}
    for name, v in [*((names[d], v) for d, v in r["decades"].items()), *((s.capitalize(), v) for s, v in r["states"].items())]:
        rows.append((name, v["months"], *(pct(v[k]) if v["months"] else "—" for k in ("top", "market", "edge"))))
    aligned(rows)
    print(f"Percent a year, simple. First {r['unlabelled']} months have too little history for a state.")
    year, high, market = r["worst_year"]
    print(f"\nWorst year against the market · {year} · top group {high:+.1%} · market {market:+.1%} · gap {(high-market)*100:+.1f} points")
    for name, f in r["falls"].items():
        print(f"Worst fall · {name} · {f['fall']:.1%} · {month(f['peak'])} to {month(f['low'])}")
    print("\nWidely published evidence. It supports or weakens the idea. It does not show AEGIS can earn it.")


def main(argv=None, root=snapshots.ROOT, now=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--refresh", action="store_true", help="Download and pin the two public files once. Prints no returns")
    args = parser.parse_args(argv)
    try:
        if args.refresh:
            fresh = refresh(root, now or datetime.now(timezone.utc))
            print("Data saved. Run long_history.py for the result." if fresh else "Data already saved. Nothing was replaced.")
        else:
            record, top, market = load(root)
            report(record, analyse(top, market))
    except (ValueError, OSError, sqlite3.Error) as exc:
        print("Long history unavailable.", ascii(str(exc)), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

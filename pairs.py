"""Fixed two-leg discovery study. Offline unless --refresh needs a missing snapshot."""
import argparse
from collections import Counter
from datetime import date, datetime, timezone
import json
import os
import sqlite3
from statistics import fmean
import sys

import archive
import market
import pair_study as ps
import snapshots
from study_output import aligned

PAIRS = (("XOM", "CVX"), ("JPM", "BAC"), ("AMD", "NVDA"),
         ("MRK", "PFE"), ("WMT", "COST"), ("MA", "V"))
SYMBOLS = ["SPY", *(name for pair in PAIRS for name in pair)]
START, END = date(2020, 1, 2), date(2025, 12, 31)
YEARS = tuple(range(2021, 2026))
SOURCE = archive.AdjustedHistory.source


def history(root, refresh, now):
    folder = root / "pairs-v1"
    for directory in (root, folder):
        if refresh:
            directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        if not directory.is_dir():
            raise ValueError("Missing pairs archive. Run pairs.py --refresh first.")
        info = directory.stat()
        if directory.is_symlink() or info.st_uid != os.getuid() or info.st_mode & 0o077:
            raise ValueError("Expected an owner-only study directory")
    archive.interval(SYMBOLS, START, END, now)
    if refresh:
        # A separate writer lock keeps concurrent first runs from pinning different vintages.
        with snapshots.database(folder, True) as lock:
            lock.execute("BEGIN IMMEDIATE")
            if snapshots.unique_id(SOURCE, folder, initialize=True) is None:
                print(f"Fetching adjusted SIP · {START} to {END} · {len(SYMBOLS)} symbols",
                      file=sys.stderr, flush=True)
                record = archive.collect(SYMBOLS, START, END, now, "sip", market.paper_credentials(),
                                         adjusted=True)
                snapshots.save(record, folder)
    number = snapshots.unique_id(SOURCE, folder)
    if number is None:
        raise ValueError("Missing input. Resume with --refresh.")
    data = archive.AdjustedHistory(snapshots.load(SOURCE, number, folder)[1])
    if (data["symbols"] != SYMBOLS or data["feed"] != "sip" or data["start"] != str(START)
            or data.end != END or datetime.fromisoformat(data["started"]) > now):
        raise ValueError("Unexpected pairs archive selection or timestamp")
    return number, data


def summary(trades):
    net = [t["net_bp"] for t in trades]
    def mean(field):
        return fmean(t[field] for t in trades) if trades else None
    return dict(trades=len(net), dates=len({t["signal"] for t in trades}),
                wins=sum(x > 0 for x in net), losses=sum(x < 0 for x in net), flat=net.count(0),
                gross=mean("gross_bp"), net=mean("net_bp"), stressed=mean("stressed_bp"),
                worst=min(net, default=None))


def report(number, data, *, audit=False):
    checks = [] if audit else None
    folds, regimes = ps.study(data.series, PAIRS, YEARS, checks=checks)
    trades = [dict(t, pair=f["pair"], year=f["year"]) for f in folds for t in f["trades"]]
    groups = {"All": summary(trades)}
    for field, values in (("regime", ("rising", "falling", "mixed")), ("year", YEARS),
                          ("pair", ["/".join(p) for p in PAIRS])):
        for value in values:
            groups[str(value)] = summary([t for t in trades if t[field] == value])
    totals = Counter()
    for trade in trades:
        totals[trade["pair"]] += trade["net_bp"]
    best = max(totals, key=totals.get, default=None)
    without = summary([t for t in trades if t["pair"] != best])
    extra = {}
    if audit:
        extra["audit"] = diagnostics(folds, regimes, checks, trades)
    return dict(**extra, schema="aegis.pairs.v1", version="0.7.3", archive=number, captured=data["started"],
                source=SOURCE, feed="sip", adjustment="all", start=str(START), end=str(END),
                sessions=len(data.series["SPY"]), symbols=SYMBOLS,
                missing={s: len(data.series["SPY"])-len(rows) for s, rows in data.series.items()},
                rules=dict(lookback=ps.LOOKBACK, eg_critical=ps.CRITICAL, entry=ps.ENTRY,
                           convergence=ps.EXIT, stop=ps.BREAK, max_hold=ps.MAX_HOLD,
                           per_side_bp=ps.SIDE_BP, long_funding=ps.FUNDING, short_borrow=ps.BORROW),
                regime_sessions=Counter(regimes.values()), best_pair_by_sum=best, without_best=without,
                units="bp of entry gross, prices in adjusted cents", folds=folds, groups=groups)


def diagnostics(folds, regimes, checks, trades):
    annual = {}
    for year in YEARS:
        sample = [f for f in folds if f["year"] == year]
        counts = Counter(f["model"]["status"] for f in sample)
        annual[year] = dict(fits=len(sample), statuses=counts, signals=sum(f["signals"] for f in sample),
                            halts=sum(f["halt"] is not None for f in sample),
                            unresolved=sum(f["unresolved"] is not None for f in sample))
    opportunity = {}
    for label in ("rising", "falling", "mixed"):
        dates = {d for d, name in regimes.items() if name == label}
        flat = [d for d, _ in checks if d in dates]
        ready = [d for d, inside in checks if inside and d in dates]
        opportunity[label] = dict(sessions=len(dates), flat_pair_days=len(flat),
                                  ready_pair_days=len(ready), ready_dates=len(set(ready)),
                                  signals=sum((f["unresolved"] or {}).get("regime") == label for f in folds)
                                          + sum(t["regime"] == label for t in trades))
    exits = {reason: summary([t for t in trades if t["reason"] == reason])
             for reason in ("convergence", "stop", "timeout", "year end")}
    omissions = {}
    for field in ("signal", "year"):
        totals = Counter()
        for trade in trades:
            totals[trade[field]] += trade["net_bp"]
        best = max(sorted(totals), key=totals.get, default=None)
        omissions[field] = dict(best=best, remaining=summary([t for t in trades if t[field] != best]))
    return dict(annual=annual, opportunity=opportunity, exits=exits, omissions=omissions)


def fmt(value):
    return "—" if value is None else f"{value:+.2f}"


def terminal(doc):
    folds = doc["folds"]
    counts = Counter(f["model"]["status"] for f in folds)
    eligible = [f for f in folds if f["model"]["status"] == "eligible"]
    print(f"AEGIS {doc['version']} · Pairs discovery · {doc['sessions']} adjusted SIP sessions · {START} to {END}")
    print("2021–25 annual tests · previous 252 closes · SPY trend at signal · next opens")
    print(f"Pair-years · {len(folds)} · " + " · ".join(f"{k} {v}" for k, v in sorted(counts.items())))
    print(f"Missing bars {sum(doc['missing'].values())} · signals {sum(f['signals'] for f in folds)}"
          f" · unresolved {sum(bool(f['unresolved']) for f in folds)}"
          f" · halts {sum(bool(f['halt']) for f in folds)}")
    print(f"Engle–Granger lag 0 · 5% screen below {ps.CRITICAL:.3f} · unadjusted for multiple tests")
    print("SPY sessions · " + " · ".join(f"{k} {doc['regime_sessions'].get(k, 0)}"
                                         for k in ("rising", "falling", "mixed")))
    if eligible:
        rows = [("Pair", "Year", "Hedge", "EG", "Half-life", "Closed", "Halt")]
        for f in eligible:
            m = f["model"]
            rows.append((f["pair"], f["year"], f"{m['beta']:.3f}", fmt(m["tau"]),
                         f"{m['half_life']:.1f}", len(f["trades"]), (f["halt"] or {}).get("reason", "—")))
        aligned(rows)
    print("\nMean bp per closed trade on initial gross exposure · 5 bp/leg/side · 5% funding · 3% borrow")
    rows = [("Group", "Trades", "Dates", "W/L/F", "Gross", "Net", "2× net", "Worst net")]
    for name, s in doc["groups"].items():
        rows.append((name, s["trades"], s["dates"], f"{s['wins']}/{s['losses']}/{s['flat']}",
                     fmt(s["gross"]), fmt(s["net"]), fmt(s["stressed"]), fmt(s["worst"])))
    aligned(rows)
    exits = Counter(t["reason"] for f in folds for t in f["trades"])
    print("Exits · " + (" · ".join(f"{k} {v}" for k, v in sorted(exits.items())) or "none"))
    if doc["best_pair_by_sum"]:
        without = doc["without_best"]
        print(f"Without best pair by total net bp ({doc['best_pair_by_sum']}) · {without['trades']} trades"
              f" · mean {fmt(without['net'])} bp · 2× {fmt(without['stressed'])} bp")
    print("Dates count signal dates. 2× doubles costs. A dash means no estimate. Groups overlap.")
    print("Revised adjusted prices, assumed borrow and fills. Exploratory only. No portfolio return.")


def audit_terminal(doc):
    audit = doc["audit"]
    print(f"AEGIS {doc['version']} · Pairs audit · 2021–25 · adjusted SIP · fixed annual fits")
    print("EG = failed Engle–Granger screen. Hedge = nonpositive hedge. Each fit counts once.")
    rows = [("Year", "Fits", "EG", "Hedge", "Other", "Eligible", "Signals", "Halts", "Unknown", "Closed")]
    for year, block in audit["annual"].items():
        s = block["statuses"]
        eg, hedge, ok = (s.get(k, 0) for k in ("failed EG", "nonpositive hedge", "eligible"))
        rows.append((year, block["fits"], eg, hedge, block["fits"]-eg-hedge-ok, ok,
                     block["signals"], block["halts"], block["unresolved"], doc["groups"][str(year)]["trades"]))
    aligned(rows)
    print("\nFlat = free to consider entry. Ready = also inside ±2 at the previous close.")
    rows = [("SPY", "Sessions", "Flat pair-days", "Ready pair-days", "Ready dates", "Signals", "Closed")]
    for label, s in audit["opportunity"].items():
        rows.append((label, s["sessions"], s["flat_pair_days"], s["ready_pair_days"],
                     s["ready_dates"], s["signals"], doc["groups"][label]["trades"]))
    aligned(rows)
    print("\nMean bp per closed trade on initial gross exposure · 2× doubles all assumed costs")
    rows = [("Exit", "Trades", "W/L/F", "Gross", "Net", "2× net", "Worst net")]
    for name, s in {"All": doc["groups"]["All"], **audit["exits"]}.items():
        rows.append((name, s["trades"], f"{s['wins']}/{s['losses']}/{s['flat']}",
                     fmt(s["gross"]), fmt(s["net"]), fmt(s["stressed"]), fmt(s["worst"])))
    aligned(rows)
    for field, item in audit["omissions"].items():
        if item["best"] is not None:
            name = "signal date" if field == "signal" else "year"
            rest = item["remaining"]
            print(f"Without best {name} by total net bp ({item['best']}) · {rest['trades']} trades"
                  f" · mean {fmt(rest['net'])} bp · 2× {fmt(rest['stressed'])} bp")
    print("A dash means no estimate. Exit groups are known only after entry. Exploratory, no portfolio return.")


def main(argv=None, *, root=snapshots.ROOT, now=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--refresh", action="store_true", help="Pin missing adjusted history with Alpaca paper keys")
    mode.add_argument("--audit", action="store_true", help="Inspect annual selection, opportunities and exits offline")
    mode.add_argument("--plan", action="store_true", help="Show the fixed research design without reading data")
    parser.add_argument("--format", choices=("text", "json"), default="text")
    args = parser.parse_args(argv)
    if args.plan:
        plan = dict(start=str(START), end=str(END), test_years=YEARS, pairs=PAIRS, benchmark="SPY",
                    adjustment="all", feed="sip", prior_sessions=ps.LOOKBACK)
        print(json.dumps(plan, indent=None if args.format == "json" else 2))
        return 0
    try:
        doc = report(*history(root, args.refresh, now or datetime.now(timezone.utc)), audit=args.audit)
        if args.format == "json":
            print(json.dumps(doc, allow_nan=False, separators=(",", ":")))
        elif args.audit:
            audit_terminal(doc)
        else:
            terminal(doc)
    except KeyboardInterrupt:
        print("Interrupted. Resume with --refresh.", file=sys.stderr)
        return 130
    except (OSError, sqlite3.Error, KeyError, TypeError, ValueError, ArithmeticError) as exc:
        print("Pairs study stopped.", ascii(str(exc)), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

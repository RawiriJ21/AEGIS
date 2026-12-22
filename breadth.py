"""Fixed historical stock panels. Offline except for explicit --refresh."""
import argparse
from datetime import date, datetime, timezone
from functools import cache
import json
import os
import sqlite3
import sys

import archive
import breadth_audit
import breakout_measure
import execution_costs
import intraday
import intraday_study
import market
import matched_study
import premarket
import risk_study
import sessions
import setup_study
import snapshots
import splits
from study_output import aligned, _signed

VERSION = "0.7.3"
DISCOVERY = ("2023-02-01", "2024-05-01", "2025-08-01")
RESERVE = ("2026-04-01",)
COSTS = execution_costs.assumptions(4, 3)


def window(start):
    i = sessions.DAYS.index(date.fromisoformat(start))
    return sessions.DAYS[i-30], sessions.DAYS[i:i+20]


def panels(reserve):
    labels = ("Original", "New A", "New B", "Reserve" if reserve else "New C")
    groups = {label: archive.PANELS[label] for label in labels}
    groups["Pooled"] = tuple(s for group in groups.values() for s in group)
    return groups


def private_folder(root, start, refresh):
    base = root / "breadth-v1"
    for folder in (root, base, base / start):
        if refresh:
            folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        if not folder.is_dir():
            raise ValueError("Missing breadth snapshots. Run with --refresh first.")
        if folder.is_symlink() or folder.stat().st_uid != os.getuid() or folder.stat().st_mode & 0o077:
            raise ValueError("Expected an owner-only study directory")
    return base / start


def replay_window(folder, start, groups, clock, credentials, *, audit=False):
    refresh = credentials is not None

    def pin(source, build):
        existing = snapshots.unique_id(source, folder, initialize=refresh)
        if existing is not None:
            return existing
        if not refresh:
            raise ValueError("Missing study input. Resume with --refresh.")
        key = credentials()
        try:
            return snapshots.save(build(key), folder)
        except ValueError as exc:
            raise ValueError(f"{start} · {source} · {exc}") from None

    warmup, days = window(start)
    stocks = list(groups["Pooled"])
    symbols = ["SPY", *stocks]
    number = pin(archive.SOURCE, lambda key: archive.collect(symbols, warmup, days[-1], clock(), "sip", key))
    history = archive.History(snapshots.load(archive.SOURCE, number, folder)[1])
    if (history["symbols"] != symbols or history["feed"] != "sip"
            or history["start"] != str(warmup) or history.end != days[-1]):
        raise ValueError("Daily archive does not match the fixed study")
    sr = pin(f"alpaca-splits:{number}", lambda key: splits.collect(number, history, clock(), key))
    actions = splits.load(folder, sr, number, history, clock())
    pins = dict(archive=number, started=history["started"], splits=sr, requested=actions["requested"], sessions=[])
    results = {label: [] for label in groups}
    for index, day in enumerate(days, 1):
        a = pin(premarket.source(number, day), lambda key: premarket.collect(
            number, history, day, clock(), stocks, key, batch=True))
        pre = premarket.load(folder, a, number, history, day, clock())
        b = pin(intraday.source(number, day), lambda key: intraday.collect(
            number, history, day, clock(), stocks, key, batch=True))
        regular = intraday.load(folder, b, number, day)
        now = clock()
        expected = intraday.validate(regular, number, history, day, now)
        if list(pre["observations"]) != stocks or list(regular["bars"]) != stocks:
            raise ValueError("Minute selection does not match the fixed stock panels")
        pins["sessions"].append(dict(session=str(day), premarket=a, intraday=b,
                                     premarket_captured=pre["captured"], intraday_captured=regular["captured"]))
        for label, names in groups.items():
            result = intraday_study.replay_loaded(
                number, history, day, names, now, actions, COSTS, pre, regular, expected,
                compare_opens=audit, setups=True, risk=True)
            if audit:
                breadth_audit.attach(result, regular, COSTS)
            results[label].append(result)
        if refresh and index % 5 == 0:
            print(f"{start} · {index}/{len(days)} sessions checked", file=sys.stderr, flush=True)
    return pins, results


def summarize(days):
    setup = setup_study.summarize(days)
    base = next(r for r in setup["summary"] if r["rule"] == "exit_30")
    audit = risk_study.summarize(days)
    stocks = audit["stocks"]
    best = max(stocks, key=lambda s: stocks[s]["sum_r"], default=None)
    return dict(sessions=len(days), partial=sum(d["partial"] for d in days),
                candidates=setup["candidates"], price_conflicts=setup["price_conflicts"],
                incomplete=setup["incomplete"], control=base, risk=audit, best_stock=best,
                without_best_r=stocks[best]["without_r"] if best else None)


def attribution(days, groups):
    """Partition the actual pooled shortlist, preserving the original rank decisions."""
    result = {}
    for label, names in groups.items():
        if label == "Pooled":
            continue
        selected = [dict(session=d["session"], rows=[r for r in d["rows"] if r["symbol"] in names])
                    for d in days]
        audit = risk_study.summarize(selected)
        result[label] = dict(candidates=sum(len(d["rows"]) for d in selected),
                             unknown=audit["unresolved"], no_entry=audit["no_entry"],
                             trades=len(audit["trades"]), sum_r=audit["all_r"],
                             dates=len({t["session"] for t in audit["trades"]}),
                             stocks=list(audit["stocks"]))
    return result


def study(root, reserve, refresh, clock, *, audit=False, matched=False, ex_tech=False, tech_audit=False, measure=False):
    if measure and (audit or matched or ex_tech or tech_audit or reserve or refresh):
        raise ValueError("Measurement requires offline discovery snapshots and no other comparison")
    if tech_audit and (audit or matched or ex_tech):
        raise ValueError("Choose a single comparison")
    audit = audit or matched or tech_audit
    if audit and (reserve or refresh):
        raise ValueError("Audit requires offline discovery snapshots")
    groups = panels(reserve)
    comparison = None
    if tech_audit:
        groups = {"Pooled": groups["Pooled"]}
        comparison = breadth_audit.tech_evidence
    if ex_tech:
        comparison = breadth_audit.tech_comparison
        if refresh or reserve or audit:
            raise ValueError("Tech comparison requires offline discovery snapshots only")
        pooled = groups["Pooled"]
        groups = dict(Pooled=pooled, Reranked=tuple(s for s in pooled if s not in breadth_audit.TECH_PROXY))
    starts = RESERVE if reserve else DISCOVERY
    totals = {label: [] for label in groups}
    windows = []
    credentials = cache(market.paper_credentials) if refresh else None
    for start in starts:
        folder = private_folder(root, start, refresh)
        if refresh:
            print(f"Checking {start} · raw SIP · 24 stocks", file=sys.stderr, flush=True)
            # Reserve a writer in a separate database while pinning the four input types.
            with snapshots.database(folder, True) as lock:
                lock.execute("BEGIN IMMEDIATE")
                pins, results = replay_window(folder, start, groups, clock, credentials)
        else:
            pins, results = replay_window(folder, start, groups, clock, None, audit=audit)
        for label, days in results.items():
            totals[label].extend(days)
        if comparison:
            windows.append(dict(start=start, end=results["Pooled"][-1]["session"], pins=pins,
                                comparison=comparison(results)))
            continue
        windows.append(dict(start=start, end=results["Pooled"][-1]["session"], pins=pins,
                            scores={k: summarize(v) for k, v in results.items()}))
        if audit:
            windows[-1]["audit"] = breadth_audit.audit(results, matched=matched)
        if measure:
            windows[-1]["measure"] = breakout_measure.measure(results["Pooled"], COSTS)
    if comparison:
        labels = (dict(schema="aegis.tech-audit.v1", proxy=breadth_audit.TECH_PROXY) if tech_audit else
                  dict(schema="aegis.breadth-tech.v1", excluded=breadth_audit.TECH_PROXY))
        return dict(**labels, version=VERSION, groups=groups, costs=COSTS, feed="sip",
                    hold_minutes=setup_study.HOLD, windows=windows, total=comparison(totals))
    doc = dict(schema="aegis.breadth.v1", version=VERSION, reserve=reserve, groups=groups,
               costs=COSTS, feed="sip", hold_minutes=setup_study.HOLD, windows=windows,
               pooled_by_group=attribution(totals["Pooled"], groups),
               totals={k: summarize(v) for k, v in totals.items()})
    if audit:
        doc["audit"] = breadth_audit.audit(totals, matched=matched)
    if measure:
        doc["measure"] = breakout_measure.measure(totals["Pooled"], COSTS)
    return doc


def terminal(doc):
    total = doc["totals"]
    n = total["Pooled"]["sessions"]
    status = "PARTIAL" if any(s["partial"] for s in total.values()) else "COMPLETE"
    stage = "Reserve" if doc["reserve"] else "Discovery"
    print(f"AEGIS {doc['version']} · {stage} · {n} sessions × 24 stocks · {status}")
    print("Raw SIP · strict first break · next open · 30m cap · 4 bp spread + 3 bp slippage per side")
    for label, names in doc["groups"].items():
        if label != "Pooled":
            print(f"{label} · {', '.join(names)}")
    print("Pooled ranks all 24 again. It overlaps the four panels. Never add their results together.")
    print("Partial counts sessions. Unknown outcomes and no entries have no R. Names counts traded stocks.")
    blocks = [(w["start"] + " to " + w["end"], w["scores"]) for w in doc["windows"]]
    if len(blocks) > 1:
        blocks.append(("All discovery dates", total))
    for title, scores in blocks:
        print("\n" + title)
        rows = [("Group", "Partial", "Cands", "No entry", "Unknown", "Trades", "Names", "W/L/F", "Sum R", "Mean R", "2× mean")]
        for label, s in scores.items():
            b = s["control"]
            rows.append((label, s["partial"], s["candidates"], b["skipped"], b["unresolved"], b["modelled"],
                         len(s["risk"]["stocks"]), f"{b['positive']}/{b['negative']}/{b['flat']}",
                         _signed(b["sum_net_r"]), _signed(b["mean_net_r"]), _signed(b["mean_double_cost_r"])))
        aligned(rows)
    print("\nAll dates · net sums without 09:30 breaks or the best stock separately · paired ATR14 cap")
    rows = [("Group", "Conflicts", "Gaps", "Ex 09:30", "Best", "Ex best", "Pairs", "Tighter", "Cap ΔR", "2× ΔR")]
    for label, s in total.items():
        r = s["risk"]
        rows.append((label, s["price_conflicts"], s["incomplete"], _signed(r["without_opening_r"]),
                     s["best_stock"] or "—", _signed(s["without_best_r"]), r["pairs"], r["tightened"],
                     _signed(r["delta_r"]), _signed(r["double_delta_r"])))
    aligned(rows)
    print("\nInside the pooled shortlist · all dates")
    rows = [("Group", "Cands", "No entry", "Unknown", "Trades", "Trade days", "Sum R", "Traded stocks")]
    for label, s in doc["pooled_by_group"].items():
        rows.append((label, s["candidates"], s["no_entry"], s["unknown"], s["trades"], s["dates"],
                     _signed(s["sum_r"]), ", ".join(s["stocks"]) or "—"))
    aligned(rows)
    print("Gaps count candidates with missing minutes. 2× doubles costs. A dash means no estimate.")
    print("Hand-picked historical sample. Treat inspected dates as exploratory. Summed R ignores overlap and capital limits.")


def main(argv=None, *, root=snapshots.ROOT, now=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--refresh", action="store_true", help="Download missing inputs with Alpaca paper credentials")
    mode.add_argument("--audit", action="store_true", help="Audit ranking and opening conflicts offline on discovery dates")
    mode.add_argument("--tech-audit", action="store_true", help="Match tech and other picks offline and audit unknowns")
    mode.add_argument("--ex-tech", action="store_true", help="Audit tech dependence offline, with and without reranking")
    mode.add_argument("--matched", action="store_true", help="Compare same-day, same-direction trades offline")
    mode.add_argument("--measure", action="store_true", help="Show corrected entry status and a one-cent spread stress offline")
    mode.add_argument("--plan", action="store_true", help="Print dates and stocks without reading data")
    parser.add_argument("--reserve", action="store_true", help="Run only the separate 2026 study")
    parser.add_argument("--format", choices=("text", "json"), default="text")
    args = parser.parse_args(argv)
    if args.plan:
        for start in RESERVE if args.reserve else DISCOVERY:
            warmup, days = window(start)
            print(f"{start} to {days[-1]} · {len(days)} sessions · daily history from {warmup}")
        for label, names in panels(args.reserve).items():
            if label != "Pooled":
                print(f"{label} · {', '.join(names)}")
        return 0
    try:
        doc = study(root, args.reserve, args.refresh, lambda: now or datetime.now(timezone.utc),
                    audit=args.audit, matched=args.matched, ex_tech=args.ex_tech, tech_audit=args.tech_audit,
                    measure=args.measure)
    except KeyboardInterrupt:
        print("Interrupted. Resume with the same --refresh command.", file=sys.stderr)
        return 130
    except (ValueError, OSError, sqlite3.Error, KeyError, TypeError, OverflowError) as exc:
        print("Breadth study stopped.", ascii(str(exc)), file=sys.stderr)
        return 1
    if args.format == "json":
        print(json.dumps(doc, allow_nan=False, separators=(",", ":")))
    elif args.measure:
        breakout_measure.terminal(doc)
    elif args.tech_audit:
        breadth_audit.evidence_terminal(doc)
    elif args.ex_tech:
        breadth_audit.tech_terminal(doc)
    elif args.matched:
        matched_study.terminal(doc)
    elif args.audit:
        breadth_audit.terminal(doc)
    else:
        terminal(doc)
    return 0


if __name__ == "__main__":
    sys.exit(main())

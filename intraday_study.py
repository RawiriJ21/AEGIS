"""Fixed-rule comparisons on pinned, retrospective premarket and regular-session snapshots."""
from collections import defaultdict
from datetime import datetime, timezone
import json
import re
import sys

import archive
import day_review
import execution_costs
import intraday
import minute_review
import premarket
import screening
import sessions
import snapshots
import splits
import study_output
import watchlist
from swing.scoring import regime

RULES = {"immediate": 0, "confirm_close": 0, "wait_5": 5, "wait_15": 15, "wait_30": 30}


def pins(value, days):
    pairs = value.split(",")
    if len(pairs) != len(days) or any(not re.fullmatch(r"[1-9][0-9]{0,17}:[1-9][0-9]{0,17}", p) for p in pairs):
        raise ValueError(f"Supply {len(days)} ordered premarket:intraday ID pairs, one per US session")
    return [tuple(p.split(":")) for p in pairs]


def compare(row, bars, expected, costs):
    outcomes = {}
    for rule, wait in RULES.items():
        seq = minute_review.sequence(row, bars, expected, wait=wait, confirm_close=rule == "confirm_close")
        model = execution_costs.simulate(dict(row, sequence=seq), bars, costs)
        outcomes[rule] = dict(sequence=seq, execution=model)
    return dict(row, outcomes=outcomes)


def replay(number, history, day, pair, stocks, root, now, split_run, costs):
    pre = premarket.load(root, pair[0], number, history, day, now)
    regular = intraday.load(root, pair[1], number, day)
    expected = intraday.validate(regular, number, history, day, now)
    selection = ",".join(stocks)
    previous = sessions.DAYS[sessions.DAYS.index(day)-1]
    prior = screening.build_report(number, history, now, previous, selection + ",SPY", details=True)
    spy = next(r for r in prior["rows"] if r["symbol"] == "SPY")
    morning = watchlist.morning(str(day), True, prior, pre, split_run)
    evening = screening.build_report(number, history, now, day, selection, details=True)
    review = day_review.compare(morning, evening, pre["run"])
    rows = [compare(r, regular["bars"].get(r["symbol"]), expected, costs) for r in review["rows"]]
    coverage = {o["symbol"]: o["status"] for o in morning["observations"]}
    partial = (any(s in ("outside query", "no bars", "stale or sparse", "review prices or split",
                         "large move under review", "split on file") for s in coverage.values())
               or any(out["execution"]["status"] == "unresolved" or out["sequence"]["bars"] < expected
                      for r in rows for out in r["outcomes"].values()))
    return dict(session=str(day), start=regular["start"], expected=expected, partial=partial,
                spy_regime=regime(spy), spy_as_of=str(previous),
                premarket=pre["run"], intraday=regular["run"], premarket_captured=pre["captured"],
                intraday_captured=regular["captured"], coverage=coverage, reviewed=review["reviewed"], rows=rows)


def summarize(rows, rule):
    models = [r["outcomes"][rule]["execution"] for r in rows]
    done = [m for m in models if m["status"] == "modelled"]
    unresolved = sum(m["status"] == "unresolved" for m in models)
    net = [m["net_r"] for m in done]
    return dict(rule=rule, candidates=len(models), modelled=len(done), unresolved=unresolved,
                skipped=len(models)-unresolved-len(done), retraced=sum(not m["beyond_trigger_at_entry"] for m in done),
                positive=sum(m["net_usd"] > 0 for m in done), negative=sum(m["net_usd"] < 0 for m in done),
                flat=sum(m["net_usd"] == 0 for m in done),
                mean_net_r=round(sum(net)/len(net), 6) if net else None,
                sum_net_r=round(sum(net), 6) if net else None)


def sensitivity(groups, rule):
    """Remove a whole date or symbol, including every loss alongside its gains."""
    totals = {}
    for key, rows in sorted(groups.items()):
        models = [row["outcomes"][rule]["execution"] for row in rows]
        net = [m["net_r"] for m in models if m["status"] == "modelled"]
        if net:
            totals[key] = (len(net), round(sum(net), 6))
    if not totals:
        return dict(groups=0, best=None, remaining=0, mean_without_best=None)
    best = max(totals, key=lambda k: totals[k][1])
    others = [value for key, value in totals.items() if key != best]
    count = sum(n for n, _ in others)
    return dict(groups=len(totals), best=best, remaining=count,
                mean_without_best=round(sum(net for _, net in others)/count, 6) if count else None)


def period(days):
    rows = [r for d in days for r in d["rows"]]
    by_date = {d["session"]: d["rows"] for d in days}
    by_symbol = defaultdict(list)
    by_side = {"long": [], "short": []}
    by_regime = defaultdict(list)
    for day in days:
        by_regime[day["spy_regime"]].append(day)
        for row in day["rows"]:
            by_symbol[row["symbol"]].append(row)
            by_side[row["side"]].append(row)

    def summaries(items):
        return [summarize(items, rule) for rule in RULES]

    summary = summaries(rows)
    for entry in summary:
        entry["dates"] = sensitivity(by_date, entry["rule"])
        entry["symbols"] = sensitivity(by_symbol, entry["rule"])
    return dict(start=days[0]["session"], end=days[-1]["session"], sessions=len(days),
                empty_sessions=sum(not d["rows"] for d in days),
                partial_sessions=sum(d["partial"] for d in days), candidates=len(rows), summary=summary,
                sides={k: summaries(v) for k, v in by_side.items()},
                regimes={k: dict(sessions=len(group), summary=summaries([r for d in group for r in d["rows"]]))
                         for k, group in sorted(by_regime.items())})


def refresh(root, number, history, days, stocks, excluded, now, paper, fmt):
    saved = []
    for day in days:
        stamp = now or datetime.now(timezone.utc)
        pre = premarket.collect(number, history, day, stamp, stocks, paper)
        pre["captured"] = (now or datetime.now(timezone.utc)).isoformat()
        regular = intraday.collect(number, history, day, stamp, stocks, paper)
        regular["captured"] = (now or datetime.now(timezone.utc)).isoformat()
        a = snapshots.save(pre, root)
        b = snapshots.save(regular, root)
        saved.append(dict(session=str(day), premarket=a, intraday=b))
        print(f"{day} ET · saved premarket:intraday {a}:{b}", file=sys.stderr)
    if fmt == "json":
        print(json.dumps(dict(archive=number, symbols=stocks, excluded=excluded, runs=saved)))
    else:
        print(",".join(f"{r['premarket']}:{r['intraday']}" for r in saved))
    return 0


def run(args, root, now, costs, credentials):
    clock = now or datetime.now(timezone.utc)
    number, raw = snapshots.load(archive.SOURCE, args.archive, root)
    history = archive.History(raw)
    names = screening.select(history, args.symbols) if args.symbols is not None else history["symbols"]
    excluded = screening.select(history, args.exclude) if args.exclude is not None else []
    stocks = [s for s in names if history.universe[s] == "stock"]
    if not set(excluded) <= set(stocks):
        raise ValueError("Only selected archived stocks can be excluded")
    stocks = [s for s in stocks if s not in excluded]
    days = [d for d in sessions.DAYS if args.start <= d <= args.end]
    if (not stocks or not set(names) <= set(history["symbols"]) or not days
            or str(args.start) < history["start"] or str(args.end) > history["end"]
            or len(history.through("SPY", days[0])) < 22):
        raise ValueError("Select archived stocks and sessions inside this archive with 21 prior US sessions")
    if args.action == "intraday-range-refresh":
        if len(days) > 20:
            raise ValueError("Refresh at most 20 US sessions at a time")
        for day in days:
            intraday.window(history, day, clock, stocks)
            premarket.window(history, day, clock, stocks)
        return refresh(root, number, history, days, stocks, excluded, now, credentials(), args.format)

    if args.holdout is not None and args.holdout not in days[1:]:
        raise ValueError("Choose a holdout US session in range with at least one earlier study session")
    pairs = pins(args.pairs, days)
    split_run = splits.load(root, args.splits, number, history, clock) if args.splits else None
    results = []
    for day, pair in zip(days, pairs, strict=True):
        try:
            results.append(replay(number, history, day, pair, stocks, root, clock, split_run, costs))
        except ValueError as exc:
            raise ValueError(f"{day} pair {pair[0]}:{pair[1]} · {exc}") from None
    doc = dict(schema="aegis.intraday-study.v1", version="0.6.8", archive=number, feed=history["feed"],
               symbols=stocks, excluded=excluded, splits=split_run["run"] if split_run else None, retrospective=True,
               status="PARTIAL" if any(d["partial"] for d in results) else "COMPLETE",
               costs=costs, days=results)
    if args.holdout:
        cut = days.index(args.holdout)
        doc.update(schema="aegis.intraday-holdout.v1", holdout=str(args.holdout),
                   periods=dict(in_sample=period(results[:cut]), holdout=period(results[cut:])))
    else:
        doc["summary"] = [summarize([r for d in results for r in d["rows"]], rule) for rule in RULES]
    if args.format == "json":
        print(json.dumps(doc, allow_nan=False, separators=(",", ":")))
    else:
        study_output.render(doc, args.details, args.format == "html")
    return 2 if doc["status"] == "PARTIAL" else 0

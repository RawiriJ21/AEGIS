"""Fixed-rule comparisons on pinned, retrospective premarket and regular-session snapshots."""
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
    prior = screening.build_report(number, history, now, previous, selection, details=True)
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
                premarket=pre["run"], intraday=regular["run"], premarket_captured=pre["captured"],
                intraday_captured=regular["captured"], coverage=coverage, reviewed=review["reviewed"], rows=rows)


def summarize(days, rule):
    models = [r["outcomes"][rule]["execution"] for day in days for r in day["rows"]]
    done = [m for m in models if m["status"] == "modelled"]
    unresolved = sum(m["status"] == "unresolved" for m in models)
    net = [m["net_r"] for m in done]
    return dict(rule=rule, candidates=len(models), modelled=len(done), unresolved=unresolved,
                skipped=len(models)-unresolved-len(done), retraced=sum(not m["beyond_trigger_at_entry"] for m in done),
                positive=sum(m["net_usd"] > 0 for m in done), negative=sum(m["net_usd"] < 0 for m in done),
                flat=sum(m["net_usd"] == 0 for m in done),
                mean_net_r=round(sum(net)/len(net), 6) if net else None,
                sum_net_r=round(sum(net), 6) if net else None)


def refresh(root, number, history, days, stocks, now, paper, fmt):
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
        print(json.dumps(dict(archive=number, symbols=stocks, runs=saved)))
    else:
        print(",".join(f"{r['premarket']}:{r['intraday']}" for r in saved))
    return 0


def run(args, root, now, costs, credentials):
    clock = now or datetime.now(timezone.utc)
    number, raw = snapshots.load(archive.SOURCE, args.archive, root)
    history = archive.History(raw)
    names = screening.select(history, args.symbols) if args.symbols is not None else history["symbols"]
    stocks = [s for s in names if history.universe[s] == "stock"]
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
        return refresh(root, number, history, days, stocks, now, credentials(), args.format)

    pairs = pins(args.pairs, days)
    split_run = splits.load(root, args.splits, number, history, clock) if args.splits else None
    results = []
    for day, pair in zip(days, pairs, strict=True):
        try:
            results.append(replay(number, history, day, pair, stocks, root, clock, split_run, costs))
        except ValueError as exc:
            raise ValueError(f"{day} pair {pair[0]}:{pair[1]} · {exc}") from None
    doc = dict(schema="aegis.intraday-study.v1", version="0.6.7", archive=number, feed=history["feed"],
               symbols=stocks, splits=split_run["run"] if split_run else None, retrospective=True,
               status="PARTIAL" if any(d["partial"] for d in results) else "COMPLETE",
               costs=costs, days=results, summary=[summarize(results, rule) for rule in RULES])
    if args.format == "json":
        print(json.dumps(doc, allow_nan=False, separators=(",", ":")))
    else:
        study_output.render(doc, args.details, args.format == "html")
    return 2 if doc["status"] == "PARTIAL" else 0

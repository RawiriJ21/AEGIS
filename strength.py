"""Offline audit of prior relative strength on simultaneous daily channel signals."""
import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone
from fractions import Fraction
import json
import sqlite3
from statistics import fmean
import sys

import pair_study as ps
import pairs
from pairs import fmt
import regimes
import snapshots
import strength_concentration
from study_output import aligned

LOOKBACK = 20


def rank(side, names, prior, closes):
    """Use only the 21 consecutive closes before the signal. Compare exact ratios."""
    if len(prior) != LOOKBACK + 1:
        return None
    ratios = {}
    for name in ["SPY", *names]:
        book = closes[name]
        if any(day not in book for day in prior):
            return None
        ratios[name] = Fraction(book[prior[-1]], book[prior[0]])
    spy = ratios.pop("SPY")
    sign = 1 if side == "long" else -1
    scores = {name: sign * 10000 * (value - spy) for name, value in ratios.items()}
    best = max(scores.values())
    return dict(start=prior[0], end=prior[-1], scores_bp={n: float(x) for n, x in scores.items()},
                selected=[n for n, x in scores.items() if x == best])


def compare(series, events):
    """Keep the original channel reservations. Rank before considering any exit."""
    closes = {n: {str(b.session): b.close for b in bars} for n, bars in series.items()}
    days = list(closes["SPY"])
    index = {d: i for i, d in enumerate(days)}
    batches = defaultdict(dict)
    for event in events:
        batches[event["signal"], event["side"]][event["symbol"]] = event
    results = []
    for (day, side), batch in sorted(batches.items()):
        names = sorted(batch)
        row = dict(signal=day, side=side, names=names)
        results.append(row)
        if len(names) == 1:
            row["status"] = "single"
            continue
        i = index[day]
        choice = rank(side, names, days[max(0, i-LOOKBACK-1):i], closes)
        if choice is None:
            row["status"] = "missing_history"
            continue
        row.update(choice)
        selected = choice["selected"]
        if len(selected) == len(names):
            row["status"] = "all_tied"
            continue
        unknown = {n: batch[n]["unknown"] for n in names if "unknown" in batch[n]}
        if unknown:
            row.update(status="unknown", unknown=unknown)
            continue
        row["status"] = "scored"
        for field in ("net_bp", "stressed_bp"):
            values = {n: batch[n]["stock"][field] for n in names}
            top = fmean(values[n] for n in selected)
            baseline = fmean(values.values())
            row[field] = dict(top=top, baseline=baseline, delta=top-baseline, by_name=values)
    return results


def summary(rows, position):
    counts = Counter(row["status"] for row in rows)
    scored = [row for row in rows if row["status"] == "scored"]
    result = dict(dates=len(rows), **{k: counts[k] for k in
                  ("single", "missing_history", "all_tied", "unknown", "scored")})
    for field in ("net_bp", "stressed_bp"):
        delta = {r["signal"]: r[field]["delta"] for r in scored}
        result[field] = dict(top=fmean(r[field]["top"] for r in scored) if scored else None,
                             baseline=fmean(r[field]["baseline"] for r in scored) if scored else None,
                             delta=regimes.estimate(delta, position))
    return result


def checks(primary, years):
    """Only consider a new validation sample when every unrounded check passes."""
    delta = primary["net_bp"]["delta"]
    top = primary["stressed_bp"]["top"]
    return {"eight blocks": delta["blocks"] >= regimes.MIN_BLOCKS,
            "two years": sum(s["scored"] > 0 for s in years.values()) >= 2,
            "positive lower bound": delta["low"] is not None and delta["low"] > 0,
            "positive 2× Top": top is not None and top > 0}


def report(number, data):
    # Use the original SPY labels without fitting any pairs.
    _, labels = ps.study(data.series, (), pairs.YEARS)
    dates = regimes.groups(data.series["SPY"], labels)
    position = {str(day): i for i, day in enumerate(sorted(labels))}
    events, missing = regimes.channel(data.series, labels)
    rows = compare(data.series, events)
    groups = {label: {side: summary([r for r in rows if r["side"] == side and r["signal"] in days],
                                   position) for side in ("long", "short")}
              for label, days in dates.items()}
    primary = [r for r in rows if r["signal"] in dates["falling"] and r["side"] == "long"]
    years = {str(y): summary([r for r in primary if r["signal"].startswith(str(y))], position)
             for y in pairs.YEARS}
    return dict(schema="aegis.strength.v1", archive=number, captured=data["started"],
                symbols=list(data.series), feed="sip", adjustment="all", years=pairs.YEARS,
                rules=dict(lookback=LOOKBACK, channel=regimes.CHANNEL, hold=regimes.HOLD,
                           side_bp=ps.SIDE_BP, funding=ps.FUNDING, borrow=ps.BORROW,
                           block=regimes.BLOCK, min_blocks=regimes.MIN_BLOCKS),
                dates={k: sorted(v) for k, v in dates.items()}, missing_checks=missing,
                groups=groups, falling_long_years=years, comparisons=rows,
                falling_long_checks=checks(groups["falling"]["long"], years))


def terminal(doc):
    print(f"AEGIS · Relative strength v1 · adjusted SIP · archive {doc['archive']} · 2021–25")
    print(f"Prior {LOOKBACK} sessions vs SPY through yesterday · strongest long or weakest short")
    print(f"Channel signals · next open for {regimes.HOLD} sessions · {sum(doc['missing_checks'].values())} unavailable checks")
    print(f"{ps.SIDE_BP:g} bp per side · {ps.FUNDING:.0%} funding · {ps.BORROW:.0%} borrow · 2× doubles all costs")
    print("Dates split into single, missing history, all tied, unknown outcome and scored.")
    print("Net bp per scored date · All = same-side signals · Δ = Top less All · 95% approximate for Δ")
    rows = [("SPY", "Side", "Dates", "Single", "Gap", "Tied", "Unk", "Scored", "Blocks",
             "Top", "All", "Δ", "95%", "2× Top", "2× Δ")]

    def add(label, side, s):
        net, stress = s["net_bp"], s["stressed_bp"]
        d = net["delta"]
        span = "—" if d["low"] is None else f"{d['low']:+.1f} to {d['high']:+.1f}"
        rows.append((label, side, s["dates"], s["single"], s["missing_history"], s["all_tied"],
                     s["unknown"], s["scored"], d["blocks"], fmt(net["top"]), fmt(net["baseline"]),
                     fmt(d["mean"]), span, fmt(stress["top"]), fmt(stress["delta"]["mean"])))

    for label, sides in doc["groups"].items():
        for side, sample in sides.items():
            add(label, side, sample)
    aligned(rows)
    print("\nFalling SPY · longs by signal year")
    rows = [("Year", *rows[0][1:])]
    for year, sample in doc["falling_long_years"].items():
        add(year, "long", sample)
    aligned(rows)
    print(f"No range below {regimes.MIN_BLOCKS} occupied {regimes.BLOCK}-session blocks. DD20 overlaps trends.")
    failed = [name for name, passed in doc["falling_long_checks"].items() if not passed]
    if failed:
        print("Falling longs · park · unmet checks · " + ", ".join(failed))
    else:
        print("Falling longs · consider fresh validation only")
    print("Exploratory · hand-picked survivors, revised prices, assumed fills and borrow. No portfolio return.")


def main(argv=None, *, root=snapshots.ROOT, now=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--format", choices=("text", "json"), default="text")
    parser.add_argument("--concentration", action="store_true",
                        help="Measure dependence on one year, stock or run of overlapping holds")
    args = parser.parse_args(argv)
    try:
        doc = report(*pairs.history(root, False, now or datetime.now(timezone.utc)))
        if args.concentration:
            doc["concentration"] = strength_concentration.audit(doc)
        if args.format == "json":
            print(json.dumps(doc, allow_nan=False, separators=(",", ":")))
        elif args.concentration:
            strength_concentration.terminal(doc)
        else:
            terminal(doc)
    except (OSError, sqlite3.Error, KeyError, TypeError, ValueError, ArithmeticError) as exc:
        print("Strength audit stopped.", ascii(str(exc)), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

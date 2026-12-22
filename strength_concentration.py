"""Descriptive omissions on frozen, scored relative-strength comparisons."""
from collections import defaultdict
from statistics import fmean

from pairs import fmt
from study_output import aligned


def means(rows):
    result = dict(dates=len(rows))
    for field in ("net_bp", "stressed_bp"):
        result[field] = {k: fmean(r[field][k] for r in rows) if rows else None
                         for k in ("top", "baseline", "delta")}
    return result


def omissions(rows, position, hold):
    """Remove whole dates. A symbol can affect either allocation, even as a peer."""
    groups = {key: defaultdict(set) for key in ("year", "symbol", "run")}
    previous = None
    for row in sorted(rows, key=lambda r: r["signal"]):
        day = row["signal"]
        groups["year"][day[:4]].add(day)
        for name in row["names"]:
            groups["symbol"][name].add(day)
        # The holding intervals are [t+1, t+1+hold). Sharing only an open is fine.
        if previous is None or position[day] - position[previous] >= hold:
            start = day
        groups["run"][start].add(day)
        previous = day

    result = dict(full=means(rows))
    for key, excluded in groups.items():
        result[key] = {label: dict(removed=sorted(days),
                                   remaining=means([r for r in rows if r["signal"] not in days]))
                       for label, days in sorted(excluded.items())}
    return result


def audit(doc):
    """Use the full test calendar, including days without any signals."""
    calendar = sorted(set().union(*doc["dates"].values()))
    position = {day: i for i, day in enumerate(calendar)}
    scored = defaultdict(list)
    for row in doc["comparisons"]:
        if row["status"] == "scored":
            scored[row["side"]].append(row)
    result = {}
    for label, dates in doc["dates"].items():
        bucket = set(dates)
        result[label] = {
            side: omissions([r for r in scored[side] if r["signal"] in bucket],
                            position, doc["rules"]["hold"])
            for side in doc["groups"][label]}
    return result


def span(items):
    values = [item["remaining"]["net_bp"]["delta"] for item in items.values()
              if item["remaining"]["dates"]]
    if not values:
        return "—"
    return f"{fmt(min(values))} to {fmt(max(values))}"


def terminal(doc):
    print(f"AEGIS · Strength concentration · archive {doc['archive']} · adjusted SIP · 2021–25")
    print("Δ = Top less All, mean net bp per scored date. Ranges omit one group at a time.")
    print("Symbol removes every date containing that name. Run joins overlapping holds within a row.")
    rows = [("SPY", "Side", "Dates", "Runs", "Δ", "Omit year", "Omit symbol", "Omit run")]
    for label, sides in doc["concentration"].items():
        for side, group in sides.items():
            full = group["full"]
            rows.append((label, side, full["dates"], len(group["run"]), fmt(full["net_bp"]["delta"]),
                         span(group["year"]), span(group["symbol"]), span(group["run"])))
    aligned(rows)
    print("\nFalling SPY · longs · whole signal years removed separately")
    rows = [("Omit", "Removed", "Left", "Top", "All", "Δ", "2× Top", "2× Δ")]
    for year, details in doc["concentration"]["falling"]["long"]["year"].items():
        left = details["remaining"]
        net, stress = left["net_bp"], left["stressed_bp"]
        rows.append((year, len(details["removed"]), left["dates"], fmt(net["top"]),
                     fmt(net["baseline"]), fmt(net["delta"]), fmt(stress["top"]), fmt(stress["delta"])))
    if len(rows) > 1:
        aligned(rows)
    else:
        print("No scored dates.")
    for key in ("symbol", "run"):
        group = doc["concentration"]["falling"]["long"]
        full = group["full"]["net_bp"]["delta"]
        valid = [(label, item["remaining"]) for label, item in group[key].items()
                 if item["remaining"]["dates"]]
        if valid:
            label, left = max(valid, key=lambda x: abs(x[1]["net_bp"]["delta"] - full))
            print(f"Largest Δ change by {key} · omit {label} · {left['dates']} left"
                  f" · remaining Δ {fmt(left['net_bp']['delta'])} bp")
    print("Empty remainders excluded from ranges · — means no estimate · DD20 overlaps trends.")
    print("Descriptive only. Runs can remain dependent. Original decision unchanged.")

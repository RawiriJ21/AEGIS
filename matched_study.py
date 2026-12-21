"""Compare modelled 30-minute outcomes within date and direction. No new signals."""
from collections import Counter, defaultdict
from statistics import fmean

from study_output import aligned, _signed


def _trades(index, alternate):
    counts = Counter()
    trades = {}
    for key, row in index.items():
        model = row["opening_30"] if alternate and "opening_30" in row else row["setups"]["exit_30"]
        counts[model["status"]] += 1
        if model["status"] == "modelled":
            trades[key] = (row["side"], model["net_r"],
                           (model["net_usd"]-model["costs_usd"])/model["risk_usd"])
    return trades, dict(candidates=len(index), trades=len(trades), unknown=counts["unresolved"],
                        no_entry=counts["no_entry"])


def _cells(trades, omit=None):
    result = defaultdict(list)
    for (day, symbol), (side, net, double) in trades.items():
        if symbol != omit:
            result[day, side].append((symbol, net, double))
    return result


def _compare(kept, dropped, omit=None):
    left, right = _cells(kept, omit), _cells(dropped, omit)
    days = defaultdict(list)
    for day, side in sorted(left.keys() & right.keys()):
        a, b = left[day, side], right[day, side]
        days[day].append(dict(side=side, pooled_names=sorted(x[0] for x in a),
                              dropped_names=sorted(x[0] for x in b),
                              pooled=fmean(x[1] for x in a), dropped=fmean(x[1] for x in b),
                              pooled_2x=fmean(x[2] for x in a), dropped_2x=fmean(x[2] for x in b)))
    daily = []
    for day, cells in days.items():
        means = {key: fmean(c[key] for c in cells) for key in ("pooled", "dropped", "pooled_2x", "dropped_2x")}
        daily.append(dict(session=day, cells=cells, **means,
                          delta=round(means["pooled"]-means["dropped"], 12),
                          delta_2x=round(means["pooled_2x"]-means["dropped_2x"], 12)))
    return daily


def _summary(daily):
    def mean(field):
        return round(fmean(d[field] for d in daily), 6) if daily else None

    cells = [c for d in daily for c in d["cells"]]
    return dict(days=len(daily), cells=len(cells), pooled_n=sum(len(c["pooled_names"]) for c in cells),
                dropped_n=sum(len(c["dropped_names"]) for c in cells),
                ahead=sum(d["delta"] > 0 for d in daily), behind=sum(d["delta"] < 0 for d in daily),
                tied=sum(d["delta"] == 0 for d in daily), pooled=mean("pooled"), dropped=mean("dropped"),
                delta=mean("delta"), pooled_2x=mean("pooled_2x"), dropped_2x=mean("dropped_2x"),
                delta_2x=mean("delta_2x"))


def evaluate(pooled, dropped, alternate=False):
    """One vote per matched date, then remove each date or ticker separately."""
    kept, a = _trades(pooled, alternate)
    rest, b = _trades(dropped, alternate)
    daily = _compare(kept, rest)
    omitted_dates = {d["session"]: _summary([x for x in daily if x != d]) for d in daily}
    names = {s for d in daily for c in d["cells"] for field in ("pooled_names", "dropped_names") for s in c[field]}
    omitted_stocks = {s: _summary(_compare(kept, rest, s)) for s in sorted(names)}
    return dict(pooled=a, dropped=b, daily=daily, summary=_summary(daily),
                omit_date=omitted_dates, omit_stock=omitted_stocks)


def _span(results):
    values = [v["delta"] for v in results.values() if v["days"]]
    if not values:
        return "—"
    span = f"{_signed(min(values))} to {_signed(max(values))}"
    if len(values) < len(results):
        span += f" ({len(results)-len(values)} empty)"
    return span


def terminal(doc):
    stats = doc["totals"]["Pooled"]
    print(f"AEGIS {doc['version']} · Matched ranking · {stats['sessions']} discovery dates · {stats['partial']} partial")
    print("Strict first break · next open · 30m · 4 bp spread + 3 bp slippage per side")
    print("Match trades on US date and direction. Average directions within date, then weight dates equally.")
    print("P/D = pooled/dropped trade counts · Δ = pooled minus dropped mean net R · 2× doubles costs.")
    blocks = [(w["start"], w["audit"]) for w in doc["windows"]] + [("All", doc["audit"])]
    for key, label in (("strict", "Strict"), ("exploratory", "Exploratory · same opening checks on both groups")):
        m = doc["audit"]["matched"][key]
        print("\n" + label)
        for group in ("pooled", "dropped"):
            counts = m[group]
            print(f"{group.title()} · {counts['candidates']} candidates · {counts['no_entry']} no entry · "
                  f"{counts['unknown']} unknown · {counts['trades']} trades before matching")
        rows = [("Window", "Days", "P/D", "Ahead/Tie/Behind", "Pool R", "Drop R", "ΔR", "2× Pool", "2× ΔR")]
        for window, block in blocks:
            r = block["matched"][key]["summary"]
            rows.append((window, r["days"], f"{r['pooled_n']}/{r['dropped_n']}",
                         f"{r['ahead']}/{r['tied']}/{r['behind']}",
                         *(_signed(r[f]) for f in ("pooled", "dropped", "delta", "pooled_2x", "delta_2x"))))
        aligned(rows)
        print(f"Omit one date · ΔR {_span(m['omit_date'])} · omit one stock · ΔR {_span(m['omit_stock'])}")
        best = doc["audit"]["pooled"]["best"]
        if best in m["omit_stock"]:
            r = m["omit_stock"][best]
            print(f"Without {best} · {r['days']} matched days · pool {_signed(r['pooled'])}R · Δ {_signed(r['delta'])}R")
        elif best:
            print(f"{best} has no matched trades in this comparison.")
    print("\nThe two samples overlap. A dash means no estimate. Positive Δ can occur when both groups lose.")
    print("Inspected dates only. Unmatched trades, skips and unknowns receive no weight.")


def contrast(left, right, *, alternate=False):
    """Same date/side weights as ranking, with neutral labels for two disjoint cohorts."""
    if left.keys() & right.keys():
        raise ValueError("Matched cohorts must be disjoint")
    daily = _compare(_trades(left, alternate)[0], _trades(right, alternate)[0])
    s = _summary(daily)
    return dict(days=s["days"], cells=s["cells"], dates=[d["session"] for d in daily],
                left_n=s["pooled_n"], right_n=s["dropped_n"], ahead=s["ahead"],
                tied=s["tied"], behind=s["behind"], left=s["pooled"], right=s["dropped"],
                delta=s["delta"], left_2x=s["pooled_2x"], right_2x=s["dropped_2x"], delta_2x=s["delta_2x"])

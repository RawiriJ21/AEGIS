"""Offline diagnostics of the fixed discovery shortlist. No reranking or new trade rules."""
from collections import Counter, defaultdict
from math import fsum

import matched_study
import setup_study
from study_output import aligned, _signed


def attach(day, regular, costs):
    """Evaluate only the already guarded opening comparison on the original 30m horizon."""
    for row in day["rows"]:
        check = row.get("open_check")
        if check and check["status"] == "replayed":
            alternate = dict(row, outcomes=check["outcomes"])
            bars = regular["bars"][row["symbol"]]
            row["opening_30"] = setup_study.evaluate(alternate, bars, costs)["exit_30"]


def _index(days):
    result = {}
    for day in days:
        for row in day["rows"]:
            key = day["session"], row["symbol"]
            if key in result:
                raise ValueError("Duplicate stock and date in panel audit")
            result[key] = row
    return result


def _score(index, alternate=False):
    stocks = defaultdict(list)
    dates = set()
    gross, costs, net, stressed = [], [], [], []
    counts = Counter()
    for (day, ticker), row in index.items():
        m = row["opening_30"] if alternate and "opening_30" in row else row["setups"]["exit_30"]
        counts[m["status"]] += 1
        if m["status"] != "modelled":
            continue
        dates.add(day)
        stocks[ticker].append(m["net_r"])
        net.append(m["net_r"])
        gross.append(m["gross_usd"]/m["risk_usd"])
        stressed.append((m["net_usd"]-m["costs_usd"])/m["risk_usd"])
        costs.append(m["costs_usd"]/m["risk_usd"])
    best = max(sorted(stocks), key=lambda s: round(fsum(stocks[s]), 6), default=None)
    rest = [r for s in stocks if s != best for r in stocks[s]]
    n = len(net)
    return dict(candidates=len(index), no_entry=counts["no_entry"], unknown=counts["unresolved"],
                trades=n, days=len(dates), names=len(stocks), wins=sum(r > 0 for r in net),
                gross_r=round(fsum(gross), 6) if n else None, cost_r=round(fsum(costs), 6) if n else None,
                sum_r=round(fsum(net), 6) if n else None, mean_r=round(fsum(net)/n, 6) if n else None,
                double_mean_r=round(fsum(stressed)/n, 6) if n else None,
                best=best, without_best_r=round(fsum(rest), 6) if rest else None)


def _reason(row):
    seq = row["outcomes"]["immediate"]["sequence"]
    if seq["status"] != "price_conflict":
        return row["setups"]["exit_30"]["reason"]
    check = row.get("open_check")
    if check and check["status"] == "replayed":
        return "Open checks passed"
    reason = (check or seq)["reason"]
    if reason.startswith("Observed minute range"):
        return "Minute range outside daily range"
    return reason


def audit(groups, *, matched=False):
    """Prove that the pooled rows are a subset before measuring the dropped candidates."""
    pooled = _index(groups["Pooled"])
    panels = _index(day for name, days in groups.items() if name != "Pooled" for day in days)
    for key, row in pooled.items():
        if key not in panels or panels[key] != row:
            raise ValueError("Pooled candidate differs from independent panel replay")
    dropped = {k: r for k, r in panels.items() if k not in pooled}
    unknown = []
    added = {}
    conflicts = 0
    for (day, symbol), row in pooled.items():
        if row["setups"]["exit_30"]["status"] != "unresolved":
            continue
        seq = row["outcomes"]["immediate"]["sequence"]
        conflicts += seq["status"] == "price_conflict"
        check = row.get("open_check", {})
        item = dict(session=day, symbol=symbol, side=row["side"], strict=seq["status"],
                    reason=_reason(row), daily_open=row.get("open"), minute_open=check.get("minute_open"))
        if "opening_30" in row:
            item["exploratory"] = row["opening_30"]
            added[day, symbol] = row
        unknown.append(item)
    extra = {}
    if matched:
        extra["matched"] = dict(strict=matched_study.evaluate(pooled, dropped),
                                exploratory=matched_study.evaluate(pooled, dropped, alternate=True))
    return dict(**extra, pooled=_score(pooled), dropped=_score(dropped),
                exploratory=_score(pooled, True), rechecked=_score(added, True),
                price_conflicts=conflicts, unknown=unknown,
                reasons=dict(Counter(x["reason"] for x in unknown)),
                coverage=dict(Counter(status for d in groups["Pooled"] for status in d["coverage"].values())))


def terminal(doc):
    totals = doc["audit"]
    count = doc["totals"]["Pooled"]
    print(f"AEGIS {doc['version']} · Discovery audit · {count['sessions']} sessions · {count['partial']} partial")
    print("Strict first break · next open · 30m · 4 bp spread + 3 bp slippage per side")
    print("Dropped = panel candidates left out of the pooled ranking. Both use identical rules.")
    rows = [("Window", "Selection", "Cands", "Skip", "Unknown", "Trades", "Days", "Sum R", "Mean R", "2× mean")]
    for label, block in [(w["start"], w["audit"]) for w in doc["windows"]] + [("All", totals)]:
        for group in ("pooled", "dropped"):
            v = block[group]
            rows.append((label, group, v["candidates"], v["no_entry"], v["unknown"], v["trades"],
                         v["days"], _signed(v["sum_r"]), _signed(v["mean_r"]), _signed(v["double_mean_r"])))
    aligned(rows)
    print("\nPooled strict unknowns ·", len(totals["unknown"]), "including", totals["price_conflicts"], "price conflicts")
    for reason, n in sorted(totals["reasons"].items()):
        print(f"{n:4}  {reason}")
    print("Premarket stock-sessions · " + " · ".join(f"{k} {v}" for k, v in sorted(totals["coverage"].items())))
    print("\nOpening comparison · exploratory includes strict and rechecked. Do not add rows.")
    rows = [("Selection", "Cands", "Skip", "Unknown", "Trades", "Gross R", "Cost R", "Net R", "Best", "Ex best")]
    for name in ("pooled", "rechecked", "exploratory"):
        v = totals[name]
        rows.append(("Strict" if name == "pooled" else name.title(), v["candidates"], v["no_entry"],
                     v["unknown"], v["trades"], _signed(v["gross_r"]), _signed(v["cost_r"]),
                     _signed(v["sum_r"]), v["best"] or "—", _signed(v["without_best_r"])))
    aligned(rows)
    print("Rechecks require complete minutes, both opens inside the first bar and matching level checks.")
    print("A dash means no estimate. Inspected dates only. Sums ignore position overlap and capital limits.")

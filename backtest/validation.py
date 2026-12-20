"""Descriptive checks only. Never change signals, position sizes or execution."""
from collections import Counter, defaultdict
from itertools import combinations, pairwise
from math import sqrt
from statistics import StatisticsError, correlation, stdev

from history import is_gap
from sessions import DAYS


def returns(prices, days):
    bars = [prices.get(d) for d in days]
    if len(bars) != 21 or not all(bars) or any(is_gap(a, b) for a, b in pairwise(bars)):
        return None
    return [b.close / a.close - 1 for a, b in pairwise(bars)]


def conditions(benchmark, regimes):
    """SPY observations known through each signal close, including warm-up history."""
    spy = {bar.session: bar for bar in benchmark}
    result = {}
    for day, regime in regimes.items():
        i = DAYS.index(day)
        changes = returns(spy, DAYS[i-20:i+1])
        volatility = trend = "unknown"
        if changes:
            vol = stdev(changes) * sqrt(252)
            volatility = "low" if vol < .15 else "high" if vol >= .25 else "medium"
            start = spy[DAYS[i-20]].close
            move = (spy[day].close - start) * 100
            trend = "sideways" if abs(move) <= 2 * start else "up" if move > 0 else "down"
        result[str(day)] = dict(year=str(day.year), regime=regime, trend=trend, volatility=volatility)
    return result


def exposure(rows, history, days):
    """Count concurrent daily positions and measure each pair once, before first overlap."""
    held = defaultdict(list)
    index = {str(d): i for i, d in enumerate(days)}
    for n, row in enumerate(rows):
        if not row["entry_day"]:
            continue
        last = row["exit_day"] or row.get("blocked_on") or str(days[-1])
        for day in days[index[row["entry_day"]]:index[last]+1]:
            held[day].append(n)
    seen = set()
    unknown = high = 0
    strongest = None
    for day in sorted(held):
        for pair in combinations(held[day], 2):
            if pair in seen:
                continue
            seen.add(pair)
            a, b = (rows[n]["symbol"] for n in pair)
            i = DAYS.index(day)
            prior = DAYS[i-21:i]
            x, y = returns(history[a], prior), returns(history[b], prior)
            if not x or not y:
                unknown += 1
                continue
            try:
                rho = correlation(x, y)
            except StatisticsError:
                unknown += 1
                continue
            high += rho >= .7
            if strongest is None or rho > strongest["rho"]:
                strongest = dict(day=str(day), symbols=[a, b], rho=rho)
    if strongest:
        strongest["rho"] = round(strongest["rho"], 6)
    return dict(peak_positions=max(map(len, held.values()), default=0),
                concurrent_sessions=sum(len(v) >= 2 for v in held.values()),
                pairs=len(seen), highly_correlated=high, unknown=unknown, highest=strongest)


def validation(rows, history, days, labels):
    closed = [r for r in rows if r["net_r"] is not None]
    groups = {}
    for field in ("year", "regime", "trend", "volatility"):
        counts = Counter(label[field] for label in labels.values())
        values = defaultdict(list)
        for row in closed:
            values[labels[row["signal_day"]][field]].append(row["net_r"])
        groups[field] = {k: dict(sessions=n, closed=len(values[k]),
                                net_r=round(float(sum(values[k])), 6) if values[k] else None,
                                mean_net_r=round(float(sum(values[k])/len(values[k])), 6) if values[k] else None)
                         for k, n in sorted(counts.items())}
    gross = sum(r["gross_r"] for r in closed)
    net = sum(r["net_r"] for r in closed)
    return dict(gross_r=round(float(gross), 6) if closed else None,
                costs_r=round(float(gross-net), 6) if closed else None,
                net_r=round(float(net), 6) if closed else None,
                groups=groups, exposure=exposure(rows, history, days))

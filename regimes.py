"""Offline market regime comparisons using the pinned pairs discovery archive."""
import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone
import json
from math import fsum, sqrt
import sqlite3
from statistics import NormalDist, fmean
import sys

import pair_study as ps
import pairs
from pairs import fmt
import snapshots
from study_output import aligned

CHANNEL, HOLD = 20, 5
TRENDS = ("falling", "mixed", "rising")
DEEP = "DD20"
MONEY = ("gross_bp", "net_bp", "stressed_bp")
# Signals inside one block of sessions count as one independent observation for the error range.
BLOCK, MIN_BLOCKS = 20, 8


def groups(spy, regimes):
    """DD20 overlaps the trend buckets. The peak starts at the archive's first close."""
    result = {label: {str(d) for d, trend in regimes.items() if trend == label} for label in TRENDS}
    result[DEEP] = set()
    peak = 0
    for bar in spy:
        peak = max(peak, bar.close)
        if bar.session in regimes and 5*bar.close <= 4*peak:
            result[DEEP].add(str(bar.session))
    return result


def single(side, entry, exit_price, days):
    ratio = exit_price/entry
    gross = (1 if side == "long" else -1) * 10000*(ratio-1)
    execution = ps.SIDE_BP*(1+ratio)
    carry = 10000*(ps.FUNDING if side == "long" else ps.BORROW)*days/365
    cost = execution+carry
    return dict(entry_price=entry, exit_price=exit_price, execution_bp=execution, carry_bp=carry,
                gross_bp=gross, net_bp=gross-cost, stressed_bp=gross-2*cost)


def hedged(side, stock, entry, exit_price, days):
    """Add an equal-dollar SPY position on the other side. Both legs pay. Bp of the stock leg."""
    leg = single("short" if side == "long" else "long", entry, exit_price, days)
    return {k: stock[k]+leg[k] for k in MONEY}


def basket(side, books, first, last, days):
    """Every stock with complete holding bars, equal weight, whether or not it signalled."""
    legs = [single(side, book[first].opening, book[last].opening, days)
            for book in books.values() if None not in book[first:last+1]]
    return dict({k: fmean(leg[k] for leg in legs) for k in MONEY}, members=len(legs))


def channel(series, regimes):
    """One event at a time per name. Fixed SPY calendar even when a stock is missing."""
    spy = series["SPY"]
    events, missing = [], Counter()
    books = {}
    for name, bars in series.items():
        if name != "SPY":
            index = {b.session: b for b in bars}
            books[name] = [index.get(b.session) for b in spy]
    baskets = {}
    for name, stock in books.items():
        free = 0
        for i, bar in enumerate(stock):
            day = spy[i].session
            if day not in regimes or i < free:
                continue
            prior = stock[max(0, i-CHANNEL):i]
            if bar is None or len(prior) != CHANNEL or None in prior:
                missing[name] += 1
                continue
            low, high = min(x.low for x in prior), max(x.high for x in prior)
            if low <= bar.close <= high:
                continue
            side = "short" if bar.close < low else "long"
            first, free = i+1, i+1+HOLD
            event = dict(symbol=name, signal=str(day), regime=regimes[day], side=side,
                         close=bar.close, low=low, high=high)
            events.append(event)
            if free >= len(spy):
                event["unknown"] = "archive end"
                continue
            event.update(entry=str(spy[first].session), exit=str(spy[free].session))
            if None in stock[first:free+1]:
                event["unknown"] = "missing stock bar"
                continue
            days = (spy[free].session-spy[first].session).days
            event.update(stock=single(side, stock[first].opening, stock[free].opening, days),
                         spy=single(side, spy[first].opening, spy[free].opening, days))
            if (i, side) not in baskets:
                baskets[i, side] = basket(side, books, first, free, days)
            event.update(basket=baskets[i, side],
                         hedged=hedged(side, event["stock"], spy[first].opening, spy[free].opening, days))
    return events, missing


def stats(events):
    by_day = defaultdict(list)
    closed = [t for t in events if "unknown" not in t]
    for t in closed:
        by_day[t["signal"]].append(t)
    def mean(asset, key):
        if by_day:
            return fmean(fmean(t[asset][key] for t in batch) for batch in by_day.values())
    net, spy = mean("stock", "net_bp"), mean("spy", "net_bp")
    stressed, control = mean("stock", "stressed_bp"), mean("spy", "stressed_bp")
    return dict(signals=len(events), unknown=len(events)-len(closed), trades=len(closed),
                dates=len(by_day), names=len({t["symbol"] for t in closed}),
                gross=mean("stock", "gross_bp"), net=net, spy=spy, stressed=stressed,
                delta=net-spy if closed else None, stressed_delta=stressed-control if closed else None,
                worst=min((t["stock"]["net_bp"] for t in closed), default=None))


def quantile(df, p=0.975):
    """Student t from the normal, Cornish-Fisher to third order. Within 0.2% from five df."""
    z = NormalDist().inv_cdf(p)
    return (z + (z**3+z)/(4*df) + (5*z**5+16*z**3+3*z)/(96*df**2)
            + (3*z**7+19*z**5+17*z**3-15*z)/(384*df**3))


def estimate(values, position):
    """Mean over signal dates with a 95% range that treats each calendar block as one observation."""
    if not values:
        return dict(mean=None, low=None, high=None, blocks=0)
    mean = fmean(values.values())
    totals = defaultdict(list)
    for day, value in values.items():
        totals[position[day]//BLOCK].append(value-mean)
    n = len(totals)
    if n < MIN_BLOCKS:
        return dict(mean=mean, low=None, high=None, blocks=n)
    error = sqrt(n/(n-1)*fsum(fsum(x)**2 for x in totals.values()))/len(values)
    width = quantile(n-1)*error
    return dict(mean=mean, low=mean-width, high=mean+width, blocks=n)


def controls(events, position):
    """Is it the market, the stock list or the selection? Same events and weights as stats."""
    by_day = defaultdict(list)
    for t in events:
        if "unknown" not in t:
            by_day[t["signal"]].append(t)
    def daily(asset, key):
        return {day: fmean(t[asset][key] for t in batch) for day, batch in by_day.items()}
    def less(other):
        stock, control = daily("stock", "net_bp"), daily(other, "net_bp")
        return estimate({day: stock[day]-control[day] for day in stock}, position)
    return dict(basket=estimate(daily("basket", "net_bp"), position)["mean"],
                members=min((t["basket"]["members"] for batch in by_day.values() for t in batch), default=None),
                selection=less("basket"), delta=less("spy"),
                hedged=estimate(daily("hedged", "net_bp"), position),
                hedged_stressed=estimate(daily("hedged", "stressed_bp"), position),
                unknown=Counter(t["unknown"] for t in events if "unknown" in t))


def omissions(events):
    """Reweight the remaining dates after each removal. Keep empty results visible."""
    result = {}
    for field in ("symbol", "signal", "year"):
        def group(t):
            return t["signal"][:4] if field == "year" else t[field]
        keys = sorted({group(t) for t in events if "unknown" not in t})
        result[field] = {k: stats([t for t in events if group(t) != k]) for k in keys}
    return result


def pair_results(folds, checks, buckets):
    trades = [dict(t, pair=f["pair"]) for f in folds for t in f["trades"]]
    pending = [f["unresolved"] for f in folds if f["unresolved"]]
    counts = Counter(fit["model"]["status"] for f in folds for fit in f.get("fits", [f]))
    sections = {}
    for label, dates in buckets.items():
        ready = {str(day) for day, inside in checks if inside and str(day) in dates}
        closed = [t for t in trades if t["signal"] in dates]
        sections[label] = dict(pairs.summary(closed), ready=len(ready),
                               unknown=sum(t["signal"] in dates for t in pending))
    return dict(fits=counts, halts=sum(bool(f["halt"]) for f in folds), groups=sections, folds=folds)


def report(number, data):
    annual, quarterly = [], []
    baseline, regimes = ps.study(data.series, pairs.PAIRS, pairs.YEARS, checks=annual)
    updated, _ = ps.study(data.series, pairs.PAIRS, pairs.YEARS, checks=quarterly, quarterly=True)
    buckets = groups(data.series["SPY"], regimes)
    events, missing = channel(data.series, regimes)
    samples = {label: {side: stats([t for t in events if t["side"] == side and t["signal"] in dates])
                       for side in ("short", "long")} for label, dates in buckets.items()}
    position = {str(day): i for i, day in enumerate(sorted(regimes))}
    fair = {label: {side: controls([t for t in events if t["side"] == side and t["signal"] in dates], position)
                    for side in ("short", "long")} for label, dates in buckets.items()}
    shorts = [t for t in events if t["regime"] == "falling" and t["side"] == "short"]
    years = {str(y): dict(stats([t for t in shorts if t["signal"].startswith(str(y))]),
                          sessions=sum(d.year == y and trend == "falling" for d, trend in regimes.items()))
             for y in pairs.YEARS}
    return dict(schema="aegis.regimes.v1", version="0.7.3", archive=number, captured=data["started"],
                feed="sip", adjustment="all", symbols=pairs.SYMBOLS, years=pairs.YEARS,
                start=str(pairs.START), end=str(pairs.END), units="adjusted cents, returns in bp",
                rules=dict(channel=CHANNEL, hold=HOLD, side_bp=ps.SIDE_BP, funding=ps.FUNDING,
                           borrow=ps.BORROW, lookback=ps.LOOKBACK, critical=ps.CRITICAL,
                           entry=ps.ENTRY, stop=ps.BREAK, convergence=ps.EXIT, max_hold=ps.MAX_HOLD,
                           error_block=BLOCK, minimum_blocks=MIN_BLOCKS),
                dates={k: sorted(v) for k, v in buckets.items()},
                missing_bars={s: len(data.series["SPY"])-len(rows) for s, rows in data.series.items()},
                pairs=dict(annual=pair_results(baseline, annual, buckets),
                           quarterly=pair_results(updated, quarterly, buckets)),
                channel=dict(groups=samples, controls=fair, falling_short_years=years, missing_checks=missing,
                             falling_short_omissions=omissions(shorts), events=events))


def fairer(controls):
    def span(e):
        return "—" if e["low"] is None else f"{e['low']:+.0f} to {e['high']:+.0f}"
    print("\nFairer controls · same events and date weights · mean net bp with approximate 95% range")
    print("Basket uses stocks with complete holding bars · Min N = smallest basket in the row")
    print("Pick = stock less basket · Hedged = stock plus opposite SPY, both pay costs · bp per stock leg")
    rows = [("SPY", "Side", "Blocks", "Min N", "Basket", "Pick", "95%", "Δ SPY", "95%", "Hedged", "95%", "2× hedged")]
    unknown = Counter()
    for label, sides in controls.items():
        for side, c in sides.items():
            if label != DEEP:
                unknown.update(c["unknown"])
            rows.append((label, side, c["hedged"]["blocks"], c["members"] or "—", fmt(c["basket"]),
                         fmt(c["selection"]["mean"]), span(c["selection"]), fmt(c["delta"]["mean"]), span(c["delta"]),
                         fmt(c["hedged"]["mean"]), span(c["hedged"]), fmt(c["hedged_stressed"]["mean"])))
    aligned(rows)
    print(f"Blocks = {BLOCK}-session periods with a closed signal. No range below {MIN_BLOCKS}. Ranges are not adjusted for reading many rows.")
    print(f"Unknown · {unknown['archive end']} run past the archive end · {unknown['missing stock bar']} missing bars")


def terminal(doc):
    print(f"AEGIS {doc['version']} · Market regimes · 2021–25 · adjusted SIP · archive {doc['archive']}")
    print("Signal close vs sloping SPY SMA200 · DD20 overlaps trends (≥20% below peak close since Jan 2020)")
    print(f"Missing bars {sum(doc['missing_bars'].values())} · 5 bp per side · 5% funding · 3% borrow · 2× doubles costs")
    print("\nPairs · same 252-close screen · ready dates across six pairs · mean bp per closed trade")
    rows = [("Refit", "SPY", "Sessions", "Ready", "Unknown", "Closed", "Dates", "Net", "2× net", "Worst")]
    for mode, sample in doc["pairs"].items():
        counts = sample["fits"]
        print(f"{mode} · eligible {counts.get('eligible', 0)}/{sum(counts.values())} scheduled fits"
              f" · {sample['halts']} pair-year halts")
        for label, s in sample["groups"].items():
            rows.append((mode, label, len(doc["dates"][label]), s["ready"], s["unknown"], s["trades"],
                         s["dates"], fmt(s["net"]), fmt(s["stressed"]), fmt(s["worst"])))
    aligned(rows)
    print("Overlapping fits, unadjusted for multiple tests. A stop still halts the pair for the year.")
    audit = doc["channel"]
    print(f"\nDaily channel · 12 stocks · prior 20 highs/lows · next open for 5 sessions"
          f" · {sum(audit['missing_checks'].values())} unavailable checks")
    print("Mean bp by signal date · Δ vs same-side SPY over the same dates · Worst is one stock event")
    def header(label):
        return (label, "Side", "Sessions", "Unknown", "Closed", "Dates", "Names", "Net", "SPY bp", "Δ",
             "2× net", "2× Δ", "Worst")
    def row(label, side, n, s):
        return (label, side, n, s["unknown"], s["trades"], s["dates"], s["names"], fmt(s["net"]),
                fmt(s["spy"]), fmt(s["delta"]), fmt(s["stressed"]), fmt(s["stressed_delta"]), fmt(s["worst"]))
    rows = [header("SPY")]
    for label, values in audit["groups"].items():
        for side, s in values.items():
            rows.append(row(label, side, len(doc["dates"][label]), s))
    aligned(rows)
    fairer(audit["controls"])
    print("\nFalling SPY · shorts by signal year")
    rows = [header("Year")]
    for year, s in audit["falling_short_years"].items():
        rows.append(row(year, "short", s["sessions"], s))
    aligned(rows)
    for field, tests in audit["falling_short_omissions"].items():
        field = "signal date" if field == "signal" else field
        valid = [s for s in tests.values() if s["dates"]]
        if valid:
            def span(key):
                values = [s[key] for s in valid]
                return f"{fmt(min(values))} to {fmt(max(values))}"
            print(f"Omit one {field} · {len(valid)}/{len(tests)} estimable · net {span('net')} · Δ {span('delta')} bp")
        else:
            print(f"Omit one {field} · no estimate")
    print("A dash means no estimate. Positive Δ can accompany a loss. SPY is not beta matched.")
    print("Exploratory sample, survivor bias, revised prices, assumed fills and borrow. Overlapping events, no portfolio return.")


def main(argv=None, *, root=snapshots.ROOT, now=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--format", choices=("text", "json"), default="text")
    args = parser.parse_args(argv)
    try:
        doc = report(*pairs.history(root, False, now or datetime.now(timezone.utc)))
        if args.format == "json":
            print(json.dumps(doc, allow_nan=False, separators=(",", ":")))
        else:
            terminal(doc)
    except (OSError, sqlite3.Error, KeyError, TypeError, ValueError, ArithmeticError) as exc:
        print("Regime study stopped.", ascii(str(exc)), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

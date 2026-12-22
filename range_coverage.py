"""Check the regime report's 95% ranges on generated markets with no edge. Offline, no archive."""
import argparse
from collections import defaultdict
from datetime import date
from math import exp
from multiprocessing import Pool
import random
from statistics import fmean, median

from aegis import Bar
import pair_study as ps
import regimes
import sessions
from study_output import aligned

DAYS = tuple(d for d in sessions.DAYS if date(2020, 1, 1) <= d <= date(2025, 12, 31))
# Daily volatilities. Market, two styles, ten sectors, one stock. All log drifts cancel, so
# every price is a fair game and every stock has a market beta of one.
MARKET, STYLE, SECTOR, OWN = 0.011, 0.005, 0.006, 0.013
STYLES, SECTORS = 2, 10
WINDOW = 60


def volatility(rng):
    """Persistent multiplier with mean near one."""
    shocks = [rng.gauss(0, 0.12) for _ in range(len(DAYS)+WINDOW)]
    total, path = sum(shocks[:WINDOW]), []
    for i in range(len(DAYS)):
        path.append(exp(total/WINDOW**0.5))
        total += shocks[i+WINDOW]-shocks[i]
    mean = fmean(path)
    return [v/mean for v in path]


def factor(rng, size, vol):
    return [size*v*rng.gauss(0, 1) for v in vol]


def bars(rng, moves, variance):
    """Open at the prior close. The high and low overshoot by a small random amount."""
    price, rows = 30000.0, []
    for day, move, var in zip(DAYS, moves, variance):
        opening = price
        price *= exp(move-var/2)
        o, c = max(1, round(opening)), max(1, round(price))
        high, low = max(o, c), min(o, c)
        rows.append(Bar(day, o, round(high*(1+abs(rng.gauss(0, 0.004)))),
                        max(1, round(low*(1-abs(rng.gauss(0, 0.004))))), c, 1000))
    return rows


def market(seed, stocks):
    rng = random.Random(seed)
    vol = volatility(rng)
    spy = factor(rng, MARKET, vol)
    styles = [factor(rng, STYLE, vol) for _ in range(STYLES)]
    sectors = [factor(rng, SECTOR, vol) for _ in range(SECTORS)]
    total = MARKET**2+STYLE**2+SECTOR**2+OWN**2
    series = {"SPY": bars(rng, spy, [(MARKET*v)**2 for v in vol])}
    variance = [total*v*v for v in vol]
    for k in range(stocks):
        own = factor(rng, OWN, vol)
        moves = [sum(x) for x in zip(spy, styles[k % STYLES], sectors[k % SECTORS], own)]
        series[f"S{k}"] = bars(rng, moves, variance)
    return series


def trial(job):
    """Gross results have a true mean of zero. Does each range contain it?"""
    seed, stocks = job
    series = market(seed, stocks)
    closes = [b.close for b in series["SPY"]]
    labels = {d: ps.regime(closes[i-219:i+1]) for i, d in enumerate(DAYS) if d.year > 2020}
    position = {str(d): i for i, d in enumerate(sorted(labels))}
    groups = defaultdict(lambda: defaultdict(list))
    for t in regimes.channel(series, labels)[0]:
        if "unknown" not in t:
            groups[t["regime"], t["side"]][t["signal"]].append(t)
    rows = []
    for key, days in groups.items():
        for name, value in (("hedged", lambda t: t["hedged"]["gross_bp"]),
                            ("pick", lambda t: t["stock"]["gross_bp"]-t["basket"]["gross_bp"])):
            e = regimes.estimate({d: fmean(map(value, batch)) for d, batch in days.items()}, position)
            if e["low"] is not None:
                rows.append((*key, name, e["blocks"], e["mean"], e["low"] <= 0 <= e["high"], (e["high"]-e["low"])/2))
    return rows


def run(markets, stocks, seed, workers=None):
    groups = defaultdict(list)
    jobs = [(seed*1_000_003+i, stocks) for i in range(markets)]
    with Pool(workers) as pool:
        for rows in pool.imap_unordered(trial, jobs, chunksize=max(1, min(8, markets//8))):
            for regime, side, name, *rest in rows:
                groups[name, regime, side].append(rest)
    return {key: dict(ranges=len(v), blocks=median(x[0] for x in v), mean=fmean(x[1] for x in v),
                      covered=fmean(x[2] for x in v), half_width=median(x[3] for x in v))
            for key, v in sorted(groups.items())}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--markets", type=int, default=600)
    parser.add_argument("--stocks", type=int, default=12)
    parser.add_argument("--seed", type=int, default=1)
    args = parser.parse_args(argv)
    if args.markets < 1 or args.stocks < 2:
        parser.error("Use at least one market and two stocks")
    print(f"AEGIS · Range check · {args.markets} generated markets · {args.stocks} stocks · seed {args.seed}")
    print(f"No edge by construction · {regimes.BLOCK}-session blocks · minimum {regimes.MIN_BLOCKS} · gross bp")
    rows = [("Result", "SPY", "Side", "Ranges", "Blocks", "Mean", "Contains zero", "± bp")]
    for (name, regime, side), s in run(args.markets, args.stocks, args.seed).items():
        rows.append((name, regime, side, s["ranges"], f"{s['blocks']:g}", f"{s['mean']:+.1f}",
                     f"{100*s['covered']:.1f}%", f"{s['half_width']:.0f}"))
    aligned(rows)
    print("Aim for 95%. Generated volatility is an assumption, so compare widths between runs, not with real results.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

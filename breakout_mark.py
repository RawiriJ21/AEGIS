"""Pass mark for the breakout journal. A PROPOSAL, not registered. Does a break add anything to shares that were just as strong and did not break? See BREAKOUT_PASS_MARK.md.

Each trade is held beside twenty shares of the same list with the most similar growth over the year before. Same opening, same end. Only the breakout pays costs.
PYTHONPATH=. python3.13 -B breakout_mark.py --markets 24       (invented markets: how often would each verdict be given?)
"""
import argparse
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from math import fsum, sqrt
from statistics import fmean, stdev
import sys

import breakout_lab as lab
import breakout_v2 as b2
from regimes import BLOCK, quantile

NEIGHBOURS = 20
LEAST_OPEN = 5                                               # A block of 20 sessions counts with five trades open on an ordinary day.
UNKNOWN = 0.05                                               # More trades lost from sight than this, and nothing passes.
LOOKS = (13, 26, 39, 65)                                     # Blocks. About one, two, three and five years of open trades.
LEVEL = 0.05/len(LOOKS)                                      # Shared between the looks, so that looking four times is no advantage.


def closes_of(bars, splits):
    """Closes in the dollars of the first session, so that two days compare. None stays None."""
    out, each = [], 1
    for i, b in enumerate(bars):
        each *= splits.get(i, 1)
        out.append(b and float(b[3]*each))
    return out


def differences(series, trades, splits=None):
    """[(session, stock, bp of the breakout less its neighbours, the same at doubled costs)] for every day of every trade.

    `trades` = [(stock, trade)] in any order, only those that were entered. A trade lost from sight counts until its last known close, and then as if the stop had been hit."""
    splits = splits or {}
    closes = [closes_of(b, splits.get(n, {})) for n, b in enumerate(series)]
    raw = lambda n, i, k: float(series[n][i][k])*closes[n][i]/series[n][i][3]       # Another price of that day, in the dollars of the first session.
    busy = defaultdict(set)
    for n, t in trades:
        busy[n].update(range(t["entry"], t.get("exit", t["last"])+1))
    out = []
    for n, t in trades:
        i, first, end = t["signal"], t["entry"], t.get("exit", t["last"])
        grown = lambda m: closes[m][i]/closes[m][i-b2.YEAR+1]
        ready = [m for m in range(len(series)) if m != n and first not in busy[m] and i-b2.YEAR+1 >= 0 and closes[m][i] and closes[m][i-b2.YEAR+1] and series[m][first]]
        if len(ready) < NEIGHBOURS:
            continue
        mine = grown(n)
        near = sorted(ready, key=lambda m: (abs(grown(m)-mine), m))[:NEIGHBOURS]
        start = raw(n, first, 0)
        base, before, theirs = {m: raw(m, first, 0) for m in near}, start, dict.fromkeys(near, 0.0)
        fee = t["net_bp"]-t["double_bp"] if t["status"] == "trade" else 10000*2*b2.cost(t["price"])/t["price"]
        for d in range(first, end+1):
            lost = t["status"] == "unknown" and d == end
            if lost:
                now = start*(1-float(t["risk"]/t["price"]))
            elif d == end:
                now = start*float(t["end"]/t["price"])
            else:
                now = closes[n][d]
            move, before = 10000*(now-before)/start, now
            other = 0.0
            for m in near:                                   # A neighbour without a price stands still until the next one. One that never returns ends at its last price.
                if series[m][d]:
                    at = raw(m, d, 0) if d == end and t.get("reason") == "gap through the stop" else closes[m][d]
                    other += 10000*(at/base[m]-1)-theirs[m]
                    theirs[m] = 10000*(at/base[m]-1)
            paid = (fee/2 if d == first else 0)+(fee/2 if d == end else 0)
            out.append((d, n, move-other/NEIGHBOURS-paid, move-other/NEIGHBOURS-2*paid))
    return out


def blocks(rows, column=2, without=None):
    """{block: bp for one open trade in 20 sessions}. Each block counts once, however many trades it had."""
    found = defaultdict(list)
    for r in rows:
        found[r[0]//BLOCK].append(r)
    return {b: BLOCK*fsum(r[column] for r in x if r[1] != without)/max(1, sum(r[1] != without for r in x)) for b, x in sorted(found.items()) if len(x) >= LEAST_OPEN*BLOCK}


def band(values, level=LEVEL):
    """(mean, low, high)"""
    mean = fmean(values)
    far = quantile(len(values)-1, 1-level/2)*stdev(values)/sqrt(len(values))
    return mean, mean-far, mean+far


def verdict(rows, lost, entered):
    """What may be said with these blocks. Only at one of the agreed looks, from the blocks until then."""
    whole = blocks(rows)
    look = max((x for x in LOOKS if x <= len(whole)), default=None)
    if look is None:
        return dict(says="too early", blocks=len(whole), needs=LOOKS[0])
    last = list(whole)[look-1]
    rows = [r for r in rows if r[0]//BLOCK <= last]
    kept = list(blocks(rows).values())
    mean, low, high = band(kept)
    stocks = defaultdict(float)
    for r in rows:
        stocks[r[1]] += r[2]
    best = max(stocks, key=lambda k: (stocks[k], -k))
    checks = {"range above zero": low > 0, "at doubled costs": fmean(blocks(rows, 3).values()) > 0, "without the best share": fmean(blocks(rows, 2, best).values()) > 0,
              "without the best block": fmean(sorted(kept)[:-1]) > 0, "few lost from sight": lost <= UNKNOWN*entered}
    says = "passes" if all(checks.values()) else "fails, stop" if high < 0 else "not shown, park it" if look == LOOKS[-1] else "go on"
    return dict(says=says, blocks=look, mean=mean, low=low, high=high, checks=checks)


def from_journal(events):
    """The same from the saved evenings. All eligible signals, also those for which the account had no place."""
    import breakout_journal as bj
    seen = bj.Seen(events)
    rows = [(n, t) for n, t in seen.trades(b2.V2) if "entry" in t]
    series, splits = [seen.bars[k] for k in seen.names], {n: seen.turns[k] for n, k in enumerate(seen.names)}
    return verdict(differences(series, rows, splits), sum(t["status"] == "unknown" for _, t in rows), len(rows))


# What the shares do together is a guess: 0.8% a day for a branch, 0.3% for shares with a strong year. Real sizes need real prices.
TOGETHER = (0.008, 0.003)
PLANTED = {"breaks fail, -300": (-300, -300, 0), "no edge": (0, 0, 0), "a small edge, +100": (100, 100, 0), "+200": (200, 200, 0), "+400": (400, 400, 0)}


def one(job):
    name, seed, shares, years = job
    series, market, _ = lab.invented(PLANTED[name], seed, shares, years+1, TOGETHER)
    states = [None if i < b2.YEAR-1 else s for i, s in enumerate(b2.market_states(market))]
    rows = [(n, t) for n, bars in enumerate(series) for t in b2.replay(bars, states, b2.V2) if t["status"] == "trade"]
    daily = differences(series, rows)
    first, whole = {}, blocks(daily)
    for look in LOOKS:                                       # The first verdict that ends it counts, as it would in life.
        if len(whole) < look:
            break
        last = list(whole)[look-1]
        v = verdict([r for r in daily if r[0]//BLOCK <= last], 0, len(rows))
        first[look] = v
        if v["says"] != "go on":
            break
    return name, dict(looks=first, trades=len(rows)/years, blocks=list(whole.values()), account=fmean(t["net_bp"] for _, t in rows))


def practice(markets, shares, years, first=0):
    found = defaultdict(list)
    with ProcessPoolExecutor(8) as pool:
        for name, x in pool.map(one, [(w, s, shares, years) for w in PLANTED for s in range(first, first+markets)]):
            found[name].append(x)
    print(f"AEGIS · proposed pass mark · {markets} invented markets each, {shares} shares, {years} years, seeds from {first} · no real price\n")
    print(f"{'planted after a break':24}{'trades/year':>12}{'bp in 20 days':>15}{'± one block':>13}" + "".join(f"{f'passed by {k}':>14}" for k in LOOKS)+f"{'stopped':>10}{'parked':>8}")
    for name, runs in found.items():
        values = [v for x in runs for v in x["blocks"]]
        passed = [sum(any(v["says"] == "passes" and k <= look for k, v in x["looks"].items()) for x in runs)/len(runs) for look in LOOKS]
        ends = [list(x["looks"].values())[-1]["says"] if x["looks"] else "too early" for x in runs]
        print(f"{name:24}{fmean(x['trades'] for x in runs):12.0f}{fmean(values):15.0f}{fmean(stdev(x['blocks']) for x in runs):13.0f}"+"".join(f"{100*p:13.0f}%" for p in passed)+f"{100*ends.count('fails, stop')/len(ends):9.0f}%{100*ends.count('not shown, park it')/len(ends):7.0f}%")
    return found


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--markets", type=int, default=24, choices=range(2, 501), metavar="2-500")
    parser.add_argument("--shares", type=int, default=500, choices=range(20, 1001), metavar="20-1000")
    parser.add_argument("--years", type=int, default=7, choices=range(1, 13), metavar="1-12")
    parser.add_argument("--first", type=int, default=0, help="First seed")
    args = parser.parse_args(argv)
    practice(args.markets, args.shares, args.years, args.first)
    return 0


if __name__ == "__main__":
    sys.exit(main())

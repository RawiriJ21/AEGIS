"""When does the second breakout engine pay, and what does each of its rules cost? Invented markets only, no real price. See BREAKOUT_V2.md.

PYTHONPATH=. python3.13 -B breakout_lab.py --markets 48
"""
import argparse
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from math import log, sqrt
from random import Random
from statistics import fmean, stdev
import sys

import breakout_v2 as b2

STOCKS, YEARS, PUSH = 60, 10, 60                             # The first year only prepares the levels. A planted move lasts 60 sessions.
SLOTS, RISK, MOST = 20, 0.0025, 0.05                         # The account of the lab: 20 places, 0.25% at risk in each, 5% of the money at most.
WORLDS = {                                                   # Planted bp after a new high in rising times, in falling times, and after a new low in falling times.
    "no edge": (0, 0, 0),
    "late buyers": (400, 400, 0),
    "late buyers, only in rising times": (400, -400, 0),
    "false breaks": (-300, -300, 0),
    "falls go on": (0, 0, -400),
    "falls snap back": (0, 0, 600),
}


def invented(world, seed, stocks=STOCKS, years=YEARS, together=(0, 0)):
    """([bars of each stock], [close of the market], [how much each stock moves with it]). True times are never told to the engine.

    `world` is a name, or its three planted numbers. `together` = daily size of what the shares of one of 11 branches do together, and of what all shares with a strong year do together."""
    r, days = Random(f"breakout/{world}/{seed}"), years*b2.YEAR
    rising, falling, lows = WORLDS[world] if isinstance(world, str) else world
    q = Random(f"breakout/together/{seed}")                   # Its own draws, so that a market without it stays the same.
    down, market, times, moves = False, [1000.0], [], []
    for _ in range(days):
        down = r.random() < (1-1/200 if down else 1/800)
        times.append(down)
        mean, size = (-0.0012, 0.015) if down else (0.0006, 0.008)
        # Two draws. If the night told the rest of the day, rules that act at the opening would be measured wrongly.
        moves.append((0.3*mean+0.55*size*r.gauss(0, 1), 0.7*mean+0.835*size*r.gauss(0, 1)))
        market.append(market[-1]*(1+moves[-1][0])*(1+moves[-1][1]))
    out, betas = [], []
    branches, strong = [[together[0]*q.gauss(0, 1) for _ in range(days)] for _ in range(11)] if together[0] else [], [together[1]*q.gauss(0, 1) for _ in range(days)]
    for number in range(stocks):
        beta, own, price, bars, left, extra = r.uniform(0.7, 1.4), r.uniform(0.012, 0.024), r.uniform(15, 150)*10000, [], 0, 0.0
        top, bottom = [], []
        for i in range(days):
            wild = 1/sqrt(r.gammavariate(2.5, 0.4))*0.775
            more = extra if left else 0
            left = max(0, left-1)
            if any(together) and i:
                year = bars[i-1][3]/bars[max(0, i-1-b2.YEAR)][3]-1
                more += (branches[number % 11][i] if branches else 0)+strong[i]*max(-2, min(2, year/0.3))
            first = max(price*(1+beta*moves[i][0]+0.3*more+own*wild*0.55*r.gauss(0, 1)), 5000)
            last = max(first*(1+beta*moves[i][1]+0.7*more+own*wild*0.835*r.gauss(0, 1)), 5000)
            # The highest and lowest price of a day without jumps between two known ends. With a few big steps instead, a stop would sell above prices that never traded.
            wide = 2*(first*sqrt((own*wild*0.835)**2+(0.835*beta*(0.015 if times[i] else 0.008))**2))**2
            far = lambda s: (first+last+s*sqrt((last-first)**2-wide*log(1-r.random())))/2
            o, c = round(first), round(last)
            h, l = max(o, c, round(far(1))), max(1, min(o, c, round(far(-1))))
            if i >= b2.YEAR and not left:
                if c > max(top[-b2.YEAR:]):
                    left, extra = PUSH, (falling if times[i] else rising)/10000/PUSH
                elif times[i] and c < min(bottom[-b2.YEAR:]):
                    left, extra = PUSH, lows/10000/PUSH
            top.append(h)
            bottom.append(l)
            bars.append((o, h, l, c))
            price = last
        out.append(bars)
        betas.append(beta)
    return out, market[1:], betas


def account(series, trades, days, splits=None):
    """Daily value of one account that takes the trades in order while a place is free. (path, share of the money in use). `splits` = {stock: {session: new shares for one old}}."""
    splits = splits or {}
    # Close of today for one share as it was bought.
    worth = lambda s, i, t: series[s][i][3]*(b2.shares(splits[s], t["entry"], i) if splits.get(s) else 1)
    starts, held, cash, path, used = defaultdict(list), {}, 1.0, [1.0], []
    for s, t in trades:
        starts[t["entry"]].append((s, t))
    for i in range(b2.YEAR, days):
        for s, t in starts[i]:
            if len(held) < SLOTS and s not in held:
                sign, before = 1 if t["side"] == "long" else -1, path[-1]
                money = min(RISK*before*t["price"]/t["risk"], MOST*before)
                held[s] = (t, sign, money/t["price"])
        value = cash
        for s, (t, sign, count) in list(held.items()):
            over = i == t["exit"]
            price = t["end"] if over else worth(s, i, t)
            gain = count*(sign*(price-t["price"]))-(count*t["price"]*(t["gross_bp"]-t["net_bp"])/10000 if over else 0)
            value += gain
            if over:
                cash += gain
                del held[s]
        path.append(value)
        used.append(sum(abs(c*worth(s, i, t)) for s, (t, _, c) in held.items())/value)
    return path, fmean(used)


def fall(path):
    peak, worst = 0.0, 0.0
    for v in path:
        peak = max(peak, v)
        worst = max(worst, 1-v/peak)
    return worst


def one(job):
    world, seed = job
    series, market, betas = invented(world, seed)
    days = len(market)
    states = b2.market_states(market)
    # The portfolio begins at index YEAR. A signal at the previous close may enter there.
    states = [None if i < b2.YEAR-1 else state for i, state in enumerate(states)]
    out = {}
    for name, rule in b2.variants().items():
        rows = [(s, t) for s, bars in enumerate(series) for t in b2.replay(bars, states, rule)]
        done = [(s, t) for s, t in rows if t["status"] == "trade"]
        whole = [t for _, t in done if t["entry"] <= days-rule.hold]          # Known at the entry. A trade that the end of the data cuts off is no result of the rule, and to leave out only those still running would leave out the winners.
        for s, t in done:
            begin = t["entry"] if rule.entry == "retest" else t["signal"]     # The way back to the level belongs to neither.
            t["over"] = t["net_bp"]-(1 if t["side"] == "long" else -1)*10000*betas[s]*(market[t["exit"]]/market[begin]-1)
        path, used = account(series, done, days)
        out[name] = dict(trades=[(t["state"], t["net_bp"], t["double_bp"], t["over"], t["days"], t["r"]) for t in whole], late=len(done)-len(whole), none=len(rows)-len(done),
                         year=path[-1]**(b2.YEAR/(len(path)-1))-1, worst=fall(path), used=used)
    return world, out


def spread(values):
    return f"{fmean(values):+7.0f} ± {1.96*stdev(values)/sqrt(len(values)):<4.0f}" if len(values) > 1 else f"{'—':>14}"


def open_years(rule):
    """Years in which a counted trade can start. The last `hold` sessions belong to trades that would be cut off."""
    return YEARS-1-rule.hold/b2.YEAR


def practice(markets, first=0):
    found = defaultdict(list)
    with ProcessPoolExecutor(8) as pool:
        for world, x in pool.map(one, [(w, s) for w in WORLDS for s in range(first, first+markets)]):
            found[world].append(x)
    print(f"AEGIS · {b2.VERSION} · {markets} invented markets a world, {STOCKS} stocks, {YEARS-1} years, seeds from {first} · no real price")
    for world, x in found.items():
        print(f"\n{world}\n{'':27}{'trades/year':>12}{'days':>6}{'winners':>9}{'net bp a trade':>16}{'at 2× costs':>15}{'beyond market':>15}{'account/year':>14}{'worst fall':>12}{'in use':>8}")
        for name, rule in b2.variants().items():
            runs = [m[name] for m in x]
            all_ = [t for m in runs for t in m["trades"]]
            each = lambda k: [fmean(t[k] for t in m["trades"]) for m in runs if m["trades"]]
            print(f"{name:27}{len(all_)/len(x)/open_years(rule):12.0f}{fmean(t[4] for t in all_):6.0f}{fmean(t[1] > 0 for t in all_)*100:8.0f}%  {spread(each(1))} {spread(each(2))} {spread(each(3))}"
                  f"{fmean(m['year'] for m in runs)*100:+12.2f}%{fmean(m['worst'] for m in runs)*100:11.1f}%{fmean(m['used'] for m in runs)*100:7.0f}%")
        for title, states in (("falling", ("falling",)), ("mixed", ("mixed",))):
            left = [t[1] for m in x for t in m["longs in any market"]["trades"] if t[0] in states]
            per = 100*len(x)*open_years(b2.V2)
            print(f"  longs started in {title:8} markets: {len(left)/len(x)/open_years(b2.V2):4.0f} a year · losses {-sum(v for v in left if v < 0)/per:6.0f}% · profits {sum(v for v in left if v > 0)/per:6.0f}% of one position, a year")
    return found


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--markets", type=int, default=16, choices=range(2, 501), metavar="2-500")
    parser.add_argument("--first", type=int, default=0, help="First seed")
    args = parser.parse_args(argv)
    practice(args.markets, args.first)
    return 0


if __name__ == "__main__":
    sys.exit(main())

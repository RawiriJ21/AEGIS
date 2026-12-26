"""Can a brake on the monthly momentum portfolio avoid big losses and still keep most of the profit? Design and practice, see CORE_BRAKES.md.

One brake, fixed in advance, against the same average amount in shares held all the time. Only so can it show more than "hold less".
Practice uses invented markets. The saved history of Step A stays closed while OPEN is False.
PYTHONPATH=. python3.13 -B core_brakes.py --practice 200
"""
import argparse
from concurrent.futures import ProcessPoolExecutor
from math import exp, sqrt
from random import Random
from statistics import fmean, median, stdev
import sys

import long_history
from regimes import quantile
import snapshots

OPEN = False                                                 # Changes only after an independent review and Rawiri's yes. The study then runs once.
VERSION = "aegis.core-brakes.v1-design"
AVERAGE, WARM = 10, 12                                       # Months of the trend, and months before the first scored one.
FEE, TURN = 0.0005, 0.7                                      # One side of a trade, and what the portfolio itself trades each month, both sides together.
BIG = 0.10                                                   # A year is a big loss beyond this. The part beyond it counts twice.
KEEP, FALL = 0.75, 0.75                                      # Marks: at least 75% of the profit kept, and at most 75% of the worst fall.


def trend(market):
    """[share in stocks] for each month: everything while the market stands at or above its ten-month average, nothing below. Known at the end of the month before."""
    level, index, out = 1.0, [1.0], []
    for r in market:
        out.append(1.0 if len(index) <= AVERAGE or index[-1] >= fmean(index[-AVERAGE:]) else 0.0)
        level *= 1+r
        index.append(level)
    return out


def account(core, cash, share, fee):
    """Monthly net returns with `share` in the portfolio and the rest in cash. Pays for the portfolio's own trades and for every change of the share."""
    out, now = [], 0.0
    for r, c, w in zip(core, cash, share, strict=True):
        net = w*r+(1-w)*c-fee*(TURN*w+abs(w-now))
        now = w*(1+r)/(1+w*r+(1-w)*c)                        # The share moves with the prices until it is set again.
        out.append(net)
    return out


def years(values):
    """[growth of each year of twelve months]."""
    out = []
    for i in range(0, len(values)-len(values) % 12, 12):
        level = 1.0
        for r in values[i:i+12]:
            level *= 1+r
        out.append(level-1)
    return out


def worst(values):
    """Largest fall from a month-end high."""
    level = peak = 1.0
    fall = 0.0
    for r in values:
        level *= 1+r
        peak = max(peak, level)
        fall = max(fall, 1-level/peak)
    return fall


def bounds(values):
    """(mean, low, high) with one value for each year, 95%."""
    n = len(values)
    t = quantile(n-1)
    mean, half = fmean(values), t*stdev(values)/sqrt(n)
    return mean, mean-half, mean+half


def beyond(year):
    return max(0.0, -BIG-year)


def judge(core, cash, market, costs):
    """The brake over one history. Returns are whole returns, not above cash. The market may begin earlier and ends with the others."""
    if not len(core) == len(cash) <= len(market) or (len(core)-WARM) % 12 or len(core) < WARM+24:
        raise ValueError("Use whole years, with one more to begin with")
    share = trend(market)[-len(core):]
    core, cash, share = core[WARM:], cash[WARM:], share[WARM:]
    fee, held = FEE*costs, fmean(share)
    full, mine, less = (account(core, cash, s, fee) for s in ([1.0]*len(core), share, [held]*len(core)))
    y = {k: years(v) for k, v in (("full", full), ("mine", mine), ("less", less), ("cash", cash))}
    saved = [beyond(b)-beyond(a) for a, b in zip(y["mine"], y["less"])]
    given = [a-b for a, b in zip(y["mine"], y["less"])]
    half = len(saved)//2
    profit = lambda k: fmean(y[k])-fmean(y["cash"])
    both = [a+b for a, b in zip(saved, given)]               # The year's growth, and once more what a big loss took.
    score = bounds(both)
    kept = profit("mine")/profit("full") if profit("full") > 0 else None
    fall = worst(mine)/worst(full) if worst(full) else None
    marks = dict(better=score[1] > 0, saves=fmean(saved) > 0, keeps=kept is not None and kept >= KEEP, falls=fall is not None and fall <= FALL,
                 lasts=fmean(both[:half]) > 0 and fmean(both[half:]) > 0)
    return dict(held=held, score=score, saved=fmean(saved), given=fmean(given), kept=kept, fall=fall, marks=marks, passed=all(marks.values()), changes=sum(abs(a-b) for a, b in zip(share, share[1:]))/len(y["full"]),
                rows={k: dict(profit=profit(k), worst=worst(v), big=sum(beyond(x) > 0 for x in y[k])) for k, v in (("full", full), ("mine", mine), ("less", less))},
                avoided=sum(max(0.0, b-a) for a, b in zip(y["full"], y["mine"]))/len(y["full"]), missed=sum(max(0.0, a-b) for a, b in zip(y["full"], y["mine"]))/len(y["full"]))


def history(record):
    """(portfolio, cash, market) from the record that Step A saved. The first scored month is January 1928."""
    top, market = long_history.returns(record)
    cash = {(y, m): long_history.growth(rf) for y, m, _, _, rf in record["rows"]}
    return [top[k] for k in sorted(top)], [cash[k] for k in sorted(top)], [market[k] for k in sorted(market)]


def show(x, costs):
    print(f"\nCosts {costs}× · in shares {x['held']*100:.0f}% of the time · {x['changes']:.1f} changes a year")
    for name, key in (("Without a brake", "full"), ("With the brake", "mine"), ("Always holding less", "less")):
        row = x["rows"][key]
        print(f"  {name:21}{row['profit']*100:+7.2f}% a year above cash · worst fall {row['worst']*100:5.1f}% · {row['big']} years below -10%")
    m, low, high = x["score"]
    print(f"  Against holding less: gain {x['given']*100:+.2f}, big losses {x['saved']*100:+.2f}, together {m*100:+.2f} points a year · 95% {low*100:+.2f} to {high*100:+.2f}")
    print(f"  Against no brake: losses avoided {x['avoided']*100:.2f}, profits missed {x['missed']*100:.2f} points a year")


def study(record):
    """The recorded study: doubled costs decide. The other two are description."""
    data = history(record)
    decides = judge(*data, 2)
    print(f"AEGIS · a brake on the core · {VERSION} · saved history of Step A · 1928 to 2025")
    show(decides, 2)
    names = dict(better="Better than holding less, whole range above zero", saves="Smaller big losses than holding less", keeps=f"Keeps at least {KEEP:.0%} of the profit", falls=f"Worst fall at most {FALL:.0%} of the one without a brake", lasts="Better in both halves")
    print()
    for k, text in names.items():
        print(f"{'PASS' if decides['marks'][k] else 'FAIL'} · {text}")
    print(f"\nThe brake · {'PASS' if decides['passed'] else 'FAIL'}\n\nDescription only, without a verdict")
    for costs in (1, 10):
        show(judge(*data, costs), costs)
    return decides


# Practice

WORLDS = {
    "nothing to see": "Every month is a new draw. No brake can know anything",
    "storms": "Wild times last for months and earn no more than calm ones",
    "paid storms": "Wild times last, and earn more in the same measure",
    "long falls": "Falling markets last about a year and lose 3% a month",
    "mild falls": "They last as long and lose 1.5% a month",
    "snap back": "A sharp fall, and at once a strong recovery",
}


def invented(world, seed, count=1188):
    """(portfolio, cash, market) by month. Round numbers of my own. Nothing is taken from the saved history."""
    r, core, market = Random(f"{world}/{seed}"), [], []
    loud, down, back, usual = 0.0, False, 0, 0.0085
    for _ in range(count):
        size, mean = 0.045, usual
        if world in ("storms", "paid storms"):
            loud = 0.92*loud+r.gauss(0, 0.2)
            size *= exp(loud-0.13)
            mean = usual*(size/0.045 if world == "paid storms" else 1)
        if world in ("long falls", "mild falls"):
            down = r.random() < (11/12 if down else 1/60)
            bad = -0.03 if world == "long falls" else -0.015
            mean, size = (bad, 0.06) if down else ((usual*6-bad)/5, 0.04)          # The same average as everywhere. One month in six is a falling one.
        if world == "snap back":
            if back:
                back, mean = back-1, 0.06
            elif r.random() < 1/80:
                back, mean = 4, -0.20
        shock = r.gauss(0, 1)/sqrt(r.gammavariate(2.5, 0.4))*0.775       # Heavy tails, with five degrees of freedom and a spread of one.
        m = max(-0.6, mean+size*shock)
        market.append(m)
        core.append(max(-0.7, 0.002+1.1*m+r.gauss(0, 0.025)))
    return core, [0.0027]*count, market


def one(job):
    world, seed, costs = job
    data = invented(world, seed)
    return world, judge(*data, costs)


def practice(markets, costs, first=0):
    found = {}
    with ProcessPoolExecutor(8) as pool:
        for world, x in pool.map(one, [(w, s, costs) for w in WORLDS for s in range(first, first+markets)], chunksize=8):
            found.setdefault(world, []).append(x)
    print(f"AEGIS · a brake on the core · {VERSION} · practice · {markets} invented markets of 99 years for each world · costs {costs}×\nNo real price. Nothing here says that a brake works.\n")
    print(f"{'world':16}{'in shares':>10}{'big losses saved':>18}{'gain given':>12}{'profit kept':>13}{'worst fall':>12}{'better':>8}{'saves':>8}{'keeps':>8}{'falls':>8}{'lasts':>8}{'ALL':>8}")
    for world, rows in found.items():
        mean = lambda f: fmean(map(f, rows))
        kept = [x["kept"] for x in rows if x["kept"] is not None]
        rate = lambda k: f"{100*mean(lambda x: x['marks'][k]):.1f}%"
        print(f"{world:16}{mean(lambda x: x['held'])*100:9.0f}%{mean(lambda x: x['saved'])*100:+15.2f} pt{mean(lambda x: x['given'])*100:+9.2f} pt{median(kept)*100:12.0f}%{mean(lambda x: x['fall'])*100:11.0f}%"
              f"{rate('better'):>8}{rate('saves'):>8}{rate('keeps'):>8}{rate('falls'):>8}{rate('lasts'):>8}{100*mean(lambda x: x['passed']):7.1f}%")
    print("\nPoints a year. Saved and given are against holding the same average amount all the time. Profit and fall are against the portfolio without a brake.")
    return found


def main(argv=None, root=snapshots.ROOT):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--practice", type=int, choices=range(10, 2001), metavar="10-2000", help="Invented markets for each world")
    parser.add_argument("--costs", type=int, choices=(1, 2), default=2)
    parser.add_argument("--first", type=int, default=0, help="First seed")
    parser.add_argument("--run", action="store_true", help="The recorded study on the saved history. Locked")
    a = parser.parse_args(argv)
    if a.run:
        if not OPEN:
            print("Locked. The design has not been reviewed. No file was opened.", file=sys.stderr)
            return 1
        study(long_history.load(root)[0])
        return 0
    practice(a.practice or 100, a.costs, a.first)
    return 0


if __name__ == "__main__":
    sys.exit(main())

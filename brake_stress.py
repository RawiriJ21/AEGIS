"""Where does the brake of S21 break? Daily invented markets. The rule that passed is not changed, and no saved history is read. See BRAKE_STRESS.md.

PYTHONPATH=. python3.13 -B brake_stress.py --markets 200
"""
import argparse
from concurrent.futures import ProcessPoolExecutor
from math import exp, sqrt
from random import Random
from statistics import fmean, stdev
import sys

import core_brakes as cb
import steady_brake as sb

MONTH, YEAR = 21, 252
WARM = 13*MONTH                                              # Twelve month-ends and one more before the first scored day.
FEE = cb.FEE*sb.COSTS
CASH = 0.0027/MONTH
WORLDS = {
    "nothing to see": "Every day is a new draw",
    "long falls": "Falling markets last about a year and lose 3% a month",
    "mild falls": "They last as long and lose 1.5% a month",
    "snap back": "Down 20% in a month, and back within four",
    "sudden crash": "Down 25% within two weeks, then an ordinary market",
    "quick V": "Down 15% within a week, and back within the next two",
    "decade of storms": "Wild and calm times last for ten years and say nothing about the direction",
}


def invented(world, seed, years=34):
    """(portfolio, market) by day. The bad stretches begin on any day, not at a month-end."""
    r, count = Random(f"stress/{world}/{seed}"), WARM+YEAR*years
    usual, size, core, market = 0.0085/MONTH, 0.045/sqrt(MONTH), [], []
    down, plan, wild = False, [], 1.0
    for _ in range(count):
        mean, s = usual, size
        if world in ("long falls", "mild falls"):
            down = r.random() < (1-1/YEAR if down else 1/(5*YEAR))
            bad = (-0.03 if world == "long falls" else -0.015)/MONTH
            mean, s = (bad, 0.06/sqrt(MONTH)) if down else ((usual*6-bad)/5, 0.04/sqrt(MONTH))
        if world in ("snap back", "sudden crash", "quick V"):
            if not plan and r.random() < 1/(7*YEAR):
                plan = {"snap back": [-0.0106]*MONTH+[0.0028]*(4*MONTH), "sudden crash": [-0.0285]*10, "quick V": [-0.032]*5+[0.0164]*10}[world]
            if plan:
                mean = plan.pop(0)
        if world == "decade of storms":
            if r.random() < 1/(10*YEAR):
                wild = r.choice((0.6, 1.0, 1.7))
            s *= wild
        m = max(-0.3, mean+s*r.gauss(0, 1)/sqrt(r.gammavariate(2.5, 0.4))*0.775)
        market.append(m)
        core.append(max(-0.4, 0.0001+1.1*m+r.gauss(0, 0.025/sqrt(MONTH))))
    return core, market


def levels(returns):
    out = [1.0]
    for r in returns:
        out.append(out[-1]*(1+r))
    return out


def vote(level, i):
    """The rule of S21 at the close before day i, with month-ends every 21 sessions back from there."""
    return sb.FLOOR+(1-sb.FLOOR)*fmean(level[i] >= fmean(level[i-MONTH*k] for k in range(n)) for n in sb.SPEEDS)


def wanted(level, kind, offset=0):
    """[share in momentum] for each day from WARM on, or None where nothing is decided and the share only drifts."""
    out, parts, low = [], [1.0]*4, False
    for i in range(WARM, len(level)-1):
        day = (i-WARM-offset) % MONTH
        if kind == "weekly quarters":                        # Four parts, each decided once a month, about a week apart.
            if i == WARM:
                parts = [vote(level, i)]*4
            elif day in (0, 5, 10, 15):
                parts[day//5] = vote(level, i)
            out.append(fmean(parts) if i == WARM or day in (0, 5, 10, 15) else None)
        elif kind == "emergency exit":                       # As the brake, and down to a third at once after 10% within the month.
            if i == WARM or day == 0:
                start, low = level[i], False
                out.append(vote(level, i))
            elif not low and level[i] < 0.9*start:
                low = True
                out.append(sb.FLOOR)
            else:
                out.append(None)
        elif kind == "every day":
            out.append(vote(level, i))
        else:
            out.append((1.0 if kind == "none" else vote(level, i)) if i == WARM or day == 0 else None)
    return out


def account(core, want):
    """Daily value of one account. Costs for every change, and for the portfolio's own monthly trades."""
    value, share, path, turned = 1.0, 0.0, [1.0], 0.0
    for r, w in zip(core[WARM:], want, strict=True):
        cost = share*cb.TURN/MONTH*FEE
        if w is not None:
            cost += abs(w-share)*FEE
            turned += abs(w-share)
            share = w
        gross = share*(1+r)+(1-share)*(1+CASH)
        share = share*(1+r)/gross
        value *= gross-cost
        path.append(value)
    return path, turned


def measure(path):
    peak, fall = 1.0, 0.0
    for v in path:
        peak = max(peak, v)
        fall = max(fall, 1-v/peak)
    return dict(year=path[-1]**(YEAR/(len(path)-1))-1, worst=fall)


KINDS = ("none", "brake", "weekly quarters", "emergency exit", "every day")


def one(job):
    world, seed = job
    core, market = invented(world, seed)
    level = levels(market)
    rows = {}
    for kind in KINDS:
        path, turned = account(core, wanted(level, kind))
        rows[kind] = dict(measure(path), turned=turned/((len(path)-1)/YEAR))
    luck = {kind: [measure(account(core, wanted(level, kind, k))[0]) for k in (0, 4, 8, 12, 16)] for kind in ("brake", "weekly quarters")}
    return world, rows, {k: {m: max(x[m] for x in v)-min(x[m] for x in v) for m in ("year", "worst")} for k, v in luck.items()}


def practice(markets, first=0):
    found = {}
    with ProcessPoolExecutor(8) as pool:
        for world, rows, luck in pool.map(one, [(w, s) for w in WORLDS for s in range(first, first+markets)], chunksize=2):
            found.setdefault(world, []).append((rows, luck))
    print(f"AEGIS · stress of the brake of S21 · {markets} invented markets of 34 years for each world, seeds from {first} · costs {sb.COSTS}×\nNo real price. The rule that passed is not changed by this.")
    for world, x in found.items():
        print(f"\n{world} · {WORLDS[world]}\n{'':18}{'a year':>9}{'worst fall':>12}{'turned a year':>15}{'against the brake: a year':>27}{'worst fall':>12}{'luck of the day: a year':>25}{'worst fall':>12}")
        for kind in KINDS:
            mean = lambda f: fmean(f(rows, luck) for rows, luck in x)
            gap = lambda m: [rows[kind][m]-rows["brake"][m] for rows, _ in x]
            pair = lambda m: f"{fmean(gap(m))*100:+.2f} ± {1.96*stdev(gap(m))/sqrt(len(x))*100:.2f}" if kind != "brake" and len(x) > 1 else "—"
            lucky = f"{mean(lambda r, l: l[kind]['year'])*100:24.2f}%{mean(lambda r, l: l[kind]['worst'])*100:11.1f}%" if kind in ("brake", "weekly quarters") else ""
            print(f"{kind:18}{mean(lambda r, l: r[kind]['year'])*100:+8.2f}%{mean(lambda r, l: r[kind]['worst'])*100:11.1f}%{mean(lambda r, l: r[kind]['turned'])*100:14.0f}%{pair('year'):>27}{pair('worst'):>12}{lucky}")
    print("\nLuck of the day: the best less the worst of five starting days, on the same market.")
    return found


def mistakes(markets, first=0):
    """How often the share changes when the month-end prices are slightly wrong. {mistake: (months changed, mean change, largest)}"""
    gaps = {k: [] for k in ("no dividends, 1.5% a year", "one price 1% too high", "one price 5% too high", "last month-end missing, older ones used")}
    for seed in range(first, first+markets):
        level = levels(invented("nothing to see", seed)[1])[::MONTH]
        r, plain = Random(f"mistakes/{seed}"), [v*(1-0.015/12)**k for k, v in enumerate(level)]
        share = lambda x: sb.FLOOR+(1-sb.FLOOR)*fmean(x[-1] >= fmean(x[-n:]) for n in sb.SPEEDS)
        for i in range(13, len(level)):
            seen = level[i-12:i+1]
            true, at = share(seen), r.randrange(1, 13)
            wrong = lambda k: [v*(k if j == at else 1) for j, v in enumerate(seen)]
            for name, x in zip(gaps, (plain[i-12:i+1], wrong(1.01), wrong(1.05), seen[:-1]), strict=True):
                gaps[name].append(abs(share(x)-true))
    return {k: (fmean(g > 1e-9 for g in v), fmean(v), max(v)) for k, v in gaps.items()}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--markets", type=int, default=40, choices=range(2, 1001), metavar="2-1000")
    parser.add_argument("--first", type=int, default=0, help="First seed")
    args = parser.parse_args(argv)
    practice(args.markets, args.first)
    print("\nWrong or missing month-end prices: how often the share changes, by how much on average, and at most")
    for name, (often, mean, most) in mistakes(args.markets, args.first).items():
        print(f"  {name:42}{often*100:5.1f}% of months{mean*100:7.1f} points{most*100:7.0f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

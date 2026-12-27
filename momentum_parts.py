"""40%, 55% and 70% in momentum, side by side with Dynamic. DESIGN AND PRACTICE. Invented prices only, nothing approved or switched on. See MOMENTUM_PARTS.md.

Dynamic is the brake of S21: between a third and all of the money, by five averages of the market. The rest of every account is cash without interest.
PYTHONPATH=. python3.13 -B momentum_parts.py --practice 8
"""
import argparse
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
from math import ceil, isfinite, sqrt
from random import Random
from statistics import NormalDist, fmean, stdev
import sys

import account_limits as al
import adaptive_risk as risk
import one_account as oa
from steady_brake import votes

VERSION, STATUS = "aegis.momentum-parts.practice4", "DESIGN. Practice only. Descriptive results. Registered comparison shelved, seeds closed"
FIXED = (40, 55, 70, 100)                                    # 100 is the first paper portfolio as it is. It is the reference, not a candidate.
PLANS = {**{f"{n}%": oa.Plan(n, swing=False) for n in FIXED}, "76%": oa.Plan(76, swing=False), "Dynamic": oa.Plan(100, swing=False, brake=votes)}
REFERENCE, MOVING, LENT = "100%", "Dynamic", "Lent"
PRACTICE = range(400, 432)                                   # Open to everyone, so nothing seen here can count as evidence.
CLOSED = range(9000, 9512)                                  # For the one registered run. This file refuses them.
LENDERS = range(9600, 10112)                                # They lend their schedules, one to each market above. Closed as well.
SESSIONS = 756                                               # Three years. Long enough to see whether a fall is made good.
COSTS = (1, 2)
CHOSEN = 0.76                                               # The fixed comparison of the second paper portfolio, chosen before its first month.
MARGIN = 3.0                                                # Proposed tolerance in points of initial capital over the whole horizon.
SIDES = ("losses_avoided", "profits_missed", "extra_profits", "extra_losses")


def falls(values):
    """The worst fall from a peak, how long it took down, and how long back up. `up` is None if it was never made good. `longest` counts every stretch below a peak."""
    peak, worst, found, run, longest = 0, 0.0, (0, 0), 0, 0
    for i, v in enumerate(values):
        if v >= values[peak]:
            peak, run = i, 0
        else:
            run += 1
            longest = max(longest, run)
        if 1-v/values[peak] > worst:
            worst, found = 1-v/values[peak], (peak, i)
    top, low = found
    back = next((i for i in range(low, len(values)) if values[i] >= values[top]), None) if worst else 0
    return dict(worst=worst, down=low-top, up=None if back is None else back-low, longest=longest, open=bool(run))


def usual(waits):
    """The middle one of the waits until a fall was made good, as words. A fall that never was counts as longer than all others, otherwise the worst accounts would look quick."""
    waits = sorted(waits, key=lambda w: (w is None, w or 0))
    middle = waits[len(waits)//2]
    return "not in time" if middle is None else f"{middle} days"


def month_ends(values, days):
    """The start and the last close of every month. `values` has one more than `days`: the money at the beginning."""
    if len(values) != len(days)+1:
        raise ValueError("One value for each day, and the money at the beginning")
    return [values[0], *(v for v, d, after in zip(values[1:], days, [*days[1:], None]) if after is None or (after.year, after.month) != (d.year, d.month))]


def _parts(mine, other, initial):
    """Monthly changes in points of starting capital or of each month’s starting balance."""
    grown = lambda v: [100*(b-a)/(v[0] if initial else a) for a, b in zip(v, v[1:])]
    out = dict.fromkeys(SIDES, 0.0)
    for a, b in zip(grown(mine), grown(other), strict=True):
        loss, profit = min(a, 0)-min(b, 0), max(a, 0)-max(b, 0)
        for x, up, down in ((loss, "losses_avoided", "extra_losses"), (profit, "extra_profits", "profits_missed")):
            out[up if x > 0 else down] += abs(x)
    return dict(out, difference=sum(grown(mine))-sum(grown(other)))


def split(mine, other):
    """Keep the original simple-month diagnostic. Only capital measures the ending wealth gap."""
    return dict(_parts(mine, other, False), capital=_parts(mine, other, True))


def measure(x):
    """The figures of one account from its daily closes."""
    values = [float(v) for v in x["navs"]]
    months, use = month_ends(values, x["days"]), [float(u) for u in x["use"]]
    return dict(falls(values), year=(values[-1]/values[0])**(252/(len(values)-1))-1, seen_monthly=falls(months)["worst"], use=fmean(use),
                costs=float(x["fees"])/values[0], day=min(b/a-1 for a, b in zip(values, values[1:])), months=months)


def between(points, at):
    """The value at `at` on the straight line between its two neighbours. `points` = [(part, value)]. None outside them: nobody extends the line."""
    points = sorted(points)
    for (a, x), (b, y) in zip(points, points[1:]):
        if a <= at <= b:
            return x if a == b else x+(y-x)*(at-a)/(b-a)
    return None


def like(accounts, at):
    """The monthly values of a fixed account that holds `at` on average: a mix of its two neighbours, set back to that mix every month."""
    points = sorted((accounts[f"{n}%"]["use"], accounts[f"{n}%"]["months"]) for n in FIXED)
    for (a, x), (b, y) in zip(points, points[1:]):
        if a <= at <= b:
            more, out = (at-a)/(b-a) if b > a else 0.0, [1.0]
            for i in range(1, len(x)):
                out.append(out[-1]*(1+(1-more)*(x[i]/x[i-1]-1)+more*(y[i]/y[i-1]-1)))
            return out
    return None


def lent(market, dates, first, seed, plan=None):
    """The plan whose timing is asked about, or `PLANS[MOVING]`, with its months moved round.

    Rotate a different practice market's tradable decisions using a separate draw.

    Include the identity rotation. Excluding it tells the control which month
    it cannot draw. A terminal close has no following opening in this account.
    This is a retrospective diagnostic, never an executable forecast.
    """
    ends = [j for j in range(len(dates)-1) if oa.month_end(dates, j)]
    brake = (plan or PLANS[MOVING]).brake
    shares = ([1.0]*len(ends) if brake is None else
              list(brake([market[b][4]/market[a][4]-1 for a, b in zip(ends, ends[1:])]+[0.0])))
    if len(shares) != len(ends):
        raise ValueError("A schedule requires a target for each decision")
    begin = ends.index(first)
    mine = shares[begin:]
    by = Random(f"practice4/rotation/{seed}").randrange(len(mine))
    moved = shares[:begin]+mine[by:]+mine[:by]
    return lambda seen: moved[:len(seen)]


def lender(seed):
    """Which market lends its schedule. In practice the next open one."""
    return PRACTICE[(PRACTICE.index(seed)+1) % len(PRACTICE)]


def one(job):
    """One invented market. {name: figures}, each against 100%, and Dynamic also against fixed accounts of its own average size and of 76%."""
    world, seed, count, costs = job
    if type(seed) is not int or seed not in PRACTICE:
        raise ValueError("Practice seeds only. The registered run stays closed")
    data, policy = al.prepare(world, seed, count), risk.revised("balanced", carry_close=True)
    _, _, other, days = al.prepare(world, lender(seed), count)
    if list(days) != list(data[3]):
        raise ValueError("The lent schedule needs the same months")
    plans = dict(PLANS, **{LENT: replace(PLANS[MOVING], brake=lent(other, days, days.index(data[0].days[0].day)+59, seed))})
    got = {k: measure(oa.run(*data, policy, replace(p, costs=costs))) for k, p in plans.items()}
    for m in got.values():
        m["against"] = split(m["months"], got[REFERENCE]["months"])
    mine = got[MOVING]
    # A 76% target is a real policy. Its realised average exposure need not be 76%.
    for name, other in (("chosen_before", got["76%"]["months"]), ("same_size", like(got, mine["use"])), ("lent", got[LENT]["months"])):
        mine[name] = None if other is None else dict(split(mine["months"], other), worst=falls(other)["worst"],
            gaps=[100*(b/a-d/c) for a, b, c, d in zip(mine["months"], mine["months"][1:], other, other[1:])])
    return world, got


def months_needed(gaps, effect, luck=0.05, miss=0.20):
    """Months until a true difference of `effect` points a month shows, if months were independent. Dependence can change this estimate."""
    z = NormalDist().inv_cdf
    return ceil(((z(1-luck)+z(1-miss))*stdev(gaps)/effect)**2)


def judge(found):
    """Proposed gate. Each world and cost maps seed IDs to terminal differences vs the actual 76% account.

    No generator here. Reject incomplete data before computing even one interval.
    """
    if set(found) != {(w, c) for w in al.WORLDS for c in COSTS} or any(type(c) is not int for _, c in found):
        raise ValueError("Need all five worlds at both costs")
    for cell in found.values():
        if not isinstance(cell, dict) or set(cell) != set(CLOSED) or any(type(k) is not int for k in cell):
            raise ValueError("Need every registered market exactly once")
        if any(type(v) not in (int, float) or not isfinite(v) for v in cell.values()):
            raise ValueError("Need finite differences")
    return _illustrate({k: [v[s] for s in CLOSED] for k, v in found.items()})


def verdict(policy, timing):
    """Design 3, proposed. `policy` is against the real 76% account, `timing` against the lent schedule. Both cover every world, cost and market.

    Against 76% alone, always holding 100% would be USEFUL too, because it holds more of what was given a profit. So USEFUL also needs better
    timing, surely above zero, in the same world at both costs. It is one more condition, so a wrong USEFUL can only get rarer. A veto stays a veto.
    Returns (verdict, {"policy": rows, "timing": rows}, the cells that are surely worse than 76%, also when they lie inside the tolerance).
    """
    said, rows = judge(policy)
    _, moved = judge(timing)
    return _both(said, rows, moved)


def _both(said, rows, moved):
    worlds = {w for w, _ in rows}
    if said == "USEFUL" and not any(all(rows[w, c][0] > 0 and moved[w, c][0] > 0 for c in COSTS) for w in worlds):
        said = "UNCLEAR"
    return said, dict(policy=rows, timing=moved), sorted(k for k, (_, high) in rows.items() if high < 0)


def _illustrate(found):
    """Arithmetic examples only. Approximate simultaneous normal intervals with a Bonferroni correction."""
    z, rows = NormalDist().inv_cdf(1-0.05/(2*len(found))), {}
    for key, each in found.items():
        half = z*stdev(each)/sqrt(len(each))
        rows[key] = fmean(each)-half, fmean(each)+half
    worlds = {w for w, _ in found}
    if set(found) != {(w, c) for w in worlds for c in COSTS}:
        return "UNCLEAR", rows
    if any(high < -MARGIN for _, high in rows.values()):
        return "NOT WORTH IT EVERYWHERE", rows
    if all(low > -MARGIN for low, _ in rows.values()) and any(all(rows[w, c][0] > 0 for c in COSTS) for w in worlds):
        return "USEFUL", rows
    return "UNCLEAR", rows


def practice(seeds, count=SESSIONS, costs=1):
    found = defaultdict(list)
    with ProcessPoolExecutor(8) as pool:
        for world, x in pool.map(one, [(w, s, count, costs) for w in al.WORLDS for s in PRACTICE[:seeds]]):
            found[world].append(x)
    return dict(found)


def show(found, count, costs=1):
    print(f"AEGIS · 40, 55 and 70% momentum beside Dynamic · {VERSION}\n{STATUS}\nInvented prices, {'normal' if costs == 1 else 'doubled'} costs. Momentum was given something to earn, so only differences between rows mean something.")
    for world, rows in found.items():
        print(f"\n{world} · {len(rows)} markets of {count} sessions\n{'':9}{'a year':>8}{'worst fall':>12}{'seen monthly':>14}{'worst day':>11}{'made good after':>17}{'never':>7}{'in shares':>11}{'costs':>8}   against 100% in points of initial capital: losses avoided, profits missed")
        for k in (*PLANS, LENT):
            m = [r[k] for r in rows]
            mean, waits = lambda f: 100*fmean(x[f] for x in m), [x["up"] for x in m]
            print(f"{k:9}{mean('year'):+7.1f}%{mean('worst'):11.1f}%{mean('seen_monthly'):13.1f}%{100*min(x['day'] for x in m):10.1f}%{usual(waits):>17}{waits.count(None):>7}{mean('use'):10.0f}%{mean('costs'):7.2f}%"
                  f"{fmean(x['against']['capital']['losses_avoided'] for x in m):18.1f}{fmean(x['against']['capital']['profits_missed'] for x in m):16.1f}")
        for name, title in (("same_size", "a retrospective exposure approximation"), ("chosen_before", f"a fixed {CHOSEN*100:.0f}%, chosen before"), ("lent", "a rotated practice schedule, descriptive only")):
            paired = [r[MOVING] for r in rows if r[MOVING][name] is not None]
            same = [r[name] for r in paired]
            print(f"  {title} · {len(same)}/{len(rows)} pairs · points of initial capital")
            if len(same) > 1:
                part, each = {s: fmean(x["capital"][s] for x in same) for s in SIDES}, [s["capital"]["difference"] for s in same]
                interval = "" if name == "lent" else f" ± {1.96*stdev(each)/sqrt(len(each)):.1f}"
                print(f"  Dynamic against {title}: losses avoided {part['losses_avoided']:.1f}, extra losses {part['extra_losses']:.1f}, extra profits {part['extra_profits']:.1f}, profits missed {part['profits_missed']:.1f}, together {fmean(each):+.1f}{interval}"
                      f" · worst fall seen monthly {100*fmean(r['seen_monthly'] for r in paired):.1f}% against {100*fmean(s['worst'] for s in same):.1f}%")
    every = [r for rows in found.values() for r in rows]
    gaps = [g for r in every for g in r[MOVING]["chosen_before"]["gaps"]]
    print("\nMonths of paper trading before Dynamic can be told from the fixed 76% account, assuming independent months: "+", ".join(f"{months_needed(gaps, e):,} for {e:.2f} points a month" for e in (0.1, 0.25, 0.5)))
    real = [abs(r["55%"]["year"]-between([(r[k]["use"], r[k]["year"]) for k in ("40%", "70%")], r["55%"]["use"])) for r in every]
    print(f"The line between 40% and 70% misses the real 55% account by {100*max(real):.2f} points a year at most.")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--practice", type=int, required=True, choices=range(2, 33), metavar="2-32", help="Invented markets for each world, from the open seeds")
    parser.add_argument("--sessions", type=int, default=SESSIONS, choices=range(63, 901), metavar="63-900")
    parser.add_argument("--costs", type=int, default=1, choices=COSTS)
    args = parser.parse_args(argv)
    show(practice(args.practice, args.sessions, args.costs), args.sessions, args.costs)
    return 0


if __name__ == "__main__":
    sys.exit(main())

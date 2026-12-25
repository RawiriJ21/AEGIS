"""Does AEGIS choose better than its peers? Trades are compared only with others of the same day, side and sector. Generated data only.

A market or a sector that rises for months lifts every trade of a group alike, so it cancels. What can still last belongs to one share.
So the range treats a block of sessions as one observation, and all trades of one share as one as well. See PEER_EVIDENCE.md.
"""
from collections import defaultdict
from math import fsum, sqrt

import confidence
from regimes import quantile

MIN_SHARES = 50                                              # Practice runs with 12 and 20 shares gave too many false alarms. A short list cannot show skill in choosing.
MOST = 0.25                                                  # One share in more than a quarter of all comparisons decides too much alone.
SAY = dict(rate="How often the higher score did better", gain="Result of a trade taken, minus the skipped trades of its group, in bp")


def _groups(rows):
    """{(day, side, sector): rows}. A share is once in a group."""
    groups = defaultdict(list)
    for r in rows:
        groups[r["day"], r["side"], r["sector"]].append(r)
    if any(len({r["share"] for r in g}) < len(g) for g in groups.values()):
        raise ValueError("One share is twice in the same group")
    return groups


def _who(a, b):
    return (a["share"], b["share"]) if a["share"] < b["share"] else (b["share"], a["share"])


def rate(rows, unknown=None):
    """[(day, (share, share), value, weight)]. 1 when the higher score did better, 0 when worse, a half when equal. Weights of a day add up to one.

    A pair with an unknown result counts as `unknown`.
    """
    days = defaultdict(list)
    for (day, *_), g in _groups(rows).items():
        for i, a in enumerate(g):
            for b in g[i+1:]:
                if a["score"] != b["score"]:
                    up, down = (a, b) if a["score"] > b["score"] else (b, a)
                    days[day].append((_who(a, b), unknown if None in (up["result"], down["result"]) else (up["result"] > down["result"])+(up["result"] == down["result"])/2))
    return [(day, who, value, 1/len(found)) for day, found in days.items() for who, value in found]


def gain(rows):
    """[(day, (share, share), value, weight)]. Each trade taken against every trade skipped in its group. Each trade taken counts the same within a day.

    It is written as pairs on purpose. A result minus the group's average hides part of what one share did, and made the range too narrow in practice runs.
    """
    days = defaultdict(list)
    for (day, *_), g in _groups(rows).items():
        taken, skipped = ([r for r in g if bool(r["taken"]) is x] for x in (True, False))
        if taken and skipped:
            days[day].append((taken, skipped))
    out = []
    for day, found in days.items():
        total = sum(len(t) for t, _ in found)
        out += [(day, _who(a, b), a["result"]-b["result"], 1/total/len(skipped)) for taken, skipped in found for a in taken for b in skipped]
    return out


def _spread(cells, scale):
    """Sum of squares over shares. A pair belongs to both of its shares, and is not counted twice.

    `scale` makes up for the pull of each share on the average, as when it is left out.
    """
    shares, both = defaultdict(float), 0.0
    for (a, b), z in cells.items():
        shares[a] += z
        shares[b] += z
        both += z*z
    return max(0.0, sum((z*scale[s])**2 for s, z in shares.items())-both)


def estimate(items, size):
    """Mean by date with a 95% range. `size` is the sessions in a block. None as a limit means withheld, with the reason."""
    dates = len({d for d, *_ in items})
    out = dict(value=None, low=None, high=None, dates=dates, blocks=len({d//size for d, *_ in items}), shares=len({s for _, who, *_ in items for s in who}), withheld=None)
    if not dates:
        return dict(out, withheld="Nothing to compare on the same day")
    mean = out["value"] = fsum(v*w for _, _, v, w in items)/dates
    if out["blocks"] < confidence.MIN_BLOCKS:
        return dict(out, withheld=f"Fewer than {confidence.MIN_BLOCKS} blocks")
    if out["shares"] < MIN_SHARES:
        return dict(out, withheld=f"Fewer than {MIN_SHARES} different shares")
    blocks, seen, whole, parts, part = defaultdict(float), defaultdict(set), defaultdict(float), defaultdict(lambda: defaultdict(float)), defaultdict(float)
    for day, who, value, weight in items:
        z, b = (value-mean)*weight, day//size
        blocks[b] += z
        seen[b].add(day)
        whole[who] += z
        parts[b][who] += z
        for s in who:
            part[s] += weight/dates
    n = len(blocks)
    # Leaving out one block at a time, as in M2. With uneven blocks the usual error runs small.
    time = (n-1)/n*sum((z/(dates-len(seen[b])))**2 for b, z in blocks.items())
    if max(part.values()) > MOST:
        return dict(out, withheld="One share is in too many of the comparisons")
    scale, k = {s: 1/(1-w) for s, w in part.items()}, len(part)
    share, within = _spread(whole, scale)/dates**2, sum(_spread(p, scale) for p in parts.values())/dates**2
    error = sqrt(max(time, share, time+share-within))
    if error <= 1e-12*max(1, abs(mean)):
        return dict(out, withheld="No usable spread")
    width = quantile(min(n, k)-1)*error
    return dict(out, low=mean-width, high=mean+width)


def report(rows, hold):
    """Both measures with ranges. `result` is None when it is not known.

    Unknown results count once as good and once as bad for the share of better pairs. For the result in bp no limit exists, so it is withheld.
    """
    if type(hold) is not int or not 1 <= hold <= 260 or any(type(r["day"]) is not int or r["day"] < 0 or type(r["taken"]) is not bool for r in rows):
        raise ValueError("Expected a hold from 1 to 260 sessions, session numbers from the start, and taken as true or false")
    size, missing = max(confidence.BLOCK, confidence.PER_HOLD*hold), sum(r["result"] is None for r in rows)
    out = dict(pairs=len(rate(rows)), unknown=missing, block=size)
    if missing:
        low, high = (estimate(rate(rows, end), size) for end in (0, 1))
        shown = low["low"] is not None and high["high"] is not None
        out["rate"] = dict(low, value=None, low=low["low"] if shown else None, high=high["high"] if shown else None, withheld=None if shown else low["withheld"] or high["withheld"])
        out["gain"] = dict(value=None, low=None, high=None, withheld=f"{missing} results are unknown")
    else:
        out.update(rate=estimate(rate(rows), size), gain=estimate(gain(rows), size))
    r = out["rate"]
    out["says"] = f"No answer: {r['withheld']}" if r["low"] is None else ("Higher scores did better than their peers" if r["low"] > 0.5 else "Higher scores did worse than their peers" if r["high"] < 0.5 else "No sign that a higher score does better")
    return out

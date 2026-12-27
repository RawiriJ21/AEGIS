"""Design of the next sizing study: rare years are made on purpose, and weighed by how often they might come. NOT RUN, and there is no way to run it from here.

A disaster in 1% of years is often absent from 400 drawn years, and then no test can see it. Here nothing waits for one to turn up.
Every number that this file prints follows from formulas. It draws nothing and opens no year. See SIZING_RARE.md. python3.13 -B sizing_rare.py --plan
"""
import argparse
from math import isfinite, log, sqrt
from statistics import NormalDist, fmean
import sys

import sizing_calibration as sc
import sizing_study as st

VERSION, STATUS = "aegis.sizing-study.v3-design", "DESIGN, NOT RUN. Waits for an independent review"
# kind: (at most this often in a year, {severity: what happens}). Proposals. They are fixed before any result, from evidence outside this study.
KINDS = {
    "market falls in a day": (0.05, {"hard": "the market opens 10% lower", "extreme": "the market opens 25% lower"}),
    "crash with rebounds": (0.10, {"hard": "20% lower over 20 sessions, with a day of -10% and one of +8%", "extreme": "40% lower over 20 sessions, with a day of -20% and one of +12%"}),
    "market jumps": (0.05, {"hard": "the market opens 8% higher", "extreme": "the market opens 17% higher"}),
    "one held company falls": (0.05, {"hard": "a held share opens 40% lower", "extreme": "a held share opens 95% lower"}),
    "one held company jumps": (0.05, {"hard": "a held share opens 30% higher", "extreme": "a held share opens 100% higher"}),
}
MOST = 0.15                                                  # At most this often in a year, all kinds together. A year holds at most one of them.
HOSTS = (("sideways", "none"), ("falling", "none"), ("together", "none"))      # The markets in which rare years are made. Only for these can a verdict be given.
SIDES = ("money", "fall", "timing")
PAIRS = 12_000                                                # Years for each host, kind and severity, each run with and without the event.
YEARS = 3000                                                 # Ordinary years for each host.
GAIN = 2_500                                                 # What one account earns in a year counts up to this many bp. A loss counts in full, and without borrowing it ends at 10,000.
REACH = 2*(10_000+GAIN)                                      # So no pair can differ by more. Method and smaller size differ by at most 12,500, with the event and without it.
CLIP = 100                                                   # What helps a claim counts up to this many bp in a pair, what hurts it counts in full.
SPLIT = 0.5                                                  # The part of each family's error that belongs to the rare years.


def counted(net):
    """The year of one account in bp of the starting money, as every comparison takes it. Without this step the reach is a hope and not a bound."""
    if type(net) not in (int, float) or not isfinite(net) or net < -10_000:
        raise ValueError("A year of an account that never borrows ends at -10,000 bp or better")
    return min(net, GAIN)


def strata():
    return [(kind, how) for kind, (_, found) in KINDS.items() for how in found]


def questions():
    """How many bounds of rare years each of the three families needs: every method, host, cost, end, stratum and number, in its own direction."""
    whole = len(st.METHODS)*len(HOSTS)*len(st.COSTS)*len(st.ENDS)*len(strata())
    return {"harm": 2*whole, "help": 2*whole, "nowhere worse": 4*whole}         # Money and fall · fall and timing · money and fall, both ways.


def doubt(family):
    return st.FAMILY*SPLIT/questions()[family]


def levels():
    """The chance of error for each question about the ordinary years. All questions count, also those of a method that drops out."""
    half, places = st.FAMILY*(1-SPLIT), len(st.METHODS)*len(HOSTS)
    return {"harm": half/(2*places*len(st.COSTS)*len(st.ENDS)), "help": half/places, "nowhere worse": half/len(st.METHODS)}


def largest_mean(seen, n, chance):
    """With numbers from 0 to 1 and this average, the largest true mean that luck alone hides with more than `chance`. Hoeffding 1963, so it holds for every spread and every n."""
    line, low, high = log(1/chance)/n, seen, 1.0
    part = lambda a, b: 0.0 if a <= 0 else float("inf") if b <= 0 else a*log(a/b)
    for _ in range(80):
        mid = (low+high)/2
        low, high = (mid, high) if part(seen, mid)+part(1-seen, 1-mid) <= line else (low, mid)
    return high


def at_least(values, chance, sign=1):
    """A number that the true mean of `sign`*values does not fall below. One unseen pair of the worst size is already counted in it."""
    if any(type(x) not in (int, float) or not isfinite(x) or abs(x) > REACH for x in values):
        raise ValueError("A pair that is missing or beyond the reach")
    span = REACH+CLIP
    return CLIP-span*largest_mean(fmean((CLIP-min(sign*x, CLIP))/span for x in values), len(values), chance)


def worst(bounds):
    """The least that rare years add in a year, for every permitted mix of how often and how hard. bounds = {(kind, severity): bound}.

    The sum is straight in every frequency, so the worst mix lies in a corner: the worst kinds first, as often as allowed.
    """
    left, total = MOST, 0.0
    for value, most in sorted((min(bounds[k, how] for how in found), most) for k, (most, found) in KINDS.items()):
        if value >= 0 or left <= 0:
            break
        total, left = total+value*min(most, left), left-min(most, left)
    return total


def breaking(ordinary, values):
    """How often one kind of year may come before the average falls to the limit of harm, from the averages alone. None if it never does."""
    room, each = ordinary+st.HARM, fmean(values)
    if room <= 0:
        return 0.0
    return None if each >= 0 or room > -each else max(0.0, -room/each)


def _steady(values, above, chance, sign=1):
    """Whether the claim stands, and still stands without the one year that supports it most."""
    x = [sign*v for v in values]
    shorter = sorted(x)[:-1]
    return all(sc.luck(sc.moments(v), above) <= chance for v in (x, shorter))


def possible(side, value, paired):
    """One contrast per ordinary year. A rare pair subtracts two contrasts."""
    limit = 10_000 + (GAIN if side == "money" else 0)
    return (type(value) in (int, float) and abs(value) <= min(REACH, limit*(2 if paired else 1))
            and isfinite(value))


def judge(ordinary, rare, use):
    """{method: verdict} for the hosts alone, for every permitted mix of rare years.

    ordinary = {(method, world, edge, cost, end): {money, fall, timing: [method minus smaller size, one number a year]}}, good is above zero.
    rare = {(the same key, kind, severity): the same, [with the event minus without it]}. use = {method: (money in shares, that of the smaller size)}, ordinary years only.
    """
    keys = {(m, w, e, c, x) for m in st.METHODS for w, e in HOSTS for c in st.COSTS for x in st.ENDS}
    out = {m: dict(verdict="UNCLEAR", why=[], helps=[], harms=[]) for m in st.METHODS}
    if set(use) != set(st.METHODS) or not set(ordinary) <= keys or not set(rare) <= {(k, *s) for k in keys for s in strata()}:
        raise ValueError("Not the registered methods, hosts or strata")
    for k in keys:
        blocks = [(ordinary.get(k), YEARS), *((rare.get((k, *s)), PAIRS) for s in strata())]
        if any(b is None or set(b) != set(SIDES) or any(len(b[s]) != n for s in SIDES) for b, n in blocks):
            out[k[0]]["why"].append("missing or short: "+" / ".join(k[1:]))
        elif any(not possible(s, x, i > 0) for i, (b, _) in enumerate(blocks) for s in SIDES for x in b[s]):
            out[k[0]]["why"].append("a number that is missing or beyond the reach: "+" / ".join(k[1:]))
    for m, (big, small) in use.items():
        if any(type(z) not in (int, float) for z in (big, small)) or not (0 < big <= 1 and 0 < small <= 1) or abs(big-small) > st.SAME_USE*big:
            out[m]["why"].append("the smaller size did not use the same money")
    whole = [m for m in st.METHODS if not out[m]["why"]]
    add = lambda k, side, family, sign=1: worst({s: at_least(rare[(k, *s)][side], doubt(family), sign) for s in strata()})
    each = levels()
    for m in whole:
        mine, found = sorted(k for k in keys if k[0] == m), out[m]
        harm = {k[1:3] for k in mine for side in ("money", "fall") if _steady(ordinary[k][side], st.HARM-add(k, side, "harm", -1), each["harm"], -1)}
        help_ = {h for h in HOSTS if all(_steady(ordinary[k][side], limit-add(k, side, "help"), each["help"]) for k in mine if k[1:3] == h for side, limit in (("fall", st.HELP), ("timing", st.TIMING)))}
        safe, same = (all(_steady(ordinary[k][side], -st.HARM-add(k, side, "nowhere worse", sign), each["nowhere worse"], sign) for k in mine for side in ("money", "fall")) for sign in (1, -1))
        found.update(helps=sorted(help_), harms=sorted(harm), verdict="HARMFUL" if harm else "USEFUL" if safe and help_ else "ONLY SMALLER" if safe and same else "UNCLEAR")
    return out


def allowance(pairs, spread, average=0.0, family="nowhere worse"):
    """What one stratum adds at worst for each 1% of years, in bp, when half of its pairs lie `spread` above the average and half below."""
    return -at_least([average+spread, average-spread]*(pairs//2), doubt(family))/100


def needed(rare, wide, chance=0.9):
    """Ordinary years needed to prove "within 50 bp" where the truth is zero. `rare` = bp already taken by the rare years, `wide` = spread of one year."""
    room, z = st.HARM-rare, NormalDist().inv_cdf
    asked = 4*len(HOSTS)                                     # Costs and ends share their years.
    return None if room <= 0 else int((wide*(z(1-st.FAMILY*(1-SPLIT)/len(st.METHODS))+z(chance**(1/asked)))/room)**2)+1


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--plan", action="store_true", required=True, help="Show the design and what it needs. Formulas only")
    parser.parse_args(argv)
    print(f"AEGIS · Sizing study with rare years · {STATUS}\n")
    for kind, (most, found) in KINDS.items():
        print(f"{kind:24} at most {most:.0%} of years · "+" · ".join(f"{k}: {v}" for k, v in found.items()))
    print(f"All kinds together at most {MOST:.0%} of years. {len(strata())} strata, {len(HOSTS)} hosts, bounds: "+", ".join(f"{k} {v:,}" for k, v in questions().items()))
    print(f"\nWhat a stratum without any true difference takes from the margin of {st.HARM} bp, for each 1% of years:")
    print(f"{'pairs':>7}"+"".join(f"{f'spread {s}':>13}" for s in (0, 100, 300, 1000)))
    for n in (400, 1000, 2000, 6000, 12000):
        print(f"{n:7,}"+"".join(f"{allowance(n, s):13.2f}" for s in (0, 100, 300, 1000)))
    print(f"\nOrdinary years for each host to prove 'within {st.HARM} bp' in nine of ten studies, when the rare years take this much:")
    print(f"{'taken, bp':>10}"+"".join(f"{f'spread {s}':>13}" for s in (100, 160, 250)))
    for taken in (0, 10, 20, 30, 40, 50):
        print(f"{taken:10}"+"".join(f"{needed(taken, s) or 'never':>13}" for s in (100, 160, 250)))
    return 0


if __name__ == "__main__":
    sys.exit(main())

"""How often does the decision rule of the sizing study claim something false? Invented results only: no account, no sizing method, no study year.

It writes the rule a second time, from SIZING_STUDY.md, and tries it on results whose truth is known. See SIZING_CALIBRATION.md.
PYTHONPATH=. python3.13 -B sizing_calibration.py --repeats 90
"""
import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from math import comb, erfc, sqrt
import random
import sys

import sizing_study as st

VERSION = "aegis.sizing-calibration.v1"
SEEDS = {"practice": 20270301, "recorded": 20270302}         # The second one stays closed until Thena has reviewed this page.
YEARS, REPEATS = 400, 1000                                   # REPEATS is for the recorded run.
LIMIT = 0.05                                                 # The upper bound of every case must lie at or below it.
CELLS = [(m, w, e, c, x) for m in st.METHODS for w in st.WORLDS for e in st.EDGES for c in st.COSTS for x in st.ENDS]
BAD = ("shocks", "weak")                                     # The one bad market of two cases.

# One year of "method minus control" in bp, with a true mean of zero.
SHAPES = {
    "even": ("Ordinary years", lambda r: r.gauss(0, 160)),
    "lasting shocks": ("15% of years hold a slump that lasts, 300 bp on average with a long tail", lambda r: r.gauss(45, 120)-(r.expovariate(1/300) if r.random() < 0.15 else 0)),
    "rare losses": ("1% of years lose 3,000 bp", lambda r: r.gauss(30, 100)-(3000 if r.random() < 0.01 else 0)),
    "rare gains": ("1% of years gain 3,000 bp", lambda r: r.gauss(-30, 100)+(3000 if r.random() < 0.01 else 0)),
    "ruin": ("0.5% of years lose everything", lambda r: r.gauss(50, 100)-(10000 if r.random() < 0.005 else 0)),
}
# True means of (money, fall, timing) everywhere, and money in the one bad market.
TRUTHS = {
    "no difference": ((0, 0, 0), None),
    "at the harm limit": ((-50, -50, 0), None),
    "at the help limit": ((0, 50, 25), None),
    "help, and one bad market": ((0, 100, 60), -50),
    "the same, and one bad market": ((0, 0, 0), -50),
    "clear help": ((0, 100, 60), None),
}


def moments(x):
    n, m = len(x), sum(x)/len(x)
    d = [v-m for v in x]
    s = [v*v for v in d]
    spread = sqrt(sum(s)/n)
    return n, m, spread, sum(a*b for a, b in zip(s, d))/n/spread**3 if spread > 1e-9*max(1.0, abs(m)) else None


def luck(moment, above, shift=0.0, sign=1):
    """The chance that luck alone gives such a mean, by the larger of the usual answer and Hall's."""
    n, m, spread, skew = moment
    m, skew = sign*(m+shift), None if skew is None else sign*skew
    if skew is None:
        return float(m <= above)
    t = (m-above)/spread
    hall = t+skew*t*t/3+skew*skew*t**3/27+skew/(6*n)
    return erfc(sqrt(n)*min(t, hall)/sqrt(2))/2


def stepwise(chances, level):
    """Holm: the smallest answer meets the strictest step, and the first that fails ends it."""
    ranked, kept = sorted(chances, key=lambda k: chances[k]), set()
    for place, key in enumerate(ranked):
        if chances[key]*(len(ranked)-place) > level:
            return kept
        kept.add(key)
    return kept


def decide(noise, truth=((0, 0, 0), None)):
    """{method: (verdict, helps, harms)} of the registered rule from the moments of each cell. Money in use counts as equal."""
    means, bad = truth
    shift = lambda k, i: bad if bad is not None and i == 0 and k[1:3] == BAD else means[i]
    p = lambda k, i, above, sign=1: luck(noise[k][i], above, shift(k, i), sign)
    third = st.ALPHA/3
    harms = {k[:3] for k, _ in stepwise({(k, i): p(k, i, st.HARM, -1) for k in noise for i in (0, 1)}, third)}
    groups = {}
    for k in noise:
        groups.setdefault(k[:3], []).append(k)
    helps = stepwise({g: max(max(p(k, 1, st.HELP), p(k, 2, st.TIMING)) for k in ks) for g, ks in groups.items()}, third)
    out = {}
    for m in st.METHODS:
        mine = [k for k in noise if k[0] == m]
        above = all(p(k, i, -st.HARM) <= third/4 for k in mine for i in (0, 1))
        below = above and all(p(k, i, -st.HARM, -1) <= third/4 for k in mine for i in (0, 1))
        harm, help_ = ({g[1:] for g in found if g[0] == m} for found in (harms, helps))
        out[m] = "HARMFUL" if harm else "USEFUL" if above and help_ else "ONLY SMALLER" if below else "UNCLEAR", help_, harm
    return out


def wrong(found, truth):
    """The false claims of one whole study, given what is true."""
    (money, fall, time), bad = truth
    lowest, out = min(money, fall, money if bad is None else bad), set()
    for verdict, helps, harms in found.values():
        if harms and lowest >= -st.HARM:
            out.add("harm")
        if helps and (fall <= st.HELP or time <= st.TIMING):
            out.add("help")
        if verdict == "USEFUL" and (lowest <= -st.HARM or fall <= st.HELP or time <= st.TIMING) or verdict == "ONLY SMALLER" and (lowest <= -st.HARM or max(money, fall) >= st.HARM):
            out.add(verdict)
    return out


def noise(shape, repeat, part="practice", years=YEARS):
    """Moments of every cell in one invented study. Methods and markets are drawn apart, which gives luck the most chances. Costs and ends share their years, with a tenth of their own."""
    if part != "practice":
        raise ValueError("The recorded calibration waits for an independent review")
    r, draw = random.Random(f"{VERSION}/{SEEDS[part]}/{shape}/{repeat}"), SHAPES[shape][1]
    small = [r.gauss(0, 16) for _ in range(5*years)]
    out = {}
    for m in st.METHODS:
        for w in st.WORLDS:
            for e in st.EDGES:
                base = [[draw(r) for _ in range(years)] for _ in range(3)]
                for c in st.COSTS:
                    for x in st.ENDS:
                        starts = [r.randrange(4*years) for _ in base]
                        out[m, w, e, c, x] = tuple(moments([a+b for a, b in zip(col, small[o:o+years])]) for col, o in zip(base, starts))
    return out


def upper(errors, repeats, doubt):
    """The largest rate that still gives this few errors with the chance `doubt` (Clopper and Pearson)."""
    if errors >= repeats:
        return 1.0
    low, high = errors/repeats, 1.0
    for _ in range(60):
        rate = (low+high)/2
        if sum(comb(repeats, k)*rate**k*(1-rate)**(repeats-k) for k in range(errors+1)) > doubt:
            low = rate
        else:
            high = rate
    return high


def unseen(level=st.FAMILY/len(st.METHODS), years=YEARS):
    """How often a year may go wrong without showing up once in the study, at the level of "nowhere worse"."""
    return 1-level**(1/years)


def one(job):
    shape, repeat = job
    data, out = noise(shape, repeat), {}
    for name, truth in TRUTHS.items():
        found = decide(data, truth)
        out[name] = wrong(found, truth), Counter(v for v, *_ in found.values())
    return shape, out


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--repeats", type=int, choices=range(2, 1001), default=90, metavar="2-1000")
    n = parser.parse_args(argv).repeats
    errors, verdicts = {}, {}
    with ProcessPoolExecutor(9) as pool:
        for shape, out in pool.map(one, [(s, k) for s in SHAPES for k in range(n)], chunksize=4):
            for name, (bad, found) in out.items():
                errors.setdefault((name, shape), Counter()).update([*bad, *(["any"] if bad else [])])
                verdicts.setdefault((name, shape), Counter()).update(found)
    doubt = 0.05/len(errors)
    print(f"AEGIS · the decision rule of the sizing study on invented results · {n} whole studies for each shape · PRACTICE, not the recorded calibration\n")
    print(f"{'truth':30} {'years':15} {'false claims':>12} {'at most':>8}  {'':12} which · verdicts of four methods")
    held = True
    for (name, shape), bad in sorted(errors.items(), key=lambda x: (list(TRUTHS).index(x[0][0]), list(SHAPES).index(x[0][1]))):
        most = upper(bad["any"], n, doubt)
        state = "holds" if most <= LIMIT else "FAILS" if bad["any"]/n > LIMIT else "inconclusive"
        held &= most <= LIMIT
        print(f"{name:30} {shape:15} {bad['any']/n:12.1%} {most:8.1%}  {state:12} "+", ".join(f"{k} {v}" for k, v in sorted(bad.items()) if k != "any")+" · "+", ".join(f"{k.lower()} {v/n/4:.0%}" for k, v in verdicts[name, shape].most_common()))
    print(f"\nEach bound holds with {1-doubt:.2%}, so all of them together with 95%. The rule {'holds' if held else 'is NOT shown to hold'} everywhere.")
    print(f"A disaster in fewer than {unseen():.2%} of years can stay unseen in {YEARS} years. No test of the results can find it.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

"""Do refused setups cost money or save it? Two rules of the swing scan, tried in invented markets whose truth is known. Practice, and no rule changes.

An invented market cannot say what real volume or real gaps mean. It can say what each answer would look like, whether the account would show it,
and how many refused setups it takes to tell the answers apart. See REJECTIONS.md. PYTHONPATH=. python3.13 -B rejection_study.py --seeds 20
"""
import argparse
from bisect import bisect
from concurrent.futures import ProcessPoolExecutor
from datetime import date
from fractions import Fraction as F
from math import exp, sqrt
from random import Random
from statistics import NormalDist, fmean, stdev
import sys

import adaptive_risk as risk
from capital_scan import FIRST, HOLD, NAMES
import capital_use as use
import risk_rehearsal as rr
import sessions

FIRST_SEED, SPAN = 1000, 5                                   # Seeds of #115 are not used again. An effect lasts five sessions, like a plan.
HIGH = 0.15                                                  # About how often volume is at least 1.5 times the usual.
TRUTHS = {                                                   # (what high volume adds in five sessions, what an opening gap does again in five sessions)
    "they say nothing": (0.0, 0.0),
    "high volume runs on": (0.015, 0.0),
    "high volume falls back": (-0.015, 0.0),
    "gaps run on": (0.0, 1.0),
    "gaps fall back": (0.0, -1.0),
}
RULES = ("relative volume", "entry zone")
MARKETS = ("down", "neutral", "up")
VOLUME = (0.5, 1.0)                                          # Bands for the refused setups.


def world(days, seed, market, truth):
    """The generated prices of capital_scan.py, with one more push. With "they say nothing" it is the same to the last cent.

    Volume pushes up after a high day and a little down after any other, so that on average it moves nothing. A gap is even on average already.
    """
    high, gap = TRUTHS[truth]
    start = sessions.DAYS.index(FIRST)
    dates = sessions.DAYS[start-219:start+days+HOLD]
    shift, rng, drift, factors = {"neutral": 0, "up": 0.002, "down": -0.002}[market], Random(seed), 0, []
    for _ in dates:
        if rng.random() < 0.04:
            drift = rng.gauss(0, 0.003)
        factors.append(shift+drift+rng.gauss(0, 0.008))
    bars = {}
    for name in NAMES:
        rng = Random(f"{seed}/{name}")
        price, rows, loud, gaps = rng.randrange(4000, 16000), [], [], []
        for day, whole in zip(dates, factors, strict=True):
            opening = round(price*exp(rng.gauss(0, 0.006)))
            gaps.append(opening/price-1)                     # A gap works from this opening on, volume from the next day on.
            extra = high/SPAN*sum(loud[-SPAN:])+gap/SPAN*sum(gaps[-SPAN:])
            close = round(opening*exp(whole+(0 if name == "SPY" else rng.gauss(0, 0.013))+extra))
            top = round(max(opening, close)*exp(abs(rng.gauss(0, 0.005))))
            low = round(min(opening, close)*exp(-abs(rng.gauss(0, 0.005))))
            rows.append([str(day), opening, top, low, close, int(3_000_000*exp(rng.gauss(0, 0.5)))])
            loud.append(0 if len(rows) < 21 else 1 if relative(rows) >= 1.5 else -HIGH/(1-HIGH))
            price = close
        bars[name] = rows
    return bars


def relative(rows):
    """Volume of the last row against the average of the twenty before it."""
    return rows[-1][5]/fmean(r[5] for r in rows[-21:-1])


def alone(tape, signal, i, policy, costs):
    """Net result in bp of one setup bought at the next opening, minus what the average share did until the same evening. None beyond its stop or target.

    Without that comparison a rising market would make every refused setup look like a missed profit.
    """
    rows = [{b.security: b for b in d.bars} for d in tape.days[i+1:i+1+signal.hold]]
    entry = rows[0][signal.security].opening
    if not signal.stop < entry < signal.target:
        return None
    for n, today in enumerate(rows, 1):
        if end := rr.exit_at(signal, today[signal.security], n, policy.ambiguity):
            usual = sum(today[k].close/rows[0][k].opening-1 for k in today)/len(today)
            return float((end[0]-entry-policy.fee(entry, costs)-policy.fee(end[0], costs))/entry-usual)*10_000


def place(tape, signal, i):
    """Where the next opening is. Whether the price comes back later that day is not known then, and says how the trade went. So it is never a group here."""
    b = next(b for b in tape.days[i+1].bars if b.security == signal.security)
    return "inside" if signal.low <= b.opening <= signal.high else "below" if b.opening < signal.low else "above"


def summary(got, tape, policy, costs):
    """The account in numbers, in bp of its start. The costs follow from each result, since every cost is one share of the traded money."""
    rate, setups, paid = policy.fee(F(1), costs), {s.key: (s, i) for i, d in enumerate(tape.days) for s in d.signals}, F(0)
    for key, (q, net) in got["trades"].items():
        s, i = setups[key]
        bought = q*next(b.opening for b in tape.days[i+1].bars if b.security == s.security)
        paid += rate*(bought+(net+bought*(1+rate))/(1-rate))
    peak, fall = got["navs"][0], F(0)
    for x in got["navs"]:
        peak = max(peak, x)
        fall = max(fall, 1-x/peak)
    return dict(net=float(got["net"]), use=float(got["use"])*10_000, fall=float(fall)*10_000, costs=float(paid), trades=len(got["trades"]))


def one(job):
    """Everything about one invented market: both rules with the whole account, and every refused setup by itself."""
    seed, market, truth, count, costs = job
    bars, policy = world(count, seed, market, truth), risk.revised("balanced", carry_close=True)
    rr.require(not policy.minimum, "Costs must be a share of the money")
    table = use.raw(bars, count)
    normal, _ = use.signals(bars, table)
    base, out, single = use.account(normal, policy, costs=costs), {}, []
    for rule in RULES:
        lifted = frozenset((rule,))
        tape = use.signals(bars, table, lifted)[0] if rule == "relative volume" else normal
        without = use.account(tape, policy, lifted, costs)
        small = use.smaller(tape, policy, lifted, base["use"], costs)
        parts = use.compare(without, base)
        out[rule] = dict({k: float(parts[k]) for k in ("avoided", "missed", "added", "effect")}, better=float(base["net"]-small["net"]),
                         calmer=summary(small, tape, policy, costs)["fall"]-summary(base, normal, policy, costs)["fall"],      # Below zero: at equal money in shares, the rule falls further.
                         without=summary(without, tape, policy, costs), small=summary(small, tape, policy, costs))
        for i, d in enumerate(tape.days):
            for s in d.signals:
                loud = relative(bars[s.security][:159+i+1])
                if rule == "relative volume" and loud >= 1.5:
                    continue                                 # Not refused for its volume.
                where, net = place(tape, s, i), alone(tape, s, i, policy, costs)
                if net is None or rule == "relative volume" and where != "inside":
                    continue
                single.append((where if rule == "entry zone" else "refused for volume", net))
                if rule == "relative volume":
                    single.append((("volume below 0.5", "volume 0.5 to 1", "volume 1 to 1.5")[bisect(VOLUME, loud)], net))
    return seed, market, truth, dict(base=summary(base, normal, policy, costs), rules=out, single=single)


def spread(x):
    return fmean(x), stdev(x)/sqrt(len(x))


def average(rows):
    """(mean, error, number, spread of one setup, how many setups count as one) where rows = [[results of one seed]]. Setups of one seed may move together."""
    whole = [x for r in rows for x in r]
    n, k = len(whole), len(rows)
    mean = fmean(whole)
    error, plain = sqrt(sum(sum(x-mean for x in r)**2 for r in rows)*k/(k-1))/n, stdev(whole)/sqrt(n)
    return mean, error, n, stdev(whole), (error/plain)**2


def verdict(mean, error, questions, seeds):
    """Fixed before the first measurement. The error is widened for all questions together."""
    z = NormalDist().inv_cdf(1-0.025/questions)*(1+2/seeds)  # A little more for the unknown spread.
    return "PRESERVES" if mean-z*error > 0 else "LOSES" if mean+z*error < 0 else "not shown"


def setups_needed(effect, deviation, together):
    """Refused setups needed to see a true average of `effect` bp in nine of ten tries, one question, both directions."""
    z = NormalDist().inv_cdf
    return int(((z(0.975)+z(0.9))*deviation/effect)**2*max(1, together))+1


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--seeds", type=int, choices=range(2, 201), default=20, metavar="2-200")
    parser.add_argument("--days", type=int, choices=range(20, 91), default=60, metavar="20-90")
    parser.add_argument("--costs", type=int, choices=(1, 2), default=1)
    a, found = parser.parse_args(argv), {}
    with ProcessPoolExecutor(8) as pool:
        for seed, market, truth, row in pool.map(one, [(s, m, t, a.days, a.costs) for t in TRUTHS for s in range(FIRST_SEED, FIRST_SEED+a.seeds) for m in MARKETS], chunksize=3):
            found.setdefault(truth, {}).setdefault(seed, []).append(row)
    print(f"AEGIS · refused setups in invented markets · {a.seeds} seeds in {len(MARKETS)} markets for each truth · {a.days} evenings · costs {a.costs}× · practice, no evidence about real shares\n")
    print("bp of the account. Effect = with the rule minus without it. Better and calmer = compared with the account without the rule, traded smaller until equal money is in shares\n")
    for rule in RULES:
        print(f"{rule.upper()}\n{'truth':24}{'avoided':>8}{'missed':>8}{'other':>7}{'effect':>16}{'better than smaller':>21}  {'verdict':10}{'in shares':>16}{'fall':>16}{'calmer than smaller':>21}{'costs':>14}")
        for truth, seeds in found.items():
            g = lambda f: spread([fmean(map(f, x)) for x in seeds.values()])
            r = lambda k: g(lambda x: x["rules"][rule][k])
            pair = lambda k, size=1: f"{g(lambda x: x['base'][k])[0]/size:.2f}/{g(lambda x: x['rules'][rule]['without'][k])[0]/size:.2f}"
            print(f"{truth:24}{r('avoided')[0]:8.1f}{r('missed')[0]:8.1f}{r('added')[0]:+7.1f}{r('effect')[0]:+9.1f} ± {r('effect')[1]:4.1f}{r('better')[0]:+13.2f} ± {r('better')[1]:5.2f}  {verdict(*r('better'), len(RULES)*len(TRUTHS), a.seeds):10}"
                  f"{pair('use', 100)+' %':>16}{pair('fall'):>16}{r('calmer')[0]:+13.2f} ± {r('calmer')[1]:5.2f}{pair('costs'):>14}")
        print("in shares, fall and costs: with the rule / without it\n")
    print("EVERY SETUP BY ITSELF, bought at the next opening. Net bp of the price, compared with the average share until the same evening")
    groups = ("inside", "below", "above", "refused for volume", "volume below 0.5", "volume 0.5 to 1", "volume 1 to 1.5")
    print(f"{'truth':24}"+"".join(f"{g:>20}" for g in groups))
    for truth, seeds in found.items():
        cells = {g: average([[x for r in rows for k, x in r["single"] if k == g] for rows in seeds.values()]) for g in groups}
        print(f"{truth:24}"+"".join(f"{f'{m:+.0f} ± {e:.0f} ({n:,})':>20}" for m, e, n, *_ in (cells[g] for g in groups)))
        if truth == "they say nothing":
            plain = cells
    print("\nRefused setups needed to see a true average in nine of ten tries")
    for g in ("refused for volume", "above"):
        *_, deviation, together = plain[g]
        print(f"  {g:20} one setup varies by {deviation:.0f} bp, {max(1, together):.1f} count as one · "+" · ".join(f"{e} bp: {setups_needed(e, deviation, together):,}" for e in (10, 25, 50, 100)))
    return 0


if __name__ == "__main__":
    sys.exit(main())

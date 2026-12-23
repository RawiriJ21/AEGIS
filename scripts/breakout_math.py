"""Numbers behind BREAKOUT_AUDIT.md. Generated prices and arithmetic only. No archive, no network."""
import argparse
from math import exp, sqrt
from multiprocessing import Pool
from pathlib import Path
import random
from statistics import NormalDist, fmean, median, stdev
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import execution_costs
import feasibility
import intraday_study
import quant_study
import regimes
import setup_study
from study_output import aligned

COSTS = execution_costs.assumptions(4, 3)
# Assumptions, not estimates: a USD 100 stock moving 2.5% a day, with a 1.5% premarket range.
PRICE, DAILY_VOL, RANGE = 10000, 0.025, 150
MINUTES, TICKS, HOLD = 150, 12, setup_study.HOLD
STEP = PRICE*DAILY_VOL/sqrt(390*TICKS)
PARTS = 8
Z = NormalDist().inv_cdf


def session(rng, push, near):
    """A fair random walk in cents. After the first break it drifts `push` bp that way over 30 minutes.

    Opens in the middle of the range, or 10 cents under the upper level when `near` is set."""
    upper = PRICE+(10 if near else RANGE//2)
    lower = upper-RANGE
    price, bars, drift, left = float(PRICE), [], 0.0, 0
    for i in range(MINUTES):
        ticks = []
        for _ in range(TICKS):
            price += rng.gauss(0, STEP) + (drift if left > 0 else 0)
            left -= 1
            ticks.append(round(price))
            if push and not drift and not lower <= ticks[-1] <= upper:
                drift = (1 if ticks[-1] > upper else -1)*push*PRICE/10000/(HOLD*TICKS)
                left = HOLD*TICKS
        bars.append([i, ticks[0], max(ticks), min(ticks), ticks[-1], max(1, round(1000*exp(rng.gauss(0, .5))))])
    return bars, upper, lower


def seen_inside(bars, entry, sign, trigger):
    """Was price at or inside the level at any point in the window? Counts entries already inside.

    The window runs from the entry bar for up to 30 bars, ends with the data and ignores exits."""
    return any(sign*(b[3 if sign == 1 else 2]-trigger) <= 0 for b in bars[entry:entry+HOLD])


def retested(bars, trade, sign, trigger):
    """Did price come back to the level while the trade was open? Only for entries beyond the level.

    None means the question does not apply, or the order inside a target minute is unknown."""
    entry, end = trade["entry_minute"], trade["exit_minute"]
    if not trade["beyond_trigger_at_entry"]:
        return None
    def touched(b):
        return sign*(b[3 if sign == 1 else 2]-trigger) <= 0
    if any(touched(b) for b in bars[entry:end]):
        return True
    if trade["exit_reason"] == "target":
        opening = bars[end][1]
        if sign*(opening-trigger) <= 0:
            return True  # The opening print is at or inside the level, before the target.
        if sign*(opening-round(100*trade["exit_reference"])) >= 0:
            return False  # A target gap exits at the open.
        return None if touched(bars[end]) else False
    return touched(bars[end])


def part(job):
    seed, count, push, near = job
    rng, rows = random.Random(seed), []
    for _ in range(count):
        bars, upper, lower = session(rng, push, near)
        for side, trigger, stop in (("long", upper, lower), ("short", lower, upper)):
            row = dict(symbol="SIM", side=side, status="order_unknown", trigger=trigger/100, invalidation=stop/100,
                       target=(2*trigger-stop)/100, open=bars[0][1]/100, high=max(b[2] for b in bars)/100,
                       low=min(b[3] for b in bars)/100)
            row = intraday_study.compare(row, bars, MINUTES, COSTS)
            for rule, m in setup_study.evaluate(row, bars, COSTS).items():
                if m["status"] == "unresolved":
                    rows.append((rule, side, None))
                if m["status"] != "modelled":
                    continue
                sign, i = (1 if side == "long" else -1), m["signal_minute"]
                rows.append((rule, side, dict(
                    gross=10000*m["gross_usd"]/m["entry_reference"], net=10000*m["net_usd"]/m["entry_reference"],
                    r=m["net_r"], cost_r=m["costs_usd"]/m["risk_usd"], reason=m["exit_reason"],
                    inside=sign*(bars[i][4]-trigger) <= 0,
                    beyond=m["beyond_trigger_at_entry"], seen=seen_inside(bars, i+1, sign, trigger),
                    retest=retested(bars, m, sign, trigger),
                    vwap=quant_study.measure("SIM", side, bars[:i+1], [], "", None)["signed_distance_bps"])))
    return rows


def simulate(pool, seed, paths, push=0, near=False):
    jobs = [(seed*1000+k, paths//PARTS, push, near) for k in range(PARTS)]
    return [row for rows in pool.map(part, jobs) for row in rows]


def pick(rows, rule, side=None):
    return [r for name, s, r in rows if r and name == rule and side in (None, s)]


def spread(values):
    return f"{fmean(values):+.1f} ± {1.96*stdev(values)/sqrt(len(values)):.1f}"


def share(flags):
    return f"{100*fmean(flags):.0f}%"


def simulated(paths, seed):
    with Pool(4) as pool:
        fair = simulate(pool, seed, paths)
        pushed = {f: simulate(pool, seed+f, paths, f) for f in (10, 20, 40)}
        close = simulate(pool, seed+100, paths//2, near=True)
    print("1. Fair market through the real engine · mean bp per trade ± 95%")
    table = [("Rule", "Side", "Trades", "Unknown", "Gross bp", "Net bp", "Mean net R", "Cost in R")]
    for rule in setup_study.EXPERIMENTS:
        for side in ("long", "short"):
            t = pick(fair, rule, side)
            table.append((setup_study.NAMES[rule], side, len(t), sum(r is None and (rule, side) == (n, s) for n, s, r in fair),
                          spread([x["gross"] for x in t]), spread([x["net"] for x in t]),
                          f"{fmean(x['r'] for x in t):+.3f}", f"{fmean(x['cost_r'] for x in t):.3f}"))
    aligned(table)
    control = pick(fair, "exit_30")
    noise = stdev(x["gross"] for x in control)
    print(f"\nExit 30m · {share([x['reason'] == 'hold_limit' for x in control])} leave on the time cap · one trade varies by {noise:.0f} bp")

    print("\n2. False breakouts happen by chance · same fair market")
    print(f"Break minute closes back on or inside the level · {share([x['inside'] for x in control])}")
    print(f"Price at or inside the level at some point in the next 30 minutes, entries inside included · "
          f"{share([x['seen'] for x in control])}")
    beyond = [x["retest"] for x in control if x["beyond"]]
    known = [x for x in beyond if x is not None]
    print(f"Entered beyond the level · {share([x['beyond'] for x in control])} · {len(beyond)} trades")
    print(f"Of those, price came back to the level while the trade was open · {share(known)} "
          f"of {len(known)} with known order · {len(beyond)-len(known)} unknown")
    print("\n3. Session VWAP mostly repeats 'close beyond the level'")
    for where, trades in (("mid-range", control), ("10c from the level", pick(close, "exit_30", "long"))):
        for name, inside in (("beyond", False), ("inside", True)):
            group = [x["vwap"] > 0 for x in trades if x["inside"] == inside]
            print(f"Opened {where}, closed {name} · on the break's side of VWAP · {100*fmean(group):.1f}% of {len(group)}")

    print("\n4. A planted drift after the break · what the engine recovers")
    table = [("Drift over 30m", "Gross bp", "Net bp", "2× net bp", "Kept")]
    for f, rows in pushed.items():
        t = pick(rows, "exit_30")
        gross, net = fmean(x["gross"] for x in t), fmean(x["net"] for x in t)
        table.append((f"{f} bp", spread([x["gross"] for x in t]), f"{net:+.1f}", f"{2*net-gross:+.1f}", f"{100*gross/f:.0f}%"))
    aligned(table)
    return noise


def sample_size(noise):
    print(f"\n5. Trading days needed to find a net edge 80% of the time · {noise:.0f} bp per trade")
    print("Trades on one day share a market move. Correlation 0.3 is an assumption.")
    table = [("Net edge", "1 trade a day", "3 a day", "3 a day, years")]
    for edge in (5, 10, 20):
        need = [((Z(.975)+Z(.8))*noise/edge)**2*(1+(m-1)*.3)/m for m in (1, 3)]
        table.append((f"{edge} bp", *(f"{n:,.0f}" for n in need), f"{need[1]/252:.1f}"))
    aligned(table)
    for name, days in (("60 discovery days", 60), ("20 reserve days", 20)):
        found = [(Z(.975)+Z(.8))*noise*sqrt((1+(m-1)*.3)/m/days) for m in (1, 3)]
        print(f"{name} could reliably find about {found[0]:.0f} bp (one trade a day) or {found[1]:.0f} bp (three a day)")
    print(f"Daily breakdown, hedged range ±146 bp on nine blocks · smallest edge {feasibility.detectable(146, 9):.0f} bp")


def costs_and_holding():
    print("\n6. Cost against ordinary movement · why short holds are harder")
    table = [("Hold", "Cost bp", "Typical move bp", "Cost / move")]
    funding = 10000*regimes.ps.FUNDING*7/365
    for name, days, cost in (("30 minutes", HOLD/390, 10), ("1 session", 1, 10), ("5 sessions, long", 5, 10+funding)):
        move = 10000*DAILY_VOL*sqrt(days)
        table.append((name, f"{cost:.0f}", f"{move:.0f}", f"{cost/move:.3f}"))
    aligned(table)
    print("\n7. One-cent minimum spread against the 4 bp assumption · round trip including 3 bp slippage a side")
    table = [("Price", "Modelled bp", "With a 1c spread", "Understated")]
    for price in (7, 12, 20, 25, 100):
        real = max(4, 100/price)+6
        table.append((f"USD {price}", "10.0", f"{real:.1f}", f"{real-10:.1f}"))
    aligned(table)
    print("\n8. Target and stop · range w, entry d past the level, negative is inside")
    print("Hit rates assume no edge, no time limit and exits filled exactly at the levels")
    table = [("Entry past level", "Reward / risk", "Fair hit rate", "Needed after costs", "Extra")]
    w = 150
    for d in (-15, 0, 5, 15, 30):
        fair = (w+d)/(2*w)
        table.append((f"{d} bp of {w}", f"{(w-d)/(w+d):.2f}", f"{fair:.1%}", f"{fair+10/(2*w):.1%}", f"{10/(2*w):.1%}"))
    aligned(table)


def indicators(seed):
    rng = random.Random(seed)
    def volume():
        return exp(rng.gauss(0, .5))
    print("\n9. Indicator noise and warm-up")
    for n in (5, 20):
        draws = sorted(volume()/median(volume() for _ in range(n)) for _ in range(20000))
        print(f"RVOL on an ordinary day, median of {n} prior sessions · 95% of readings {draws[500]:.2f}x to {draws[19500]:.2f}x"
              f" · below 1.0x {share([x < 1 for x in draws])}")
    print("Volume close filter on ordinary volume that decays after the open (assumed 1 + 4·e^(-t/15))")
    def curve(t):
        return 1+4*exp(-t/15)
    rates = []
    for t in (5, 15, 30, 120):
        hits = [curve(t)*volume() >= 1.5*median(curve(t-k)*volume() for k in range(1, 6)) for _ in range(20000)]
        rates.append(f"minute {t} {share(hits)}")
    print("Passes 1.5x by chance · " + " · ".join(rates))
    print(f"ATR14 from 21 sessions · weight still on the plain average of the first 14 · {(13/14)**7:.0%}")
    print(f"EMA20 after 30 closes, the first breadth session · weight still on the first 20-day average · {(19/21)**10:.0%}")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--paths", type=int, default=16000, help="Generated sessions per case")
    parser.add_argument("--seed", type=int, default=1)
    args = parser.parse_args(argv)
    noise = simulated(args.paths, args.seed)
    sample_size(noise)
    costs_and_holding()
    indicators(args.seed)


if __name__ == "__main__":
    main()

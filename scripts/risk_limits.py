"""Do the proposed Stage 2 account limits work together? Invented returns, fixed seed. Not a strategy test."""
from math import exp, sqrt
import random

SEED, RUNS = 20261222, 4000
RISK, CAP, OPEN_RISK, DRAWDOWN = 0.005, 0.10, 0.02, 0.10


def sizing():
    print("Stop distance   Size wanted   Size allowed   Risk actually taken")
    for stop in (0.01, 0.02, 0.05, 0.08, 0.15):
        want = RISK/stop
        size = min(want, CAP)
        print(f"{stop:>12.0%} {want:>13.1%} {size:>14.1%} {size*stop:>20.2%}")


def gaps():
    print("\nFour full-size positions, each planned to lose 0.5%, all gap past a 5% stop overnight")
    for gap in (0.05, 0.10, 0.20, 0.40):
        print(f"  {gap:.0%} gap · account loses {4*CAP*gap:.1%} against a 2% daily limit")


def drawdowns(rng):
    """One trade at a time, each risking 0.5% of current equity. Wins are 1.5 times losses."""
    print("\nChance of reaching the 10% drawdown limit, wins 1.5 times losses, trades independent")
    print("Average result per trade      100 trades   250 trades   500 trades")
    for edge in (-0.10, 0.0, 0.10, 0.20):
        win, hits = (1+edge)/2.5, [0, 0, 0]
        for _ in range(RUNS):
            value = peak = 1.0
            for n in range(500):
                value *= 1+RISK*(1.5 if rng.random() < win else -1)
                peak = max(peak, value)
                if value <= peak*(1-DRAWDOWN):
                    for k, limit in enumerate((100, 250, 500)):
                        hits[k] += n < limit
                    break
        print(f"  {edge:+.2f} of the amount risked  "+"".join(f"{h/RUNS:>11.0%}  " for h in hits))


def market(rng):
    """A fully invested stock portfolio: 8% a year, volatility that drifts and clusters around 16%."""
    days = daily = weeks = weekly = halted = 0
    for _ in range(1000):
        level, path = 0.0, [1.0]
        for _ in range(252):
            level = 0.98*level+0.08*rng.gauss(0, 1)
            sd = 0.16/sqrt(252)*exp(level-0.08)
            path.append(path[-1]*(1+0.08/252+sd*rng.gauss(0, 1)))
        days += 252
        daily += sum(b/a-1 <= -0.02 for a, b in zip(path, path[1:]))
        weeks += 50
        weekly += sum(path[i+5]/path[i]-1 <= -0.04 for i in range(0, 250, 5))
        peak = 0
        for x in path:
            peak = max(peak, x)
            if x <= 0.9*peak:
                halted += 1
                break
    print("\nThe same limits on a fully invested stock portfolio, such as the monthly momentum book")
    print(f"  2% daily limit hit about {252*daily/days:.0f} days a year · 4% weekly limit about {50*weekly/weeks:.1f} weeks a year")
    print(f"  10% drawdown limit reached in {halted/1000:.0%} of years")


if __name__ == "__main__":
    print("INVENTED RETURNS · checks the arithmetic of the limits, not any strategy\n")
    sizing()
    gaps()
    rng = random.Random(SEED)
    drawdowns(rng)
    market(rng)

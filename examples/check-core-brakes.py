"""Study S20 a second time, written from CORE_BRAKES.md and not from core_brakes.py. Two pots of money, 50 digits.

It only compares numbers with the study. It is the same single run and tries nothing else. PYTHONPATH=. python3.13 -B examples/check-core-brakes.py
"""
from decimal import Decimal as D, getcontext
import sys

getcontext().prec = 50


def second(rows, side):
    """rows = [[year, month, momentum % or None, market above bills %, bills %]]. `side` = cost of one side of a trade."""
    level, ends, months = D(1), [D(1)], []
    for year, month, high, excess, bill in rows:
        last = ends[-10:]                                    # The last ten month-ends, this one included.
        months.append((year, D(high)/100 if high is not None else None, D(bill)/100, len(ends) < 11 or ends[-1]*10 >= sum(last)))
        level *= 1+(D(excess)+D(bill))/100
        ends.append(level)
    months = [m for m in months if m[0] >= 1928]
    average = D(sum(m[3] for m in months))/len(months)
    out = {}
    for name in ("full", "mine", "less"):
        stock, bank, start, high, fall, yearly = D(0), D(1), D(1), D(1), D(0), []
        for i, (year, top, bill, inside) in enumerate(months):
            money = stock+bank
            want = money*(D(1) if name == "full" else D(int(inside)) if name == "mine" else average)
            cost = side*(abs(want-stock)+D("0.7")*want)
            a, b = want*(1+top), (money-want)*(1+bill)
            end = a+b-cost
            stock, bank = end*a/(a+b), end*b/(a+b)
            high = max(high, end)
            fall = max(fall, 1-end/high)
            if i % 12 == 11:
                yearly.append(end/start-1)
                start = end
        out[name] = yearly, fall
    bills = []
    for i in range(0, len(months), 12):
        g = D(1)
        for m in months[i:i+12]:
            g *= 1+m[2]
        bills.append(g-1)
    mean = lambda v: sum(v)/len(v)
    lost = lambda x: max(D(0), D("-0.1")-x)
    saved = [lost(b)-lost(a) for a, b in zip(out["mine"][0], out["less"][0])]
    given = [a-b for a, b in zip(out["mine"][0], out["less"][0])]
    both = [a+b for a, b in zip(saved, given)]
    n, m = len(both), mean(both)
    half = D("1.984723")*(sum((x-m)**2 for x in both)/(n-1)/n).sqrt()       # Student t, 97 degrees of freedom.
    profit = {k: mean(v[0])-mean(bills) for k, v in out.items()}
    marks = dict(better=m > half, saves=mean(saved) > 0, keeps=profit["mine"] >= D("0.75")*profit["full"] > 0, falls=out["mine"][1] <= D("0.75")*out["full"][1],
                 lasts=mean(both[:n//2]) > 0 and mean(both[n//2:]) > 0)
    return dict(years=n, held=average, score=m, low=m-half, high=m+half, saved=mean(saved), given=mean(given), profit=profit, fall={k: v[1] for k, v in out.items()}, marks=marks)


def compare(record):
    """[(what, study, second)] that differ, and the second calculation at doubled costs."""
    import core_brakes as cb
    out = []
    for costs in (1, 2, 10):
        x, y = cb.judge(*cb.history(record), costs), second(record["rows"], D("0.0005")*costs)
        pairs = [("held", x["held"], y["held"]), ("saved", x["saved"], y["saved"]), ("given", x["given"], y["given"]), *zip(("score", "low", "high"), x["score"], (y["score"], y["low"], y["high"]))]
        pairs += [(f"{k} {what}", x["rows"][k][what], y[b][k]) for k in ("full", "mine", "less") for what, b in (("profit", "profit"), ("worst", "fall"))]
        out += [(costs, k, a, float(b)) for k, a, b in pairs if abs(a-float(b)) > 1e-6]
        out += [(costs, k, a, y["marks"][k]) for k, a in x["marks"].items() if a != y["marks"][k]]
    return out, y


def main():
    import core_brakes, long_history, snapshots
    if not core_brakes.OPEN:
        print("Locked. No file was opened.", file=sys.stderr)
        return 1
    wrong, _ = compare(long_history.load(snapshots.ROOT)[0])
    print("The second calculation agrees at all three costs, every number and every mark." if not wrong else f"DIFFERENT: {wrong}")
    return int(bool(wrong))


if __name__ == "__main__":
    sys.exit(main())

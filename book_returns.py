"""M4. Returns, falls and turnover from the P4 ledger. Invented data only.

A day counts only if every holding had a real closing price. An old price never becomes a 0% return.
"""
import argparse
from fractions import Fraction
import math
from statistics import stdev
import sys

from book_ledger import Calculation, FILLED, example
from sessions import DAYS

VOLATILITY_DAYS = 60


def series(calc, name):
    """[(session, equity, money added)] for every US session since the strategy opened. Equity is None without real prices."""
    known = {d: books[name] for d, books in calc.days.items() if name in books}
    if not known:
        raise ValueError(f"Strategy {name} has no days")
    rows, before = [], None
    for day in map(str, DAYS):
        if not min(known) <= day <= max(known):
            continue
        b = known.get(day)
        if b is None:                                        # Nothing was recorded. Only a book with no holdings has a known value.
            rows.append((day, None if before["holdings"] else before["equity"], Fraction(0)))
            continue
        rows.append((day, b["equity"] if b["complete"] else None, b["deposits"]-(before["deposits"] if before else 0)))
        before = b
    return rows


def paid(calc, name):
    """{day: fees and funding charged that day}."""
    found, before = {}, Fraction(0)
    for day, books in sorted(calc.days.items()):
        if name in books:
            total = books[name]["fees"]+books[name]["funding"]
            found[day], before = total-before, total
    return found


def chain(rows, costs=None):
    """Time-weighted growth. Money added or taken out counts from the start of its day.

    `single` holds returns over exactly one session, which statistics may use. `spans` holds returns across missing
    prices. They belong in the total but are not daily returns. If money moves while a value is unknown, the total
    cannot be worked out, so it is withheld from there on.

    With `costs`, each period's own fees and funding are added back first. That gives the return before costs on the
    money actually invested. It is not what a free account would have earned, because earlier costs still left the account.
    """
    spent = Fraction(0)
    index, value, gap, base = Fraction(1), Fraction(0), None, None
    points, single, spans, reason = [], [], [], None
    for day, equity, flow in rows:
        if gap is None:
            base = value+flow
        elif flow:
            base, reason = None, reason or f"Money moved on {day}, when the account had no real value"
        spent += (costs or {}).get(day, 0)
        if equity is None:
            gap = gap or day
            points.append((day, None))
            continue
        if base is not None and base > 0:
            r = (equity+spent)/base-1
            (single if gap is None else spans).append((day, r) if gap is None else (gap, day, r))
            index *= 1+r
        elif base is not None and (base or equity):
            reason = reason or f"The account had nothing invested on {day}"
        points.append((day, None if reason else index))
        value, gap, spent = equity, None, Fraction(0)
    last = next(((d, i) for d, i in reversed(points) if i is not None), (None, None))
    return dict(total=None if reason or last[1] is None else last[1]-1, through=last[0], reason=reason, points=points, single=single, spans=spans,
                left_out=sum(e is None for _, e, _ in rows)+len(spans))


def fall(points):
    """Worst close-to-close fall from the highest earlier close, starting value included. Times are in sessions.

    `peak` None with a real fall means the starting value was the high.
    """
    named = lambda n: None if n is None or n < 0 else points[n][0]
    levels = [(-1, Fraction(1)), *((n, i) for n, (_, i) in enumerate(points) if i is not None)]
    peak, worst, top, low = levels[0], Fraction(0), None, None
    for n, i in levels:
        if i >= peak[1]:
            peak = n, i
        elif i/peak[1]-1 < worst:
            worst, top, low = i/peak[1]-1, peak, n
    missing = sum(i is None for _, i in points)
    if missing:                                              # A deeper fall may be hidden in the missing days.
        return dict(worst=None, at_least=worst, missing=missing, underwater=None, recovery=None, open=None, peak=None, low=None, back=None)
    back = top and next((n for n, i in levels if n > low and i >= top[1]), None)
    return dict(worst=worst, at_least=worst, missing=0, underwater=top and (levels[-1][0] if back is None else back)-top[0],
                recovery=None if back is None else back-low, open=bool(top) and back is None,
                peak=named(top and top[0]), low=named(low), back=named(back))


def volatility(single):
    """Yearly volatility from one-session returns with real prices at both ends."""
    n = len(single)
    if n < VOLATILITY_DAYS:
        return None, f"Withheld · {n} of {VOLATILITY_DAYS}"
    return stdev(float(r) for _, r in single)*math.sqrt(252), None


def turnover(calc, name):
    """All trading, and half of it, over average equity on days with real prices. Costs are the fees recorded."""
    rows = [e for _, e in calc.events if e["kind"] == "order" and e["strategy"] == name and e["outcome"] == FILLED]
    traded = sum((Fraction(*e["shares"])*Fraction(e["price"], 1_000_000) for e in rows), Fraction(0))
    equity = [e for _, e, _ in series(calc, name) if e is not None]
    average = sum(equity, Fraction(0))/len(equity) if equity else 0
    if average <= 0:
        return None
    return dict(traded=traded/average, turnover=traded/average/2, cost=sum((Fraction(e["fee"], 100) for e in rows), Fraction(0)))


def paired(first, second, marks):
    """Compare two strategies between the same dates. A date without a real value for both joins its two periods into one."""
    a, b = (dict(chain(rows)["points"]) for rows in (first, second))
    if list(marks) != sorted(set(marks)) or any(m not in a or m not in b for m in marks):
        raise ValueError("Both strategies need the same dates, in order")
    good = [m for m in marks if a[m] is not None and b[m] is not None]
    if len(good) < 2:
        return None
    grow = lambda path, s, e: path[e]/path[s] if path[s] else Fraction(1)      # Once everything is lost, nothing more is earned.
    periods = [(s, e, grow(a, s, e)-1, grow(b, s, e)-1) for s, e in zip(good, good[1:])]
    x, y = grow(a, good[0], good[-1]), grow(b, good[0], good[-1])
    return dict(periods=periods, first=x-1, second=y-1, gap=sum(p-q for *_, p, q in periods)/len(periods), ratio=x/y-1 if y else None, joined=len(marks)-len(good))


def _pct(x, plus=True):
    return "Withheld" if x is None else f"{float(x)*100:{'+' if plus else ''}.2f}%"


def terminal(calc, name):
    rows = series(calc, name)
    got, last = chain(rows), calc.days[max(calc.days)][name]
    worst, (vol, why), trades = fall(got["points"]), volatility(got["single"]), turnover(calc, name)
    yield "Return", _pct(got["total"])+(f" · through {got['through']}" if got["total"] is not None else f" · {got['reason'] or 'no real value yet'}")
    before = chain(rows, paid(calc, name))["total"]
    if got["total"] is not None:
        yield "Before costs", f"{_pct(before)} · costs took {float(before-got['total'])*100:.2f} points · USD {float(last['fees']+last['funding']):,.2f}"
    yield "Money result", f"USD {float(last['equity']-last['deposits']):+,.2f}"+("" if last["complete"] else " · provisional")
    for d in last["doubts"]:
        yield "Check this price", f"{d['security']} went from {float(d['before']):,.2f} to {float(d['after']):,.2f} on {d['day']} with no event. Confirm {d['id']} or add the split"
    yield "Worst fall", _pct(worst["worst"]) if worst["worst"] is not None else f"Withheld · {worst['missing']} day{'' if worst['missing'] == 1 else 's'} without real prices. At least {_pct(worst['at_least'])}"
    if worst["underwater"]:
        yield "Fall dates", f"{worst['peak'] or 'the start'} to {worst['low']} · "+(f"recovered {worst['back']}" if worst["back"] else "not recovered")
        yield "Below its high", f"{worst['underwater']} sessions"+(" · still open" if worst["open"] else f" · {worst['recovery']} from the low")
    yield "Volatility", why or _pct(vol, plus=False)
    yield "Days left out", str(got["left_out"])
    if trades:
        yield "Turnover", f"{_pct(trades['turnover'], plus=False)} · {_pct(trades['traded'], plus=False)} traded · fees USD {float(trades['cost']):,.2f}"
    yield "Sharpe, Sortino", "Withheld · needs Treasury bill returns, which are not approved"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--demo", action="store_true", required=True, help="One invented week. Offline")
    parser.parse_args(argv)
    print("INVENTED RESULTS · USD · offline\n")
    for label, text in terminal(Calculation(example()), "demo"):
        print(f"{label:<17}{text}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

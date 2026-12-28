"""Breakouts, second engine. Daily prices, held for weeks, with separate rules for rising and falling markets. See BREAKOUT_V2.md.

The first engine (setup_study.py, intraday_study.py) stays frozen with its results. This is a new rule with a new name.
Prices are whole numbers of 1/10,000 dollar, exactly as supplied. No source, no order, nothing is switched on.
"""
from collections import deque
from dataclasses import dataclass, replace

VERSION = "aegis.breakout.v2.draft1"
CENT = 100
YEAR, CALM = 252, 100                                        # Sessions behind the level, and behind the ordinary daily range.
SPREAD, SLIP = 4, 3                                          # Full spread and slippage a side, in bp. The spread is never under one cent.
BORROW = 300                                                 # bp a year for a short.
MINIMUM = 5                                                  # The stop is at least five round trips away (B3, F4).
STATES = ("rising", "mixed", "falling")


@dataclass(frozen=True)
class Rule:
    long_in: tuple = ("rising", "mixed")                     # Market states in which a long may start. A position is never closed because the state changes.
    short_in: tuple = ()                                     # Off. S08 failed.
    lookback: int = YEAR
    entry: str = "open"                                      # "open" is the next opening. "retest" waits up to five sessions for the level.
    exit: str = "trail"                                      # "trail" follows the best close. "target" sells one range past the level.
    width: int = 6                                           # Ordinary daily ranges between price and stop.
    falling_width: int = 0                                   # Used instead while the market is falling. 0 changes nothing.
    hold: int = 120                                          # Sessions at most.


V2 = Rule()
OLD = Rule(long_in=STATES, short_in=STATES, lookback=20, entry="retest", exit="target", hold=5)     # The idea of the first engine and of the swing retest, on daily prices.


def check(bars):
    for b in bars:
        if b is not None and (len(b) != 4 or any(type(x) is not int or x <= 0 for x in b) or not b[2] <= min(b[0], b[3]) <= max(b[0], b[3]) <= b[1]):
            raise ValueError("A bar is (open, high, low, close) in whole 1/10,000 dollars")


def cost(price, times=1):
    """One side, in the units of the price."""
    return times*(max(price*SPREAD/10000, CENT)/2+price*SLIP/10000)


def signals(bars, lookback):
    """{session: (sign, level, width of the range, ordinary daily range)} known at that close. Nothing without a complete history."""
    out, high, low, ranges = {}, deque(), deque(), deque()
    total, whole, need = 0, 0, max(lookback, CALM+1)
    for i, b in enumerate(bars):
        if b is None:
            high, low, ranges, total, whole = deque(), deque(), deque(), 0, 0
            continue
        if whole >= need:
            top, bottom = bars[high[0]][1], bars[low[0]][2]
            sign = 1 if b[3] >= top+CENT else -1 if b[3] <= bottom-CENT else 0
            if sign:
                out[i] = (sign, top if sign == 1 else bottom, top-bottom, total/CALM)
        if whole:                                            # Only now, so that a wild break does not move its own stop away.
            before = bars[i-1][3]
            ranges.append(max(b[1], before)-min(b[2], before))
            total += ranges[-1]
            if len(ranges) > CALM:
                total -= ranges.popleft()
        for q, k, s in ((high, 1, 1), (low, 2, -1)):
            while q and s*bars[q[-1]][k] <= s*b[k]:
                q.pop()
            q.append(i)
            if q[0] <= i-lookback:
                q.popleft()
        whole += 1
    return out


def restricted(bars, k, inside):
    """After a fall of 10% from the close before, ordinary shorts are held back for the rest of that day and the next (Rule 201).

    A fall on the entry day itself counts only for an entry within the session, where the order is unknown."""
    return any(j > 0 and bars[j] and bars[j-1] and 10*bars[j][2] <= 9*bars[j-1][3] for j in ((k-1, k) if inside else (k-1,)))


def start(bars, i, found, rule):
    """(session, price, already moving within the session) of the entry after the signal at `i`, or the reason for none."""
    sign, level, width, calm = found
    if rule.entry == "open":
        if i+1 >= len(bars):
            return "end of data"
        return (i+1, bars[i+1][0], False) if bars[i+1] else "missing bar"
    for k in range(i+1, min(i+6, len(bars))):
        if bars[k] is None:
            return "missing bar"
        o, h, l, _ = bars[k]
        if sign*(o-level) <= 0:
            return k, o, False
        if sign*((l if sign == 1 else h)-level) <= 0:
            return k, level, True
    return "never came back" if i+5 < len(bars) else "end of data"


def follow(bars, i, found, states, rule):
    """One trade from its signal to its end."""
    sign, level, width, calm = found
    row = dict(signal=i, side="long" if sign == 1 else "short", state=states[i], status="no entry")
    got = start(bars, i, found, rule)
    if isinstance(got, str):
        return dict(row, reason=got, status="unknown" if got == "missing bar" else "no entry", last=min(i+5, len(bars)-1) if rule.entry == "retest" else i)
    k, price, inside = got
    if sign == -1 and restricted(bars, k, inside):
        return dict(row, reason="short restricted", last=k)
    distance = width if rule.exit == "target" else rule.width*calm
    stop = level-sign*distance if rule.exit == "target" else price-sign*distance
    target = level+sign*distance if rule.exit == "target" else None
    risk = sign*(price-stop)
    if stop <= 0 or risk < MINIMUM*2*cost(price):
        return dict(row, reason="risk too small" if stop > 0 else "no positive stop", last=k)
    if target is not None and (target <= 0 or sign*(target-price) <= 0):
        return dict(row, reason="opened past the target", last=k)
    best, end, reason, unsure = price, None, None, False
    for t in range(k, min(k+rule.hold, len(bars))):
        if bars[t] is None:
            return dict(row, status="unknown", reason="missing bar", entry=k, price=price, stop=stop, risk=risk, last=t)
        o, h, l, c = bars[t]
        worst, good = (l, h) if sign == 1 else (h, l)
        fresh = t == k and inside                            # The opening was before the entry.
        if not fresh and sign*(o-stop) <= 0:
            end, reason = o, "gap through the stop" if t > k else "stop"
        elif target is not None and not fresh and sign*(o-target) >= 0:
            end, reason = target, "target"
        elif sign*(worst-stop) <= 0:
            end, reason, unsure = stop, "stop", target is not None and sign*(good-target) >= 0
        elif target is not None and sign*(good-target) >= 0 and (not fresh or sign*(c-target) >= 0):
            end, reason = target, "target"
        if end is not None:
            break
        if target is None:                                   # Only a finished day moves the stop, never backwards.
            best = max(best, c) if sign == 1 else min(best, c)
            gap = rule.falling_width*calm if rule.falling_width and states[t] == "falling" else distance
            stop = max(stop, best-gap) if sign == 1 else min(stop, best+gap)
    else:
        end, reason = c, "time" if t == k+rule.hold-1 else "end of data"
    days = t-k+1
    paid = cost(price)+cost(end)+(price*BORROW/10000*days/YEAR if sign == -1 else 0)
    gross = sign*(end-price)
    bp = lambda x: 10000*x/price
    return dict(row, status="trade", reason=reason, entry=k, price=price, risk=risk, exit=t, end=end, days=days, unsure=unsure, last=t,
                gross_bp=bp(gross), net_bp=bp(gross-paid), double_bp=bp(gross-2*paid), r=(gross-paid)/risk)


def replay(bars, states, rule=V2, found=None):
    """Every signal of one stock in order, with what became of it. One position at a time. `states` is the market at each close, None when unknown. `found` is signals() of the same bars, checked when supplied."""
    check(bars)
    current = signals(bars, rule.lookback)
    if found is not None and found != current:
        raise ValueError("Cached signals disagree with these bars or this lookback")
    found = current
    if len(bars) != len(states) or any(s is not None and s not in STATES for s in states):
        raise ValueError("Give one market state for each session")
    out, free = [], 0
    for i, one in found.items():
        if i < free:
            continue
        side = rule.long_in if one[0] == 1 else rule.short_in
        if states[i] not in side:                            # An unknown market starts nothing.
            continue
        out.append(follow(bars, i, one, states, rule))
        free = out[-1]["last"]                               # A signal at the close of the last day may start the next one.
    return out


def market_states(closes):
    """The project's own definition, from the last 220 closes of the market."""
    from pair_study import regime
    return [regime(closes[i-219:i+1]) if i >= 219 and None not in closes[i-219:i+1] else None for i in range(len(closes))]


def variants():
    """The old idea, the draft, and the draft with one thing changed at a time."""
    return {"the old idea": OLD,
            "v2": V2,
            "stop 3 ranges away": replace(V2, width=3),
            "stop 10 ranges away": replace(V2, width=10),
            "3 ranges when falling": replace(V2, falling_width=3),
            "longs in any market": replace(V2, long_in=STATES),
            "longs only when rising": replace(V2, long_in=("rising",)),
            "waits for a retest": replace(V2, entry="retest"),
            "shorts when falling": replace(V2, long_in=(), short_in=("falling",))}

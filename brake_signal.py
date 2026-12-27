"""The brake of S21 as one decision from dated prices. It refuses instead of guessing. No source, no order, nothing is switched on.

`sb.votes` answers "fully invested" while an average is incomplete. That is right for a study, and wrong for money. Here twelve complete month-ends are needed.
"""
from datetime import date
from fractions import Fraction as F

from sessions import DAYS
from steady_brake import SPEEDS

VERSION = "aegis.brake-signal.v1"
JUMP = F(35, 100)                                            # A larger move of a whole market within a month needs a second look.


def month_ends(day, count=max(SPEEDS)):
    """The last sessions of `count` months up to `day`, which has to be one itself."""
    ends = [a for a, b in zip(DAYS, DAYS[1:]) if a.month != b.month]
    if type(day) is not date or day not in ends:
        raise ValueError("The brake decides only after the last session of a month")
    i = ends.index(day)
    if i+1 < count:
        raise ValueError("Too few months in the calendar")
    return ends[i+1-count:i+1]


def decide(day, closes, checked=()):
    """The share in momentum from the next opening on. `closes` = {month-end: closing level with dividends, a positive whole number}.

    Exactly the twelve month-ends are needed: none missing, none more. `checked` names month-ends whose large move a person has confirmed with a second source.
    """
    wanted = month_ends(day)
    if any((d.year, d.month) == (2026, 4) for d in wanted):
        raise ValueError("Refused. The April 2026 reserve stays closed. The first possible decision is 30 April 2027")
    if set(closes) != set(wanted):
        missing, more = sorted(set(wanted)-set(closes)), sorted(set(closes)-set(wanted), key=str)
        raise ValueError("Month-ends do not fit. Missing: "+(", ".join(map(str, missing)) or "none")+". Not wanted: "+(", ".join(map(str, more)) or "none"))
    if any(type(v) is not int or v <= 0 for v in closes.values()):
        raise ValueError("Every closing level is a positive whole number")
    checked = tuple(checked)
    if any(type(d) is not date or d not in wanted for d in checked):
        raise ValueError("Confirmations must name a month-end inside this decision window")
    level = [closes[d] for d in wanted]
    for d, a, b in zip(wanted[1:], level, level[1:]):
        if abs(F(b, a)-1) > JUMP and d not in checked:
            raise ValueError(f"The market moved by more than 35% in the month to {d}. Compare it with a second source first")
    above = {n: n*level[-1] >= sum(level[-n:]) for n in SPEEDS}
    share = F(1, 3)+F(2, 3)*F(sum(above.values()), len(SPEEDS))
    return dict(rule=VERSION, day=day, share=share, above=above, closes={str(d): closes[d] for d in wanted}, checked=sorted(map(str, checked)))

"""AEGIS Forward Swing Validation v1.0: dates, limits and the switch, in one place. The switch is off, and nothing here asks anybody for anything.

The strategy itself is `swing.daily.v1`, frozen in swing_freeze.json. This module adds no rule to it. See docs/forward/SPECIFICATION.md.
"""
from datetime import date, datetime, time, timedelta, timezone
from hashlib import sha256
import json
from pathlib import Path

from aegis import NY, NZ
import pair_study
import payoffs
import sessions
import swing_adapter

ACTIVE = False                                               # Real prices. Only Rawiri switches this on, in a change of its own.
VERSION, EXPERIMENT = "forward-swing.v1.0", "AEGIS-FORWARD-SWING"
HERE = Path(__file__).resolve().parent
FROZEN = swing_adapter.RULES
RULE, HOLD = FROZEN["rule"], FROZEN["hold"]
BENCHMARK = "SPY"

# April 2026 is protected. Nothing older is needed, so everything before May is refused as well.
FLOOR = date(2026, 5, 1)
HISTORY = 100                                                # Sessions that the frozen indicators may read.
LABEL = 220                                                  # SPY closes behind the label for reports.
UNKNOWN = "unknown"

# No start date is set anywhere. Practice begins when Rawiri allows it, and counting begins when practice has passed. See SPECIFICATION.md.
PRACTISED = 5                                                # Practice evenings in a row whose trades must all be over.
OPENING = 14                                                 # The first counted sessions, which are checked for completeness.
EVALUATION = 8*48                                            # Sessions in eight complete blocks of the registered range.

SIZE, FALLBACK = 250, 100
MIN_PRICE, MIN_TURNOVER, TURNOVER_DAYS, MIN_DAYS = 1000, 50_000_000_00, 60, 100      # Cents, cents, sessions, sessions.
COVERAGE = (99, 100)
COSTS, BORROW = dict(payoffs.COSTS), str(pair_study.BORROW)

# Every file whose change makes another experiment. The frozen strategy has its own list in swing_freeze.json.
CODE = ("forward_rules.py", "forward_universe.py", "forward_prices.py", "forward_swing.py", "forward_settle.py", "forward_check.py", "forward_journal.py", "swing_adapter.py", "sessions.py")


def encode(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def digest(value):
    return sha256(encode(value).encode()).hexdigest()


def code():
    """The frozen strategy is checked file by file first. Then one checksum over it and everything around it."""
    return digest([swing_adapter.code(), {name: sha256((HERE/name).read_bytes()).hexdigest() for name in CODE}])


def moment(value, name="time"):
    """An exact time from text or a datetime. A time without an offset is refused."""
    when = datetime.fromisoformat(value) if isinstance(value, str) else value
    if not isinstance(when, datetime) or when.utcoffset() is None:
        raise ValueError(f"{name} needs an exact time with an offset")
    return when.astimezone(timezone.utc)


def session(value):
    day = date.fromisoformat(value) if isinstance(value, str) else value
    if type(day) is not date or day not in sessions.DAY_SET:
        raise ValueError(f"{value} is no US session")
    return day


def permitted(first, last):
    """Called before anything is asked for or stored. It never depends on the switch."""
    if type(first) is not date or type(last) is not date or first > last:
        raise ValueError("Expected a first and a last day, in order")
    if first < FLOOR:
        raise ValueError(f"Refused before any request. April 2026 is protected, and nothing before {FLOOR} is used")
    if last > sessions.LAST:
        raise ValueError(f"Refused. The calendar ends on {sessions.LAST}")
    return first, last


def index(day):
    return sessions.DAYS.index(session(day))


def after(day, count=1):
    """The session `count` places after this one."""
    i = index(day)+count
    if not 0 <= i < len(sessions.DAYS):
        raise ValueError("Outside the calendar")
    return sessions.DAYS[i]


def between(first, last):
    return tuple(d for d in sessions.DAYS if first <= d <= last)


def opening(day):
    return datetime.combine(session(day), time(9, 30), NY).astimezone(timezone.utc)


def window(day):
    """(first moment, end) for a decision. The relative volume decides, so the volume must be final first. The next regular opening ends it."""
    return max(sessions.close(session(day))+sessions.BUFFER, sessions.volume_final(session(day))), opening(after(day))


def matures(day):
    """The last session of a trade decided after this close."""
    return after(day, HOLD)


def cutoff(first):
    """The last close that may choose the companies: the last session of the month before practice begins. So nobody picks a convenient day."""
    first = session(first)
    return max(d for d in sessions.DAYS if (d.year, d.month) < (first.year, first.month))


def earliest(first):
    """The first session that can count if practice begins at `first` and passes at once. Every trade of the practice evenings must be over."""
    return after(matures(after(first, PRACTISED-1)))


def upcoming(now):
    """The next session that has not closed. Only this one can be the first counted session, so a start is never planned ahead or added later."""
    return next(d for d in sessions.DAYS if sessions.close(d) > now)


def label(day, closes):
    """The market label for reports, or unknown. `closes` = {day: SPY close in cents}. It never enters a decision.

    It needs 220 closes in a row, none of them from before the floor. A gap or a short history is unknown, and never "mixed".
    """
    day = session(day)
    i = sessions.DAYS.index(day)+1
    days = sessions.DAYS[i-LABEL:i] if i >= LABEL else ()
    if not days or days[0] < FLOOR or any(d not in closes for d in days):
        return UNKNOWN
    return pair_study.regime([closes[d] for d in days])


def first_label():
    """The first session that can have a label, if no close is missing."""
    return next(d for i, d in enumerate(sessions.DAYS) if i+1 >= LABEL and sessions.DAYS[i+1-LABEL] >= FLOOR)


def nz(when, seconds=False):
    return f"{when.astimezone(NZ):%a %-d %b %Y %H:%M{':%S' if seconds else ''}} NZ"


def schedule(first):
    """An example, never a promise: the sessions with their New Zealand times if practice began at `first` and passed at once."""
    start = earliest(first)
    rows = [("practice", d) for d in between(first, after(start, -1))]+[("counted", d) for d in between(start, after(start, OPENING-1))]
    return [dict(kind=k, session=str(d), decide=window(d)[0], end=window(d)[1], matures=str(matures(d))) for k, d in rows]


if __name__ == "__main__":
    print(f"AEGIS forward swing · {VERSION} · real prices {'ON' if ACTIVE else 'OFF'} · orders do not exist here\n")
    for r in schedule(upcoming(datetime.now(timezone.utc))):
        print(f"{r['kind']:9} {r['session']}  decide {nz(r['decide'])} to {nz(r['end'])}  trades over after {r['matures']}")
    print(f"\nFirst possible market label for reports: {first_label()}")

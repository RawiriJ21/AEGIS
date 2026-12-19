"""Translate validated daily stock bars into contiguous, completed indicator candles."""
from bisect import bisect_left
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from itertools import groupby, pairwise
from typing import Callable

import indicators
import sessions


@dataclass(frozen=True)
class Calendar:
    name: str
    days: tuple[date, ...]
    close: Callable[[date], datetime]


US = Calendar("US regular", sessions.DAYS, sessions.close)


def is_gap(prev, curr):
    return abs(curr.opening - prev.close) * 4 >= prev.close


def trailing(bars, limit, calendar):
    """Avoid smoothing across an older missing day or a possible split."""
    if type(limit) is not int or not 21 <= limit <= 100:
        raise ValueError("Indicator history must be 21 to 100 daily sessions")
    recent = bars[-limit:]
    index = bisect_left(calendar.days, recent[-1].session)
    if index == len(calendar.days) or calendar.days[index] != recent[-1].session:
        raise ValueError("Invalid indicator session")
    for offset, (curr, prev) in enumerate(pairwise(reversed(recent)), 1):
        if index < offset or calendar.days[index-offset] != prev.session:
            return recent[-offset:], "missing_session"
        if is_gap(prev, curr):
            return recent[-offset:], "opening_gap"
    return recent, None


def complete_weeks(bars, calendar):
    """Only aggregate exact weeks, including weeks shortened by exchange holidays."""
    def week(day):
        return day.isocalendar()[:2]

    schedule = {k: tuple(days) for k, days in groupby(calendar.days, week)}
    for k, items in groupby(bars, lambda b: week(b.session)):
        group = list(items)
        if tuple(b.session for b in group) != schedule[k]:
            continue
        # A bounded calendar may start or end in the middle of a week.
        if (k == week(calendar.days[0]) and calendar.days[0].weekday() > 0 or
                k == week(calendar.days[-1]) and calendar.days[-1].weekday() < 4):
            continue
        yield group


def summarize(bars, interval="1d", history=100, calendar=US):
    recent, reset = trailing(bars, history, calendar)
    if interval == "1d":
        groups = ([b] for b in recent)
    elif interval == "1w":
        groups = complete_weeks(recent, calendar)
    else:
        raise ValueError("Unsupported indicator interval")
    candles = []
    for group in groups:
        last = group[-1]
        candles.append(indicators.Candle(
            calendar.close(last.session), Decimal(max(b.high for b in group)) / 100,
            Decimal(min(b.low for b in group)) / 100, Decimal(last.close) / 100))
    readings = indicators.latest(candles)
    return {
        "periods": len(candles), "history_reset": reset,
        "through": candles[-1].end.isoformat() if candles else None,
        "values": {k: round(float(v), 8) if v is not None else None for k, v in readings.items()},
    }

"""Bounded US regular equity calendar. Source: https://www.nyse.com/trade/hours-calendars"""
from bisect import bisect_right
from datetime import date, datetime, time, timedelta, timezone

from aegis import NY

FIRST = date(2026, 1, 1)
LAST = date(2028, 12, 31)
HOLIDAYS = frozenset(map(date.fromisoformat, """
2026-01-01 2026-01-19 2026-02-16 2026-04-03 2026-05-25 2026-06-19 2026-07-03 2026-09-07 2026-11-26 2026-12-25
2027-01-01 2027-01-18 2027-02-15 2027-03-26 2027-05-31 2027-06-18 2027-07-05 2027-09-06 2027-11-25 2027-12-24
2028-01-17 2028-02-21 2028-04-14 2028-05-29 2028-06-19 2028-07-04 2028-09-04 2028-11-23 2028-12-25
""".split()))
SHORT = frozenset(map(date.fromisoformat, """
2026-11-27 2026-12-24 2027-11-26 2028-07-03 2028-11-24
""".split()))
DAYS = tuple(d for d in (FIRST + timedelta(days=n) for n in range((LAST - FIRST).days + 1))
             if d.weekday() < 5 and d not in HOLIDAYS)
# Policy buffer, not a promise of vendor finality.
BUFFER = timedelta(hours=1)


def close(day):
    if day not in DAYS:
        raise ValueError("No supported regular session on this date")
    return datetime.combine(day, time(13 if day in SHORT else 16), NY).astimezone(timezone.utc)


def expected(now):
    if now.utcoffset() is None:
        raise ValueError("Need an offset-aware timestamp")
    day = now.astimezone(NY).date()
    if not FIRST <= day <= LAST:
        raise ValueError("US calendar covers 2026–2028 only")
    i = bisect_right(DAYS, day)
    if i and now < close(DAYS[i-1]) + BUFFER:
        i -= 1
    if not i:
        raise ValueError("No completed session in calendar")
    return DAYS[i-1]


def window(day):
    i = bisect_right(DAYS, day)
    if i < 21 or DAYS[i-1] != day:
        raise ValueError("Need 21 scheduled sessions ending on a trading day in 2026–2028")
    return DAYS[i-21:i]

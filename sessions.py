"""Bounded US regular equity calendar. Source: https://www.nyse.com/trade/hours-calendars"""
from bisect import bisect_right
from datetime import date, datetime, time, timedelta, timezone

from aegis import NY

FIRST = date(2016, 1, 1)
LAST = date(2028, 12, 31)
HOLIDAYS = frozenset(map(date.fromisoformat, """
2016-01-01 2016-01-18 2016-02-15 2016-03-25 2016-05-30 2016-07-04 2016-09-05 2016-11-24 2016-12-26
2017-01-02 2017-01-16 2017-02-20 2017-04-14 2017-05-29 2017-07-04 2017-09-04 2017-11-23 2017-12-25
2018-01-01 2018-01-15 2018-02-19 2018-03-30 2018-05-28 2018-07-04 2018-09-03 2018-11-22 2018-12-05 2018-12-25
2019-01-01 2019-01-21 2019-02-18 2019-04-19 2019-05-27 2019-07-04 2019-09-02 2019-11-28 2019-12-25
2020-01-01 2020-01-20 2020-02-17 2020-04-10 2020-05-25 2020-07-03 2020-09-07 2020-11-26 2020-12-25
2021-01-01 2021-01-18 2021-02-15 2021-04-02 2021-05-31 2021-07-05 2021-09-06 2021-11-25 2021-12-24
2022-01-17 2022-02-21 2022-04-15 2022-05-30 2022-06-20 2022-07-04 2022-09-05 2022-11-24 2022-12-26
2023-01-02 2023-01-16 2023-02-20 2023-04-07 2023-05-29 2023-06-19 2023-07-04 2023-09-04 2023-11-23 2023-12-25
2024-01-01 2024-01-15 2024-02-19 2024-03-29 2024-05-27 2024-06-19 2024-07-04 2024-09-02 2024-11-28 2024-12-25
2025-01-01 2025-01-09 2025-01-20 2025-02-17 2025-04-18 2025-05-26 2025-06-19 2025-07-04 2025-09-01 2025-11-27 2025-12-25
2026-01-01 2026-01-19 2026-02-16 2026-04-03 2026-05-25 2026-06-19 2026-07-03 2026-09-07 2026-11-26 2026-12-25
2027-01-01 2027-01-18 2027-02-15 2027-03-26 2027-05-31 2027-06-18 2027-07-05 2027-09-06 2027-11-25 2027-12-24
2028-01-17 2028-02-21 2028-04-14 2028-05-29 2028-06-19 2028-07-04 2028-09-04 2028-11-23 2028-12-25
""".split()))
SHORT = frozenset(map(date.fromisoformat, """
2016-11-25 2017-07-03 2017-11-24 2018-07-03 2018-11-23 2018-12-24 2019-07-03 2019-11-29 2019-12-24
2020-11-27 2020-12-24 2021-11-26 2022-11-25 2023-07-03 2023-11-24
2024-07-03 2024-11-29 2024-12-24 2025-07-03 2025-11-28 2025-12-24
2026-11-27 2026-12-24 2027-11-26 2028-07-03 2028-11-24
""".split()))
DAYS = tuple(d for d in (FIRST + timedelta(days=n) for n in range((LAST - FIRST).days + 1))
             if d.weekday() < 5 and d not in HOLIDAYS)
DAY_SET = frozenset(DAYS)
# Policy buffer, not a promise of vendor finality.
BUFFER = timedelta(hours=1)
# Nasdaq, NYSE Arca and others trade from 9 pm to 4 am New York time since this evening. A session starts only on the evening before a
# regular one. Source: UTP SIP Extended Trading Hours FAQ 1.2, August 2026, questions 7, 8, 11 and 12.
OVERNIGHT = date(2026, 12, 6)


def close(day):
    if day not in DAY_SET:
        raise ValueError("No supported regular session on this date")
    return datetime.combine(day, time(13 if day in SHORT else 16), NY).astimezone(timezone.utc)


def volume_final(day):
    """The earliest time a regular session's volume is treated as finished. A policy with room to spare, not a promise by the provider.

    Trading after the close counts as volume until 8 pm New York time. The evening session from 9 pm belongs to the next trading day, but
    the provider dates each trade by the New York calendar day, so it adds to this day's bar until midnight. One more hour is for late
    reports and the provider's own delay. Early closes and changes to daylight saving time do not move it.
    """
    close(day)  # Refuses a day without a session.
    return datetime.combine(day+timedelta(days=1), time(0), NY).astimezone(timezone.utc)+BUFFER


def decide_from(day):
    """The earliest time a real monthly decision for this session can be made: after the close, and after its volume is final."""
    return max(close(day)+BUFFER, volume_final(day))


def no_session(day):
    """Why the calendar has no regular session on this day, and whether an evening session could explain trades dated on it."""
    if day in DAY_SET or not FIRST <= day <= LAST:
        raise ValueError("Expected a day without a regular session, inside the calendar")
    name = "Saturday" if day.weekday() == 5 else "Sunday" if day.weekday() == 6 else "holiday"
    return name, day >= OVERNIGHT and day+timedelta(days=1) in DAY_SET


def expected(now):
    if now.utcoffset() is None:
        raise ValueError("Need an offset-aware timestamp")
    day = now.astimezone(NY).date()
    if not FIRST <= day <= LAST:
        raise ValueError("US calendar covers 2016–2028 only")
    i = bisect_right(DAYS, day)
    if i and now < close(DAYS[i-1]) + BUFFER:
        i -= 1
    if not i:
        raise ValueError("No completed session in calendar")
    return DAYS[i-1]


def window(day):
    i = bisect_right(DAYS, day)
    if i < 21 or DAYS[i-1] != day:
        raise ValueError("Need 21 scheduled sessions ending on a trading day in 2016–2028")
    return DAYS[i-21:i]

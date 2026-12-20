"""Archive-bound premarket observations. Only refresh reaches the data provider."""
from datetime import datetime, time, timedelta, timezone
import re
from urllib.parse import urlencode

from aegis import NY
import feeds
from sessions import DAYS
import snapshots
from splits import binding


def source(number, day):
    return f"alpaca-premarket:{number}:{day}"


def window(history, day, now, symbols):
    if day not in DAYS or day == DAYS[0]:
        raise ValueError("Choose a supported US session")
    prior = DAYS[DAYS.index(day)-1]
    if (not history["start"] <= str(prior) <= history["end"]
            or datetime.fromisoformat(history["started"]) > now
            or not symbols or not set(symbols) <= set(history["symbols"])):
        raise ValueError("Use an existing archive with the selected symbols and previous session")
    cutoff = datetime.combine(day, time(9), NY)
    if now < cutoff + timedelta(minutes=16):
        raise ValueError("Refresh from 09:16 New York time to allow for delayed bars")
    return cutoff.replace(hour=4), cutoff


def _append(rows, data, start, end):
    if not isinstance(data, dict):
        raise ValueError
    for symbol, bars in data.items():
        if symbol not in rows or not isinstance(bars, list):
            raise ValueError
        group = rows[symbol]
        for bar in bars:
            if not re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:00(?:\.0+)?(?:Z|[+-]\d\d:\d\d)", bar["t"]):
                raise ValueError
            stamp = datetime.fromisoformat(bar["t"]).astimezone(NY)
            if not start <= stamp < end or (group and stamp <= group[-1][0]):
                raise ValueError
            group.append((stamp, feeds.make_bar(start.date(), [bar[k] for k in ("o", "h", "l", "c", "v")])))


def _summary(group):
    if not group:
        return None
    stamp, last = group[-1]
    return dict(last_minute=stamp.isoformat(), count=len(group), close=last.close,
                high=max(b.high for _, b in group), low=min(b.low for _, b in group),
                volume=sum(b.volume for _, b in group))


def collect(number, history, day, now, symbols, paper):
    start, end = window(history, day, now, symbols)
    if not paper:
        raise ValueError("Use paper credentials for the premarket refresh")
    query = dict(symbols=",".join(symbols), timeframe="1Min", feed=history["feed"], adjustment="raw",
                 asof="-", start=start.astimezone(timezone.utc).isoformat(),
                 end=(end-timedelta(minutes=1)).astimezone(timezone.utc).isoformat(), sort="asc", limit=1000)
    rows, seen = {s: [] for s in symbols}, set()
    for page in range(1, 11):
        raw = feeds.download(feeds.ALPACA_HOST, "/v2/stocks/bars?" + urlencode(query), paper=paper)
        try:
            data = feeds.decode(raw)
            _append(rows, data["bars"], start, end)
            token = data.get("next_page_token")
            if token is None:
                break
            if not isinstance(token, str) or not 1 <= len(token) <= 2048 or token in seen:
                raise ValueError
            seen.add(token)
            query["page_token"] = token
        except (ValueError, KeyError, TypeError, OverflowError, RecursionError):
            raise feeds.FeedError("Invalid premarket page or minute. No snapshot saved.") from None
    else:
        raise feeds.FeedError("Premarket page limit reached. No snapshot saved.")
    return dict(source=source(number, day), schema=1, archive=binding(number, history),
                captured=now.isoformat(), pages=page, cutoff=end.isoformat(),
                observations={s: _summary(group) for s, group in rows.items()})


def load(root, run, number, history, day, now):
    index, doc = snapshots.load(source(number, day), None if run == "latest" else int(run), root)
    captured = datetime.fromisoformat(doc["captured"])
    rows = doc["observations"]
    start, end = window(history, day, captured, rows)
    if captured > now or doc["archive"] != binding(number, history) or doc["cutoff"] != end.isoformat():
        raise ValueError("Premarket snapshot does not match this archive or cutoff")
    for row in rows.values():
        if row is None:
            continue
        stamp = datetime.fromisoformat(row["last_minute"])
        if (not start <= stamp < end or stamp.second or stamp.microsecond
                or any(type(row[k]) is not int for k in ("count", "volume", "low", "close", "high"))
                or not 1 <= row["count"] <= (stamp-start).total_seconds() // 60 + 1
                or not 0 < row["low"] <= row["close"] <= row["high"] or row["volume"] < row["count"]):
            raise ValueError("Invalid saved premarket observation")
    return dict(doc, run=index)

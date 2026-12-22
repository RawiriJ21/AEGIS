"""Bounded, paginated Alpaca minute queries shared by the two session windows."""
from datetime import datetime, timedelta, timezone
import re
import time
from urllib.parse import urlencode

from aegis import NY
import feeds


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


def download(history, symbols, paper, start, end, *, batch=False):
    if not paper:
        raise ValueError("Use paper credentials for minute data")
    query = dict(symbols=",".join(symbols), timeframe="1Min", feed=history["feed"], adjustment="raw",
                 asof="-", start=start.astimezone(timezone.utc).isoformat(),
                 end=(end-timedelta(minutes=1)).astimezone(timezone.utc).isoformat(), sort="asc", limit=2000 if batch else 1000)
    rows, seen = {s: [] for s in symbols}, set()
    for page in range(1, 11):
        if batch:
            time.sleep(0.4)
        raw = feeds.download(feeds.ALPACA_HOST, "/v2/stocks/bars?" + urlencode(query), paper=paper)
        try:
            data = feeds.decode(raw)
            _append(rows, data["bars"], start, end)
            token = data.get("next_page_token")
            if token is None:
                break
            if not isinstance(token, str) or not 1 <= len(token) <= 2048 or token in seen or not token.isprintable():
                raise ValueError
            seen.add(token)
            query["page_token"] = token
        except (ValueError, KeyError, TypeError, OverflowError, RecursionError):
            raise feeds.FeedError("Invalid page or minute bar. No snapshot saved.") from None
    else:
        raise feeds.FeedError("Minute data page limit reached. No snapshot saved.")
    return rows, page

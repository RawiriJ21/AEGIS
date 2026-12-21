"""Bounded historical US daily bars. Only collect() connects to Alpaca."""
from bisect import bisect_right
from datetime import date, datetime
from urllib.parse import urlencode

import aegis
import feeds
from sessions import DAYS, FIRST, LAST, close, expected

SOURCE = "alpaca-history"
MAX_PAGES = 100
# Explicit historical selections only. Daily refresh and news keep their original lists.
ARCHIVE_UNIVERSE = dict(feeds.UNIVERSE, TM="stock", MA="stock", V="stock", AMZN="stock", COST="stock", VOO="ETF")


# Fixed six-stock panels for breadth v1. Only historical archives gain symbols.
PANELS = {
    "Original": ("AAPL", "AMD", "SOFI", "JPM", "CLF", "LMT"),
    "New A": ("MSFT", "TSLA", "BAC", "XOM", "PFE", "WMT"),
    "New B": ("META", "UBER", "GS", "CVX", "JNJ", "DIS"),
    "New C": ("GOOGL", "PLTR", "C", "OXY", "MRK", "F"),
    "Reserve": ("ORCL", "SHOP", "WFC", "SLB", "ABBV", "KO"),
}
ARCHIVE_UNIVERSE.update({s: "stock" for panel in PANELS.values() for s in panel})


def interval(symbols, start, end, now):
    if ("SPY" not in symbols or len(set(symbols)) != len(symbols)
            or not set(symbols) <= ARCHIVE_UNIVERSE.keys()):
        raise ValueError("Use unique approved symbols including SPY")
    if not start or not end or not FIRST <= start <= end <= LAST:
        raise ValueError("Choose ordered start and end dates in the supported calendar")
    days = tuple(d for d in DAYS if start <= d <= end)
    if len(days) < 34 or days[-1] > expected(now):
        raise ValueError("Select at least 34 completed US sessions")
    return days


class History(dict):
    """Validate once on import and again on replay. Expose only prefixes to screening."""
    universe = ARCHIVE_UNIVERSE
    source = SOURCE
    adjustment = "raw"

    def __init__(self, record):
        super().__init__(record)
        start, end = date.fromisoformat(self["start"]), date.fromisoformat(self["end"])
        days = interval(self["symbols"], start, end, datetime.fromisoformat(self["started"]))
        if (self["source"] != self.source or self.get("adjustment", "raw") != self.adjustment
                or self["feed"] not in ("sip", "iex") or self["errors"]
                or set(self["bars"]) != set(self["symbols"]) or (start, end) != (days[0], days[-1])):
            raise ValueError("Invalid archive metadata")
        self.name = self.source + "-" + self["feed"]
        self.end = end
        self.series, self.dates = {}, {}
        allowed = set(days)
        for sym, rows in self["bars"].items():
            if not isinstance(rows, list) or not 1 <= len(rows) <= len(days):
                raise ValueError("Missing or excessive historical bars")
            bars = tuple(aegis.Bar(date.fromisoformat(d), o, h, low, c, v)
                         for d, o, h, low, c, v in rows)
            dates = tuple(b.session for b in bars)
            if (aegis.price_error(bars) or dates != tuple(sorted(set(dates)))
                    or not set(dates) <= allowed or dates[-1] != end):
                raise ValueError("Invalid, unordered or incomplete archive. Check the last session.")
            if sym == "SPY" and dates != days:
                raise ValueError("Archive requires continuous SPY coverage")
            self.series[sym], self.dates[sym] = bars, dates

    def through(self, symbol, target):
        return self.series[symbol][:bisect_right(self.dates[symbol], target)]


def _append(groups, rows):
    if not isinstance(groups, dict) or not groups or not groups.keys() <= rows.keys():
        raise ValueError
    for sym, items in groups.items():
        if not isinstance(items, list) or not items or len(rows[sym]) + len(items) > len(DAYS):
            raise ValueError
        for item in items:
            stamp = datetime.fromisoformat(item["t"])
            if stamp.utcoffset() is None:
                raise ValueError
            local = stamp.astimezone(aegis.NY)
            if any((local.hour, local.minute, local.second, local.microsecond)):
                raise ValueError
            bar = feeds.make_bar(local.date(), [item[k] for k in ("o", "h", "l", "c", "v")])
            rows[sym].append([str(bar.session), bar.opening, bar.high, bar.low, bar.close, bar.volume])


class AdjustedHistory(History):
    """Separate namespace for the fixed pairs study. Never label these rows as raw."""
    source = "alpaca-pairs-v1"
    adjustment = "all"


def collect(symbols, start, end, now, feed, paper, *, adjusted=False):
    kind = AdjustedHistory if adjusted else History
    days = interval(symbols, start, end, now)
    if feed not in ("sip", "iex") or not paper:
        raise ValueError("Choose a supported history feed and use paper credentials")
    query = dict(symbols=",".join(symbols), timeframe="1Day", feed=feed, adjustment=kind.adjustment,
                 asof="-", start=f"{days[0]}T00:00:00Z", end=close(days[-1]).strftime("%Y-%m-%dT%H:%M:%SZ"),
                 sort="asc", limit=1000)
    rows, seen = {s: [] for s in symbols}, set()
    for page in range(1, MAX_PAGES + 1):
        path = "/v2/stocks/bars?" + urlencode(query)
        raw = feeds.download(feeds.ALPACA_HOST, path, paper=paper)
        try:
            data = feeds.decode(raw)
            _append(data["bars"], rows)
            token = data["next_page_token"]
            if token is None:
                break
            if (not isinstance(token, str) or not 1 <= len(token) <= 2048
                    or not token.isprintable() or token in seen):
                raise ValueError
            seen.add(token)
            query["page_token"] = token
        except (ValueError, TypeError, KeyError, OverflowError, RecursionError):
            raise feeds.FeedError("Invalid Alpaca history page. No archive saved.") from None
    else:
        raise feeds.FeedError("History page limit reached. Request a smaller range.")
    record = dict(source=kind.source, schema=1, feed=feed, started=now.isoformat(),
                  start=str(days[0]), end=str(days[-1]), symbols=symbols,
                  pages=page, bars=rows, errors={})
    if adjusted:
        record["adjustment"] = kind.adjustment
    return kind(record)


def summary(number, record):
    total = len(record["bars"]["SPY"])
    coverage = {s: dict(bars=len(rows), missing=total-len(rows), first=rows[0][0])
                for s, rows in record["bars"].items()}
    return dict(archive=number, feed=record["feed"], start=record["start"], end=record["end"],
                pages=record["pages"], sessions=total, coverage=coverage)

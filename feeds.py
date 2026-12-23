"""Read-only daily feeds. Each request has a fixed destination and symbol allowlist."""
import errno
import os
import http.client
import json
import re
import socket
import ssl
from contextlib import closing
from datetime import date, datetime
from decimal import Decimal, ROUND_HALF_UP
from typing import Protocol

from aegis import Bar, NY

UNIVERSE = {s: "stock" for s in "NVDA AAPL AMD SOFI JPM CLF LMT".split()}
UNIVERSE.update({s: "ETF" for s in ("SPY", "QQQ", "IWM")})
MAX_BYTES = 512 * 1024


class FeedError(ValueError):
    """Safe, local diagnostic. Do not include response text."""


class RateLimit(FeedError):
    pass


class ProviderUnavailable(FeedError):
    """Stop requesting more symbols from the same host in this run."""


class Feed(Protocol):
    name: str
    universe: dict[str, str]

    def fetch(self, symbol: str) -> tuple[Bar, ...]: ...


ALPACA_HOST = "data.alpaca.markets"
# This host also serves accounts and orders. Allow one exact read-only path, never a prefix.
ASSETS_HOST = "paper-api.alpaca.markets"
ASSETS_PATH = "/v2/assets?status=inactive&asset_class=us_equity"
ASSETS_BYTES = 32 * 1024 * 1024


# Public lists of today's US listings. Two exact files, never sent with credentials.
LISTING_HOST = "www.nasdaqtrader.com"
LISTING_PATHS = tuple(f"/dynamic/SymDir/{name}.txt" for name in ("nasdaqlisted", "otherlisted"))
LISTING_BYTES = 4 * 1024 * 1024

SEC_HOST = "data.sec.gov"
SEC_PATH = re.compile(r"/(?:submissions|api/xbrl/companyfacts)/CIK[0-9]{10}\.json")
CONTACT = re.compile(r"[a-zA-Z0-9._%+~-]{1,64}@[a-zA-Z0-9.-]{1,180}\.[a-zA-Z]{2,24}")


def download(host, path, *, paper=None, sec_contact=None):
    # A direct HTTPS connection never follows redirects, cookies or environment proxies.
    headers = {"User-Agent": "AEGIS/0.7.3", "Accept-Encoding": "identity"}
    limit = MAX_BYTES
    if host == LISTING_HOST:
        if path not in LISTING_PATHS or paper is not None or sec_contact is not None:
            raise ProviderUnavailable("Blocked unexpected listing request")
        limit = LISTING_BYTES
    if sec_contact is not None or host == SEC_HOST:
        if (host != SEC_HOST or not SEC_PATH.fullmatch(path) or paper is not None
                or not CONTACT.fullmatch(sec_contact or "") or os.environ.get("SSLKEYLOGFILE")):
            raise ProviderUnavailable("Blocked unsafe SEC request, invalid contact or TLS logging")
        headers["User-Agent"] += " " + sec_contact
        limit = (48 if "/companyfacts/" in path else 4) * 1024 * 1024
    if paper is not None:
        assets = (host, path) == (ASSETS_HOST, ASSETS_PATH)
        market_data = host == ALPACA_HOST and path.startswith(
            ("/v2/stocks/bars?", "/v1beta1/news?", "/v1/corporate-actions?"))
        if not (assets or market_data) or os.environ.get("SSLKEYLOGFILE"):
            raise ProviderUnavailable("Blocked unsafe credential destination or TLS logging")
        if assets:
            limit = ASSETS_BYTES
        headers.update({"APCA-API-KEY-ID": paper[0], "APCA-API-SECRET-KEY": paper[1]})
    try:
        context = ssl.create_default_context()
    except OSError as exc:
        raise ProviderUnavailable("TLS trust setup failed") from exc
    stage = "connecting or sending request"
    try:
        with closing(http.client.HTTPSConnection(host, timeout=12, context=context)) as conn:
            conn.request("GET", path, headers=headers)
            stage = "waiting for headers"
            response = conn.getresponse()
            if paper is not None and response.status in (401, 403):
                if path.startswith("/v1beta1/news?"):
                    raise ProviderUnavailable("Alpaca denied access. Check paper credentials and news access.")
                if path.startswith("/v1/corporate-actions?"):
                    raise ProviderUnavailable("Alpaca denied access. Check paper credentials and corporate actions access.")
                if host == ASSETS_HOST:
                    raise ProviderUnavailable("Alpaca denied access. Check paper credentials and asset list access.")
                if "feed=sip" in path:
                    raise ProviderUnavailable("Alpaca denied access. Check paper credentials and historical SIP access.")
                raise ProviderUnavailable("Alpaca denied access. Check paper credentials and IEX access.")
            if response.status == 429:
                raise RateLimit("rate limited; try later")
            if response.status != 200:
                raise FeedError(f"HTTP {response.status}")
            if response.getheader("Content-Encoding", "identity").lower() != "identity":
                raise FeedError("unexpected compression")
            stage = "reading response"
            data = response.read(limit + 1)
            if response.length and len(data) <= limit:  # First, so an answer cut off before its first byte is not called empty.
                raise FeedError("truncated response")
            if len(data) > limit or not data:
                raise FeedError("empty or oversized response")
            return data
    except ssl.SSLCertVerificationError as exc:
        code = getattr(exc, "verify_code", None)
        suffix = f" (code {code})" if type(code) is int else ""
        raise ProviderUnavailable("TLS certificate verification failed" + suffix) from exc
    except ssl.SSLError as exc:
        raise FeedError(f"TLS error while {stage}") from exc
    except socket.gaierror as exc:
        raise ProviderUnavailable("DNS lookup failed") from exc
    except TimeoutError as exc:
        raise FeedError(f"timeout while {stage}") from exc
    except ConnectionRefusedError as exc:
        raise ProviderUnavailable("connection refused") from exc
    except PermissionError as exc:
        raise ProviderUnavailable("network access denied") from exc
    except ConnectionError as exc:
        raise FeedError(f"connection interrupted while {stage}") from exc
    except OSError as exc:
        if exc.errno in (errno.ENETDOWN, errno.ENETUNREACH, errno.EHOSTUNREACH):
            raise ProviderUnavailable("network or host unreachable") from exc
        raise FeedError(f"network error while {stage}") from exc
    except http.client.HTTPException as exc:
        raise FeedError("invalid or incomplete HTTP response") from exc


def distinct(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise FeedError("duplicate JSON field")
    return obj


def reject_constant(_):
    raise FeedError("invalid numeric value")


def decode(raw):
    return json.loads(raw.decode("utf-8"), object_pairs_hook=distinct,
                      parse_float=Decimal, parse_constant=reject_constant)


def number(value):
    if not re.fullmatch(r"[0-9]{1,13}(?:\.[0-9]{1,12})?", str(value)):
        raise FeedError("invalid number")
    return Decimal(str(value))


def make_bar(day, fields):
    prices = [number(v) for v in fields[:4]]
    volume = number(fields[4])
    o, h, low, c = prices
    if not (0 < low <= o <= h <= 10**10 and low <= c <= h
            and 0 < volume <= 10**12 and volume == int(volume)):
        raise FeedError("invalid daily bar")
    cents = [int((p * 100).to_integral_value(rounding=ROUND_HALF_UP)) for p in prices]
    if min(cents) < 1:
        raise FeedError("sub-cent price")
    return Bar(day, *cents, int(volume))


def ordered(bars):
    if not 1 <= len(bars) <= 100:
        raise FeedError("unexpected history length")
    if any(a.session >= b.session for a, b in zip(bars, bars[1:])):
        raise FeedError("duplicate or out-of-order session")
    return tuple(bars)


class MarketHistory:
    name = "market-history"
    universe = UNIVERSE

    def fetch(self, symbol):
        if symbol not in self.universe:
            raise FeedError("unapproved symbol")
        raw = download("getmarkethistory.com", f"/api/v1/bars/stocks/us/{symbol}/1d")
        return self.parse(symbol, raw)

    @staticmethod
    def parse(symbol, raw):
        # The free preview is NDJSON, one US regular session per line.
        bars = []
        for line in raw.splitlines():
            if not line.strip():
                continue
            row = decode(line)
            if not isinstance(row, dict) or row.get("symbol") != symbol:
                raise FeedError("symbol mismatch")
            if row["is_gap"] is not False or row["gap_fill_method"] != 0:
                raise FeedError("vendor gap flag")
            ts = datetime.fromisoformat(row["timestamp"])
            if ts.utcoffset() is None:
                raise FeedError("missing timezone")
            local = ts.astimezone(NY)
            if any((local.hour, local.minute, local.second, local.microsecond)):
                raise FeedError("unexpected session boundary")
            bars.append(make_bar(local.date(), [row[x] for x in ("open", "high", "low", "close", "volume")]))
        return ordered(bars)


class IBMExample:
    """Independent real-data smoke check. Public demo endpoint, never a fallback."""
    name = "ibm-demo"
    universe = {"IBM": "stock"}

    def fetch(self, symbol):
        if symbol != "IBM":
            raise FeedError("demo supports IBM only")
        raw = download("www.alphavantage.co", "/query?function=TIME_SERIES_DAILY&symbol=IBM&apikey=demo")
        return self.parse(symbol, raw)

    @staticmethod
    def parse(symbol, raw):
        obj = decode(raw)
        if not isinstance(obj, dict) or "Meta Data" not in obj:
            raise FeedError("demo unavailable or quota reached")
        meta = obj["Meta Data"]
        if meta["2. Symbol"] != symbol or meta["5. Time Zone"] != "US/Eastern":
            raise FeedError("unexpected symbol or timezone")
        data = obj["Time Series (Daily)"]
        if not isinstance(data, dict) or not data or max(data) != meta["3. Last Refreshed"]:
            raise FeedError("inconsistent history metadata")
        keys = ("1. open", "2. high", "3. low", "4. close", "5. volume")
        return ordered([make_bar(date.fromisoformat(day), [data[day][k] for k in keys])
                        for day in sorted(data)])


class AlpacaIEX:
    """One local session of daily data. The registry instance holds no credentials."""
    name = "alpaca-iex"
    universe = UNIVERSE

    def __init__(self, paper=None, target=None):
        self._paper = paper
        self._target = target

    def fetch(self, symbol):
        from sessions import DAYS, close
        if symbol not in self.universe or self._paper is None or self._target not in DAYS:
            raise ProviderUnavailable("Expected approved symbol, paper credentials and completed session")
        start = DAYS[max(0, DAYS.index(self._target) - 99)]
        end = close(self._target).strftime("%Y-%m-%dT%H:%M:%SZ")
        path = (f"/v2/stocks/bars?symbols={symbol}&timeframe=1Day&feed=iex&adjustment=raw"
                f"&start={start}T00:00:00Z&end={end}&sort=asc&limit=200")
        raw = download(ALPACA_HOST, path, paper=self._paper)
        data = decode(raw)
        if not isinstance(data, dict) or data.get("next_page_token") is not None:
            raise FeedError("incomplete Alpaca response")
        groups = data.get("bars")
        if not isinstance(groups, dict) or set(groups) != {symbol} or not isinstance(groups[symbol], list):
            raise FeedError("missing or unexpected IEX symbol")
        bars = []
        for item in groups[symbol]:
            ts = datetime.fromisoformat(item["t"])
            if ts.utcoffset() is None:
                raise FeedError("missing IEX timezone")
            local = ts.astimezone(NY)
            if (any((local.hour, local.minute, local.second, local.microsecond))
                    or not start <= local.date() <= self._target or local.date() not in DAYS):
                raise FeedError("unexpected IEX session")
            bars.append(make_bar(local.date(), [item[k] for k in ("o", "h", "l", "c", "v")]))
        return ordered(bars)


FEEDS = {provider.name: provider for provider in (MarketHistory(), IBMExample(), AlpacaIEX())}

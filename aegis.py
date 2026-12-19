"""AEGIS 0.1 • Deterministic offline screening of fictional daily bars only."""
from dataclasses import dataclass, replace
from datetime import date, datetime, time, timezone
from fractions import Fraction
import re
from statistics import median
from zoneinfo import ZoneInfo

# This frozen calendar is for a single synthetic replay. No wall clock or live input.
SESSIONS = tuple(date.fromisoformat(s) for s in """
2026-11-19 2026-11-20 2026-11-23 2026-11-24 2026-11-25 2026-11-27 2026-11-30
2026-12-01 2026-12-02 2026-12-03 2026-12-04 2026-12-07 2026-12-08 2026-12-09
2026-12-10 2026-12-11 2026-12-14 2026-12-15 2026-12-16 2026-12-17 2026-12-18
""".split())
NY = ZoneInfo("America/New_York")
NZ = ZoneInfo("Pacific/Auckland")


def closes_at(day):
    if day not in SESSIONS:
        raise ValueError("Outside fixture calendar")
    hour = 13 if day == date(2026, 11, 27) else 16
    return datetime.combine(day, time(hour), NY).astimezone(timezone.utc)


@dataclass(frozen=True)
class Rules:
    min_close_cents: int = 500
    min_turnover_cents: int = 2_000_000_000
    min_relative: Fraction = Fraction(3, 2)


@dataclass(frozen=True)
class Bar:
    session: date
    # All prices are integer USD cents, volume is shares.
    opening: int
    high: int
    low: int
    close: int
    volume: int


@dataclass(frozen=True)
class Series:
    symbol: str
    kind: str
    bars: tuple[Bar, ...]


@dataclass(frozen=True)
class Result:
    symbol: str
    kind: str
    reasons: tuple[str, ...]
    close: int = 0
    turnover: Fraction = Fraction(0)
    relative: Fraction = Fraction(0)
    prior_high: int = 0

    @property
    def breakout(self):
        return self.close > self.prior_high


def price_error(bars):
    for b in bars:
        if any(type(n) is not int or not 0 < n <= 10**12
               for n in (b.opening, b.high, b.low, b.close, b.volume)):
            return "invalid price or share volume"
        if not (b.low <= b.close <= b.high and b.low <= b.opening <= b.high):
            return "inconsistent price range"
    return None


def evaluate(item, rules=Rules(), *, sessions=SESSIONS):
    if len(sessions) != 21 or tuple(sorted(set(sessions))) != sessions:
        raise ValueError("Expected 21 ordered, distinct sessions")
    def excluded(reason):
        return Result(item.symbol, item.kind, (reason,))

    if item.kind not in ("stock", "ETF"):
        return excluded("ineligible instrument")
    bars = item.bars
    if not bars:
        return excluded("no history")
    days = tuple(b.session for b in bars)
    if any(type(x) is not date for x in days):
        return excluded("invalid date")
    if len(set(days)) != len(days):
        return excluded("duplicate session")
    if days != tuple(sorted(days)):
        return excluded("out-of-order history")
    if days[-1] != sessions[-1]:
        return excluded("stale session" if days[-1] < sessions[-1] else "future session")
    if days != sessions:
        return excluded("missing or unexpected session")
    if problem := price_error(bars):
        return excluded(problem)

    prev, last = bars[:-1], bars[-1]
    typical = median(Fraction(b.close * b.volume) for b in prev)
    rvol = Fraction(last.volume * len(prev), sum(b.volume for b in prev))
    prior_high = max(b.high for b in prev)
    reasons = []
    if last.close < rules.min_close_cents:
        reasons.append("price below minimum")
    if typical < rules.min_turnover_cents:
        reasons.append("low historical turnover")
    if rvol < rules.min_relative:
        reasons.append("low relative volume")
    return Result(item.symbol, item.kind, tuple(reasons), last.close, typical, rvol, prior_high)


def scan(items, rules=Rules(), *, sessions=SESSIONS):
    eligible, rejected, seen = [], [], set()
    for item in items:
        if not re.fullmatch(r"[A-Z][A-Z0-9.]{0,11}", item.symbol) or item.symbol in seen:
            raise ValueError("Invalid or duplicate symbol")
        seen.add(item.symbol)
        row = evaluate(item, rules, sessions=sessions)
        (rejected if row.reasons else eligible).append(row)
    eligible.sort(key=lambda r: (-r.relative, -r.turnover, r.symbol))
    rejected.sort(key=lambda r: r.symbol)
    return eligible, rejected


def fixture(symbol="SIM.A", kind="stock", price=5000, shares=1_000_000,
            latest=5400, volume=2_000_000):
    history = tuple(Bar(d, price, price + 200, price - 100, price, shares)
                    for d in SESSIONS[:-1])
    last = Bar(SESSIONS[-1], price, max(price, latest) + 50,
               min(price, latest) - 50, latest, volume)
    return Series(symbol, kind, history + (last,))


def examples():
    stock = fixture()
    return (stock, fixture("SIM.B", "ETF", 10000, 3_000_000, 10100, 5_400_000),
            fixture("SIM.C", shares=100_000, volume=400_000),
            fixture("SIM.D", volume=800_000),
            replace(stock, symbol="SIM.E", bars=stock.bars[:-1]),
            replace(stock, symbol="SIM.F", bars=stock.bars[:6] + stock.bars[7:]))


def main():
    rules = Rules()
    items = examples()
    passed, blocked = scan(items, rules)
    at = closes_at(SESSIONS[-1])
    print("AEGIS 0.1  /  OFFLINE REPLAY  /  FICTIONAL US STOCKS AND ETFs")
    print(f"US close {at.astimezone(NY):%a %d %b %Y %H:%M %Z}"
          f"  |  Auckland {at.astimezone(NZ):%a %d %b %Y %H:%M %Z}")
    print(f"Minima  USD {rules.min_close_cents/100:.2f} close  /  "
          f"USD {rules.min_turnover_cents/100:,.0f} typical turnover  /  "
          f"{float(rules.min_relative):.2f}x relative volume")
    print(f"\n{len(passed)} of {len(items)} pass all filters  |  20 prior sessions  |  USD")
    print("Symbol   Type      Close    Typical turnover     RVOL   Prior high   Breakout")
    for row in passed:
        print(f"{row.symbol:8} {row.kind:5} {row.close/100:9,.2f} "
              f"{float(row.turnover/100):19,.2f} {float(row.relative):7.2f}x "
              f"{row.prior_high/100:12.2f}   {'Yes' if row.breakout else 'No'}")
    print("\nExcluded")
    for row in blocked:
        print(f"  {row.symbol}   {', '.join(row.reasons)}")
    print("\nHistorical turnover only. Current spreads and depth unavailable. Research only.")


if __name__ == "__main__":
    main()

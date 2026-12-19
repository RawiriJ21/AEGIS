"""Price indicators for completed candles. No feed, calendar, currency or UI dependencies."""
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal, localcontext
from itertools import pairwise


@dataclass(frozen=True)
class Candle:
    end: datetime
    high: Decimal
    low: Decimal
    close: Decimal

    def __post_init__(self):
        if self.end.utcoffset() is None:
            raise ValueError("Candle time must include a UTC offset")
        if not all(isinstance(p, Decimal) and p.is_finite() and 0 < p <= 10**12
                   for p in (self.high, self.low, self.close)):
            raise ValueError("Invalid decimal price")
        if not self.low <= self.close <= self.high:
            raise ValueError("Invalid candle range")


def smooth(values, period, *, wilder=False):
    """Return only defined values, seeded by the arithmetic mean of the first period."""
    if type(period) is not int or period < 1:
        raise ValueError("Expected a positive period")
    if len(values) < period:
        return []
    result = [sum(values[:period], Decimal(0)) / period]
    weight = Decimal(1) / period if wilder else Decimal(2) / (period + 1)
    for value in values[period:]:
        result.append(result[-1] + weight * (value - result[-1]))
    return result


def rsi(prices, period=14):
    changes = [b - a for a, b in pairwise(prices)]
    gains = smooth([max(d, 0) for d in changes], period, wilder=True)
    if not gains:
        return None
    losses = smooth([max(-d, 0) for d in changes], period, wilder=True)
    total = gains[-1] + losses[-1]
    return 100 * gains[-1] / total if total else Decimal(50)


def atr(bars, period=14):
    ranges = [bars[0].high - bars[0].low] if bars else []
    ranges.extend(max(b.high, a.close) - min(b.low, a.close) for a, b in pairwise(bars))
    values = smooth(ranges, period, wilder=True)
    return values[-1] if values else None


def macd(prices):
    fast, slow = smooth(prices, 12), smooth(prices, 26)
    line = [f - s for f, s in zip(fast[26-12:], slow, strict=True)]
    signal = smooth(line, 9)
    return (line[-1] if line else None, signal[-1] if signal else None,
            line[-1] - signal[-1] if signal else None)


def latest(bars):
    """Return Decimal readings or None during warm-up. Input must be oldest first."""
    if any(a.end >= b.end for a, b in pairwise(bars)):
        raise ValueError("Candle ends must increase")
    with localcontext() as ctx:
        ctx.prec = 40
        prices = [b.close for b in bars]
        ema = smooth(prices, 20)
        middle = lower = upper = None
        if len(prices) >= 20:
            sample = prices[-20:]
            middle = sum(sample) / 20
            width = 2 * (sum((v - middle)**2 for v in sample) / 20).sqrt()
            lower, upper = middle - width, middle + width
        line, signal, hist = macd(prices)
        return dict(rsi14=rsi(prices), atr14=atr(bars), sma20=middle,
                    ema20=ema[-1] if ema else None, band_lower=lower, band_upper=upper,
                    macd=line, macd_signal=signal, macd_histogram=hist)

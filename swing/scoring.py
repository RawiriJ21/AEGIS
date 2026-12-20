"""Versioned heuristic rubric. Each scored item carries the evidence for its points."""
from fractions import Fraction


MODEL = "swing.long.v1"
WEIGHTS = {"liquidity": 20, "trend": 20, "momentum": 15, "structure": 15,
           "reward_risk": 20, "market": 10}


def regime(spy):
    if spy is None or spy["state"] not in ("qualified", "filtered"):
        return "unknown"
    m, v = spy["metrics"], spy["indicators"]["values"]
    if m["close"] > max(v["sma20"], v["ema20"]) and m["move_pct"] > 0:
        return "bullish"
    if m["close"] < min(v["sma20"], v["ema20"]) and m["move_pct"] < 0:
        return "bearish"
    return "mixed"


def category(*tests):
    checks = [dict(points=points if passed else 0, available=points, test=text)
              for points, passed, text in tests]
    return dict(points=sum(c["points"] for c in checks),
                maximum=sum(c["available"] for c in checks), checks=checks)


def score(row, plan, market):
    """Only called after the exact daily screen, history and benchmark checks."""
    if row["state"] != "qualified" or market not in ("bullish", "mixed", "bearish"):
        raise ValueError("A qualified row and known market regime are required")
    m, v = row["metrics"], row["indicators"]["values"]
    ratio = Fraction(plan["reward"], plan["risk"])
    # Evaluate volume gates on the original shares and cents, before display rounding.
    bars = row["bars"]
    double_volume = bars[-1]["volume"] * 10 >= sum(b["volume"] for b in bars[:-1])
    components = {
        "liquidity": category(
            (10, True, "Passed the daily liquidity screen"),
            (5, double_volume, "RVOL at least 2x"),
            (5, m["turnover_usd"] >= 100_000_000, "Typical turnover at least USD 100M")),
        "trend": category(
            (8, m["close"] > v["sma20"], "Above SMA20"),
            (8, m["close"] > v["ema20"], "Above EMA20"),
            (4, m["move_pct"] > 0, "Positive 20-session move")),
        "momentum": category(
            (5, 50 <= v["rsi14"] <= 70, "RSI14 between 50 and 70 inclusive"),
            (5, v["macd"] > 0, "Positive MACD"),
            (5, v["macd_histogram"] > 0, "MACD above signal")),
        "structure": category(
            (5, plan["low5"] > plan["low20"], "Five-session low above 20-session low"),
            (5, 2*plan["close"] >= plan["high20"] + plan["low20"], "At or above prior range midpoint"),
            (5, plan["close"] - plan["entry_low"] <= plan["atr"], "Within one ATR of entry floor")),
        "reward_risk": category(*[(5, ratio >= threshold, f"Target 1 at least {float(threshold):g}R")
                                  for threshold in (1, Fraction(3, 2), 2, 3)]),
        "market": category(
            (5, market in ("mixed", "bullish"), "SPY mixed or bullish"),
            (5, market == "bullish", "SPY bullish")),
    }
    return sum(c["points"] for c in components.values()), components

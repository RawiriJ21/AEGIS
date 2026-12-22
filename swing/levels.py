"""Illustrative scenarios for a later session. All calculations use integer USD cents."""
from decimal import Decimal, ROUND_CEILING, ROUND_HALF_UP


def cents(price, rounding=ROUND_HALF_UP):
    return int((Decimal(str(price)) * 100).to_integral_value(rounding=rounding))


def scenario(row, direction="long"):
    """Use prior daily bars for levels. Today's close determines the setup type."""
    prior = row["bars"][:-1]
    if len(prior) != 20:
        raise ValueError("Expected 20 prior daily bars")
    support = min(cents(b["low"]) for b in prior)
    recent_low = min(cents(b["low"]) for b in prior[-5:])
    resistance = max(cents(b["high"]) for b in prior)
    close = cents(row["metrics"]["close"])
    readings = row["indicators"]["values"]
    atr = cents(readings["atr14"], ROUND_CEILING)
    if atr <= 0 or resistance <= support:
        return None, "Flat range or zero ATR"
    if direction == "short":
        # A close below support, not merely a red candle or an intraday wick.
        if close >= support:
            return None, "Close did not break below the prior 20-session low"
        width = resistance - support
        lower, upper = max(close, support - atr // 4), support
        stop = support + atr
        target1, target2 = support - width // 2, support - width
        if not 0 < target2 < target1 < lower <= upper < stop:
            return None, "No valid positive-price scenario with downside to target 1"
        return dict(setup="breakdown_retest", direction="short", low20=support,
                    low5=recent_low, high20=resistance,
                    high5=max(cents(b["high"]) for b in prior[-5:]),
                    entry_low=lower, entry_high=upper, invalidation=stop,
                    target1=target1, target2=target2, risk=stop-lower,
                    reward=lower-target1, atr=atr, close=close), None
    if direction != "long":
        raise ValueError("Invalid direction")
    if close < recent_low:
        return None, "Close broke below the prior five-session low"

    if close > resistance:
        setup = "breakout_retest"
        anchor = resistance
        width = resistance - support
        target1 = resistance + width // 2
        target2 = resistance + width
    else:
        setup = "pullback"
        ema = cents(readings["ema20"])
        anchor = ema if recent_low < ema <= close else recent_low
        target1 = resistance
        target2 = resistance + atr

    upper = min(close, anchor + atr // 4)
    stop = anchor - atr
    if not 0 < stop < anchor <= upper < target1 < target2:
        return None, "No valid positive-price scenario with upside to target 1"

    return dict(setup=setup, low20=support, low5=recent_low, high20=resistance,
                entry_low=anchor, entry_high=upper, invalidation=stop,
                target1=target1, target2=target2, risk=upper-stop,
                reward=target1-upper, atr=atr, close=close), None


def public_levels(plan):
    """Serialize dollar levels separately from the unrounded score calculation."""
    fields = ("low20", "low5", "high20", "entry_low", "entry_high", "invalidation",
              "target1", "target2", "risk", "reward", "atr", "close")
    result = dict(setup=plan["setup"], reward_risk=round(plan["reward"] / plan["risk"], 6),
                  **{field: plan[field] / 100 for field in fields})
    if plan.get("direction") == "short":
        result.update(direction="short", high5=plan["high5"] / 100)
    return result

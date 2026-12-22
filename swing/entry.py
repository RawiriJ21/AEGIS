"""Entry conditions are independent of the research score. All price inputs are cents."""
from decimal import Decimal
from fractions import Fraction
import re


def minimum_rr(value):
    """Accept plain, nonnegative decimals. Reject NaN, exponents and excessive input."""
    text = str(value)
    if not re.fullmatch(r"[0-9]{1,6}(?:\.[0-9]{1,6})?", text):
        raise ValueError("Use a nonnegative minimum R multiple with up to six decimal places")
    return Decimal(text)


def assess(plan, minimum, *, close=None, low=None, high=None):
    """Use only the signal close unless explicitly checking a subsequent session."""
    price = plan["close"] if close is None else close
    bottom, top = plan["entry_low"], plan["entry_high"]
    distance = max(price - top, bottom - price, 0)
    side = "above" if price > top else "below" if price < bottom else "inside"
    short = plan.get("direction") == "short"
    stop = plan["invalidation"]
    invalid = (price >= stop or (high is not None and high >= stop)) if short else (
        price <= stop or (low is not None and low <= stop))
    if invalid:
        status = "invalidated"
    elif side == "inside":
        status = "within_entry_zone"
    elif side == ("below" if short else "above") and distance <= plan["atr"]:
        status = "approaching_entry"
    else:
        status = "monitoring"

    # Never compare the rounded T1/R shown in Terminal with the selected floor.
    passes = Fraction(plan["reward"], plan["risk"]) >= minimum
    if status == "invalidated":
        group = "invalidated"
    elif not passes:
        group = "below_min_rr"
    elif status == "within_entry_zone":
        group = "in_zone"
    else:
        group = "watchlist"
    result = dict(status=status, group=group, close=price / 100, side=side,
                session_low=low / 100 if low is not None else None,
                distance_pct=round(100 * distance / price, 8),
                passes_min_rr=passes, ready_for_review=group == "in_zone")
    if short:
        result["session_high"] = high / 100 if high is not None else None
    return result


def unavailable(reason):
    return dict(status="unavailable", group="unavailable", close=None, side=None, session_low=None,
                distance_pct=None, passes_min_rr=None, ready_for_review=False, reason=reason)

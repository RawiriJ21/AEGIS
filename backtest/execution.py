"""Daily long simulations using frozen prices in integer USD cents."""
from fractions import Fraction

from history import is_gap

MODEL = "next_open_in_zone.v1"
TOUCH = "zone_touch_from_above.v1"


def simulate(levels, signal, sessions, prices, hold, cost_bps, *, entry_model="open", valid_days=1):
    """Return an outcome and last reserved session. New signals may form at exit close."""
    floor, ceiling = levels["entry_low"], levels["entry_high"]
    stop, target = levels["invalidation"], levels["target1"]
    if not 0 < stop < floor <= ceiling < target:
        raise ValueError("Invalid long levels")
    risk = ceiling - stop
    result = dict(entry_day=None, entry=None, exit_day=None, exit=None, entry_kind=None,
                  gross_r=None, net_r=None, ambiguous=False, uncertain_target=False, reason=None)
    previous, entry, held = signal, None, 0
    for i, day in enumerate(sessions):
        bar = prices.get(day)
        if bar is None or is_gap(previous, bar):
            reason = "missing_bar" if bar is None else "gap_review"
            # Hold the slot through the last possible exit. No trade through a data break.
            last = i + hold - held if entry is not None else valid_days + hold - 1
            return dict(result, outcome="unavailable", reason=reason,
                        blocked_on=str(day)), sessions[last-1] if last <= len(sessions) else None
        previous = bar
        touched = False
        if entry is None:
            if floor <= bar.opening <= ceiling:
                entry = bar.opening
            elif entry_model == "open" or bar.opening < floor:
                reason = "open_outside_zone" if entry_model == "open" else "opened_below_zone"
                return dict(result, outcome="no_entry", reason=reason, next_open=bar.opening / 100), day
            elif bar.low <= ceiling:
                entry, touched = ceiling, True
            elif i + 1 == valid_days:
                return dict(result, outcome="no_entry", reason="zone_not_reached"), day
            else:
                continue
            result.update(entry_day=str(day), entry=entry / 100,
                          entry_kind="touch" if touched else "open")
        held += 1
        # A high or open before a downward touch cannot prove a later profitable exit.
        if not touched and bar.opening <= stop:
            outcome, price = "stop_gap", bar.opening
        elif not touched and bar.opening >= target:
            outcome, price = "target", target
        elif bar.low <= stop:
            result["ambiguous"] = bar.high >= target
            outcome, price = "stop", stop
        elif bar.high >= target and (not touched or bar.close >= target):
            outcome, price = "target", target
        else:
            if touched and bar.high >= target:
                result["uncertain_target"] = True
            if held < hold:
                continue
            outcome, price = "timeout", bar.close
        gross = Fraction(price - entry, risk)
        costs = Fraction((entry + price) * cost_bps, 10000 * risk)
        return dict(result, outcome=outcome, exit_day=str(day), exit=price / 100,
                    gross_r=gross, net_r=gross - costs), day
    # Do not make a new signal eligible while a pending scenario owns its slot.
    return dict(result, outcome="pending"), None

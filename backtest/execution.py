"""Long-only daily execution assumptions. Prices in integer USD cents."""
from fractions import Fraction

from history import is_gap

MODEL = "next_open_in_zone.v1"


def simulate(levels, signal, sessions, prices, hold, cost_bps):
    """Return one outcome and the last session reserved by this scenario.

    The signal and levels are frozen. A new signal at the close of the exit
    session can schedule another entry for the following open.
    """
    floor, ceiling = levels["entry_low"], levels["entry_high"]
    stop, target = levels["invalidation"], levels["target1"]
    if not 0 < stop < floor <= ceiling < target:
        raise ValueError("Invalid long levels")
    risk = ceiling - stop
    result = dict(entry_day=None, entry=None, exit_day=None, exit=None,
                  gross_r=None, net_r=None, ambiguous=False, reason=None)
    previous = signal
    for i, day in enumerate(sessions[:hold], 1):
        bar = prices.get(day)
        if bar is None or is_gap(previous, bar):
            # A data break cannot turn into a favourable exit, or free a slot early.
            reason = "missing_bar" if bar is None else "gap_review"
            return dict(result, outcome="unavailable", reason=reason,
                        blocked_on=str(day)), sessions[:hold][-1]
        if i == 1:
            if not floor <= bar.opening <= ceiling:
                return dict(result, outcome="no_entry", reason="open_outside_zone",
                            next_open=bar.opening / 100), day
            entry = bar.opening
            result.update(entry_day=str(day), entry=entry / 100)
        if bar.opening <= stop:
            outcome, price = "stop_gap", bar.opening
        elif bar.opening >= target:
            outcome, price = "target", target
        elif bar.low <= stop:
            result["ambiguous"] = bar.high >= target
            outcome, price = "stop", stop
        elif bar.high >= target:
            outcome, price = "target", target
        elif i == hold:
            outcome, price = "timeout", bar.close
        else:
            previous = bar
            continue
        gross = Fraction(price - entry, risk)
        costs = Fraction((entry + price) * cost_bps, 10000 * risk)
        return dict(result, outcome=outcome, exit_day=str(day), exit=price / 100,
                    gross_r=gross, net_r=gross - costs), day
    # A snapshot ending mid-trade is not a forced exit.
    return dict(result, outcome="pending"), sessions[-1] if sessions else signal.session

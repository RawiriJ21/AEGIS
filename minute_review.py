"""First decisive observations in a regular session. Never infer fills or intrabar order."""
from datetime import datetime

from intraday import MINUTE


def _opening_conflict(levels, bars, expected):
    """Extra constraints for the study's secondary replay. Use the same boundaries as sequence."""
    if len(bars) != expected or any(bar[0] != i for i, bar in enumerate(bars)):
        return "The regular session has missing minutes."
    _, minute, high, low, _, _ = bars[0]
    daily = round(levels["open"]*100)
    sign = 1 if levels["side"] == "long" else -1
    for name, test in (("trigger", lambda d: d > 0), ("invalidation", lambda d: d <= 0),
                       ("target", lambda d: d >= 0)):
        if levels[name] is not None:
            boundary = round(levels[name]*100)
            if test(sign*(minute-boundary)) != test(sign*(daily-boundary)):
                return f"The two opens disagree at the {name}."
    if not (low <= daily <= high and low <= minute <= high):
        return "The first minute’s range does not contain both opens."
    return None


def sequence(levels, bars, expected, *, wait=0, confirm_close=False, compare_open=False):
    result = dict(bars=len(bars or []), expected=expected, events=[])
    if levels["status"] == "withheld":
        return dict(result, status="withheld")
    if not bars:
        return dict(result, status="outside_query" if bars is None else "no_bars")

    # Daily and minute aggregates may differ. Never silently substitute a different open.
    high, low = max(b[2] for b in bars), min(b[3] for b in bars)
    daily_high, daily_low = round(levels["high"]*100), round(levels["low"]*100)
    if bars[0][0] == 0 and bars[0][1] != round(levels["open"]*100):
        opening = bars[0][1]/100
        reason = f"First minute opened at {opening:.2f} vs daily {levels['open']:.2f}."
        # A complete series entirely inside both boundaries cannot supply an
        # entry, irrespective of the exact open. Never relax an entry check.
        if (len(bars) == expected and all(b[0] == i for i, b in enumerate(bars))
                and daily_low <= low <= high <= daily_high and levels["status"] == "no_break"
                and levels.get("invalidation_reached") is False and levels.get("beyond_trigger") is False):
            result.update(open_mismatch=True, minute_open=opening, reason=reason)
        elif compare_open:
            conflict = _opening_conflict(levels, bars, expected)
            if conflict:
                return dict(result, status="price_conflict", reason=conflict)
            # Keep the recorded bars. The open only affects the initial level checks.
            result.update(secondary_open=True, minute_open=opening)
        else:
            return dict(result, status="price_conflict", reason=reason)
    if high > daily_high or low < daily_low:
        return dict(result, status="price_conflict", reason=f"Observed minute range {low/100:.2f}–{high/100:.2f}.")

    sign = 1 if levels["side"] == "long" else -1
    trigger = sign * round(levels["trigger"]*100)
    invalid = sign * round(levels["invalidation"]*100)
    target = sign * round(levels["target"]*100) if levels["target"] is not None else None
    # With full coverage, a daily-only level crossing would contradict the replay.
    # Do not require an identical closing print or identical non-decisive extrema.
    if len(bars) == expected:
        def touches(upper, lower):
            best, worst = (upper, lower) if sign == 1 else (-lower, -upper)
            return best > trigger, worst <= invalid, target is not None and best >= target
        if touches(high, low) != touches(daily_high, daily_low):
            return dict(result, status="price_conflict", reason="Only the daily bar shows a level crossing.")
    active = False

    def event(kind, offset):
        detail = dict(kind=kind, minute=offset)
        if kind != "incomplete":
            _, opening, high, low, closing, volume = bars[offset]
            detail.update(open=opening/100, high=high/100, low=low/100, close=closing/100, shares=volume)
        result["events"].append(detail)

    def finish(status, offset):
        event(status, offset)
        return dict(result, status=status)

    for index, (offset, opening, high, low, closing, _) in enumerate(bars):
        if index != offset:
            return finish("incomplete", index)
        first = sign * opening
        best, worst = (high, low) if sign == 1 else (-low, -high)
        # Delay from the regular open. Retain the original boundaries and
        # never resurrect an idea that hit either exit during the wait.
        if offset < wait:
            if worst <= invalid or (target is not None and best >= target):
                return finish("expired_while_waiting", offset)
            continue
        # The opening print precedes both extrema. A gap through the trigger
        # is reported separately, including gaps between two adjacent bars.
        if not active:
            if first <= invalid:
                return finish("opened_invalid" if not offset else "invalid_before_break", offset)
            if first > trigger:
                return finish("opened_beyond" if not offset else "skipped_trigger", offset)
            if worst <= invalid:
                return finish("order_unknown" if best > trigger else "invalid_before_break", offset)
            if best <= trigger:
                continue
            active = True
            event("break", offset)
            if (confirm_close and sign * closing <= trigger
                    and (target is None or best < target)):
                return finish("unconfirmed", offset)

        if first <= invalid:
            return finish("invalid_after_break", offset)
        if target is not None and first >= target:
            return finish("target_reached", offset)
        hit = target is not None and best >= target
        if worst <= invalid:
            return finish("order_unknown" if hit else "invalid_after_break", offset)
        if hit:
            return finish("target_reached", offset)

    if len(bars) < expected:
        return finish("incomplete", len(bars))
    if wait and not active:
        return dict(result, status="no_break_after_wait")
    return dict(result, status="break_only" if active else "no_break")


def attach(review, snapshot, count):
    review["intraday"] = dict(run=snapshot["run"], start=snapshot["start"], cutoff=snapshot["cutoff"])
    for row in review["rows"]:
        row["sequence"] = sequence(row, snapshot["bars"].get(row["symbol"]), count)


LABELS = {
    "no_break_after_wait": "No break after the wait.",
    "unconfirmed": "Break minute closed on or inside the trigger. Watch cancelled.",
    "expired_while_waiting": "Target or invalidation reached during the wait.",
    "outside_query": "Outside this minute query.",
    "no_bars": "No regular-session bars returned.",
    "price_conflict": "Daily and minute prices disagree on the open, range or levels. Sequence withheld.",
    "opened_invalid": "Opened at or past invalidation.",
    "opened_beyond": "Opened beyond the trigger.",
    "skipped_trigger": "Minute opened beyond the trigger. The level may have been skipped.",
    "invalid_before_break": "Invalidation came before a break. Watch cancelled.",
    "order_unknown": "Both sides reached in one minute. Order unknown.",
    "target_reached": "Target reached before invalidation.",
    "invalid_after_break": "Invalidation after the break.",
    "incomplete": "Missing minute. Sequence unresolved from here.",
    "break": "Trigger broken.",
    "no_break": "No break by the close.",
    "break_only": "Break still unresolved at the close.",
}


def describe(meta, result):
    start = datetime.fromisoformat(meta["start"])
    parts = [f"Minute replay · {result['bars']}/{result['expected']} bars"]
    for event in result["events"]:
        stamp = start + event["minute"] * MINUTE
        kind = event["kind"]
        message = f"{stamp:%H:%M} ET {LABELS[kind]}"
        if kind == "order_unknown":
            message += f" Range {event['low']:.2f}–{event['high']:.2f}."
        elif kind == "skipped_trigger":
            message += f" Minute open {event['open']:.2f}."
        parts.append(message)
    if not result["events"] or result["status"] == "break_only":
        parts.append(LABELS[result["status"]])
    if result.get("open_mismatch"):
        parts.append("Both ranges stayed clear of a break and invalidation. Opening prices differ.")
    if "reason" in result:
        parts.append(result["reason"])
    return " · ".join(parts)

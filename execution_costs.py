"""Optional one-share cost sensitivity for a reconstructed breakout. No orders or quote data."""
from datetime import datetime
from fractions import Fraction

from intraday import MINUTE


def assumptions(spread_bps, slippage_bps):
    if any(type(x) is not int or not 0 <= x <= 100 for x in (spread_bps, slippage_bps)):
        raise ValueError("Supply both --spread-bps and --slippage-bps as whole numbers from 0 to 100")
    return dict(model="next_minute_open.v1", full_spread_bps=spread_bps, slippage_bps_per_side=slippage_bps)


def estimate(entry, exit_price, sign, stop, settings):
    # Reference prices in cents. Half the assumed full spread on each leg.
    gross = sign * (exit_price-entry)
    risk = abs(entry-stop)
    spread = Fraction((entry+exit_price)*settings["full_spread_bps"], 20000)
    slippage = Fraction((entry+exit_price)*settings["slippage_bps_per_side"], 10000)
    net = gross-spread-slippage
    return dict(gross_usd=gross/100, spread_usd=float(spread/100), slippage_usd=float(slippage/100),
                costs_usd=float((spread+slippage)/100), net_usd=float(net/100),
                risk_usd=risk/100, gross_r=round(gross/risk, 6), net_r=round(float(net/risk), 6))


def simulate(row, bars, settings):
    """Use only resolved minute events. Use the following bar for the entry reference."""
    seq = row["sequence"]
    status = seq["status"]
    if status not in ("target_reached", "invalid_after_break", "break_only"):
        return dict(status="unresolved" if status in ("order_unknown", "incomplete", "price_conflict",
                                                      "outside_query", "no_bars", "withheld") else "no_entry")
    if row["target"] is None:
        return dict(status="no_target")
    first, last = seq["events"][0], seq["events"][-1]
    entry_minute = first["minute"] + 1
    if status != "break_only" and last["minute"] < entry_minute:
        return dict(status="resolved_before_entry")
    if entry_minute >= seq["expected"]:
        return dict(status="session_ended")
    # sequence() guarantees an unbroken prefix through the decision bar.
    sign = 1 if row["side"] == "long" else -1
    stop, target = round(row["invalidation"]*100), round(row["target"]*100)
    entry = bars[entry_minute][1]
    if sign*(entry-stop) <= 0 or sign*(entry-target) >= 0:
        return dict(status="outside_at_entry", entry_minute=entry_minute, next_open=entry/100)

    if status == "break_only":
        exit_minute, exit_price, reason = bars[-1][0], bars[-1][4], "time_exit"
    elif status == "target_reached":
        exit_minute, exit_price, reason = last["minute"], target, "target"
    else:
        exit_minute = last["minute"]
        opening = bars[exit_minute][1]
        gap = sign*(opening-stop) < 0
        exit_price, reason = (opening, "gap_stop") if gap else (stop, "stop")
    return dict(status="modelled", entry_minute=entry_minute, exit_minute=exit_minute,
                entry_reference=entry/100, exit_reference=exit_price/100, exit_reason=reason,
                beyond_trigger_at_entry=sign*(entry-round(row["trigger"]*100)) > 0,
                **estimate(entry, exit_price, sign, stop, settings))


def attach(review, snapshot, settings):
    review["execution_assumptions"] = settings
    for row in review["rows"]:
        row["execution"] = simulate(row, snapshot["bars"].get(row["symbol"]), settings)


SKIPS = {
    "unresolved": "Insufficient or conflicting evidence.",
    "no_entry": "No eligible break.",
    "no_target": "No usable target.",
    "resolved_before_entry": "The target was reached during the break minute, before the model could enter.",
    "session_ended": "No regular minute followed the break.",
}
EXITS = {"target": "target", "stop": "invalidation", "gap_stop": "gap through invalidation",
         "hold_limit": "30-minute close", "time_exit": "last minute close"}


def header(settings):
    return ("Hypothetical USD per share · next minute open after a break · "
            f"{settings['full_spread_bps']} bps full spread, half each side · "
            f"{settings['slippage_bps_per_side']} bps slippage each side. "
            "1R is the distance from entry to invalidation before costs. "
            "Spread and slippage are assumptions. Fees, borrow and available size are excluded.")


def describe(meta, result):
    start = datetime.fromisoformat(meta["start"])

    def clock(offset):
        return (start + offset*MINUTE).strftime("%H:%M")

    status = result["status"]
    if status == "outside_at_entry":
        return (f"No estimate · {clock(result['entry_minute'])} ET opened at {result['next_open']:.2f}, "
                "already at or beyond an exit level.")
    if status != "modelled":
        return "No estimate · " + SKIPS[status]
    retraced = "" if result.get("reversal") or result["beyond_trigger_at_entry"] else " Price had already returned to or inside the premarket range at entry."
    return (f"Simulation · {clock(result['entry_minute'])} ET entry {result['entry_reference']:.2f} → "
            f"{clock(result['exit_minute'])} ET {EXITS[result['exit_reason']]} {result['exit_reference']:.2f}. "
            f"Gross {result['gross_usd']:+.4f} · costs {result['costs_usd']:.4f} · "
            f"net {result['net_usd']:+.4f} USD/share ({result['net_r']:+.2f}R).{retraced}")

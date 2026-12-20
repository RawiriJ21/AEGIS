"""Optional, price-based hypotheses. No orders, signal changes or inferred headline sentiment."""
from datetime import date
import re
from itertools import pairwise

from history import is_gap
from screening import saved_bars
from sessions import DAYS


def _history(record, symbol, end):
    if symbol not in record["symbols"] or symbol in record["errors"]:
        return {}
    return {b.session: b for b in saved_bars(record, symbol, end)}


def _change(bars, days, *, allow_first_gap=False):
    if any(day not in bars for day in days):
        return None
    pairs = pairwise(days[1:] if allow_first_gap else days)
    if any(is_gap(bars[a], bars[b]) for a, b in pairs):
        return None
    return round(100 * (bars[days[-1]].close / bars[days[0]].close - 1), 4)


def _relative(bars, spy, days, symbol, *, event=False):
    move = _change(bars, days, allow_first_gap=event)
    benchmark = _change(spy, days) if symbol != "SPY" else None
    spread = None if move is None or benchmark is None else round(move - benchmark, 4)
    return dict(through=str(days[-1]), change_pct=move, vs_spy_pp=spread)


def _drift(symbol, gap, bars, spy, end):
    # Event session is day one. Compare with the last close before the opening gap.
    i = DAYS.index(date.fromisoformat(gap["previous"]))
    result = {}
    for n in (1, 5):
        if i + n >= len(DAYS) or DAYS[i+n] > end:
            continue
        days = DAYS[i:i+n+1]
        if str(days[1]) != gap["session"]:
            continue
        move = _relative(bars, spy, days, symbol, event=True)
        if move["change_pct"] is not None:
            move["gap_retained_pct"] = round(100 * (bars[days[-1]].close - bars[days[0]].close)
                                             / (bars[days[1]].opening - bars[days[0]].close), 2)
        result[f"D{n}"] = move
    return result


def attach_watch(doc, record):
    """Show raw gap outcomes separately from eligibility, even when the screen excludes a name."""
    end = date.fromisoformat(doc.get("through") or doc["session"])
    spy = _history(record, "SPY", end)
    gaps = list(doc.get("gap_events", []))
    if "through" not in doc:
        gaps.extend(dict(g, symbol=r["symbol"]) for r in doc["rows"] for g in r["gaps"])
    doc["gap_watch"] = []
    for gap in gaps:
        symbol = gap["symbol"]
        bars = _history(record, symbol, end)
        doc["gap_watch"].append(dict(symbol=symbol, day=gap["session"], gap_pct=gap["change_pct"],
                                     drift=_drift(symbol, gap, bars, spy, end)))


def _thesis(metrics, bars, floor):
    high = metrics["prior_high"]
    low = min(b.low for b in bars[:-1]) / 100
    price = metrics["close"]
    volume = metrics["rvol"]
    if price > high or price < low:
        above = price > high
        boundary = high if above else low
        side = "above" if above else "below"
        label = "breakout" if above else "breakdown"
        level = f"${boundary:.2f}"
        return (f"The {label} may persist if the next close stays {side} {level} "
                f"with relative volume of at least {floor:.2f}x. Today's reading was {volume:.2f}x.",
                f"A close back inside the prior 20-session range (${low:.2f} to ${high:.2f}) "
                f"would weaken the {label} case.")
    return (f"Range trading may continue between ${low:.2f} and ${high:.2f}.",
            f"A close outside that range on at least {floor:.2f}x relative volume would challenge it.")


# These are prompts to investigate a mechanism. A keyword is never a verified event.
TOPICS = (
    (r"split|reverse split", "Check the split ratio and effective date before interpreting the raw price move."),
    (r"earnings|eps|guidance|revenue|profit|margin",
     "An outlook change could shift expected cash flows. Compare guidance and margins with the prior filing."),
    (r"ceo|leadership|chief executive|management|cfo",
     "A leadership change could alter expectations. Verify the effective date and look for changes to guidance."),
    (r"oil|crude|brent|shipping|tanker",
     "Higher input costs could squeeze margins, while producers may benefit. Check actual fuel exposure and oil prices."),
    (r"yields?|fed|rates?|inflation|gold",
     "A rate shock could change valuations. Check Treasury yields and the dollar against the timing of the move."),
)


def _evidence(row, doc):
    gap = row["gaps"][-1] if row["gaps"] else None
    day = gap["session"] if gap else doc["session"]
    kind = "gap open" if gap else "close"
    evidence = gap.get("research_at_open", []) if gap else row.get("research", [])
    if any(m["status"] == "disputed" for m in evidence):
        return "Sources disagree. Resolve the conflicting accounts before assigning a catalyst."
    windows = doc.get("news", {}).get("windows", [])
    stories = [s for w in windows if w["symbol"] == row["symbol"] and w["day"] == day
               and w["kind"] == kind for s in w["stories"]]
    for story in stories:
        for pattern, question in TOPICS:
            if re.search(r"\b(?:" + pattern + r")\b", story["headline"], re.I):
                return f"{day} {story['timing']} headline #{story['id']} (keyword only). {question}"
    if evidence:
        return f"{day} {evidence[0]['link']} research. {evidence[0]['reason']}"
    if stories:
        return "Check the tagged stories against the original announcement and sector moves. Timing alone is weak evidence."
    return "No direct catalyst established here. Compare the move with peers and check filings."


def _trend(moves):
    daily, weekly = moves["1d"]["vs_spy_pp"], moves["5d"]["vs_spy_pp"]
    if daily is None or weekly is None:
        return None
    if daily * weekly < 0:
        return "Today's relative move runs against the five-session trend. Check whether the reversal persists."
    if daily == 0 or weekly == 0:
        return "At least one window tracked SPY. Check sector peers before assuming a company-specific move."
    direction = "led" if daily > 0 else "lagged"
    return f"The symbol {direction} SPY in both overlapping windows. A sector comparison could separate industry effects."


def speculate(doc, record):
    end = date.fromisoformat(doc["session"])
    i = DAYS.index(end)
    spy = _history(record, "SPY", end)
    doc["scenarios"] = []
    for row in doc["rows"]:
        symbol = row["symbol"]
        if row["state"] == "excluded":
            continue
        bars = _history(record, symbol, end)
        moves = {f"{n}d": _relative(bars, spy, DAYS[i-n:i+1], symbol) for n in (1, 5)}
        if row["gaps"]:
            gap = row["gaps"][-1]
            up = gap["open"] > gap["close"]
            side = "above" if up else "below"
            current = bars[end].close / 100
            retained = (current - gap["close"]) / (gap["open"] - gap["close"])
            thesis = (f"The {gap['session']} gap has {retained:.1%} remaining at ${current:.2f}. "
                      f"A next close {side} the gap open of ${gap['open']:.2f} would support repricing.")
            if retained > 0:
                alternative = f"A return to the pre-gap close of ${gap['close']:.2f} would fully retrace the gap."
            else:
                alternative = f"The gap has already retraced to or through the prior close of ${gap['close']:.2f}."
            if len(row["gaps"]) > 1:
                alternative += " Multiple gaps complicate attribution."
        else:
            ordered = [bars[d] for d in DAYS[i-20:i+1]]
            thesis, alternative = _thesis(row["metrics"], ordered, doc["filters"]["min_rvol"])
        doc["scenarios"].append(dict(symbol=symbol, moves=moves, hypothesis=thesis,
                                     alternative=alternative, trend=_trend(moves),
                                     evidence_check=_evidence(row, doc)))


def render(doc):
    def change(move):
        if move["change_pct"] is None:
            return "unavailable"
        spread = move["vs_spy_pp"]
        return f"{move['change_pct']:+.2f}%" + ("" if spread is None else f" ({spread:+.2f} pp vs SPY)")

    if doc.get("gap_watch"):
        print("\nGap watch | raw prices from pre-gap close | corporate actions unresolved | review retained")
        for event in doc["gap_watch"]:
            print(f"{event['symbol']} {event['day']} opening gap {event['gap_pct']:+.2f}%")
            for label, move in event["drift"].items():
                retained = move.get("gap_retained_pct")
                extra = "" if retained is None else f" | gap retained {retained:.1f}%"
                print(f"  {label} {move['through']} {change(move)}{extra}")
    if "scenarios" in doc:
        print("\nOptional hypotheses | untested | technical scores unchanged")
        for item in doc["scenarios"]:
            print(item["symbol"], " | ".join(f"{k} {change(v)}" for k, v in item["moves"].items()))
            if item["trend"]:
                print("  " + item["trend"])
            for key in ("hypothesis", "alternative", "evidence_check"):
                print("  " + item[key])

"""Build a read-only research report from one snapshot and one target session."""
from bisect import bisect_right
from datetime import datetime

from history import is_gap
from screening import build_report, saved_bars
from sessions import DAYS, expected

from .entry import assess, minimum_rr, unavailable
from .levels import public_levels, scenario
from .scoring import MODEL, SHORT_MODEL, WEIGHTS, regime, score


def evaluate(row, market, budget, minimum, record, check_on, direction="long"):
    state = row["state"]
    result = dict(symbol=row["symbol"], kind=row["kind"], screen_state=state,
                  state=state, reasons=row["reasons"], gaps=row["gaps"],
                  score=None, components=None, levels=None, whole_shares=None, cautions=[], entry=None)
    if direction == "short":
        result["direction"] = direction
    if state != "qualified":
        return result
    info = row["indicators"]
    if info["periods"] < 34 or any(v is None for v in info["values"].values()):
        result.update(state="insufficient_history",
                      reasons=[f"Need 34 contiguous sessions, have {info['periods']}"])
        return result
    if market == "unknown":
        result.update(state="missing_benchmark", reasons=["Need valid SPY in this snapshot"])
        return result
    plan, reason = scenario(row, direction)
    if plan is None:
        result.update(state="no_setup", reasons=[reason])
        return result
    total, parts = score(row, plan, market)
    if plan["reward"] < plan["risk"]:
        result["cautions"].append("Target 1 offers less than 1R before costs")
    observation = assess(plan, minimum)
    if check_on is not None:
        # Do not rebuild levels, components or the SPY regime with a later session.
        bars = saved_bars(record, row["symbol"], check_on)
        if bars[-1].session != check_on:
            observation = unavailable("Missing next session")
        elif is_gap(bars[-2], bars[-1]):
            observation = unavailable("Next open gapped at least 25%. Review corporate actions")
        else:
            observation = assess(plan, minimum, close=bars[-1].close, low=bars[-1].low, high=bars[-1].high)
    away = "below" if direction == "short" else "above"
    if observation["status"] == "monitoring" and observation["side"] == away:
        result["cautions"].append(f"Close is more than one ATR {away} the entry zone")
    if market == ("bullish" if direction == "short" else "bearish"):
        result["cautions"].append(f"SPY trend is {market}")
    if direction == "short":
        result["cautions"].append("Hypothetical short only; borrow availability and margin not checked")
    result.update(state="ranked", score=total, components=parts, levels=public_levels(plan),
                  entry=observation)
    if budget is not None and observation["group"] in ("in_zone", "watchlist"):
        result["whole_shares"] = budget.shares(plan)
    return result


def build_swing(num, record, now, as_of=None, selection=None, budget=None, *,
                min_rr=0, check_on=None, direction="long"):
    """A ticker subset can use SPY outside the selection, never outside this run."""
    if direction not in ("long", "short"):
        raise ValueError("Invalid direction")
    if direction == "short" and budget is not None:
        raise ValueError("Short sizing is not implemented")
    minimum = minimum_rr(min_rr)
    doc = build_report(num, record, now, as_of, selection, details=True)
    if check_on is not None:
        if as_of is None:
            raise ValueError("--check-on requires an explicit --as-of session")
        index = bisect_right(DAYS, as_of)
        if index == len(DAYS) or check_on != DAYS[index]:
            raise ValueError("--check-on must be the next scheduled US session after --as-of")
        if check_on > expected(datetime.fromisoformat(doc["started"])):
            raise ValueError("Check session is newer than the snapshot. Use a later run.")
    if budget is not None and len(doc["rows"]) != 1:
        raise ValueError("Sizing requires a single symbol")
    spy = next((r for r in doc["rows"] if r["symbol"] == "SPY"), None)
    if spy is None and "SPY" in record["symbols"]:
        spy = build_report(num, record, now, as_of, "SPY")["rows"][0]
    market = regime(spy)
    results = [evaluate(row, market, budget, minimum, record, check_on, direction) for row in doc["rows"]]
    # For equal scores, use the ticker without a second volume comparison.
    results.sort(key=lambda r: (-(r["score"] if r["score"] is not None else -1), r["symbol"]))
    ranked = sum(r["state"] == "ranked" for r in results)
    blocked = {"manual_review", "excluded", "insufficient_history", "missing_benchmark"}
    groups = {k: [] for k in ("in_zone", "watchlist", "below_min_rr", "invalidated", "unavailable")}
    for row in results:
        if row["entry"] is not None:
            groups[row["entry"]["group"]].append(row["symbol"])
    incomplete = sum(r["state"] in blocked for r in results) + len(groups["unavailable"])
    status = "COMPLETE"
    if incomplete:
        status = "UNAVAILABLE" if incomplete == len(results) else "PARTIAL"
    return dict(schema="aegis.swing.v1", version=doc["version"], model=SHORT_MODEL if direction == "short" else MODEL,
                direction=direction, research_only=True, backtested=False, currency="USD", source=doc["source"],
                session=doc["session"], replay=doc["replay"], run=num, started=doc["started"],
                close_basis=doc["close_basis"], adjusted=False, benchmark="SPY", regime=market,
                weights=dict(WEIGHTS), status=status, screen_status=doc["status"],
                counts=dict(requested=len(results), ranked=ranked, incomplete=incomplete),
                entry_review=dict(session=check_on.isoformat() if check_on else doc["session"],
                                  next_session=check_on is not None, minimum_rr=float(minimum),
                                  approaching_atr=1, groups=groups),
                rows=results)


def find_replay(num, record, now, selection=None, *, min_rr=0, direction="long"):
    """Choose the newest qualifying signal before examining its follow-up."""
    if direction not in ("long", "short"):
        raise ValueError("Invalid direction")
    started = datetime.fromisoformat(record["started"])
    if started > now:
        raise ValueError("Snapshot time is in the future. Check the system clock.")
    if "SPY" not in record["symbols"] or "SPY" in record["errors"]:
        raise ValueError("Replay search needs SPY in the same run")
    minimum = minimum_rr(min_rr)
    last = expected(started)
    # SPY is required on the signal date. Use scheduled dates, never the
    # next available quote, which could accidentally bridge a missing day.
    benchmark = saved_bars(record, "SPY", last)
    searched = 0
    for bar in reversed(benchmark[20:]):
        day = bar.session
        if day >= last:
            continue
        signal = build_swing(num, record, now, day, selection, min_rr=minimum, direction=direction)
        searched += 1
        groups = signal["entry_review"]["groups"]
        if groups["in_zone"] or groups["watchlist"]:
            check = DAYS[bisect_right(DAYS, day)]
            result = build_swing(num, record, now, day, selection, min_rr=minimum, check_on=check, direction=direction)
            result["replay_search"] = dict(sessions_checked=searched,
                                           signal_candidates=groups["in_zone"] + groups["watchlist"])
            return result
    return dict(schema="aegis.replay_search.v1", run=num, source=record["source"], direction=direction,
                status="NO_MATCH", sessions_checked=searched, minimum_rr=float(minimum),
                message="No earlier ranked setup met the selected filters in this snapshot.")

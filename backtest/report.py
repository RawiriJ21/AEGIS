"""Historical swing signals, frozen on each close. No network or file access."""
from collections import Counter
from datetime import datetime

from screening import saved_bars
from sessions import DAYS, expected
from swing.entry import minimum_rr
from swing.levels import cents
from swing.report import build_swing
from swing.scoring import MODEL as SIGNAL_MODEL

from .execution import MODEL, simulate


def performance(rows):
    closed = [r for r in rows if r["net_r"] is not None]
    net = [r["net_r"] for r in closed]
    wins = sum(r > 0 for r in net)
    count = len(net)
    return dict(closed=count, wins=wins, losses=sum(r < 0 for r in net),
                flat=net.count(0), win_pct=round(100 * wins / count, 2) if count else None,
                mean_net_r=round(float(sum(net) / count), 6) if count else None,
                worst_net_r=round(float(min(net)), 6) if count else None,
                ambiguous=sum(r["ambiguous"] for r in closed))


def backtest(num, record, now, selection=None, *, as_of=None, min_rr=0, hold=5, cost_bps=5):
    if type(hold) is not int or not 1 <= hold <= 20:
        raise ValueError("Hold must be 1 to 20 sessions")
    if type(cost_bps) is not int or not 0 <= cost_bps <= 100:
        raise ValueError("Cost must be 0 to 100 basis points per side")
    minimum = minimum_rr(min_rr)
    started = datetime.fromisoformat(record["started"])
    if started > now:
        raise ValueError("Snapshot time is in the future")
    last = expected(started)
    end = as_of or last
    if end > last or end not in DAYS:
        raise ValueError("Use a completed US session covered by the snapshot")
    if "SPY" not in record["symbols"] or "SPY" in record["errors"]:
        raise ValueError("Backtest needs SPY in the same run")
    benchmark = saved_bars(record, "SPY", end)
    if len(benchmark) < 34 or any(bar.session not in DAYS for bar in benchmark):
        raise ValueError("Need at least 34 daily SPY bars in the supported calendar")
    # Walk scheduled sessions, even if a subsequent bar is missing.
    days = DAYS[DAYS.index(benchmark[0].session) + 33:DAYS.index(end) + 1]
    if not 1 <= len(days) <= 100:
        raise ValueError("Invalid snapshot session span")
    states, busy, history, rows = Counter(), {}, {}, []
    partial_days = 0
    for i, day in enumerate(days):
        doc = build_swing(num, record, now, day, selection, min_rr=minimum)
        partial_days += doc["status"] != "COMPLETE"
        for row in doc["rows"]:
            sym = row["symbol"]
            if row["state"] != "ranked":
                states[row["state"]] += 1
                continue
            if row["entry"]["group"] not in ("in_zone", "watchlist"):
                states[row["entry"]["group"]] += 1
                continue
            if sym in busy and day < busy[sym]:
                states["overlap"] += 1
                continue
            states["tested"] += 1
            if sym not in history:
                history[sym] = {b.session: b for b in saved_bars(record, sym, end)}
            levels = row["levels"]
            plan = {k: cents(levels[k]) for k in ("entry_low", "entry_high", "invalidation", "target1")}
            prices = history[sym]
            result, busy[sym] = simulate(plan, prices[day], days[i+1:], prices, hold, cost_bps)
            rows.append(dict(signal_day=str(day), symbol=sym, score=row["score"], regime=doc["regime"],
                             levels=levels, **result))
    stats = performance(rows)
    for row in rows:
        for key in ("gross_r", "net_r"):
            if row[key] is not None:
                row[key] = round(float(row[key]), 6)
    outcomes = Counter(r["outcome"] for r in rows)
    status = "PARTIAL" if partial_days or outcomes["unavailable"] else "COMPLETE"
    if not rows:
        status = "NO_MATCH" if not partial_days else "PARTIAL"
    return dict(schema="aegis.backtest.v1", version=doc["version"], status=status,
                source=doc["source"], run=num, research_only=True, adjusted=False, currency="USD",
                signal_model=SIGNAL_MODEL, execution_model=MODEL, started=doc["started"],
                first_signal_date=str(days[0]), through=str(end), sessions=len(days),
                partial_sessions=partial_days, symbols=sorted(r["symbol"] for r in doc["rows"]),
                rules=dict(hold_sessions=hold, cost_bps_per_side=cost_bps, minimum_rr=float(minimum),
                           risk_basis="zone_high_minus_stop", ambiguous_bar="stop_first"),
                screening=dict(states), outcomes=dict(outcomes), stats=stats, rows=rows)

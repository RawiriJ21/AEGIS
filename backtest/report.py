"""Freeze swing signals once per session and reuse them across execution models."""
from collections import Counter
from datetime import datetime

from archive import History
from screening import saved_bars
from sessions import DAYS, DAY_SET, expected
from swing.entry import minimum_rr
from swing.levels import cents
from swing.report import build_swing
from swing.scoring import MODEL as SIGNAL_MODEL, SHORT_MODEL

from .diagnostics import collect_gaps, diagnostics
from .validation import conditions, validation
from .portfolio import allocate
from .execution import MODEL, TOUCH, SHORT_TOUCH, simulate


def performance(rows):
    closed = [r for r in rows if r["net_r"] is not None]
    net = [r["net_r"] for r in closed]
    wins = sum(r > 0 for r in net)
    count = len(net)
    gains = sum(r for r in net if r > 0)
    losses = -sum(r for r in net if r < 0)
    # Group exits by day. Intraday ordering across symbols is unknown.
    daily = Counter()
    for row in closed:
        daily[row["exit_day"]] += row["net_r"]
    equity = peak = drawdown = 0
    for day in sorted(daily):
        equity += daily[day]
        peak = max(peak, equity)
        drawdown = max(drawdown, peak - equity)
    mean = round(float(sum(net) / count), 6) if count else None
    return dict(closed=count, wins=wins, losses=sum(r < 0 for r in net),
                flat=net.count(0), win_pct=round(100 * wins / count, 2) if count else None,
                mean_net_r=mean, expectancy_r=mean,
                profit_factor=round(float(gains / losses), 6) if losses else None,
                max_closed_drawdown_r=round(float(drawdown), 6) if count else None,
                worst_net_r=round(float(min(net)), 6) if count else None,
                ambiguous=sum(r["ambiguous"] for r in closed),
                uncertain_targets=sum(r["uncertain_target"] for r in rows))


def backtest(num, record, now, selection=None, *, as_of=None, holdout=None, **options):
    if holdout is None:
        return _period(num, record, now, selection, as_of=as_of, **options)
    if holdout not in DAY_SET or holdout <= DAYS[33]:
        raise ValueError("Holdout must start on a supported trading day after warm-up")
    boundary = DAYS[DAYS.index(holdout)-1]
    if as_of is not None and as_of < holdout:
        raise ValueError("Holdout starts after the selected end")
    # Rebuild from an empty busy map. Training cannot see fills after its own end.
    train = _period(num, record, now, selection, as_of=boundary, checks=True, **options)
    test = _period(num, record, now, selection, as_of=as_of, first=holdout, checks=True, **options)
    statuses = {train["status"], test["status"]}
    status = "PARTIAL" if "PARTIAL" in statuses else "NO_MATCH" if "NO_MATCH" in statuses else "COMPLETE"
    return dict(schema="aegis.holdout.v1", version=train["version"], status=status,
                holdout=str(holdout), periods={"in_sample": train, "holdout": test})


def _period(num, record, now, selection, *, as_of=None, first=None, checks=False, portfolio=None, min_rr=0, hold=5, cost_bps=5,
             entry_model="open", valid_days=1, min_score=0, regime="any", compare=False, direction="long"):
    if direction not in ("long", "short"):
        raise ValueError("Invalid direction")
    if type(hold) is not int or not 1 <= hold <= 20:
        raise ValueError("Hold must be 1 to 20 sessions")
    if type(cost_bps) is not int or not 0 <= cost_bps <= 100:
        raise ValueError("Cost must be 0 to 100 basis points per side")
    if type(min_score) is not int or not 0 <= min_score <= 100:
        raise ValueError("Score must be 0 to 100")
    if regime not in ("any", "bullish", "mixed", "bearish"):
        raise ValueError("Invalid SPY regime")
    if type(valid_days) is not int or not 1 <= valid_days <= 10:
        raise ValueError("Entry window must be 1 to 10 sessions")
    if entry_model not in ("open", "touch") or (not compare and entry_model == "open" and valid_days != 1):
        raise ValueError("Use touch for multi-session entry")
    minimum = minimum_rr(min_rr)
    started = datetime.fromisoformat(record["started"])
    if started > now:
        raise ValueError("Snapshot time is in the future")
    last = expected(started)
    if isinstance(record, History):
        last = min(record.end, last)
        checks = True
        if selection is not None and not {s.strip().upper() for s in selection.split(",")} <= set(record["symbols"]):
            raise ValueError("Select only symbols saved in this archive")
    end = as_of or last
    if end > last or end not in DAYS:
        raise ValueError("Use a completed US session covered by the snapshot")
    if "SPY" not in record["symbols"] or "SPY" in record["errors"]:
        raise ValueError("Backtest needs SPY in the same run")
    benchmark = saved_bars(record, "SPY", end)
    if len(benchmark) < 34 or any(bar.session not in DAY_SET for bar in benchmark):
        raise ValueError("Need at least 34 daily SPY bars in the supported calendar")
    days = DAYS[DAYS.index(benchmark[0].session) + 33:DAYS.index(end) + 1]
    if not days or (len(days) > 100 and not isinstance(record, History)):
        raise ValueError("Invalid snapshot session span")
    if first is not None:
        if first not in days:
            raise ValueError("Holdout start is outside the signal range")
        days = days[days.index(first):]
    regimes = {}
    states, history, signals, issues = Counter(), {}, [], []
    gap_events = {}
    rejected = dict(min_rr=0, min_score=0, regime=0)
    ranked = 0
    partial_days = 0
    for i, day in enumerate(days):
        doc = build_swing(num, record, now, day, selection, min_rr=minimum, direction=direction)
        regimes[day] = doc["regime"]
        partial_days += doc["status"] != "COMPLETE"
        for row in doc["rows"]:
            sym = row["symbol"]
            collect_gaps(gap_events, sym, row["gaps"], day)
            if row["state"] != "ranked":
                states[row["state"]] += 1
                if row["state"] in ("excluded", "manual_review", "insufficient_history", "missing_benchmark"):
                    issues.append(dict(day=str(day), symbol=sym, state=row["state"], reasons=row["reasons"]))
                continue
            ranked += 1
            rejected["min_rr"] += not row["entry"]["passes_min_rr"]
            rejected["min_score"] += row["score"] < min_score
            rejected["regime"] += regime != "any" and regime != doc["regime"]
            if row["entry"]["group"] not in ("in_zone", "watchlist"):
                states[row["entry"]["group"]] += 1
            elif row["score"] < min_score:
                states["below_min_score"] += 1
            elif regime != "any" and regime != doc["regime"]:
                states["regime_filtered"] += 1
            else:
                if sym not in history:
                    history[sym] = {b.session: b for b in saved_bars(record, sym, end)}
                signals.append((i, row, doc["regime"]))
    sequential = dict(min_rr=states["below_min_rr"], min_score=states["below_min_score"],
                      regime=states["regime_filtered"])
    filters = dict(ranked=ranked, alone=rejected, sequential=sequential, passed=len(signals))
    common = dict(version=doc["version"], source=doc["source"], run=num, research_only=True,
                  adjusted=False, currency="USD", signal_model=SHORT_MODEL if direction == "short" else SIGNAL_MODEL,
                  direction=direction, started=doc["started"],
                  first_signal_date=str(days[0]), through=str(end), sessions=len(days),
                  partial_sessions=partial_days, symbols=sorted(r["symbol"] for r in doc["rows"]),
                  quality_issues=issues, gap_events=list(gap_events.values()), filter_counts=filters)
    rules = dict(hold_sessions=hold, cost_bps_per_side=cost_bps, minimum_rr=float(minimum),
                 minimum_score=min_score, regime=regime,
                 risk_basis="stop_minus_zone_low" if direction == "short" else "zone_high_minus_stop",
                 ambiguous_bar="stop_first")

    labels = conditions(benchmark, regimes) if checks else None

    def run(model, window):
        return evaluate(common, rules, states.copy(), history, days, signals, model, window, labels, portfolio)

    if not compare:
        return run(entry_model, valid_days)
    reports = [run("open", 1), run("touch", 1)]
    if valid_days > 1:
        reports.append(run("touch", valid_days))
    status = "PARTIAL" if any(r["status"] == "PARTIAL" for r in reports) else reports[0]["status"]
    return dict(common, schema="aegis.entry_comparison.v1", status=status, reports=reports)


def evaluate(common, rules, states, history, days, signals, model, window, labels=None, portfolio=None):
    busy, rows, releases = {}, [], []
    for i, row, regime in signals:
        day, sym = days[i], row["symbol"]
        if sym in busy and (busy[sym] is None or day < busy[sym]):
            states["overlap"] += 1
            continue
        states["tested"] += 1
        levels = row["levels"]
        plan = {k: cents(levels[k]) for k in ("entry_low", "entry_high", "invalidation", "target1")}
        plan["direction"] = common["direction"]
        prices = history[sym]
        result, busy[sym] = simulate(plan, prices[day], days[i+1:], prices, rules["hold_sessions"],
                                    rules["cost_bps_per_side"], entry_model=model, valid_days=window)
        releases.append(busy[sym])
        rows.append(dict(signal_day=str(day), symbol=sym, score=row["score"], regime=regime,
                         direction=common["direction"], levels=levels, **result))
    stats = performance(rows)
    breakdown = diagnostics(rows)
    extra = {} if labels is None else dict(validation=validation(rows, history, days, labels))
    if portfolio is not None:
        extra["portfolio"] = allocate(portfolio, rules["cost_bps_per_side"], days, rows, releases)
    for row in rows:
        for key in ("gross_r", "net_r"):
            if row[key] is not None:
                row[key] = round(float(row[key]), 6)
    outcomes = Counter(r["outcome"] for r in rows)
    status = "PARTIAL" if common["partial_sessions"] or outcomes["unavailable"] else "COMPLETE"
    if not rows and status == "COMPLETE":
        status = "NO_MATCH"
    return dict(common, schema="aegis.backtest.v1", status=status,
                execution_model=MODEL if model == "open" else (SHORT_TOUCH if common["direction"] == "short" else TOUCH),
                rules=dict(rules, entry_model=model, valid_days=window),
                screening=dict(states), outcomes=dict(outcomes), stats=stats, rows=rows,
                diagnostics=breakdown, **extra)

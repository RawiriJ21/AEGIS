"""Build one versioned scan result for local clients. No I/O or display layout."""
from datetime import date, datetime
from itertools import pairwise

import aegis
from archive import History
from feeds import FEEDS, ordered
from history import US, is_gap, summarize
from sessions import close, expected, window


def select(provider, selection):
    symbols = list(provider.universe) if selection is None else [
        s.strip().upper() for s in selection.split(",")]
    if not symbols or any(s not in provider.universe for s in symbols) or len(set(symbols)) != len(symbols):
        raise ValueError("Use unique symbols from " + ", ".join(provider.universe))
    return symbols


def saved_bars(record, symbol, target):
    if isinstance(record, History):
        return record.through(symbol, target)
    rows = record["bars"][symbol]
    if not isinstance(rows, list) or not 1 <= len(rows) <= 100:
        raise ValueError("Invalid snapshot history length")
    bars = ordered([aegis.Bar(date.fromisoformat(d), o, h, low, c, v)
                    for d, o, h, low, c, v in rows])
    history = tuple(b for b in bars if b.session <= target)
    if problem := aegis.price_error(history):
        raise ValueError(problem)
    return history


def opening_gaps(bars):
    return [{"previous": a.session.isoformat(), "close": a.close / 100,
             "session": b.session.isoformat(), "open": b.opening / 100,
             "change_pct": round((b.opening - a.close) * 100 / a.close, 8)}
            for a, b in pairwise(bars) if is_gap(a, b)]


def analyse(record, target, symbols):
    provider = record if isinstance(record, History) else FEEDS[record["source"]]
    dates = window(target)
    items, issues, data = [], {}, {}
    for sym in symbols:
        if sym not in record["symbols"]:
            issues[sym] = ("missing_symbol", "not in snapshot", [])
            continue
        if sym in record["errors"]:
            error = record["errors"][sym]
            if not isinstance(error, str) or not error.isprintable() or len(error) > 120:
                error = "invalid diagnostic"
            issues[sym] = ("feed_error", error, [])
            continue
        history = saved_bars(record, sym, target)
        if not history or history[-1].session != target:
            last = history[-1].session.isoformat() if history else "none"
            issues[sym] = ("stale", f"missing target or stale (last {last})", [])
            continue
        prior = history[-len(dates):]
        item = aegis.Series(sym, provider.universe[sym], prior)
        check = aegis.evaluate(item, sessions=dates)
        if not check.close:
            issues[sym] = ("invalid_window", ", ".join(check.reasons), [])
            continue
        if gaps := opening_gaps(prior):
            issues[sym] = ("opening_gap", "opening gap >=25% (review prices and corporate actions)", gaps)
            continue
        items.append(item)
        data[sym] = history
    passed, filtered = aegis.scan(items, sessions=dates)
    return passed, filtered, issues, data


def bar_fields(b):
    return dict(session=b.session.isoformat(), open=b.opening / 100, high=b.high / 100,
                low=b.low / 100, close=b.close / 100, volume=b.volume)


def build_report(num, record, now, as_of=None, selection=None, details=False, *,
                 interval="1d", history=100):
    provider = record if isinstance(record, History) else FEEDS[record["source"]]
    included = select(provider, ",".join(record["symbols"]))
    if included != record["symbols"]:
        raise ValueError("Invalid snapshot symbols")
    requested = select(provider, selection) if selection is not None else included
    started = datetime.fromisoformat(record["started"])
    if started > now:
        raise ValueError("Snapshot time is in the future. Check the system clock.")
    latest = expected(now)
    target = as_of or latest
    if target > latest:
        raise ValueError("Session not yet available under the one-hour publication buffer")
    if as_of and target > expected(started):
        raise ValueError("Requested session is newer than this snapshot")
    passed, filtered, issues, data = analyse(record, target, requested)
    rows = []
    for r in passed + filtered:
        bars = data[r.symbol]
        metrics = dict(close=r.close / 100, move_pct=round((r.close / bars[-21].close - 1) * 100, 8),
                       turnover_usd=float(r.turnover / 100), rvol=round(float(r.relative), 8),
                       prior_high=r.prior_high / 100, breakout=r.breakout)
        rows.append(dict(symbol=r.symbol, kind=r.kind, reasons=list(r.reasons),
                         state="filtered" if r.reasons else "qualified", issue=None, gaps=[],
                         metrics=metrics, indicators=summarize(bars, interval, history),
                         bars=[bar_fields(b) for b in bars[-21:]] if details else []))
    for sym, (code, message, gaps) in issues.items():
        rows.append(dict(symbol=sym, kind=provider.universe[sym], reasons=[message],
                         state="manual_review" if gaps else "excluded", issue=code, gaps=gaps,
                         metrics=None, indicators=None, bars=[]))
    rules = aegis.Rules()
    return dict(
        schema="aegis.scan.v1", version="0.6.15", run=num, source=provider.name,
        market="us_equities", currency="USD", volume_unit="shares", adjusted=False,
        calendar=US.name, session=target.isoformat(), replay=as_of is not None,
        close_at=close(target).isoformat(), started=started.isoformat(),
        close_basis="last_regular_minute" if provider.name == "market-history" else "provider_daily",
        screen_interval="1d", prior_sessions=20, indicator_interval=interval, history_limit=history,
        filters=dict(min_close=rules.min_close_cents / 100, min_turnover_usd=rules.min_turnover_cents / 100,
                     min_rvol=float(rules.min_relative)),
        status="UNAVAILABLE" if not data else "PARTIAL" if issues else "COMPLETE",
        counts=dict(requested=len(rows), valid=len(data), qualified=len(passed), filtered=len(filtered),
                    manual_review=sum(row["state"] == "manual_review" for row in rows),
                    excluded=sum(row["state"] == "excluded" for row in rows)),
        rows=rows)

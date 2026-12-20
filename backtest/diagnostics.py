"""Read-only diagnostics. Run after technical decisions and before rounding trade R."""
from collections import defaultdict
from datetime import date, datetime

from history import is_gap
from screening import saved_bars
from sessions import expected


def collect_gaps(groups, symbol, gaps, day):
    for gap in gaps:
        key = symbol, gap["previous"], gap["session"]
        event = groups.setdefault(key, dict(gap, symbol=symbol, affected_sessions=[]))
        event["affected_sessions"].append(str(day))


def compare_gaps(doc, reference_id, reference, now):
    """Use only the exact pair in a separate saved feed. Never repair a price."""
    source = reference["source"]
    if {doc["source"], source} != {"market-history", "alpaca-iex"}:
        raise ValueError("Gap comparison needs Market History and Alpaca IEX")
    started = datetime.fromisoformat(reference["started"])
    if started > now:
        raise ValueError("Reference snapshot time is in the future")
    end = min(date.fromisoformat(doc["through"]), expected(started))
    doc["gap_reference"] = dict(source=source, run=reference_id, through=str(end))
    history = {}
    for gap in doc["gap_events"]:
        symbol = gap["symbol"]
        if symbol not in reference["symbols"] or symbol in reference["errors"]:
            gap["comparison"] = dict(status="missing_symbol")
            continue
        if symbol not in history:
            history[symbol] = {str(b.session): b for b in saved_bars(reference, symbol, end)}
        a = history[symbol].get(gap["previous"])
        b = history[symbol].get(gap["session"])
        if not a or not b:
            gap["comparison"] = dict(status="missing_session")
            continue
        pct = (b.opening - a.close) * 100 / a.close
        if (pct > 0) != (gap["change_pct"] > 0) or pct == 0:
            status = "direction_mismatch"
        elif is_gap(a, b):
            status = "same_direction_large_gap"
        else:
            status = "below_review_threshold"
        gap["comparison"] = dict(status=status, close=a.close / 100, open=b.opening / 100,
                                 change_pct=round(pct, 8),
                                 difference_pp=round(pct - gap["change_pct"], 8))


def _rounded(value):
    return round(float(value), 6)


def _mean(values):
    return _rounded(sum(values) / len(values)) if values else None


def _groups(rows, name):
    result = defaultdict(list)
    for row in rows:
        result[row[name]].append(row["net_r"])
    return {key: dict(closed=len(values), total_net_r=_rounded(sum(values)), mean_net_r=_mean(values))
            for key, values in sorted(result.items())}


def diagnostics(rows):
    closed = [row for row in rows if row["net_r"] is not None]
    gains = [r["net_r"] for r in closed if r["net_r"] > 0]
    losses = [r["net_r"] for r in closed if r["net_r"] < 0]
    daily = defaultdict(int)
    for row in closed:
        daily[row["exit_day"]] += row["net_r"]
    streak = longest = 0
    for day in sorted(daily):
        streak = streak + 1 if daily[day] < 0 else 0
        longest = max(longest, streak)
    best = max(sorted(daily), key=daily.get, default=None)
    sensitivity = None
    if best is not None and daily[best] > 0:
        other = [r["net_r"] for r in closed if r["exit_day"] != best]
        won = sum(r["net_r"] for r in closed if r["exit_day"] == best and r["net_r"] > 0)
        sensitivity = dict(day=best, net_r=_rounded(daily[best]), winning_r_pct=_rounded(100 * won / sum(gains)),
                           remaining_closed=len(other), remaining_mean_r=_mean(other))
    return dict(mean_win_r=_mean(gains), mean_loss_r=_mean(losses),
                longest_losing_exit_day_streak=longest, best_exit_day=sensitivity,
                by_symbol=_groups(closed, "symbol"), by_exit_day=_groups(closed, "exit_day"),
                by_regime=_groups(closed, "regime"))


def render_diagnostics(doc):
    from .terminal import metric

    counts = doc["filter_counts"]
    print(f"\nFilters | {counts['ranked']} ranked before overlap | rejected alone / in sequence")
    for key in ("min_rr", "min_score", "regime"):
        print(f"  {key} {counts['alone'][key]} / {counts['sequential'][key]}")
    print(f"  {counts['passed']} passed all filters before overlap")
    if "gap_reference" in doc:
        ref = doc["gap_reference"]
        print(f"Gap comparison | {ref['source']} run {ref['run']} through {ref['through']} | raw prices")
    print(f"Distinct opening gaps in screened windows: {len(doc['gap_events'])}")
    for gap in doc["gap_events"]:
        print(f"  {gap['symbol']} {gap['previous']} close {gap['close']:.2f} -> "
              f"{gap['session']} open {gap['open']:.2f} ({gap['change_pct']:+.2f}%) | "
              f"{len(gap['affected_sessions'])} affected session(s) | review retained")
        if peer := gap.get("comparison"):
            prices = (f" {peer['close']:.2f} -> {peer['open']:.2f} ({peer['change_pct']:+.2f}%)"
                      if "change_pct" in peer else "")
            print(f"    Reference: {peer['status']}{prices}")
    for item in doc.get("reports", [doc]):
        rules, stats = item["rules"], item["diagnostics"]
        print(f"\n{rules['entry_model']} {rules['valid_days']}d | {item['screening'].get('overlap', 0)} overlaps"
              f" | mean win {metric(stats['mean_win_r'])}R | mean loss {metric(stats['mean_loss_r'])}R"
              f" | longest run of losing exit dates {stats['longest_losing_exit_day_streak']}")
        if best := stats["best_exit_day"]:
            print(f"  Best exit date {best['day']} {best['net_r']:+.3f}R | {best['winning_r_pct']:.2f}% of winning R"
                  f" | excluding it: {best['remaining_closed']} closed, mean {metric(best['remaining_mean_r'])}R")
        for field in ("by_symbol", "by_regime", "by_exit_day"):
            for name, group in stats[field].items():
                print(f"  {field[3:]} {name} | {group['closed']} closed | "
                      f"total {group['total_net_r']:+.3f}R | mean {group['mean_net_r']:+.3f}R")

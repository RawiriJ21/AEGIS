"""Check reconstructed morning levels against a saved daily range, without inferring fills."""
import minute_review
import execution_costs


def _result(idea, side, row):
    trigger, invalid, target = idea["trigger"], idea["invalidation"], idea["target"]
    result = dict(symbol=idea["symbol"], side=side, trigger=trigger, invalidation=invalid, target=target)
    if row["state"] not in ("qualified", "filtered"):
        return dict(result, status="withheld", reason=row["state"])
    bar = row["bars"][-1]
    sign = 1 if side == "long" else -1
    extreme = bar["high"] if sign == 1 else bar["low"]
    adverse = bar["low"] if sign == 1 else bar["high"]
    # A touch alone is not a break. Levels and daily OHLC share the same cent precision.
    crossed = sign * (extreme-trigger) > 0
    hit = target is not None and sign * (extreme-target) >= 0
    invalidated = sign * (adverse-invalid) <= 0
    if sign * (bar["open"]-invalid) <= 0:
        status = "opened_invalid"
    elif sign * (bar["open"]-trigger) > 0:
        status = "opened_beyond"
    elif not crossed:
        status = "no_break"
    elif invalidated:
        status = "order_unknown"
    elif hit:
        status = "target_reached"
    else:
        status = "break_only"
    return dict(result, status=status, open=bar["open"], high=bar["high"], low=bar["low"],
                close=bar["close"], beyond_trigger=crossed, target_reached=hit, invalidation_reached=invalidated)


def compare(morning, evening, run):
    rows = {r["symbol"]: r for r in evening["rows"]}
    results = [_result(idea, side, rows[idea["symbol"]])
               for side in ("long", "short") for idea in morning[side]]
    return dict(run=run, feed=morning["feed"], rows=results,
                reviewed=[r["symbol"] for r in morning["observations"]
                          if r["status"] in ("large move under review", "split on file", "review prices or split")])


LABELS = {
    "withheld": "Daily price unavailable or under review.",
    "opened_invalid": "Opened at or past invalidation.",
    "opened_beyond": "Opened beyond the trigger. The level may have been skipped.",
    "no_break": "No break of the trigger.",
    "order_unknown": "Both sides reached. The daily bar cannot resolve the sequence.",
    "target_reached": "The range reached the target and stayed clear of invalidation.",
    "break_only": "Broke the trigger and stayed short of the target.",
}


def lines(review):
    yield "h3", "Morning levels at the close"
    replay = review.get("intraday")
    basis = (f"Daily range and retrospective {review['feed'].upper()} minute run {replay['run']}. "
             "Times mark bar starts. Replay stops at the first decisive event, missing minute or unresolved order."
             if replay else "Daily range checks only.")
    settings = review.get("execution_assumptions")
    yield "small", (f"Reconstructed from premarket run {review['run']} with this selection and current rules. "
                    f"{basis} Price checks alone cannot establish fills or returns.")
    if settings:
        yield "small", execution_costs.header(settings)
    if not review["rows"]:
        yield "p", "No qualifying morning levels to check."
    for r in review["rows"]:
        label = LABELS[r["status"]]
        if replay and r["status"] == "order_unknown":
            label = "Daily range crossed the trigger and reached invalidation."
            if r["target"] is not None:
                label += " The target was also in range." if r["target_reached"] else " The target was out of range."
        yield "strong", f"{r['symbol']} · {r['side']} · {label}"
        if r["status"] == "withheld":
            continue
        target = f"{r['target']:.2f}" if r["target"] is not None else "unavailable"
        yield "p", (f"Trigger {r['trigger']:.2f} · target {target} · invalidation {r['invalidation']:.2f}. "
                    f"Opened at {r['open']:.2f}, traded between {r['low']:.2f} and {r['high']:.2f} "
                    f"and closed at {r['close']:.2f}.")
        if replay:
            yield "p", minute_review.describe(replay, r["sequence"])
            if settings:
                yield "p", execution_costs.describe(replay, r["execution"])
    if review["reviewed"]:
        yield "small", "Under review before the open · " + ", ".join(sorted(review["reviewed"]))

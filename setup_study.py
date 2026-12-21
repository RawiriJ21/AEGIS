"""Predefined intraday experiments on the strict first break. Prices are cents."""
from collections import Counter
from statistics import median

import execution_costs

NAMES = {"immediate": "First break", "confirm_close": "Close confirms",
         "retest": "Retest", "reversal": "Reversal", "volume": "Volume close",
         "exit_30": "Exit 30m"}
EXPERIMENTS = ("retest", "reversal", "volume", "exit_30")
VOLUME_LOOKBACK = 5
HOLD = 30


def _skip(reason, *, unknown=False):
    return dict(status="unresolved" if unknown else "no_entry", reason=reason)


def _extremes(bar, sign):
    return (bar[2], bar[3]) if sign == 1 else (-bar[3], -bar[2])


def simulate_trade(bars, signal, sign, trigger, stop, target, costs, limit=None):
    """Enter at the next open. Inspect exits from that bar, including its open."""
    entry = signal + 1
    plan = dict(signal_minute=signal, side="long" if sign == 1 else "short",
                stop=stop/100, target=target/100)
    if entry >= len(bars):
        return dict(plan, **_skip("No next regular minute"))
    price = bars[entry][1]
    if not sign*stop < sign*price < sign*target:
        return dict(plan, next_open=price/100, **_skip("Next open outside exits"))
    end = min(len(bars), entry+limit) if limit else len(bars)
    for i in range(entry, end):
        opening = bars[i][1]
        best, worst = _extremes(bars[i], sign)
        if sign*opening <= sign*stop:
            exit_price = opening
            reason = "stop" if opening == stop else "gap_stop"
            break
        if sign*opening >= sign*target:
            exit_price, reason = target, "target"
            break
        if worst <= sign*stop and best >= sign*target:
            return dict(plan, entry_minute=entry, entry_reference=price/100, ambiguous_minute=i,
                        **_skip("Both exits in one minute", unknown=True))
        if worst <= sign*stop:
            exit_price, reason = stop, "stop"
            break
        if best >= sign*target:
            exit_price, reason = target, "target"
            break
    else:
        exit_price = bars[end-1][4]
        reason = "hold_limit" if end < len(bars) else "time_exit"
    return dict(plan, status="modelled", entry_minute=entry, exit_minute=i,
                entry_reference=price/100, exit_reference=exit_price/100, exit_reason=reason,
                beyond_trigger_at_entry=sign*(price-trigger) > 0,
                **execution_costs.estimate(price, exit_price, sign, stop, costs))


def _retest(bars, start, sign, trigger, stop, target, costs):
    for i in range(start+1, len(bars)):
        best, worst = _extremes(bars[i], sign)
        if worst <= sign*stop or best >= sign*target:
            return _skip("Exit touched before retest confirmation")
        # The later bar must actually trade at the level and close back through it.
        if worst <= sign*trigger < sign*bars[i][4]:
            return simulate_trade(bars, i, sign, trigger, stop, target, costs)
    return _skip("No later retest and close beyond")


def evaluate(row, bars, costs):
    """Use the original break event, never the eventual outcome, to form a signal."""
    base = row["outcomes"]["immediate"]
    seq = base["sequence"]

    def all_skip(reason, unknown=False):
        return {key: _skip(reason, unknown=unknown) for key in EXPERIMENTS}

    if not bars or len(bars) != seq["expected"] or any(i != b[0] for i, b in enumerate(bars)):
        return all_skip("Incomplete regular session", True)
    first = next(iter(seq["events"]), None)
    if not first or first["kind"] != "break":
        return all_skip(seq["status"], base["execution"]["status"] == "unresolved")
    if row["target"] is None:
        return all_skip("No usable target")
    trigger, stop, target = (round(row[k]*100) for k in ("trigger", "invalidation", "target"))
    sign = 1 if row["side"] == "long" else -1
    i = first["minute"]
    bar = bars[i]
    best, worst = _extremes(bar, sign)
    if best >= sign*target or worst <= sign*stop:
        return all_skip("Exit touched on break bar")
    close = sign*(bar[4]-trigger)
    results = dict(retest=_retest(bars, i, sign, trigger, stop, target, costs),
                   exit_30=simulate_trade(bars, i, sign, trigger, stop, target, costs, HOLD))
    # Opposite direction. Risk extends one cent past the actual failed excursion.
    reverse_stop = sign*(best+1)
    if close >= 0:
        results["reversal"] = _skip("Break did not close strictly inside")
    elif reverse_stop <= 0:
        results["reversal"] = _skip("Nonpositive reversal stop")
    else:
        results["reversal"] = simulate_trade(bars, i, -sign, trigger, reverse_stop, stop, costs)

    results["reversal"]["reversal"] = True
    if i < VOLUME_LOOKBACK:
        volume = _skip("Fewer than five prior minutes")
    else:
        reference = median(b[5] for b in bars[i-VOLUME_LOOKBACK:i])
        if reference <= 0:
            volume = _skip("No positive volume baseline")
        elif close <= 0:
            volume = _skip("Break did not close beyond")
        elif bar[5]*2 < reference*3:
            volume = _skip("Volume below 1.5x median")
        else:
            volume = simulate_trade(bars, i, sign, trigger, stop, target, costs)
        volume.update(break_shares=bar[5], prior_median_shares=reference)
    results["volume"] = volume
    return results


def _execution(row, rule):
    if rule in EXPERIMENTS:
        return row["setups"][rule]
    base = row["outcomes"][rule]
    if base["sequence"]["bars"] != base["sequence"]["expected"]:
        return _skip("Incomplete regular session", unknown=True)
    return base["execution"]


def _mean(values):
    return round(sum(values)/len(values), 6) if values else None


def _payoff(done):
    """Descriptive only. Net-flat trades do not affect the non-flat break-even rate."""
    wins = [m["net_usd"]/m["risk_usd"] for m in done if m["net_usd"] > 0]
    losses = [-m["net_usd"]/m["risk_usd"] for m in done if m["net_usd"] < 0]
    n = len(wins)+len(losses)
    required = None
    if wins and losses:
        win, loss = sum(wins)/len(wins), sum(losses)/len(losses)
        required = round(loss/(win+loss), 6)
    return dict(positive=len(wins), negative=len(losses), flat=len(done)-n,
                mean_win_r=_mean(wins), mean_loss_magnitude_r=_mean(losses),
                nonflat_win_rate=round(len(wins)/n, 6) if n else None,
                breakeven_nonflat_win_rate=required,
                mean_double_cost_r=_mean([(m["net_usd"]-m["costs_usd"])/m["risk_usd"] for m in done]))


def summarize(days):
    """Match by session and symbol. Missing evidence and skipped trades have no R."""
    rows = {(d["session"], r["symbol"]): r for d in days for r in d["rows"]}
    results = []
    for rule in NAMES:
        executions = {key: _execution(r, rule) for key, r in rows.items()}
        done = {k: m for k, m in executions.items() if m["status"] == "modelled"}
        net = {k: m["net_r"] for k, m in done.items()}
        unknown = sum(m["status"] == "unresolved" for m in executions.values())
        values = sorted(net.values())
        control = "confirm_close" if rule == "volume" else "immediate"
        other = {k: _execution(r, control) for k, r in rows.items()}
        matched = [net[k]-other[k]["net_r"] for k in sorted(net) if other[k]["status"] == "modelled"]
        skipped_controls = [m["net_r"] for k, m in other.items() if m["status"] == "modelled"
                            and executions[k]["status"] not in ("unresolved", "modelled")]
        results.append(dict(rule=rule, modelled=len(done), unresolved=unknown,
                            skipped=len(rows)-len(done)-unknown,
                            **_payoff(done.values()),
                            mean_net_r=_mean(values), sum_net_r=round(sum(values), 6) if values else None,
                            mean_without_best=_mean(values[:-1]), control=control,
                            matched=len(matched), mean_paired_delta_r=_mean(matched),
                            control_only=len(skipped_controls), mean_control_only_r=_mean(skipped_controls),
                            exit_counts=dict(Counter(m["exit_reason"] for m in done.values())),
                            reasons=dict(Counter(m.get("reason", m["status"]) for m in executions.values()
                                                 if m["status"] != "modelled"))))
    sequences = [r["outcomes"]["immediate"]["sequence"] for r in rows.values()]
    return dict(candidates=len(rows), summary=results, strict=True,
                price_conflicts=sum(s["status"] == "price_conflict" for s in sequences),
                incomplete=sum(s["bars"] != s["expected"] for s in sequences),
                partial=any(d["partial"] for d in days) or any(r["unresolved"] for r in results))

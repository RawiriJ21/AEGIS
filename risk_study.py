"""Fixed volatility and stop audit for the existing strict 30-minute control."""
from collections import Counter
from decimal import ROUND_FLOOR

import indicators
import sessions
import setup_study

MODEL = "aegis.atr-cap.v1"


def prior_range(history, symbol, day, split_run):
    """Use a fixed window of completed daily bars. All prices here are cents."""
    previous = sessions.DAYS[sessions.DAYS.index(day)-1]
    dates = sessions.window(previous)
    bars = history.through(symbol, previous)[-len(dates):]
    if tuple(b.session for b in bars) != dates:
        return dict(reason="daily gap")
    if not split_run:
        return dict(reason="no split run")
    if any(e["symbol"] == symbol and str(dates[0]) < e["ex_date"] <= str(day)
           for e in split_run["events"]):
        return dict(reason="split")
    atr = indicators.atr(bars)
    if atr < 1:
        return dict(reason="ATR below one cent")
    return dict(as_of=str(previous), atr_usd=round(float(atr)/100, 8),
                cap_cents=int(atr.to_integral_value(rounding=ROUND_FLOOR)),
                fast_slow=round(float(indicators.atr(bars, 5)/atr), 6),
                previous_close=bars[-1].close/100)


def excursions(base, bars):
    """Gross lower bounds in initial R. Discard unordered wicks on price exits."""
    start, end = base["entry_minute"], base["exit_minute"]
    full = end + int(base["exit_reason"] in ("hold_limit", "time_exit"))
    entry = round(base["entry_reference"]*100)
    sign = 1 if base["side"] == "long" else -1
    points = [entry, round(base["exit_reference"]*100)]
    for bar in bars[start:full]:
        points.extend(bar[2:4])
    changes = [sign*(p-entry)/round(base["risk_usd"]*100) for p in points]
    return dict(favourable_r=round(max(changes), 6), adverse_r=round(abs(min(changes)), 6))


def evaluate(row, bars, history, day, split_run, costs):
    base = row["setups"]["exit_30"]
    if base["status"] != "modelled":
        return dict(status=base["status"], reason=base["reason"])
    info = excursions(base, bars)
    context = prior_range(history, row["symbol"], day, split_run)
    if "reason" in context:
        return dict(info, status="unrated", **context)

    # Stop placement depends only on information through the modelled entry open.
    i = base["signal_minute"]
    prefix = bars[:i+1]
    previous = round(context["previous_close"]*100)
    high = max(previous, max(b[2] for b in prefix))
    low = min(previous, min(b[3] for b in prefix))
    entry = bars[i+1][1]
    sign = 1 if row["side"] == "long" else -1
    stop = round(row["invalidation"]*100)
    width = abs(entry-stop)
    capped = entry-sign*min(width, context["cap_cents"])
    info.update(context, range_at_break_atr=round((high-low)/(100*context["atr_usd"]), 6),
                stop_atr=round(width/(100*context["atr_usd"]), 6),
                tightened=capped != stop, cap_stop=capped/100)
    alt = setup_study.simulate_trade(bars, i, sign, round(row["trigger"]*100), capped,
                                     round(row["target"]*100), costs, setup_study.HOLD)
    if alt["status"] != "modelled":
        return dict(info, status="ambiguous", reason=alt["reason"], execution=alt)
    # Preserve the original risk denominator even when the shadow stop moves.
    risk = base["risk_usd"]
    return dict(info, status="paired", execution=alt, cap_r=round(alt["net_usd"]/risk, 6),
                delta_r=round((alt["net_usd"]-base["net_usd"])/risk, 6),
                double_delta_r=round((alt["net_usd"]-base["net_usd"]-alt["costs_usd"]+base["costs_usd"])/risk, 6))


def _total(trades, field):
    return round(sum(t[field] for t in trades), 6) if trades else None


def summarize(days):
    trades = []
    counts = Counter()
    for day in days:
        for row in day["rows"]:
            base, audit = row["setups"]["exit_30"], row["risk"]
            counts[audit["status"]] += 1
            if base["status"] != "modelled":
                continue
            trades.append(dict({k: v for k, v in audit.items() if k != "execution"},
                               session=day["session"], symbol=row["symbol"], side=row["side"],
                               signal_minute=base["signal_minute"], base_r=base["net_r"]))
    paired = [t for t in trades if t["status"] == "paired"]
    later = [t for t in trades if t["signal_minute"] != 0]
    stocks = {}
    for stock in sorted({t["symbol"] for t in trades}):
        group = [t for t in trades if t["symbol"] == stock]
        stocks[stock] = dict(n=len(group), sum_r=_total(group, "base_r"),
                             without_r=_total([t for t in trades if t["symbol"] != stock], "base_r"))
    return dict(trades=trades, stocks=stocks, all_r=_total(trades, "base_r"),
                opening=len(trades)-len(later), without_opening_r=_total(later, "base_r"),
                unresolved=counts["unresolved"], no_entry=counts["no_entry"],
                unrated=counts["unrated"], ambiguous=counts["ambiguous"],
                pairs=len(paired), tightened=sum(t["tightened"] for t in paired),
                improved=sum(t["delta_r"] > 0 for t in paired), worse=sum(t["delta_r"] < 0 for t in paired),
                base_r=_total(paired, "base_r"), cap_r=_total(paired, "cap_r"),
                delta_r=_total(paired, "delta_r"), double_delta_r=_total(paired, "double_delta_r"))

"""One fixed shadow filter. Inputs at the break close and outcomes stay separate."""
from collections import defaultdict
from statistics import median

MODEL = "aegis.break-participation.v1"
LOOKBACK = 5


def _complete(bars, n):
    return len(bars) == n and all(b[0] == i for i, b in enumerate(bars))


def measure(symbol, side, prefix, history, session, split_run):
    """Only consume regular OHLCV through the break, including on prior dates."""
    n = len(prefix)
    if not n or not _complete(prefix, n):
        return dict(decision="unrated", reason="incomplete prefix")
    shares = sum(b[5] for b in prefix)
    if shares <= 0:
        return dict(minute=n-1, decision="unrated", reason="no volume")
    # Prices are cents. Keep the unrounded numerator for the side comparison.
    weighted = sum((b[2]+b[3]+b[4])*b[5] for b in prefix)
    delta = (1 if side == "long" else -1)*(3*shares*prefix[-1][4]-weighted)
    info = dict(minute=n-1, shares=shares, turnover_proxy_usd=round(weighted/300, 2),
                vwap_proxy_usd=round(weighted/(300*shares), 6),
                signed_distance_bps=round(10000*delta/weighted, 6))
    if len(history) < LOOKBACK:
        return dict(info, decision="unrated", reason="warmup")
    if not split_run:
        return dict(info, decision="unrated", reason="no split run")
    if any(e["symbol"] == symbol and history[0][0] < e["ex_date"] <= session
           for e in split_run["events"]):
        return dict(info, decision="unrated", reason="split")
    volumes = []
    for date, data in history:
        bars = data.get(symbol, [])[:n]
        if date >= session or not _complete(bars, n):
            return dict(info, decision="unrated", reason="history gap")
        volumes.append(sum(b[5] for b in bars))
    ref = median(volumes)
    if ref <= 0:
        return dict(info, decision="unrated", reason="no reference")
    skip = shares < ref and delta <= 0
    return dict(info, decision="skip" if skip else "keep", reference_shares=ref,
                rvol=round(shares/ref, 6))


def observe(row, bars, history, session, split_run):
    # A signal can still have an ambiguous exit or an untradeable next open.
    minute = row["setups"]["exit_30"].get("signal_minute")
    if minute is None:
        return dict(decision="no signal")
    return measure(row["symbol"], row["side"], bars[:minute+1], history, session, split_run)


def _metrics(trades):
    n = len(trades)
    total = sum(t["net_r"] for t in trades)
    stress = sum(t["double_cost_r"] for t in trades)
    return dict(trades=n, days=len({t["session"] for t in trades}),
                wins=sum(t["net_r"] > 0 for t in trades), losses=sum(t["net_r"] < 0 for t in trades),
                sum_r=round(total, 6) if n else None, mean_r=round(total/n, 6) if n else None,
                mean_double_cost_r=round(stress/n, 6) if n else None)


def _without_group(trades, group):
    """Leave out one whole rated session or symbol. No iid assumption or p-value."""
    changes = defaultdict(float)
    for t in trades:
        changes[t[group]] += -t["net_r"] if t["decision"] == "skip" else 0
    if len(changes) < 2:
        return None
    total = sum(changes.values())
    return [round(total-max(changes.values()), 6), round(total-min(changes.values()), 6)]


def summarize(days):
    trades = []
    missing = skipped = 0
    for day in days:
        for row in day["rows"]:
            m = row["setups"]["exit_30"]
            if m["status"] == "unresolved":
                missing += 1
            elif m["status"] != "modelled":
                skipped += 1
            else:
                trades.append(dict(row["quant"], session=day["session"], symbol=row["symbol"],
                                   side=row["side"], net_r=m["net_r"],
                                   double_cost_r=(m["net_usd"]-m["costs_usd"])/m["risk_usd"]))
    rated = [t for t in trades if t["decision"] in ("keep", "skip")]
    kept = [t for t in rated if t["decision"] == "keep"]
    removed = [t for t in rated if t["decision"] == "skip"]
    avoided = [-t["net_r"] for t in removed if t["net_r"] < 0]
    missed = [t["net_r"] for t in removed if t["net_r"] > 0]
    # Each rated trade has probability k/n of removal in a uniform k-subset.
    delta = sum(avoided)-sum(missed)
    random_delta = None
    if removed and kept:
        random_delta = -len(removed)*sum(t["net_r"] for t in rated)/len(rated)
    return dict(baseline=_metrics(trades), no_entry=skipped, unresolved=missing,
                unrated=len(trades)-len(rated), rated=_metrics(rated), kept=_metrics(kept),
                removed=len(removed), avoided_losses=len(avoided), missed_wins=len(missed),
                avoided_r=round(sum(avoided), 6), missed_r=round(sum(missed), 6),
                delta_r=round(delta, 6) if rated else None,
                uniform_delta_r=round(random_delta, 6) if random_delta is not None else None,
                excess_delta_r=round(delta-random_delta, 6) if random_delta is not None else None,
                double_cost_delta_r=round(-sum(t["double_cost_r"] for t in removed), 6) if rated else None,
                without_date_delta_r=_without_group(rated, "session"),
                without_stock_delta_r=_without_group(rated, "symbol"), trades=trades)

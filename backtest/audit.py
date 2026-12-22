"""Independent checks on archived trade arithmetic, daily bars and review windows."""
from collections import Counter, defaultdict
from datetime import date
from fractions import Fraction

import splits
from history import trailing, US
from sessions import DAYS
from swing.levels import cents


def _check(ok, label):
    if not ok:
        raise ValueError("Archive audit failed: " + label)


def _r(value):
    return round(float(value), 6)


def _trade(row, rules, prices):
    levels = row["levels"]
    short = row["direction"] == "short"
    side = -1 if short else 1
    stop = cents(levels["invalidation"])
    floor, ceiling = cents(levels["entry_low"]), cents(levels["entry_high"])
    risk = stop-floor if short else ceiling-stop
    entry, exit_price = cents(row["entry"]), cents(row["exit"])
    start, end = row["entry_day"], row["exit_day"]
    first, last = prices.get(start), prices.get(end)
    _check(first and last and row["signal_day"] < start <= end, "trade dates")
    _check(risk > 0 and risk == cents(levels["risk"]), "risk distance")
    _check(floor <= entry <= ceiling and first.low <= entry <= first.high, "entry price")
    if row["entry_kind"] == "open":
        _check(entry == first.opening, "opening fill")
    else:
        _check(rules["entry_model"] == "touch" and row["entry_kind"] == "touch"
               and entry == (floor if short else ceiling), "touch fill")
    outcome = row["outcome"]
    if outcome == "stop_gap":
        _check(start < end and exit_price == last.opening and side*(exit_price-stop) <= 0, "gap stop")
    elif outcome == "stop":
        _check(exit_price == stop and last.low <= stop <= last.high, "stop")
    elif outcome == "timeout":
        _check(exit_price == last.close, "timeout")
    else:
        # A favourable gap receives at most the target, even when outside the bar.
        _check(outcome == "target" and exit_price == cents(levels["target1"])
               and (last.low <= exit_price if short else last.high >= exit_price), "target")
    gross = Fraction(side * (exit_price-entry), risk)
    cost = Fraction(rules["cost_bps_per_side"], 10000) * (entry+exit_price) / risk
    net = gross - cost
    _check((_r(gross), _r(net)) == (row["gross_r"], row["net_r"]), "per-trade R")
    detail = dict(symbol=row["symbol"], entry_day=start, exit_day=end, entry=entry/100,
                  exit=exit_price/100, stop=stop/100, risk=risk/100, outcome=outcome,
                  exit_open=last.opening/100, gross_r=_r(gross), costs_r=_r(cost), net_r=_r(net),
                  beyond_stop_r=_r(max(0, Fraction(side * (stop-exit_price), risk))))
    return gross, cost, net, detail


def _ledger(report, bars):
    rows, stats, rules = report["rows"], report["stats"], report["rules"]
    counts = report["screening"]
    _check(sum(counts.values()) == report["sessions"] * len(report["symbols"]), "screen counts")
    _check(counts.get("tested", 0) == len(rows) and Counter(r["outcome"] for r in rows)
           == report["outcomes"], "setup counts")
    blocked, trades = [], []
    for row in rows:
        _check(report["first_signal_date"] <= row["signal_day"] <= report["through"]
               and row["direction"] == report["direction"], "signal window")
        if row["outcome"] in ("unavailable", "pending", "no_entry"):
            _check(row["net_r"] is None and row["gross_r"] is None and not row["exit_day"], "unclosed R")
            if row["outcome"] == "unavailable":
                blocked.append({k: row[k] for k in ("symbol", "signal_day", "blocked_on", "reason")})
            continue
        _check(row["exit_day"] <= report["through"], "exit beyond period")
        trades.append(_trade(row, rules, bars[row["symbol"]]))
    gross = sum(t[0] for t in trades)
    costs = sum(t[1] for t in trades)
    net = sum(t[2] for t in trades)
    total = report["validation"]
    for key, value in (("gross_r", gross), ("costs_r", costs), ("net_r", net)):
        _check(total[key] == (_r(value) if trades else None), key)
    _check(len(trades) == stats["closed"] and stats["wins"] == sum(t[2] > 0 for t in trades)
           and stats["losses"] == sum(t[2] < 0 for t in trades)
           and stats["flat"] == sum(t[2] == 0 for t in trades), "closed counts")
    profit = sum(t[2] for t in trades if t[2] > 0)
    loss = -sum(t[2] for t in trades if t[2] < 0)
    _check(stats["profit_factor"] == (_r(profit/loss) if loss else None), "profit factor")
    # The worst drawdown is the largest negative sum of consecutive exit days.
    daily = defaultdict(int)
    for _, _, net_r, trade in trades:
        daily[trade["exit_day"]] += net_r
    decline = largest = 0
    for day in sorted(daily):
        decline = max(0, decline - daily[day])
        largest = max(largest, decline)
    _check(stats["max_closed_drawdown_r"] == (_r(largest) if trades else None), "drawdown")
    _check(stats["mean_net_r"] == (_r(net/len(trades)) if trades else None), "expectancy")
    worst = min(trades, key=lambda t: t[2])[3] if trades else None
    _check(stats["worst_net_r"] == (worst["net_r"] if worst else None), "worst trade")
    return dict(entry=rules["entry_model"], valid_days=rules["valid_days"], checked=len(trades),
                gross_below_minus_one=sum(t[0] < -1 for t in trades),
                net_below_minus_one=sum(t[2] < -1 for t in trades), worst=worst, blocked=blocked)


def _crossings(report, history, actions):
    """Find closed simulations that may span small splits missed by the raw gap rule."""
    flagged = []
    for row in report["rows"]:
        if row["exit_day"] is None:
            continue
        symbol, signal = row["symbol"], row["signal_day"]
        for sym, ex in actions:
            if sym not in (symbol, "SPY") or ex > row["exit_day"]:
                continue
            if ex > signal:
                if sym != symbol:
                    continue
                reason = "execution"
            else:
                recent, _ = trailing(history.through(sym, date.fromisoformat(signal)), 100, US)
                if ex <= str(recent[0].session):
                    continue
                reason = "indicator_window"
            flagged.append(dict(symbol=symbol, signal_day=signal, split_symbol=sym,
                                ex_date=ex, reason=reason))
    return flagged


def attach(doc, history, saved=None):
    """Only annotate completed reports. Keep retrospective events out of trading decisions."""
    through = date.fromisoformat(doc["through"])
    bars = {s: {str(b.session): b for b in history.through(s, through)} for s in doc["symbols"]}
    reports = doc.get("reports", [doc])
    ledgers = [_ledger(r, bars) for r in reports]
    gaps = {(g["symbol"], g["session"]): g for g in doc["gap_events"]}
    reviewed = {(g["symbol"], d) for g in gaps.values() for d in g["affected_sessions"]}
    _check(reviewed == {(i["symbol"], i["day"]) for i in doc["quality_issues"]
                        if i["state"] == "manual_review"}, "gap review dates")
    events = defaultdict(list)
    start = DAYS.index(date.fromisoformat(doc["first_signal_date"]))
    warmup = str(DAYS[max(0, start-99)])
    symbols = set(doc["symbols"]) | {"SPY"}
    if saved:
        for e in saved["events"]:
            if (e["symbol"] in symbols and warmup <= e["ex_date"] <= doc["through"]
                    and e["process_date"] <= doc["through"]):
                events[e["symbol"], e["ex_date"]].append(e)
    for report, ledger in zip(reports, ledgers):
        ledger["split_crossings"] = _crossings(report, history, events)
    comparisons = []
    for sym, day in sorted(set(gaps) | set(events), key=lambda k: (k[1], k[0])):
        match = splits.reconcile(history, sym, day, events[sym, day])
        if not saved:
            match["status"] = "splits_not_queried"
        gap = gaps.get((sym, day))
        if gap:
            _check((match.get("close"), match.get("open")) == (gap["close"], gap["open"]), "gap prices")
        match["reviews"] = len(gap["affected_sessions"]) if gap else 0
        comparisons.append(match)
    doc["audit"] = dict(ledgers=ledgers, gaps=len(gaps), review_symbol_days=len(reviewed),
                        split_run=saved["run"] if saved else None,
                        requested=saved["requested"] if saved else None, comparisons=comparisons)


def render(doc):
    audit = doc["audit"]
    print(f"Archive audit | {audit['gaps']} distinct screened gaps | "
          f"{audit['review_symbol_days']} symbol-days under review")
    if audit["split_run"]:
        print(f"Split run {audit['split_run']} | retrospective | raw prices and review flags unchanged")
        print("A missing match cannot rule out corporate actions.")
    for row in audit["comparisons"]:
        print(f"  {row['symbol']} {row['day']} | {row['reviews']} reviews | {row['status']}")
        if "raw_pct" in row:
            print(f"    Close {row['close']:.2f} to open {row['open']:.2f} ({row['raw_pct']:+.2f}%)")
        for e in row["events"]:
            print(f"    {e['kind']} {e['new_rate']} for {e['old_rate']} | {e['id']}")
        if "residual_pct" in row:
            print(f"    Prior close on new share basis {row['split_basis_close']:.4f} | "
                  f"residual {row['residual_pct']:+.2f}%")
    for ledger in audit["ledgers"]:
        print(f"  {ledger['entry']} {ledger['valid_days']}d | {ledger['checked']} closed trades reconciled | "
              f"below -1R gross {ledger['gross_below_minus_one']}, net {ledger['net_below_minus_one']}")
        for crossing in ledger["split_crossings"]:
            print(f"    Review {crossing['symbol']} signal {crossing['signal_day']} | {crossing['reason']} "
                  f"crosses {crossing['split_symbol']} split on {crossing['ex_date']}")
        for b in ledger["blocked"]:
            print(f"    {b['symbol']} signal {b['signal_day']} blocked {b['blocked_on']} | {b['reason']}")
        if t := ledger["worst"]:
            print(f"    Worst {t['symbol']} {t['entry_day']} entry {t['entry']:.2f} | "
                  f"stop {t['stop']:.2f} | 1R {t['risk']:.2f} USD")
            print(f"    {t['exit_day']} {t['outcome']} | open {t['exit_open']:.2f} | exit {t['exit']:.2f} | "
                  f"beyond stop {t['beyond_stop_r']:.4f}R")
            print(f"    Gross {t['gross_r']:+.4f}R | costs {t['costs_r']:.4f}R | net {t['net_r']:+.4f}R")

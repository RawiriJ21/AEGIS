"""Plain-text view of the same data returned by --format json."""


from collections import Counter


def metric(value):
    return "—" if value is None else f"{value:.3f}"


def render_backtest(doc, details=False):
    compare = "reports" in doc
    reports = doc["reports"] if compare else [doc]
    rules = reports[0]["rules"]
    kind = "archive" if doc["source"].startswith("alpaca-history-") else "run"
    print(f"AEGIS {doc['version']} | OFFLINE BACKTEST | {kind} {doc['run']} | {doc['source']} | {doc['status']}")
    print(f"{doc['first_signal_date']} to {doc['through']} US | {doc['sessions']} sessions "
          f"({doc['partial_sessions']} partial) | {len(doc['symbols'])} symbols")
    print(f"Direction: {doc.get('direction', 'long').upper()} | {doc['signal_model']}")
    print(f"Signal score >= {rules['minimum_score']} | SPY {rules['regime']} | "
          f"minimum T1/R {rules['minimum_rr']:g} | max hold {rules['hold_sessions']} | "
          f"{rules['cost_bps_per_side']} bps per side")
    if compare:
        basis = "stop minus zone low" if doc.get("direction") == "short" else "zone high minus stop"
        print(f"1R = {basis}. Only closed simulations count. Raw prices, no portfolio return.")
        if doc.get("direction") == "short":
            print("Hypothetical shorts; no borrow costs, locates, margin, dividends or short-sale restrictions modelled.")
        print("Entry   Days Setups Closed Missed Pending Blocked  Mean R  Profit factor  Max DD (R)")
        for item in reports:
            config, stats, counts = item["rules"], item["stats"], item["outcomes"]
            print(f"{config['entry_model']:<7} {config['valid_days']:>4} {len(item['rows']):>6} "
                  f"{stats['closed']:>6} {counts.get('no_entry', 0):>6} {counts.get('pending', 0):>7} "
                  f"{counts.get('unavailable', 0):>7} {metric(stats['mean_net_r']):>7} "
                  f"{metric(stats['profit_factor']):>14} {metric(stats['max_closed_drawdown_r']):>11}")
        for item in reports:
            config, stats = item["rules"], item["stats"]
            if stats["ambiguous"] or stats["uncertain_targets"]:
                print(f"{config['entry_model']} {config['valid_days']}d | stop first {stats['ambiguous']} | "
                      f"unconfirmed touch-day targets {stats['uncertain_targets']}")
        print("Mean R is net expectancy. Drawdown groups closed results by exit day. — means undefined.")
        print("Daily touch is hypothetical. Unconfirmed same-day targets receive no credit. No orders placed.")
    if not compare or details:
        for report in reports:
            render_one(report, details)
    for report in reports:
        if "validation" in report:
            render_checks(report)
        if "portfolio" in report:
            render_portfolio(report, details)
    issues = Counter((i["symbol"], i["state"], ", ".join(i["reasons"])) for i in doc["quality_issues"])
    for (symbol, state, reason), n in sorted(issues.items()):
        print(f"Data quality | {symbol} | {state} | {n} session(s) | {reason}")


def render_one(doc, details):
    rules, stats, counts = doc["rules"], doc["stats"], doc["outcomes"]
    print(f"Entry {rules['entry_model']} | valid for {rules['valid_days']} session(s)")
    print(f"{len(doc['rows'])} setups | {stats['closed']} closed | {counts.get('no_entry', 0)} no entry | "
          f"{counts.get('pending', 0)} pending | {counts.get('unavailable', 0)} unavailable")
    print("Screen counts by symbol and day | " + ", ".join(
          f"{k} {v}" for k, v in sorted(doc["screening"].items())))
    if stats["closed"]:
        print(f"After modelled costs | {stats['wins']} wins / {stats['losses']} losses / {stats['flat']} flat | "
              f"win rate {stats['win_pct']:.2f}% | mean {stats['mean_net_r']:+.3f}R | "
              f"worst {stats['worst_net_r']:+.3f}R")
    else:
        print("No closed trades. Performance unavailable.")
    print(f"Net profit factor {metric(stats['profit_factor'])} | "
          f"max closed drawdown {metric(stats['max_closed_drawdown_r'])} R | "
          f"unconfirmed entry-day targets {stats['uncertain_targets']}")
    print(f"Both levels touched on {stats['ambiguous']} ambiguous bars. Stop counted first.")
    if details and doc["rows"]:
        print("Signal      Symbol Score  Entry date  Entry USD  Exit date   Exit USD  Net R   Outcome")
        for row in doc["rows"]:
            entry = "-" if row["entry"] is None else f"{row['entry']:.2f}"
            price = "-" if row["exit"] is None else f"{row['exit']:.2f}"
            net = "-" if row["net_r"] is None else f"{row['net_r']:+.3f}"
            note = " (both touched)" if row["ambiguous"] else ""
            if row["uncertain_target"]:
                note += " (target timing unknown)"
            if row["reason"]:
                note += f" ({row['reason']})"
            print(f"{row['signal_day']}  {row['symbol']:<6} {row['score']:>4}   {row['entry_day'] or '-':10}  "
                  f"{entry:>9}  {row['exit_day'] or '-':10}  {price:>8}  {net:>6}  {row['outcome']}{note}")
    basis = "stop minus zone low" if doc.get("direction") == "short" else "zone high minus stop"
    print(f"1R = {basis}. Only closed simulations count. Raw prices, no portfolio return.")
    if doc.get("direction") == "short":
        print("Hypothetical shorts; no borrow costs, locates, margin, dividends or short-sale restrictions modelled.")
    print("Small, selected sample. Missing data and corporate actions can bias results. No orders placed.")


def render_checks(report):
    result = report["validation"]
    rules = report["rules"]
    print(f"Checks | {rules['entry_model']} {rules['valid_days']}d | closed trades in R | "
          f"gross {metric(result['gross_r'])} | costs {metric(result['costs_r'])} | net {metric(result['net_r'])}")
    best = report["diagnostics"]["best_exit_day"]
    if best:
        print(f"Best exit {best['day']} | {best['winning_r_pct']:.1f}% of winning R | "
              f"without it {best['remaining_closed']} closed, mean {metric(best['remaining_mean_r'])} R")
    e = result["exposure"]
    print(f"Daily overlap | peak {e['peak_positions']} positions | {e['concurrent_sessions']} sessions with 2+ | "
          f"{e['pairs']} pairs | prior 20d correlation >=0.70 for {e['highly_correlated']} | unknown {e['unknown']}")
    if top := e["highest"]:
        print(f"Highest correlation {top['rho']:.3f} | {' / '.join(top['symbols'])} | first overlap {top['day']}")
    print("Signal close     Group       Sessions   Closed    Net R   Mean R")
    for field, groups in result["groups"].items():
        for name, g in groups.items():
            print(f"{field:<16} {name:<11} {g['sessions']:>8} {g['closed']:>8} "
                  f"{metric(g['net_r']):>8} {metric(g['mean_net_r']):>8}")
    print("SPY 20-session move within ±2% = sideways. Annualised volatility low <15%, high >=25%.")


def _money(usd):
    return f"{'-' if usd < 0 else ''}${abs(usd):,.2f}"


def render_portfolio(report, details):
    book = report["portfolio"]
    rules, limits, counts = report["rules"], book["limits"], book["counts"]
    print(f"Hypothetical portfolio | {rules['entry_model']} {rules['valid_days']}d | "
          f"USD {limits['capital_usd']:,} | {limits['risk_bps']} bps per order | "
          f"{limits['max_risk_bps']} bps combined | {limits['max_positions']} slots")
    if book["halted_on"]:
        print(f"INCOMPLETE | stopped before {book['halted_on']} due to missing or flagged prices | "
              f"{book['unprocessed']} setups unevaluated")
    print("  Orders | " + " | ".join(f"{k} {counts.get(k, 0)}" for k in
          ("closed", "missed", "blocked", "skipped", "pending", "unresolved")))
    if book["skipped_by"]:
        print("  Skipped | " + " | ".join(f"{k} {v}" for k, v in sorted(book["skipped_by"].items())))
    print(f"  Peak slots {book['peak_slots']} | peak reserved ${book['peak_reserved_usd']:,.2f} | "
          f"peak planned loss ${book['peak_planned_loss_usd']:,.2f}")
    if basis := book["peak_risk_basis"]:
        print(f"  At peak {basis['day']} | {basis['used_bps']:.2f} bps of {_money(basis['equity_usd'])} "
              f"| combined limit {_money(basis['limit_usd'])}")
    print(f"  Closed only | gross {_money(book['gross_usd'])} | costs ${book['costs_usd']:,.2f} | "
          f"net {_money(book['net_usd'])} | realised equity {_money(book['realized_equity_usd'])}")
    print(f"  Max closed drawdown ${book['max_closed_drawdown_usd']:,.2f} | "
          f"losses beyond plan {book['losses_beyond_plan']}")
    for d in book["decisions"]:
        if details or d.get("exceeded_plan"):
            net = f" | net {_money(d['net_usd'])}" if "net_usd" in d else ""
            excess = f" | over plan ${d['excess_loss_usd']:,.2f}" if d.get("exceeded_plan") else ""
            print(f"    {d['signal_day']} {d['symbol']} | {d['status']} | {d['shares']} shares | "
                  f"planned loss ${d['planned_loss_usd']:,.2f}{net}{excess}")
    print("  Whole shares. Waiting entries reserve cash. Open positions are unvalued. Stops can gap.")

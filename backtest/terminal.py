"""Plain-text view of the same data returned by --format json."""


def render_backtest(doc, details=False):
    rules, stats, counts = doc["rules"], doc["stats"], doc["outcomes"]
    print(f"AEGIS {doc['version']} | OFFLINE BACKTEST | run {doc['run']} | {doc['source']} | {doc['status']}")
    print(f"{doc['first_signal_date']} to {doc['through']} US | {doc['sessions']} sessions "
          f"({doc['partial_sessions']} partial) | {len(doc['symbols'])} symbols")
    print(f"Next open in frozen zone | minimum T1/R {rules['minimum_rr']:g} | "
          f"max {rules['hold_sessions']} sessions | {rules['cost_bps_per_side']} bps per side")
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
    print(f"Both levels touched on {stats['ambiguous']} ambiguous bars. Stop counted first.")
    if details and doc["rows"]:
        print("Signal      Symbol Score  Entry date  Entry USD  Exit date   Exit USD  Net R   Outcome")
        for row in doc["rows"]:
            entry = "-" if row["entry"] is None else f"{row['entry']:.2f}"
            price = "-" if row["exit"] is None else f"{row['exit']:.2f}"
            net = "-" if row["net_r"] is None else f"{row['net_r']:+.3f}"
            note = " (both touched)" if row["ambiguous"] else ""
            if row["reason"]:
                note += f" ({row['reason']})"
            print(f"{row['signal_day']}  {row['symbol']:<6} {row['score']:>4}   {row['entry_day'] or '-':10}  "
                  f"{entry:>9}  {row['exit_day'] or '-':10}  {price:>8}  {net:>6}  {row['outcome']}{note}")
    print("1R = zone high minus stop. Only closed simulations count. Raw prices, no portfolio return.")
    print("Small, selected sample. Missing data and corporate actions can bias results. No orders placed.")

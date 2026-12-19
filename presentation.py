"""Terminal rendering of aegis.scan.v1. The scanner owns every decision."""
from datetime import datetime
from aegis import NZ


def local_time(stamp, seconds=False):
    return datetime.fromisoformat(stamp).astimezone(NZ).strftime(
        "%Y-%m-%d %H:%M:%S %Z" if seconds else "%Y-%m-%d %H:%M %Z")


def reading(value):
    return "—" if value is None else f"{value:.2f}"


def render(doc):
    mode = "HISTORICAL REPLAY" if doc["replay"] else "LAST EXPECTED SESSION"
    counts, limits = doc["counts"], doc["filters"]
    print(f"AEGIS {doc['version']} | {doc['source']} | {mode} | run {doc['run']}")
    print(f"US session {doc['session']} | Auckland close time {local_time(doc['close_at'])}")
    print(f"Snapshot started {local_time(doc['started'], True)} | daily raw USD")
    print(f"{doc['status']} | {counts['valid']}/{counts['requested']} valid | "
          f"{counts['qualified']} passed | {counts['manual_review']} for review")
    if doc["close_basis"] == "last_regular_minute":
        print("Close uses the last regular-session minute. The official auction price can differ.")
        print("Volume and RVOL depend on this feed's trade coverage.")
    print(f"Filters: close >= ${limits['min_close']:g}, typical turnover >= "
          f"${limits['min_turnover_usd']/1e6:g}M, relative volume >= {limits['min_rvol']:.2f}x")
    print("Symbol   Type    Close    20d move    Typical $M     RVOL   Prior high   Breakout")
    for state, label in (("qualified", "Qualified"), ("filtered", "Below thresholds")):
        print(label if counts[state] else label + " — none")
        for row in doc["rows"]:
            if row["state"] != state:
                continue
            m = row["metrics"]
            print(f"{row['symbol']:7} {row['kind']:5} {m['close']:8.2f} {m['move_pct']:9.2f}% "
                  f"{m['turnover_usd']/1e6:13,.2f} {m['rvol']:7.2f}x {m['prior_high']:12.2f}   "
                  f"{'Yes' if m['breakout'] else 'No'}")
            if row["reasons"]:
                print("  " + ", ".join(row["reasons"]))
    for state, title in (("manual_review", "Manual review"), ("excluded", "Unavailable data")):
        if counts[state]:
            print("\n" + title)
        for row in doc["rows"]:
            if row["state"] != state:
                continue
            print(f"Excluded {row['symbol']}: {row['reasons'][0]}")
            for g in row["gaps"]:
                print(f"  {g['previous']} close ${g['close']:.2f} -> "
                      f"{g['session']} open ${g['open']:.2f} ({g['change_pct']:+.2f}%)")
    if counts["valid"]:
        print(f"\nIndicators | {doc['indicator_interval']} | — means insufficient history")
        print("Symbol   As of        Bars   RSI14   ATR14   SMA20   EMA20    MACD  Signal    Hist   Lower   Upper")
    for row in doc["rows"]:
        info = row["indicators"]
        if info is None:
            continue
        fields = ("rsi14", "atr14", "sma20", "ema20", "macd", "macd_signal",
                  "macd_histogram", "band_lower", "band_upper")
        values = " ".join(f"{reading(info['values'][k]):>7}" for k in fields)
        print(f"{row['symbol']:8} {(info['through'] or '—')[:10]:10} {info['periods']:6} {values}")
        if info["history_reset"]:
            print("  Earlier history omitted due to " + info["history_reset"].replace("_", " "))
    for row in doc["rows"]:
        if row["bars"]:
            print(f"\n{row['symbol']} | US session      Open       High        Low      Close         Shares")
        for b in row["bars"]:
            print(f"      {b['session']} {b['open']:10.2f} {b['high']:10.2f} {b['low']:10.2f} "
                  f"{b['close']:10.2f} {b['volume']:14,}")
    print("Unadjusted historical turnover only. Verify splits and quotes independently.")

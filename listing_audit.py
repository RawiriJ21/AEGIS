"""Does listing exchange or sector explain unknown breakouts? Offline discovery dates only."""
import argparse
from datetime import date, datetime, timezone
import json
from math import comb, fsum, log
import sqlite3
import sys

import archive
import breadth
import breadth_audit
import intraday
import snapshots
from study_output import aligned

# Entered by hand. No saved snapshot records a listing venue, so check these before relying on them.
NASDAQ = frozenset(("AAPL", "AMD", "GOOGL", "META", "MSFT", "SOFI", "TSLA"))
MOVED_TO_NASDAQ = {"PLTR": date(2024, 11, 26), "WMT": date(2025, 12, 9)}
NYSE = frozenset(("BAC", "C", "CLF", "CVX", "DIS", "F", "GS", "JNJ", "JPM", "LMT", "MRK", "OXY", "PFE", "UBER", "XOM"))


def exchange(symbol, day):
    if symbol in MOVED_TO_NASDAQ:
        return "Nasdaq" if day >= MOVED_TO_NASDAQ[symbol] else "NYSE"
    if symbol in NASDAQ:
        return "Nasdaq"
    if symbol in NYSE:
        return "NYSE"
    raise ValueError(f"No listing exchange recorded for {symbol}")


def opening(symbol, day, daily, bars):
    """Compare the two recorded opens in cents. No tolerance."""
    known = bool(bars) and bars[0][0] == 0
    row = dict(session=str(day), symbol=symbol, exchange=exchange(symbol, day),
               sector="Tech" if symbol in breadth_audit.TECH_PROXY else "Other",
               daily_open=daily.opening, minute_open=bars[0][1] if known else None, differ=None, inside=None)
    if known:
        row.update(differ=bars[0][1] != daily.opening, inside=bars[0][3] <= daily.opening <= bars[0][2])
    return row


def load(root, clock):
    sessions, candidates = [], []
    groups = {"Pooled": breadth.panels(False)["Pooled"]}
    for start in breadth.DISCOVERY:
        folder = breadth.private_folder(root, start, False)
        pins, results = breadth.replay_window(folder, start, groups, clock, None)
        number = pins["archive"]
        history = archive.History(snapshots.load(archive.SOURCE, number, folder)[1])
        opens = {}
        for pin in pins["sessions"]:
            day = date.fromisoformat(pin["session"])
            regular = intraday.load(folder, pin["intraday"], number, day)
            for symbol, bars in regular["bars"].items():
                daily = history.through(symbol, day)[-1]
                if daily.session == day:
                    opens[pin["session"], symbol] = dict(window=start, **opening(symbol, day, daily, bars))
        sessions += opens.values()
        for result in results["Pooled"]:
            for row in result["rows"]:
                unknown = row["setups"]["exit_30"]["status"] == "unresolved"
                candidates.append(dict(opens[result["session"], row["symbol"]], unknown=unknown))
    return sessions, candidates


def rate(rows, field):
    hits, n = sum(r[field] for r in rows), len(rows)
    return dict(hits=hits, n=n, rate=round(hits/n, 6) if n else None)


def split(rows, field, *keys):
    groups = {}
    for row in rows:
        groups.setdefault(tuple(row[k] for k in keys), []).append(row)
    return [dict(zip(keys, key), **rate(group, field)) for key, group in sorted(groups.items())]


def explained(rows, field, *keys):
    """Drop in binomial deviance from one overall rate to one rate per group."""
    def deviance(groups):
        return -2*fsum(k*log(k/n) for g in groups for k, n in ((g["hits"], g["n"]), (g["n"]-g["hits"], g["n"])) if k)
    return round(deviance([rate(rows, field)]) - deviance(split(rows, field, *keys)), 6)


def fisher(a, n, b, m):
    """Two-sided exact test. Treats stock-dates as independent, which flatters the evidence."""
    total = a+b
    weights = [comb(n, i)*comb(m, total-i) for i in range(max(0, total-m), min(n, total)+1)]
    observed = comb(n, a)*comb(m, b)
    return sum(w for w in weights if w <= observed)/comb(n+m, total)


def rounding(rows):
    """Expected SOFI mismatches if its gaps matched Nasdaq tech in percent, rounded to cents at SOFI's price."""
    tech = [abs(r["minute_open"]-r["daily_open"])/r["daily_open"]
            for r in rows if r["exchange"] == "Nasdaq" and r["sector"] == "Tech"]
    sofi = [r for r in rows if r["symbol"] == "SOFI"]
    if not tech or not sofi:
        return None
    expected = fsum(fsum(min(1, gap*r["daily_open"]) for gap in tech)/len(tech) for r in sofi)
    return dict(expected=round(expected, 6), **rate(sofi, "differ"))


def summarize(sessions, candidates):
    usable = [r for r in sessions if r["differ"] is not None]
    samples = dict(sessions=(usable, "differ"), candidates=(candidates, "unknown"))
    result = {}
    for name, (rows, field) in samples.items():
        pltr = [rate([r for r in rows if r["symbol"] == "PLTR" and r["exchange"] == venue], field)
                for venue in ("NYSE", "Nasdaq")]
        result[name] = dict(
            field=field, sector=split(rows, field, "sector"), exchange=split(rows, field, "exchange"),
            both=split(rows, field, "exchange", "sector"), windows=split(rows, field, "window", "exchange"),
            stocks=split(rows, field, "exchange", "symbol"),
            explained=dict(sector=explained(rows, field, "sector"), exchange=explained(rows, field, "exchange"),
                           both=explained(rows, field, "exchange", "sector")),
            pltr=dict(nyse=pltr[0], nasdaq=pltr[1],
                      p=round(fisher(pltr[0]["hits"], pltr[0]["n"], pltr[1]["hits"], pltr[1]["n"]), 6)))
    unknown = [r for r in candidates if r["unknown"]]
    return dict(missing_first_minute=len(sessions)-len(usable), **result, sofi_rounding=rounding(usable),
                differ_inside_first_minute=rate([r for r in usable if r["differ"]], "inside"),
                unknown_with_open_mismatch=sum(r["differ"] is True for r in unknown), unknown=len(unknown))


def terminal(doc):
    s = doc["summary"]

    def cell(r):
        return f"{r['hits']}/{r['n']}", f"{100*r['rate']:.1f}%" if r["n"] else "—"

    print(f"AEGIS {doc['version']} · Listing audit · discovery dates only · strict rules unchanged")
    print("Sessions = daily and first-minute opens differ. Candidates = strict 30m outcome unknown.")
    rows = [("Group", "Sessions", "%", "Candidates", "%")]
    for key in ("sector", "exchange", "both"):
        other = {tuple(r.get(k) for k in ("exchange", "sector")): r for r in s["candidates"][key]}
        for r in s["sessions"][key]:
            pair = r.get("exchange"), r.get("sector")
            rows.append((" ".join(filter(None, pair)), *cell(r), *cell(other.get(pair, dict(hits=0, n=0, rate=None)))))
    for name, venue in (("PLTR on NYSE", "nyse"), ("PLTR on Nasdaq", "nasdaq")):
        rows.append((name, *cell(s["sessions"]["pltr"][venue]), *cell(s["candidates"]["pltr"][venue])))
    aligned(rows)
    print("\nVariation explained (drop in deviance, higher is better)")
    aligned([("Sample", "Sector", "Exchange", "Both")] +
            [(k.title(), *(f"{s[k]['explained'][m]:.1f}" for m in ("sector", "exchange", "both")))
             for k in ("sessions", "candidates")])
    print("\nOpens differ by stock")
    aligned([("Stock", "Exchange", "Sessions", "%")] +
            [(r["symbol"], r["exchange"], *cell(r)) for r in s["sessions"]["stocks"]])
    r = s["sofi_rounding"]
    if r:
        print(f"\nSOFI · {r['hits']}/{r['n']} opens differ · {r['expected']:.1f} expected from Nasdaq tech gaps at SOFI's price")
    r = s["differ_inside_first_minute"]
    print(f"Daily open inside the first minute's range · {r['hits']}/{r['n']} differing opens")
    print(f"Unknown candidates with differing opens · {s['unknown_with_open_mismatch']}/{s['unknown']}")
    print("Listings are entered by hand. SOFI is the only Nasdaq stock outside tech. Inspected dates only.")


def main(argv=None, *, root=snapshots.ROOT, now=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--format", choices=("text", "json"), default="text")
    args = parser.parse_args(argv)
    try:
        sessions, candidates = load(root, lambda: now or datetime.now(timezone.utc))
        doc = dict(schema="aegis.listing-audit.v1", version=breadth.VERSION,
                   summary=summarize(sessions, candidates), sessions=sessions, candidates=candidates)
    except (ValueError, OSError, sqlite3.Error, KeyError, TypeError, OverflowError) as exc:
        print("Listing audit stopped.", ascii(str(exc)), file=sys.stderr)
        return 1
    if args.format == "json":
        print(json.dumps(doc, allow_nan=False, separators=(",", ":")))
    else:
        terminal(doc)
    return 0


if __name__ == "__main__":
    sys.exit(main())

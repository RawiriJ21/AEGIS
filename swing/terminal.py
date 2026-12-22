"""Terminal-only presentation and opt-in local budget input."""
from getpass import getpass, GetPassWarning
import sys
import warnings

from .sizing import Budget


def ask_budget():
    if not sys.stdin.isatty():
        raise ValueError("Sizing needs an interactive Terminal with hidden input")
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", GetPassWarning)
            return Budget.parse(getpass("Hypothetical cash (NZD): ").strip(),
                                getpass("Risk budget for this scenario (NZD): ").strip(),
                                getpass("USD per NZD for this session: ").strip())
    except (GetPassWarning, EOFError, KeyboardInterrupt):
        raise ValueError("Private sizing cancelled") from None


def render_entry_review(doc):
    review = doc["entry_review"]
    groups = review["groups"]
    floor = review["minimum_rr"]
    threshold = f"{floor:.6f}".rstrip("0").rstrip(".") + "R" if floor else "off"
    print(f"\nEntry review at {review['session']} close | Minimum T1/R: {threshold}")
    if review["next_session"]:
        stop_rule = "high at or above" if doc.get("direction") == "short" else "low at or below"
        print(f"Levels and scores frozen on {doc['session']}. A {stop_rule} invalidation cancels a setup.")
    print("In zone and passes filter: " + (", ".join(groups["in_zone"]) or "none"))
    print("Watchlist passing filter: " + (", ".join(groups["watchlist"]) or "none"))
    if groups["below_min_rr"]:
        print("Below minimum T1/R: " + ", ".join(groups["below_min_rr"]))
    print("Symbol     Close    To zone   Side     Setup status          T1/R    Filter")
    for row in doc["rows"]:
        entry = row["entry"]
        if entry is None:
            continue
        if entry["status"] == "unavailable":
            print(f"{row['symbol']:7} unavailable | {entry['reason']}")
            continue
        ratio = row["levels"]["reward_risk"]
        # Show extra digits when a 2-decimal value would obscure a filter decision.
        label = f"{ratio:.2f}"
        if floor and float(label) == floor:
            label = f"{ratio:.6f}"
        verdict = "pass" if entry["passes_min_rr"] else "below"
        status = entry["status"].replace("_", " ")
        distance = f"{entry['distance_pct']:.2f}%"
        if entry["side"] != "inside" and distance == "0.00%":
            distance = "<0.01%"
        print(f"{row['symbol']:7} {entry['close']:8.2f} {distance:>10}   {entry['side']:8} "
              f"{status:19} {label:>7}    {verdict if floor else 'off'}")
        if entry["status"] == "invalidated":
            extreme = "high" if doc.get("direction") == "short" else "low"
            value = entry.get("session_" + extreme)
            label = f"Session {extreme} {value:.2f}" if value is not None else f"Close {entry['close']:.2f}"
            print(f"  {label} reached invalidation {row['levels']['invalidation']:.2f}")
    print("Distance uses the nearest zone edge as a percentage of the observed close. Review only.")


def render_swing(doc, details=False):
    if doc["status"] == "NO_MATCH":
        print(f"Run {doc['run']} | {doc.get('direction', 'long').upper()} | NO MATCH | {doc['sessions_checked']} signal dates checked")
        print(doc["message"])
        return
    mode = "HISTORICAL REPLAY" if doc["replay"] else "LAST EXPECTED SESSION"
    print(f"AEGIS {doc['version']} | {doc['model']} | {mode} | run {doc['run']}")
    print(f"US {doc['session']} | {doc['source']} | SPY {doc['regime']} | {doc['status']}")
    if search := doc.get("replay_search"):
        print(f"Latest matching signal | {search['sessions_checked']} dates checked | "
              f"Passed on {doc['session']}: {', '.join(search['signal_candidates'])}")
    short = doc.get("direction") == "short"
    label = "Short-only" if short else "Long-only"
    print(f"{doc['counts']['ranked']}/{doc['counts']['requested']} ranked | "
          f"{label} research | Experimental score /100 | No backtest or win probability")
    print("Hypothetical next-session levels in raw USD. No fills assumed. Check gaps, splits and feed coverage.")
    if not doc["counts"]["ranked"] and doc["entry_review"]["next_session"]:
        print(f"No ranked setups on {doc['session']}. Nothing to check on "
              f"{doc['entry_review']['session']}. The minimum R filter applies after ranking.")
    if doc["counts"]["ranked"]:
        render_entry_review(doc)
        print(f"\nResearch scores on {doc['session']} | All ranked candidates before the entry filter")
        print("Symbol  Score     Close  Scenario               Entry zone   Invalid        T1        T2    T1/R")
    for row in doc["rows"]:
        if row["state"] != "ranked":
            continue
        p = row["levels"]
        zone = f"{p['entry_low']:.2f}–{p['entry_high']:.2f}"
        name = p["setup"].replace("_", " ")
        print(f"{row['symbol']:7} {row['score']:5} {p['close']:9.2f}  {name:15} {zone:>16} "
              f"{p['invalidation']:10.2f} {p['target1']:9.2f} {p['target2']:9.2f} "
              f"{p['reward_risk']:6.2f}")
        for caution in row["cautions"]:
            print(f"  ! {caution}")
        if row["whole_shares"] is not None:
            print(f"  Hypothetical whole shares: {row['whole_shares']} | before costs and slippage")
        if details:
            print(f"  Prior lows (5/20): {p['low5']:.2f} / {p['low20']:.2f} | "
                  f"prior high (20): {p['high20']:.2f} | risk per share: {p['risk']:.2f} USD")
            for key, part in row["components"].items():
                print(f"  {key.replace('_', ' '):14} {part['points']:2}/{part['maximum']}")
                for check in part["checks"]:
                    print(f"    {check['points']:+3}  {check['test']}")
    if doc["counts"]["ranked"] < doc["counts"]["requested"]:
        print("\nUnranked")
    for row in doc["rows"]:
        if row["state"] != "ranked":
            print(f"{row['symbol']:7} {row['state'].replace('_', ' ')} | {', '.join(row['reasons'])}")
            for gap in row["gaps"]:
                print(f"  {gap['previous']} to {gap['session']} ({gap['change_pct']:+.2f}%)")
    basis = "invalidation minus entry zone low" if short else "entry zone high minus invalidation"
    print(f"1R = {basis}. Gaps can cause larger losses. No orders placed.")
    if short:
        print("Borrow, margin, locate, dividend and short-sale restrictions are not modelled.")

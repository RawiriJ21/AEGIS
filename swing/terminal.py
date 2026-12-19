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


def render_swing(doc, details=False):
    mode = "HISTORICAL REPLAY" if doc["replay"] else "LAST EXPECTED SESSION"
    print(f"AEGIS {doc['version']} | {doc['model']} | {mode} | run {doc['run']}")
    print(f"US {doc['session']} | {doc['source']} | SPY {doc['regime']} | {doc['status']}")
    print(f"{doc['counts']['ranked']}/{doc['counts']['requested']} ranked | "
          "Long-only research | Experimental score /100 | No backtest or win probability")
    print("Hypothetical next-session levels in raw USD. No fills assumed. Check gaps, splits and feed coverage.")
    if doc["counts"]["ranked"]:
        print("\nSymbol  Score     Close  Scenario               Entry zone   Invalid        T1        T2    T1/R")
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
    print("1R = entry zone high minus invalidation. Gaps can cause larger losses. No orders placed.")

"""Offline check of the combined core and swing record on an invented market.

No account path, external prices, order or strategy switch. The purchase probe
uses a separate fictional budget. It never changes the replay it examines.
"""
import argparse
from collections import Counter
from dataclasses import replace
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import account_join as aj
import adaptive_risk as risk
import decision_record as decisions
import one_account as oa
import paper_account as pa


def review(saved, rebuilt, *, start, through, pending):
    """Compare a declared window. Missing evidence cannot grant a pass."""
    if start is None or through is None:
        raise ValueError("An independent calendar window is required")
    rows = aj.compare(saved, rebuilt, start=start, through=through)
    state, worst = aj.verdict(rows)
    check = {"agrees": "passed", "differs": "failed",
             "not compared": "unavailable", "open": "unavailable"}[state]
    if pending is not None and check == "passed":
        check = "unavailable"
    issues = [dict(day=str(r["session"]), state=r["state"], fields=[v[0] for v in r["all"]],
                   totals_agree=r["totals_agree"], questions=list(r["questions"]))
              for r in rows if r["state"] != "agrees"]
    return dict(start=str(start), through=str(through), expected=len(rows),
                counts=dict(Counter(r["state"] for r in rows)), verdict=state,
                worst_day=str(worst["session"]) if worst else None,
                pending_receipt=pending, account_check=check, issues=issues)


def probe(policy, report):
    """Check only the wiring of the account verdict into the existing risk guard.

    All other inputs are fixed controls. This is not sizing for the combined book.
    """
    book = risk.Budget(10000, 10000)
    setup = risk.Setup("probe", "Example Issuer", "Example Sector", 100, 100, 98,
                       100_000_000, 100, "rising", 100, 0)
    checks = dict.fromkeys(("price", "volume", "company", "sector", "notices"), "passed")
    checks["account"] = report["account_check"]
    plan, after = decisions.guarded(policy, book, setup, checks, peak=10000)
    return dict(blocked=plan["state"] == "blocked", unchanged=after == book,
                reasons=[f.text for f in plan["reasons"]], shares=plan["shares"])


def diagnose():
    """Repeat an existing synthetic fixture, close and reopen mid-run, then compare."""
    policy = risk.revised("balanced", carry_close=True)
    tape, core, market, dates = oa.prepare("rising", 2, 63)
    days = tuple(d.day for d in tape.days[60:])
    x = oa.run(tape, core, market, dates, policy, oa.Plan(70))
    calculated = aj.independent(x, policy)
    rebuilt = aj.rebuild(x["fills"], (), aj.price_of(core, tape, dates), days, policy)
    with TemporaryDirectory() as room:
        folder = Path(room)/"combined"
        identity = pa.digest(dict(fixture="rising", seed=2, count=63, core=70, dates=days))
        aj.Joint(folder, identity).keep(calculated[:len(days)//2])
        aj.Joint(folder, identity).keep(calculated)
        reopened = aj.Joint(folder, identity)
        saved, pending = reopened.evenings, reopened.store.pending
        restored = saved == calculated

    def check(left, right, receipt=None):
        report = review(left, right, start=days[0], through=days[-1], pending=receipt)
        report["probe"] = probe(policy, report)
        return report

    actual = check(saved, rebuilt, pending)
    sleeves = sorted({key.split()[0] for e in saved for key in e.shares})
    passed = (restored and sleeves == ["core", "swing"] and actual["account_check"] == "passed"
              and actual["probe"]["shares"] > 0 and not actual["probe"]["blocked"])
    controls = {}
    if passed:
        last = saved[-1]

        def changed(**fields):
            return [*saved[:-1], replace(last, **fields)]

        for label, left, right, receipt, expected in (
            ("offsetting errors", changed(cash=last.cash-1, owed=last.owed+1), rebuilt, None, "differs"),
            ("both missing last session", saved[:-1], rebuilt[:-1], None, "not compared"),
            ("stale prices", changed(through=days[-2]), rebuilt, None, "not compared"),
            ("partial holdings", changed(complete=False), rebuilt, None, "open"),
            ("unresolved price", changed(questions=("missing close",)), rebuilt, None, "open"),
            ("missing receipt", saved, rebuilt, len(saved)+1, "agrees"),
        ):
            r = check(left, right, receipt)
            p = r["probe"]
            good = (r["verdict"] == expected and p["blocked"] and p["unchanged"] and p["shares"] == 0
                    and r["account_check"] == ("failed" if expected == "differs" else "unavailable"))
            if label == "offsetting errors":
                good = good and r["issues"][0]["totals_agree"] and set(r["issues"][0]["fields"]) == {"cash", "owed"}
            controls[label] = dict(detected=good, verdict=r["verdict"], reasons=p["reasons"])
            passed = passed and good
    return dict(schema="aegis.account.diagnostics.v1", synthetic=True, orders_enabled=False,
                passed=passed, restored=restored, strategies=sleeves, comparison=actual, controls=controls)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--demo", required=True, action="store_true", help="Only the built-in invented market")
    parser.add_argument("--json", action="store_true", help="Print the machine-readable result")
    args = parser.parse_args(argv)
    result = diagnose()
    if args.json:
        print(json.dumps(result, sort_keys=True, allow_nan=False))
    else:
        report = result["comparison"]
        print("AEGIS · OFFLINE ACCOUNT DIAGNOSTICS · INVENTED INPUTS · NO ORDERS")
        print(f"{report['start']} to {report['through']} · {report['counts'].get('agrees', 0)}/{report['expected']} sessions agree")
        print(f"Restart matched: {result['restored']} · Strategies: {', '.join(result['strategies'])}")
        print(f"Account check: {report['account_check']} · Pending receipt: {report['pending_receipt']}")
        for issue in report["issues"]:
            print(issue["day"], issue["state"], *issue["fields"], *issue["questions"])
        for name, row in result["controls"].items():
            print("PASS" if row["detected"] else "FAIL", name, "·", *row["reasons"])
        print("PASS" if result["passed"] else "FAIL", "· Synthetic checks only. No change to paper status.")
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())

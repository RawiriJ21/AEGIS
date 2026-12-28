"""Compare a frozen shadow exit with the same entry held to its scheduled close."""
import argparse
from collections import Counter, defaultdict
from fractions import Fraction
import json

from aegis import NY
import payoffs
from shadow_setup import Bar, Plan, freeze, replay
from trade_ledger import price, stamp

ZERO = Fraction()


def _execution(p, outcome, reason, path):
    """What was visible during the trade, in units of actual opening risk."""
    entry, exit_ = price(outcome["entry"], "entry"), price(outcome["exit"], "exit")
    sign = 1 if p.side == "long" else -1
    risk = sign*(entry - price(p.stop, "stop"))
    reward = sign*(price(p.target, "target") - entry)
    if min(risk, reward) <= 0:
        raise ValueError("Entry outside frozen levels")
    actual = sign*(exit_ - entry)
    last = stamp(outcome["exited"], "exited").astimezone(NY).date()
    # A touch bar gives a known fill but no ordering of the opposite wick.
    # For opening gaps even the range beyond the opening print is unavailable.
    known = [ZERO, actual]
    possible = []
    for day in p.days():
        b = path[str(day)]
        if day == last and reason != "time exit":
            if reason in ("target", "stop"):
                known.append(sign*(price(b.opening, "open") - entry))
                touched_high = (p.side == "long" and reason == "target") or (p.side == "short" and reason == "stop")
                opposite = b.low if touched_high else b.high
                possible.append(sign*(price(opposite, "opposite extreme") - entry))
            break
        known.extend(sign*(price(v, "bar") - entry) for v in (b.low, b.high))
        if day == last:
            break
    else:
        raise ValueError("Exit outside planned sessions")

    # Opening through a target receives the resting limit in shadow_setup.
    # This is a modelled fill path, not a claim of executable extremes.
    favourable = [max(known)/risk, max(known + possible)/risk]
    adverse = [-min(known)/risk, -min(known + possible)/risk]
    move = actual/risk
    metrics = dict(risk_usd=risk, target_r=reward/risk, gross_r=move,
                   favourable_r=favourable, adverse_r=adverse,
                   giveback_r=[v-move for v in favourable],
                   gap_beyond_stop_r=max(ZERO, -move-1))
    return entry, exit_, risk, metrics


def _case(side, entry, exit_, carry, stress):
    gross, cost = payoffs.split(side, entry, exit_, carry, payoffs.COSTS, stress[1])
    return gross, stress[0]*cost


def _control_gap(p, last, path, actions, released=()):
    """Why the days after the exit cannot price the control. A split there would look like a large gain or loss avoided."""
    before = None
    for day in p.days():
        b = path[str(day)]
        if day > last:
            if (p.security_id, str(day)) in actions:
                return f"Corporate action on {day}"
            if 4*abs(price(b.opening, "open") - before) >= before and (p.security_id, str(day)) not in released:
                return f"Open moved at least 25% on {day}. Check for a corporate action"
        before = price(b.close, "close")
    return None


def _audit(p, row, outcome, reason, path, actions, released=()):
    status = outcome["result"] if outcome else "capacity"
    result = dict(id=row["id"], security_id=p.security_id, action=p.action, side=p.side,
                  status=status, exit_reason=reason, hold=p.hold, cases={})
    if status != "traded":
        return result
    entry, exit_, risk, metrics = _execution(p, outcome, reason, path)
    result.update(metrics, entry=entry, exit=exit_)
    missing = [str(d) for d in p.days() if str(d) not in path]
    result["missing_control_days"] = missing
    last = stamp(outcome["exited"], "exited").astimezone(NY).date()
    result["control_doubt"] = None if missing else _control_gap(p, last, path, actions, released)
    result["sessions_held"], result["control_sessions"] = p.days().index(last) + 1, p.hold
    known = not missing and not result["control_doubt"]
    if known:
        final = price(path[str(p.days()[-1])].close, "final close")
        full_carry = sum(price(path[str(d)].carry, "carry", zero=True) for d in p.days())
    carry = price(outcome["carry"], "carry", zero=True)
    for key, stress in payoffs.CASES.items():
        gross, cost = _case(p.side, entry, exit_, carry, stress)
        net = gross - cost
        paired = None
        if known:
            end_gross, end_cost = _case(p.side, entry, final, full_carry, stress)
            control = end_gross - end_cost
            # Compare the two positive parts and the two negative parts separately.
            # A loss in place of a profit has both a sacrificed gain and an added loss.
            paired = dict(control_net=control, price_effect=gross-end_gross,
                          costs_saved=end_cost-cost, benefit=net-control,
                          profit_change=max(net, ZERO)-max(control, ZERO),
                          loss_reduction=max(-control, ZERO)-max(-net, ZERO))
        result["cases"][key] = dict(gross=gross, cost=cost, net=net,
                                    net_r=net*entry/(10000*risk), paired=paired)
    return result


def _summary(rows):
    """One decision date. Equal original notionals within this group. No capital reuse."""
    counts = Counter(r["status"] for r in rows)
    filled = [r for r in rows if r["status"] == "traded"]
    missing = sum(bool(r["missing_control_days"] or r["control_doubt"]) for r in filled)
    state = "incomplete" if counts["unknown"] or missing else "paired" if filled else "no fills"
    result = dict(status=state, counts=dict(counts), missing_control=missing, cases={})
    if state != "paired":
        return result
    n = len(filled)
    # Leaving sooner also means less exposure. In a trending market that alone moves the difference.
    result.update(sessions_held=Fraction(sum(r["sessions_held"] for r in filled), n),
                  control_sessions=Fraction(sum(r["control_sessions"] for r in filled), n))
    for key in payoffs.CASES:
        values = [r["cases"][key] for r in filled]
        pairs = [v["paired"] for v in values]
        changes = [p["benefit"] for p in pairs]
        improved = [x for x in changes if x > 0]
        worse = [-x for x in changes if x < 0]
        saved = [p["loss_reduction"] for p in pairs if p["loss_reduction"] > 0]
        forgone = [-p["profit_change"] for p in pairs if p["profit_change"] < 0]
        result["cases"][key] = dict(
            avoided_losses=len(saved), avoided_loss_sum=sum(saved, ZERO),
            sacrificed_gains=len(forgone), sacrificed_gain_sum=sum(forgone, ZERO),
            largest_forgone_gain=max(forgone, default=None),
            added_loss_sum=sum((-p["loss_reduction"] for p in pairs if p["loss_reduction"] < 0), ZERO),
            added_gain_sum=sum((p["profit_change"] for p in pairs if p["profit_change"] > 0), ZERO),
            planned_net=sum(v["net"] for v in values)/n, control_net=sum(p["control_net"] for p in pairs)/n,
            mean_benefit=sum(changes)/n, improved=len(improved), worse=len(worse), unchanged=changes.count(0),
            improvement_sum=sum(improved, ZERO), deterioration_sum=sum(worse, ZERO),
            largest_deterioration=max(worse, default=None))
    return result


def report(plans, receipt, bars, *, recorded, actions=None, released=()):
    """Replay first. Future bars after each exit enter only the separate control calculation.

    `actions` lists every (security ID, day) with a split, payout or other corporate action, as in `replay`. An empty list says
    that someone looked and found none. Without it the report says that nobody did.
    `released` lists every (security ID, day) with a large move after the exit that was proven to be a real price.
    A corporate action on that day still withholds it.
    """
    plans, bars = tuple(plans), tuple(bars)
    checked, actions = actions is not None, frozenset(actions or ())
    ledger, reasons = replay(plans, receipt, bars, recorded=recorded, actions=actions)
    paths = defaultdict(dict)
    for bar in bars:
        paths[bar.security_id][bar.day] = bar
    shadows = ledger.shadows()
    indexed = {p.security_id: p for p in plans}
    rows = []
    for row in ledger.rows():
        p = indexed[row["decision"]["security_id"]]
        outcome = shadows[row["id"]] if p.action == "abstain" else row["outcome"]
        rows.append(_audit(p, row, outcome, reasons[row["id"]], paths[p.security_id], actions, frozenset(released)))
    groups = defaultdict(list)
    for r in rows:
        if r["action"] == "capacity":
            continue
        group = "taken" if r["action"] == "enter" else "shadow"
        groups[group].append(r)
        groups[group + "/" + r["side"]].append(r)
    summaries = {k: _summary(v) for k, v in sorted(groups.items())}
    for name, part in summaries.items():
        part["overall"] = summaries[name.split("/")[0]]["status"]  # So a complete side never hides an incomplete whole.
    first = plans[0]
    return payoffs.plain(dict(schema="aegis.exit-attribution.v1", stage="generated",
                              experiment=first.experiment, rule=first.rule, session=first.session,
                              receipt=receipt, regime=first.regime, costs=payoffs.COSTS.copy(),
                              unit="payoffs in bp of entry value, excursions in R, initial risk in USD per share",
                              capacity=sum(r["action"] == "capacity" for r in rows),
                              rows=rows, groups=summaries, corporate_actions="supplied" if checked else "not checked",
                              probability="No calibrated probability", promotion=False))


def demo():
    plans = [Plan("demo", "fictional.v1", name, "2025-03-07", "2025-03-07T21:00:00Z",
                  "2025-03-07T21:01:00Z", "long", "enter", "Invented example", "mixed", 4,
                  "demo.score.v1", "95", "110", 2) for name in ("SIM-A", "SIM-B")]
    receipt = freeze(plans)
    bars = [Bar(p.security_id, "2025-03-10", "100", "104", "94", "96", "0") for p in plans]
    bars += [Bar("SIM-A", "2025-03-11", "96", "97", "84", "85", "0.01"),
             Bar("SIM-B", "2025-03-11", "96", "109", "95", "108", "0.01")]
    return report(plans, receipt, bars, recorded="2025-03-11T20:01:00Z")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--demo", action="store_true", required=True)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    doc = demo()
    if args.json:
        print(json.dumps(doc, indent=2, allow_nan=False))
    else:
        print("Invented entries · stop and target vs holding to the planned close · net bp")
        print("Name         Exit        Planned     Hold     Difference")
        for row in doc["rows"]:
            c = row["cases"]["baseline"]
            print(f"{row['security_id']:12} {row['exit_reason']:9} {c['net']:+9.2f}"
                  f" {c['paired']['control_net']:+9.2f} {c['paired']['benefit']:+12.2f}")
        base = doc["groups"]["taken"]["cases"]["baseline"]
        print(f"Across both trades · loss avoided {base['avoided_loss_sum']:.2f} · profit forgone "
              f"{base['sacrificed_gain_sum']:.2f} · added loss {base['added_loss_sum']:.2f} bp")
        print("Mean difference by cost case")
        for key, c in doc["groups"]["taken"]["cases"].items():
            print(f"{key:20} {c['mean_benefit']:+9.2f}")
        print("One fictional date. No portfolio comparison or rule change.")

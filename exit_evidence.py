"""Offline gross exit accounting for two frozen long baskets. No market or archive access."""
import argparse
from dataclasses import dataclass
from datetime import date
from fractions import Fraction
import json

from study_output import aligned

# Only final, documented cash outcomes resolve a holding. All values are raw USD cents.
FINAL = {"sale", "cash_paid", "cancelled_zero"}
PENDING = {"halt", "missing_bar", "delisted", "bankruptcy", "cash_announced", "stock_exchange"}


@dataclass(frozen=True)
class Holding:
    """One stable security ID, one entry price, whole shares in each basket."""
    security_id: str
    entry_cents: int
    strategy: int
    benchmark: int


@dataclass(frozen=True)
class Evidence:
    """An event and the first date it was known, at end-of-day precision."""
    security_id: str
    kind: str
    occurred: date
    known: date
    source: str
    cash_per_share: int | None = None


@dataclass(frozen=True)
class RecoveryScenario:
    """One conditional high value per security, separate from evidence of proceeds."""
    security_id: str
    as_of: date
    known: date
    source: str
    upper_cents: int


def _scenarios(scenarios, history, entered, through):
    result = {}
    for s in scenarios:
        if type(s.as_of) is not date or type(s.known) is not date:
            raise ValueError("Expected dated recovery assumptions")
        if s.known > through or s.as_of > through:
            continue
        if (s.security_id not in history or s.security_id in result or not _text(s.source)
                or not entered <= s.as_of <= s.known
                or type(s.upper_cents) is not int or s.upper_cents < 0):
            raise ValueError("Use one sourced, in-window upper value per security in whole cents")
        result[s.security_id] = s
    return result


def _text(s):
    return isinstance(s, str) and bool(s) and s == s.strip() and s.isprintable()


def _index(holdings, events, entered, through):
    if type(entered) is not date or type(through) is not date or through < entered:
        raise ValueError("Invalid observation window")
    history = {}
    for h in holdings:
        if not _text(h.security_id) or h.security_id in history:
            raise ValueError("Use a distinct security ID per holding")
        if (type(h.entry_cents) is not int or h.entry_cents <= 0
                or any(type(n) is not int or n < 0 for n in (h.strategy, h.benchmark))
                or h.strategy + h.benchmark == 0):
            raise ValueError("Invalid entry or share count")
        history[h.security_id] = []
    for e in events:
        if type(e.known) is not date or type(e.occurred) is not date:
            raise ValueError("Expected dated evidence")
        if e.known > through or e.occurred > through:
            continue
        if e.security_id not in history or e.occurred < entered or not _text(e.source):
            raise ValueError("Evidence needs a matching holding, in-window date and source")
        if e.kind in FINAL:
            if (type(e.cash_per_share) is not int or e.cash_per_share < 0
                    or (e.cash_per_share == 0) != (e.kind == "cancelled_zero")
                    or e.known < e.occurred):
                raise ValueError("Require confirmed proceeds or documented cancellation at zero")
        elif e.kind not in PENDING or e.cash_per_share is not None:
            raise ValueError("A non-final event cannot supply cash")
        history[e.security_id].append(e)
    return history


def _bp(value):
    return round(float(value * 10000), 6)


def audit(holdings, events, *, entered, through, scenarios=()):
    """Apply the same outcome to both baskets. Keep all initial capital in each denominator."""
    holdings = tuple(holdings)
    history = _index(holdings, events, entered, through)
    assumptions = _scenarios(scenarios, history, entered, through)
    totals = {}
    for side in ("strategy", "benchmark"):
        cost = sum(h.entry_cents * getattr(h, side) for h in holdings)
        if not cost:
            raise ValueError("Both baskets need positive initial cost")
        totals[side] = dict(cost_cents=cost, proceeds_cents=0, pending_cost_cents=0)

    rows = []
    low_move = high_move = Fraction(0)
    missing_low, missing_high = [], []
    for h in holdings:
        items = history[h.security_id]
        final = [e for e in items if e.kind in FINAL]
        if len(final) > 1:
            raise ValueError("Conflicting or duplicate settlement evidence")
        event = final[0] if final else max(items, key=lambda e: (e.occurred, e.known, e.kind, e.source),
                                           default=None)
        cash = event.cash_per_share if final else None
        for side, book in totals.items():
            shares = getattr(h, side)
            if cash is None:
                book["pending_cost_cents"] += h.entry_cents * shares
            else:
                book["proceeds_cents"] += cash * shares
        # Both baskets receive the same recovery per share. Its sign in the
        # spread determines which endpoint needs an upper value.
        scenario = assumptions.get(h.security_id) if cash is None else None
        if cash is None:
            slope = (Fraction(h.strategy, totals["strategy"]["cost_cents"])
                     - Fraction(h.benchmark, totals["benchmark"]["cost_cents"]))
            if scenario is not None:
                move = slope * scenario.upper_cents
                low_move += min(0, move)
                high_move += max(0, move)
            elif slope < 0:
                missing_low.append(h.security_id)
            elif slope > 0:
                missing_high.append(h.security_id)
        rows.append(dict(security_id=h.security_id, status=event.kind if event else "no_evidence",
                         scenario=None if scenario is None else dict(upper_cents=scenario.upper_cents,
                             as_of=str(scenario.as_of), known=str(scenario.known), source=scenario.source),
                         cash_per_share_cents=cash, source=event.source if event else None,
                         occurred=str(event.occurred) if event else None, known=str(event.known) if event else None,
                         entry_cents=h.entry_cents, strategy_shares=h.strategy, benchmark_shares=h.benchmark))

    returns = {}
    for side, book in totals.items():
        cost, pending = book["cost_cents"], book["pending_cost_cents"]
        zero = Fraction(book["proceeds_cents"], cost) - 1
        at_cost = zero + Fraction(pending, cost)
        returns[side] = zero, at_cost
        book.update(confirmed_bp=None if pending else _bp(zero), zero_recovery_bp=_bp(zero),
                    cost_recovery_bp=_bp(at_cost))
    zero, at_cost = (a-b for a, b in zip(returns["strategy"], returns["benchmark"], strict=True))
    complete = all(b["pending_cost_cents"] == 0 for b in totals.values())
    delta = dict(confirmed_bp=_bp(zero) if complete else None, zero_recovery_bp=_bp(zero),
                 cost_recovery_bp=_bp(at_cost), scenario_min_bp=None if missing_low else _bp(zero+low_move),
                 scenario_max_bp=None if missing_high else _bp(zero+high_move),
                 missing_min_ids=missing_low, missing_max_ids=missing_high)
    return dict(schema="aegis.exit_evidence.v2", entered=str(entered), through=str(through),
                holdings=rows, **totals, delta=delta)


def demo():
    """Fictional cash flows only. No prices are inferred from missing observations."""
    lots = [Holding("A", 10000, 3, 1), Holding("B", 10000, 0, 1), Holding("C", 10000, 0, 1)]
    end = date(2024, 6, 28)
    later = date(2024, 7, 12)
    events = [Evidence("A", "sale", end, end, "sample sale", 9800),
              Evidence("B", "cash_paid", end, end, "sample cash merger", 11000),
              Evidence("C", "halt", end, end, "sample halt"),
              Evidence("C", "cash_paid", later, later, "sample final recovery", 4000)]
    assumptions = [RecoveryScenario("C", end, end, "sample announced terms", 18000)]
    return [audit(lots, events, entered=date(2024, 6, 3), through=d, scenarios=assumptions)
            for d in (end, later)]


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--demo", required=True, action="store_true", help="Run the synthetic example")
    parser.add_argument("--format", choices=("text", "json"), default="text")
    args = parser.parse_args()
    docs = demo()
    if args.format == "json":
        print(json.dumps(docs, allow_nan=False, separators=(",", ":")))
        return
    print("AEGIS · Exit evidence · fictional holdings · gross bp before costs")
    print("Each basket starts at $300. Strategy holds 3 A. Benchmark holds 1 each of A, B and C.")
    print("A sold for $98. B paid $110. C halted, then paid $40 in July.")
    print("June scenarios allow $0 to $180 for C based on fictional announced terms.")
    rows = [("Through", "C", "Strategy", "Benchmark", "Δ", "Δ zero", "Δ cost", "Δ min", "Δ max")]
    def fmt(x):
        return "—" if x is None else f"{x:+.2f}"
    for doc in docs:
        rows.append((doc["through"], doc["holdings"][2]["status"],
                     *(fmt(doc[k]["confirmed_bp"]) for k in ("strategy", "benchmark", "delta")),
                     *(fmt(doc["delta"][k]) for k in ("zero_recovery_bp", "cost_recovery_bp",
                                                       "scenario_min_bp", "scenario_max_bp"))))
    aligned(rows)
    print("Δ = strategy less benchmark. — means unresolved. Scenarios apply only to pending proceeds.")


if __name__ == "__main__":
    main()

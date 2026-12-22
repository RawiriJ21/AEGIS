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


def audit(holdings, events, *, entered, through):
    """Apply the same outcome to both baskets. Keep all initial capital in each denominator."""
    holdings = tuple(holdings)
    history = _index(holdings, events, entered, through)
    totals = {}
    for side in ("strategy", "benchmark"):
        cost = sum(h.entry_cents * getattr(h, side) for h in holdings)
        if not cost:
            raise ValueError("Both baskets need positive initial cost")
        totals[side] = dict(cost_cents=cost, proceeds_cents=0, pending_cost_cents=0)

    rows = []
    low_move = high_move = Fraction(0)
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
        # Moving one pending security from zero recovery to cost moves the spread
        # by its original weight difference. A shared security cannot pay two prices.
        if cash is None:
            move = (Fraction(h.entry_cents * h.strategy, totals["strategy"]["cost_cents"])
                    - Fraction(h.entry_cents * h.benchmark, totals["benchmark"]["cost_cents"]))
            low_move += min(0, move)
            high_move += max(0, move)
        rows.append(dict(security_id=h.security_id, status=event.kind if event else "no_evidence",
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
                 cost_recovery_bp=_bp(at_cost), scenario_min_bp=_bp(zero+low_move),
                 scenario_max_bp=_bp(zero+high_move))
    return dict(schema="aegis.exit_evidence.v1", entered=str(entered), through=str(through),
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
    return [audit(lots, events, entered=date(2024, 6, 3), through=d) for d in (end, later)]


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
    rows = [("Through", "C", "Strategy", "Benchmark", "Δ", "Δ if zero", "Δ if cost")]
    def fmt(x):
        return "—" if x is None else f"{x:+.2f}"
    for doc in docs:
        rows.append((doc["through"], doc["holdings"][2]["status"],
                     *(fmt(doc[k]["confirmed_bp"]) for k in ("strategy", "benchmark", "delta")),
                     fmt(doc["delta"]["zero_recovery_bp"]), fmt(doc["delta"]["cost_recovery_bp"])))
    aligned(rows)
    print("Δ = strategy less benchmark. — means unresolved. Scenarios apply only to pending proceeds.")


if __name__ == "__main__":
    main()

"""One day's books as a statement in whole cents, and a check against someone else's figures. Invented data only.

Nothing is hidden or adjusted. Rounding has its own line, and any difference of one cent or more stops the check.
"""
import argparse
from fractions import Fraction
import sys

from book_ledger import Calculation, example, question
from study_output import aligned

# Each side adds up to equity. Lines marked -1 are taken away.
OWNED = (("cash", 1), ("incoming", 1), ("owed", 1), ("market", 1), ("provisional", 1), ("liabilities", -1))
EARNED = (("deposits", 1), ("realised", 1), ("unrealised", 1), ("dividends", 1), ("fees", -1), ("funding", -1))
NAMES = dict(cash="Settled cash", incoming="Sales not yet settled", owed="Dividends and deals owed", market="Holdings at real closes",
             provisional="Holdings at old prices", liabilities="Less money owed", deposits="Money put in", realised="Realised", unrealised="Unrealised",
             dividends="Dividends", fees="Less fees", funding="Less funding")


OUTSIDE = ("cash", "incoming", "owed", "liabilities", "equity")   # What an outside statement must show, besides shares.


def cents(amount):
    return round(amount*100)


def lines(b):
    """Two lists of (line, cents), each ending with its rounding, and the equity both must reach.

    Both sides must first agree exactly, before anything is rounded. A real gap can then never pass as rounding.
    """
    for title, side in (("What it holds", OWNED), ("Where it came from", EARNED)):
        if (total := sum(sign*b[k] for k, sign in side)) != b["equity"]:
            raise ArithmeticError(f"{title} does not add up to the equity. It is out by USD {float(total-b['equity']):+,.6f}. Nothing is shown")
    equity, sides = cents(b["equity"]), []
    for side in (OWNED, EARNED):
        rows = [(k, sign*cents(b[k])) for k, sign in side]
        sides.append(rows+[("rounding", equity-sum(v for _, v in rows))])
    return dict(owned=sides[0], earned=sides[1], equity=equity)


def reconcile(books, reported):
    """Compare each strategy with an outside statement: {strategy: {cash, incoming, owed, liabilities, equity, shares}}.

    Money is in whole cents and shares are {security: [n, d]}. `cash` is settled cash and never negative. An overdraft and
    purchases not yet paid for are liabilities. `incoming` is money from sales that have not settled.
    Returns (state, differences). `reconciled` needs every figure to agree and every holding to have a real close. When a
    holding has an old price, equity cannot be compared fairly. That is said, and never called a match or a difference.
    """
    if not books and not reported:
        raise ValueError("There are no books and no outside statement. Nothing was compared")
    skipped = []
    found = [f"{name} · no outside statement" for name in sorted(set(books)-set(reported))]
    found += [f"{name} · not in the ledger" for name in sorted(set(reported)-set(books))]
    for name in sorted(set(books) & set(reported)):
        b, r = books[name], reported[name]
        if set(r) != {*OUTSIDE, "shares"} or any(type(r[k]) is not int for k in OUTSIDE):
            raise ValueError(f"The outside statement for {name} needs {', '.join(OUTSIDE)} in whole cents, and shares")
        if r["cash"] < 0 or r["liabilities"] < 0:
            raise ValueError(f"The outside statement for {name} must show an overdraft as a liability, not as negative cash")
        if not isinstance(r["shares"], dict) or not all(isinstance(q, (list, tuple)) and len(q) == 2 and all(type(n) is int for n in q) and q[0] >= 0 < q[1] for q in r["shares"].values()):
            raise ValueError(f"The outside statement for {name} needs shares as two whole numbers, such as [50, 1]")
        lines(b)                                             # Refuses a book that does not add up exactly.
        for label in OUTSIDE:
            ours = cents(b[label])
            if label == "equity" and not all(h["fresh"] for h in b["holdings"].values()):
                skipped.append(f"{name} · equity not compared, because a price is old · ledger {ours/100:,.2f}, statement {r[label]/100:,.2f}")
            elif ours != r[label]:
                found.append(f"{name} · {label} · ledger {ours/100:,.2f}, statement {r[label]/100:,.2f}, difference {(ours-r[label])/100:+,.2f}")
        ours, theirs = {s: h["shares"] for s, h in b["holdings"].items()}, {s: Fraction(*q) for s, q in r["shares"].items()}
        for s in sorted(set(ours) | set(theirs)):
            if ours.get(s, 0) != theirs.get(s, 0):
                found.append(f"{name} · {s} · ledger {float(ours.get(s, 0)):g} shares, statement {float(theirs.get(s, 0)):g}")
    if found:
        return "blocked", found
    stale = [f"{name} · {s} · last real price {h['dated']}" for name, b in sorted(books.items()) for s, h in b["holdings"].items() if h["provisional"]]
    stale += [f"{name} · unexplained · {question(d)}" for name, b in sorted(books.items()) for d in b["doubts"]]+skipped
    return ("provisional", stale) if stale else ("reconciled", [])


def terminal(b):
    doc = lines(b)
    for title, moves in (("UNEXPLAINED", b["doubts"]), ("Check", b["checks"])):
        for d in moves:
            print(f"{title} · {question(d)}")
    for title, side in (("What it holds", "owned"), ("Where it came from", "earned")):
        aligned([(title, "USD"), *((NAMES.get(k, "Rounding"), f"{v/100:,.2f}") for k, v in doc[side] if v or k in ("rounding", "liabilities")), ("Equity", f"{doc['equity']/100:,.2f}")])
        print()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--demo", action="store_true", required=True, help="One invented day, and an outside statement that is one cent out")
    parser.parse_args(argv)
    calc = Calculation(example())
    day = max(calc.days)
    books = calc.days[day]
    print(f"INVENTED BOOK · {day} · offline\n")
    terminal(books["demo"])
    good = dict({k: cents(books["demo"][k]) for k in OUTSIDE}, shares={"X": [60, 1]})
    for label, statement in (("Outside statement", good), ("The same, one cent out", dict(good, cash=good["cash"]-1))):
        state, why = reconcile(books, dict(demo=statement))
        print(f"{label} · {state.upper()}"+"".join(f"\n  {w}" for w in why))
    return 0


if __name__ == "__main__":
    sys.exit(main())

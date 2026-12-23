"""Recalculate the monthly paper experiment in the P4 ledger and compare every book. Offline, and changes nothing.

Only the ranking, opening prices and company events are taken from the paper record. Positions, fees, funding, the amount
traded, the value before trading, cash and values are worked out again: exact shares and cents here, repeated halving with
decimals in `paper_rules.py`. The dates of company events are not in the results of the paper record. Where the caller does
not supply one it is rebuilt from the order of events, and marked as such.
"""
import argparse
from collections import Counter
from datetime import date
from fractions import Fraction
from math import fsum, isfinite
import sys

from book_ledger import Calculation
from sessions import DAYS

BOOKS = {"momentum": 100, "benchmark": 500}
# Cost in bp per dollar traded, then yearly funding, typed from PAPER_RULES.md and not imported.
CASES = {"original": (Fraction(5), Fraction(5, 100)), "doubled": (Fraction(10), Fraction(10, 100)), "unborrowed": (Fraction(5), Fraction(0))}
CAPITAL = 10**12                                             # Invented USD, so whole cents are far below the tolerance.
TOLERANCE = 1e-9                                             # 0.0000001%, from BOOK_DESIGN.md.
KINDS = ("value", "before", "traded", "funding", "cash", "fees", "carried")
DOCUMENTED, REBUILT = "documented", "reconstructed"
PART = 10**6                                                 # Shares are kept to a millionth.


def size(total, sold, held, slots, rate):
    """The equal amount for each pick after all fees, exactly. `held` lists what each pick is already worth.

    Solves total = slots x amount + rate x (sold + what must be bought or trimmed). Between two values in `held` this is a straight line.
    """
    edges = [Fraction(0), *sorted(set(held)), None]
    for low, high in zip(edges, edges[1:]):
        above = [h for h in held if h > low]                 # These must be trimmed. The rest are bought.
        below = len(held)-len(above)
        # total = slots*x + rate*(sold + (sum(above) - len(above)*x) + (below*x - sum(rest)))
        x = (total-rate*(sold+sum(above)-(sum(held)-sum(above))))/(slots+rate*(below-len(above)))
        if x >= low and (high is None or x <= high):
            return x
    raise ValueError("Not enough capital left to trade")


class Match:
    """One ledger for some or all of the paper books. `dates` gives the real day of a company event, if known."""
    def __init__(self, names=None, capital=CAPITAL, dates=None):
        self.log, self.now = [], None
        self.names, self.capital, self.dates = names or [f"{b}.{c}" for b in BOOKS for c in CASES], capital, dates or {}
        self.dated, self.before = [], {}                     # Where each event date came from, and each book just before it traded.
        self.basis = {}                                      # Each book's value at the last rebalance, at that rebalance's own prices.

    def calc(self):
        self.log.sort(key=lambda e: e["recorded"])
        return Calculation(self.log)

    def put(self, kind, day, basis=None, **more):
        """`basis` says whether the day of a company event is documented or rebuilt."""
        self.log.append(dict(id=f"M{len(self.log):06}", kind=kind, day=str(day), recorded=self.now, evidence="paper record"+(f" · {basis} date" if basis else ""), **more))
        if basis:
            self.dated.append(dict(event=self.log[-1]["id"], kind=kind, security=more.get("security"), of=more.get("of"), day=str(day), basis=basis))
        return self.log[-1]["id"]

    def change(self, old, action, last, session, opens):
        """Company events are entered on the sessions just before, one a day, because the opening price already includes them.

        A supplied date is used only for the holding period it falls in. Payment dates and spin-off dates are always rebuilt.
        """
        at = DAYS.index(session)
        known = old in self.dates and last < self.dates[old] <= session
        final, basis = (self.dates[old], DOCUMENTED) if known else (DAYS[at-1], REBUILT)
        into, ratio, each = action["into"], action["ratio"], action["cash"]
        spun = sorted(action.get("spun", {}).items())
        for n, (new, r) in enumerate(spun):
            day = DAYS[at-3-len(spun)+n]
            self.put("spin", day, REBUILT, security=old, ratio=list(r), into=new)
            before = each+(opens[into]*Fraction(*ratio) if into else 0)   # What one old share was still worth before its later events.
            for s, price in ((old, before), (new, opens[new])):
                self.put("price", day, security=s, price=round(price))
        if into is None:
            self.put("payment", max(final, DAYS[at-1]), REBUILT, of=self.put("takeover", final, basis, security=old, each=each), each=each)
        elif into != old:
            key = self.put("merger", final, basis, security=old, ratio=list(ratio), into=into, each=each)
            if each:
                self.put("payment", max(final, DAYS[at-1]), REBUILT, of=key, each=each)
        else:
            if each:                                         # With a split as well, one date cannot belong to both.
                paid = (final, basis) if ratio[0] == ratio[1] else (DAYS[at-2], REBUILT)
                self.put("payment", max(paid[0], DAYS[at-1]), REBUILT, of=self.put("dividend", *paid, security=old, each=each), each=each)
            if ratio[0] != ratio[1]:
                self.put("split", final, basis, security=old, ratio=list(ratio))

    def accept(self, large, last, daily):
        """Confirm large moves the paper record used. With daily closes, a wrongly rebuilt event date looks just like one, so that stops."""
        for d in large:
            if daily and any(x["security"] == d["security"] and x["basis"] == REBUILT and last["session"] < x["day"] for x in self.dated):
                raise ValueError(f"{d['security']} moved {float(d['move']):+.0%} on {d['day']} and its company event has a reconstructed date. Supply the documented date")
            self.put("confirm", d["day"], security=d["security"], of=d["id"])

    def rebalance(self, plan, done, last, calc):
        session, opens = date.fromisoformat(done["session"]), {k: p for k, p in done["marks"].items() if done["marked"][k] == done["session"]}
        self.now = done["session"]                           # When the record was made. Company events happened a little earlier.
        if last is None:
            for name in self.names:
                self.put("open", session, strategy=name, reuse_proceeds=True)
                self.put("deposit", session, strategy=name, amount=self.capital*100)
            before, calc = {}, None
        else:
            before = calc.days[last["session"]]
        held = {s for b in before.values() for s in b["holdings"]}
        waits = {s for s in held if any(p not in opens for p in self._parts(s, done["actions"]))}
        for s in sorted(held & set(done["actions"])-waits):
            self.change(s, done["actions"][s], date.fromisoformat(last["session"]), session, opens)
        calc = calc if calc and not done["actions"] else self.calc()
        calc._settle(done["session"])                        # Yesterday's trades have settled.
        books = calc.books
        for name in self.names:
            book, (case, count) = books[name], (name.split(".")[1], BOOKS[name.split(".")[0]])
            bp, yearly = CASES[case]
            funding = Fraction(0)
            if last and yearly:
                cents = round(self.basis[name]*yearly*(session-date.fromisoformat(last["session"])).days/365*100)
                funding = Fraction(cents, 100)
                self.put("funding", session, strategy=name, amount=cents)
            targets = [k for k, _ in plan["ranking"][:count]]
            value = {s: n*Fraction(opens[s], 10**6) for s, n in book.shares.items() if s not in waits}
            picks = [k for k in targets if k in opens and k not in waits]
            cash = (Fraction(self.capital) if last is None else book.settled+sum(book.owed.values()))-funding
            waiting = sum((n*calc.price(s)[0] for s, n in book.shares.items() if s in waits), Fraction(0))
            seen = self.before[name] = dict(before=sum(value.values())+waiting+cash, funding=funding, traded=Fraction(0))
            each = size(sum(value.values())+cash, sum(v for s, v in value.items() if s not in picks), [value.get(k, Fraction(0)) for k in picks],
                        count-sum(k in waits for k in targets), bp/10_000)
            for s in sorted(set(value) | set(picks)):
                price, now = Fraction(opens[s], 10**6), book.shares.get(s, Fraction(0))
                want = Fraction(each/price*PART//1, PART) if s in picks else Fraction(0)
                if want == now:
                    continue
                n = abs(want-now)
                seen["traded"] += n*price
                self.put("order", session, strategy=name, security=s, side="buy" if want > now else "sell", shares=[n.numerator, n.denominator], price=opens[s],
                         fee=int(n*price*bp/100), decided=f"{plan['day']}T{'21' if want > now else '20'}:00+00:00", settles=str(DAYS[DAYS.index(session)+1]), outcome=None)
        for s, p in sorted(opens.items()):
            self.put("price", session, security=s, price=p)

    def freeze(self, books, marks):
        """Funding is charged on the value at the rebalance. Closing prices later that day or month must not change it."""
        self.basis = {name: b["equity"]+sum((h["shares"]*(Fraction(marks[s], 10**6)-h["price"]) for s, h in b["holdings"].items()), Fraction(0)) for name, b in books.items()}

    @staticmethod
    def _parts(s, actions):
        a = actions.get(s)
        return [s] if a is None else [*([a["into"]] if a["into"] else []), *a.get("spun", {})]


def implied_funding(last, done, name):
    """The funding the paper record must have charged: what it held, at the new prices, less its own value before trading.

    The record never states it. Only its own numbers are used here.
    """
    if last is None:
        return 0.0
    book, total = last["books"][name], []
    for key, value in book["holdings"].items():
        if key in done["books"][name]["stuck"]:
            total.append(value)
            continue
        a = done["actions"].get(key, dict(into=key, ratio=[1, 1], cash=0))
        parts = [(a["into"], a["ratio"]), *a.get("spun", {}).items()]
        each = a["cash"]+sum(top/bottom*done["marks"][k] for k, (top, bottom) in parts if k is not None)
        total.append(value*each/last["marks"][key])
    return fsum((book["cash"], *total, -done["books"][name]["before"]))


def _sound(paper):
    """Whether a paper book has every amount, as real numbers. Nothing compares as different from "not a number"."""
    amounts = [paper.get(k) for k in ("value", "before", "traded", "cash", "fees")]
    held = paper.get("holdings")
    return isinstance(held, dict) and all(type(x) in (int, float) and isfinite(x) for x in (*amounts, *held.values())) and min(amounts[:2]) > 0


def _mark(m, calc, closes, first, last):
    """Closing prices from one rebalance up to the next, for the shares held between them."""
    held = {s for b in calc.books.values() for s in b.shares}
    for day in (d for d in DAYS if first <= str(d) < last):
        m.now = str(day)
        for s in sorted(held):
            if p := closes(s, day):
                m.put("price", day, security=s, price=p)


def match(history, names=None, capital=CAPITAL, tolerance=TOLERANCE, dates=None, closes=None):
    """Compare every book at every rebalance. Refuses if anything differs by more than the tolerance, or if nothing was compared.

    `closes(security, day)` adds a closing price in USD millionths, or None, for every session the shares are held.
    Returns the largest difference as a share of the book, the number of comparisons in total and by kind, every comparison
    left out with its reason, where each company event date came from, and large moves accepted from the paper record.
    Without `names` the record must hold exactly the six books. With them, `unmatched` lists every book that was not checked.
    """
    if not (isfinite(tolerance) and tolerance > 0 and isfinite(capital) and capital > 0):
        raise ValueError("The tolerance and capital must be positive numbers")
    unmatched = set()
    m, plan, last, calc, worst = Match(names, capital, dates), None, None, None, 0.0
    fees, counts, excluded, accepted = {}, Counter(), [], []
    if odd := [n for n in m.names if n.split(".")[0] not in BOOKS or n.split(".")[-1] not in CASES]:
        raise ValueError("Unknown books · "+", ".join(odd))
    for e in history:
        if e["kind"] == "decision":
            plan = e
        if e["kind"] == "missed":
            for name in m.names:
                m.now = e["day"]
                m.put("missed", e["day"], strategy=name, reason=e["reason"])
        if e["kind"] != "rebalance":
            continue
        if closes and last:
            _mark(m, calc, closes, last["session"], e["session"])
            calc = m.calc()
        m.rebalance(plan, e, last, calc)
        calc = m.calc()
        # The paper record accepted these opening prices, so its result is what must be matched. They are listed, not hidden.
        # A share that was replaced since has no mark of its own.
        if large := {d["id"]: d for b in calc.days[e["session"]].values() for d in b["doubts"] if all(e["marked"].get(s, e["session"]) == e["session"] for s in d["now"])}:
            m.accept(large.values(), last, bool(closes))
            accepted += [{k: d[k] for k in ("security", "day", "move", "hint")} for d in large.values()]
            calc = m.calc()
        extra = set(e["books"])-set(m.names)
        if set(calc.days[e["session"]]) != set(m.names) or not set(m.names) <= set(e["books"]) or extra and not names:
            raise ValueError(f"The two records do not have the same books on {e['session']}"+(" · unexpected "+", ".join(sorted(extra)) if extra and not names else ""))
        unmatched |= extra
        if odd := sorted(n for n in e["books"] if not _sound(e["books"][n])):
            raise ValueError(f"The paper record has a missing or impossible amount on {e['session']} · "+", ".join(odd))
        for name, b in calc.days[e["session"]].items():
            paper, ours = e["books"][name], m.before[name]
            fees[name] = fees.get(name, 0.0)+paper["fees"]
            if b["capacity"] or set(b["holdings"]) != set(paper["holdings"]):
                raise ValueError(f"{name} holds different shares on {e['session']}")
            pairs = [("value", b["equity"], paper["value"]), ("cash", b["spendable"], paper["cash"]), ("fees", b["fees"], fees[name]),
                     ("before", ours["before"], paper["before"]), ("traded", ours["traded"], paper["traded"]), *([("funding", ours["funding"], implied_funding(last, e, name))] if last else []),
                     ("carried", b["provisional"], sum(paper["holdings"][k] for k in paper["stuck"])),
                     *((s, h["value"], paper["holdings"][s]) for s, h in b["holdings"].items())]
            if closes:                                       # A halted share has a newer last price here than the paper rule sees. Compare the rest.
                late = sum((h["value"] for h in b["holdings"].values() if h["provisional"]), Fraction(0))
                if {s for s, h in b["holdings"].items() if h["provisional"]} != set(paper["stuck"]):
                    raise ValueError(f"{name} carries different shares on {e['session']}")
                whole = ("value", "before")
                pairs = [(w, x-late if w in whole else x, y-sum(paper["holdings"][k] for k in paper["stuck"]) if w in whole else y)
                         for w, x, y in pairs if w != "carried" and w not in paper["stuck"]]
                if paper["stuck"]:
                    why = "The paper record keeps the last rebalance price. The ledger has a newer close"
                    excluded += [dict(session=e["session"], book=name, what=s, reason=why) for s in paper["stuck"]]
                    excluded.append(dict(session=e["session"], book=name, what="carried", reason=why))
                    excluded += [dict(session=e["session"], book=name, what=w, reason="Compared without the carried shares, for the same reason", partly=True) for w in whole]
            for what, ours, theirs in pairs:
                gap = abs(float(ours/capital)-theirs)/paper["value"]
                worst = max(worst, gap)
                if what != "carried" or paper["stuck"]:      # Nothing against nothing is checked, but it is not evidence.
                    counts[what if what in KINDS else "holding"] += 1
                if not gap <= tolerance:                     # Also stops on anything that is not a number.
                    raise ValueError(f"{name} {what} differs on {e['session']} by {gap:.2e} of the book. The report is stopped")
        m.freeze(calc.days[e["session"]], e["marks"])
        last = e
    if missing := [k for k in ("value", "before", "traded", "cash", "fees", "holding") if not counts[k]]:
        raise ValueError("Nothing was compared for: "+", ".join(missing)+". An empty comparison is not a match")
    if not counts["funding"]:
        excluded.append(dict(session=last["session"], book="all", what="funding", reason="There is only one rebalance, so no funding has been charged yet"))
    return dict(worst=worst, compared=sum(counts.values()), counts=dict(counts), excluded=excluded, books=sorted(m.names), unmatched=sorted(unmatched), dated=m.dated, accepted=accepted, log=m.log)


def summary(got):
    """The parts of a match that a person must see besides the largest difference."""
    basis = Counter(d["basis"] for d in got["dated"])
    yield "Compared", f"{got['compared']:,} amounts · "+", ".join(f"{n:,} {k}" for k, n in sorted(got["counts"].items()))
    left, part = ([x for x in got["excluded"] if bool(x.get("partly")) is p] for p in (False, True))
    yield "Books", f"{len(got['books'])} checked"+(" · NOT CHECKED: "+", ".join(got["unmatched"]) if got["unmatched"] else "")
    yield "Left out", f"{len(left)}"+("" if not left else " · "+", ".join(sorted({f"{x['what']} on {x['session']}" for x in left})))
    if part:
        yield "Partly compared", ", ".join(sorted({f"{x['what']} on {x['session']}" for x in part}))+" · without the carried shares, whose price here is newer"
    yield "Event dates", f"{basis[DOCUMENTED]} documented · {basis[REBUILT]} rebuilt from the order of events"
    yield "Large moves", f"{len(got['accepted'])}"+("" if not got["accepted"] else " · "+", ".join(f"{a['security']} {float(a['move']):+.0%} on {a['day']}" for a in got["accepted"][:5]))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--rehearse", action="store_true", required=True, help="Match the invented six-month rehearsal")
    parser.parse_args(argv)
    try:
        import paper_journal
    except ImportError:
        print("The paper rehearsal is not in this checkout")
        return 1
    got = match(paper_journal.rehearse()[1])
    print(f"INVENTED REHEARSAL · matched in {len(BOOKS)*len(CASES)} books\n")
    for label, text in (*summary(got), ("Largest difference", f"{got['worst']:.1e} of a book · allowed {TOLERANCE:.0e}")):
        print(f"{label:<20}{text}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

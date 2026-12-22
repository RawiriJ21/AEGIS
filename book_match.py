"""Recalculate the monthly paper experiment in the P4 ledger and compare every book. Offline, and changes nothing.

Only the ranking, opening prices and company events are taken from the paper record. Positions, fees, cash and values
are worked out again: exact shares and cents here, repeated halving with decimals in `paper_rules.py`.
"""
import argparse
from datetime import date
from fractions import Fraction
import sys

from book_ledger import Calculation
from sessions import DAYS

BOOKS = {"momentum": 100, "benchmark": 500}
# Cost in bp per dollar traded, then yearly funding, typed from PAPER_RULES.md and not imported.
CASES = {"original": (Fraction(5), Fraction(5, 100)), "doubled": (Fraction(10), Fraction(10, 100)), "unborrowed": (Fraction(5), Fraction(0))}
CAPITAL = 10**12                                             # Invented USD, so whole cents are far below the tolerance.
TOLERANCE = 1e-9                                             # 0.0000001%, from BOOK_DESIGN.md.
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

    def calc(self):
        self.log.sort(key=lambda e: e["recorded"])
        return Calculation(self.log)

    def put(self, kind, day, **more):
        self.log.append(dict(id=f"M{len(self.log):06}", kind=kind, day=str(day), recorded=self.now, evidence="paper record", **more))
        return self.log[-1]["id"]

    def change(self, old, action, session, opens):
        """Company events are entered on the sessions just before, one a day, because the opening price already includes them."""
        at = DAYS.index(session)
        final = self.dates.get(old, DAYS[at-1])
        into, ratio, each = action["into"], action["ratio"], action["cash"]
        spun = sorted(action.get("spun", {}).items())
        for n, (new, r) in enumerate(spun):
            day = DAYS[at-3-len(spun)+n]
            self.put("spin", day, security=old, ratio=list(r), into=new)
            before = each+(opens[into]*Fraction(*ratio) if into else 0)   # What one old share was still worth before its later events.
            for s, price in ((old, before), (new, opens[new])):
                self.put("price", day, security=s, price=round(price))
        if into is None:
            self.put("payment", max(final, DAYS[at-1]), of=self.put("takeover", final, security=old, each=each), each=each)
        elif into != old:
            key = self.put("merger", final, security=old, ratio=list(ratio), into=into, each=each)
            if each:
                self.put("payment", max(final, DAYS[at-1]), of=key, each=each)
        else:
            if each:
                paid = final if ratio[0] == ratio[1] else DAYS[at-2]
                self.put("payment", DAYS[at-1], of=self.put("dividend", paid, security=old, each=each), each=each)
            if ratio[0] != ratio[1]:
                self.put("split", final, security=old, ratio=list(ratio))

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
            self.change(s, done["actions"][s], session, opens)
        calc = calc if calc and not done["actions"] else self.calc()
        calc._settle(done["session"])                        # Yesterday's trades have settled.
        books = calc.books
        for name in self.names:
            book, (case, count) = books[name], (name.split(".")[1], BOOKS[name.split(".")[0]])
            bp, yearly = CASES[case]
            funding = Fraction(0)
            if last and yearly:
                cents = round(before[name]["equity"]*yearly*(session-date.fromisoformat(last["session"])).days/365*100)
                funding = Fraction(cents, 100)
                self.put("funding", session, strategy=name, amount=cents)
            targets = [k for k, _ in plan["ranking"][:count]]
            value = {s: n*Fraction(opens[s], 10**6) for s, n in book.shares.items() if s not in waits}
            picks = [k for k in targets if k in opens and k not in waits]
            cash = (Fraction(self.capital) if last is None else book.settled+sum(book.owed.values()))-funding
            each = size(sum(value.values())+cash, sum(v for s, v in value.items() if s not in picks), [value.get(k, Fraction(0)) for k in picks],
                        count-sum(k in waits for k in targets), bp/10_000)
            for s in sorted(set(value) | set(picks)):
                price, now = Fraction(opens[s], 10**6), book.shares.get(s, Fraction(0))
                want = Fraction(each/price*PART//1, PART) if s in picks else Fraction(0)
                if want == now:
                    continue
                n = abs(want-now)
                self.put("order", session, strategy=name, security=s, side="buy" if want > now else "sell", shares=[n.numerator, n.denominator], price=opens[s],
                         fee=int(n*price*bp/100), decided=f"{plan['day']}T{'21' if want > now else '20'}:00+00:00", settles=str(DAYS[DAYS.index(session)+1]), outcome=None)
        for s, p in sorted(opens.items()):
            self.put("price", session, security=s, price=p)

    @staticmethod
    def _parts(s, actions):
        a = actions.get(s)
        return [s] if a is None else [*([a["into"]] if a["into"] else []), *a.get("spun", {})]


def _mark(m, calc, closes, first, last):
    """Closing prices from one rebalance up to the next, for the shares held between them."""
    held = {s for b in calc.books.values() for s in b.shares}
    for day in (d for d in DAYS if first <= str(d) < last):
        m.now = str(day)
        for s in sorted(held):
            if p := closes(s, day):
                m.put("price", day, security=s, price=p)


def match(history, names=None, capital=CAPITAL, tolerance=TOLERANCE, dates=None, closes=None):
    """(largest difference as a share of the book, comparisons made). Refuses if anything differs by more than the tolerance.

    `closes(security, day)` adds a closing price in USD millionths, or None, for every session the shares are held.
    """
    m, plan, last, calc, worst, count = Match(names, capital, dates), None, None, None, 0.0, 0
    fees = {}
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
        for name, b in calc.days[e["session"]].items():
            paper = e["books"][name]
            fees[name] = fees.get(name, 0.0)+paper["fees"]
            if b["capacity"] or set(b["holdings"]) != set(paper["holdings"]):
                raise ValueError(f"{name} holds different shares on {e['session']}")
            pairs = [("value", b["equity"], paper["value"]), ("cash", b["spendable"], paper["cash"]), ("fees", b["fees"], fees[name]),
                     ("carried", b["provisional"], sum(paper["holdings"][k] for k in paper["stuck"])),
                     *((s, h["value"], paper["holdings"][s]) for s, h in b["holdings"].items())]
            if closes:                                       # A halted share has a newer last price here than the paper rule sees. Compare the rest.
                late = sum((h["value"] for h in b["holdings"].values() if h["provisional"]), Fraction(0))
                if {s for s, h in b["holdings"].items() if h["provisional"]} != set(paper["stuck"]):
                    raise ValueError(f"{name} carries different shares on {e['session']}")
                pairs = [(w, x-late if w == "value" else x, y-sum(paper["holdings"][k] for k in paper["stuck"]) if w == "value" else y)
                         for w, x, y in pairs if w != "carried" and w not in paper["stuck"]]
            for what, ours, theirs in pairs:
                gap = abs(float(ours/capital)-theirs)/paper["value"]
                worst, count = max(worst, gap), count+1
                if gap > tolerance:
                    raise ValueError(f"{name} {what} differs on {e['session']} by {gap:.2e} of the book. The report is stopped")
        last = e
    return dict(worst=worst, compared=count, log=m.log)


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
    print(f"INVENTED REHEARSAL · matched\n\n{got['compared']:,} amounts compared in {len(BOOKS)*len(CASES)} books\nLargest difference {got['worst']:.1e} of a book · allowed {TOLERANCE:.0e}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

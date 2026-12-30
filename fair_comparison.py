"""Are two results comparable at all? And do their months add up to the whole path? Offline and invented data only.

It measures results that exist already. It changes no benchmark, no pass mark and no recorded result.
"""
import argparse
from dataclasses import dataclass, field
from fractions import Fraction as F
from hashlib import sha256
import json
from math import isfinite, prod
import sys

import book_returns as br
import paper_rules as rules
import sessions
from study_output import aligned

ALL_500 = "all 500"                                          # The frozen comparison: the same shares, all of them, with the same dates and costs.
SAME = ("capital", "money", "sessions", "costs", "inputs", "benchmark")


@dataclass(frozen=True)
class Run:
    """One result and everything that has to be the same before it may be compared. What is not stated stays None, and None is never equal."""
    name: str
    rows: tuple                                              # (session, value or None, money added). The first one brings the starting capital.
    costs: tuple = None                                      # (bp of each trade, share a year on borrowed money)
    inputs: dict = field(default=None)                       # {session: digest of the prices and events that were used}
    benchmark: str = None

    def __post_init__(self):
        days = [d for d, *_ in self.rows]
        if not days or days != sorted(set(days)) or any(type(x) is not F for _, v, m in self.rows for x in (v, m) if x is not None) or any(m is None for *_, m in self.rows):
            raise ValueError("A result needs dates in order, and exact amounts")
        if not self.capital > 0:
            raise ValueError("A result needs its starting capital on the first day")

    @property
    def capital(self):
        return self.rows[0][2]

    @property
    def before(self):
        """The session before the first one, when there was only the capital."""
        return str(sessions.DAYS[[str(d) for d in sessions.DAYS].index(self.rows[0][0])-1])

    @property
    def anchored(self):
        """The rows with the starting capital as its own point, so the first cost and the first loss are measured from it."""
        first = self.rows[0]
        return ((self.before, self.capital, self.capital), (first[0], first[1], F(0)), *self.rows[1:])


def digest(value):
    return sha256(json.dumps(value, sort_keys=True, default=str).encode()).hexdigest()


def unequal(a, b):
    """[(what, why)] for everything that keeps the two apart. Empty means that they may be compared."""
    out = []
    if a.capital != b.capital:
        out.append(("capital", f"{float(a.capital):,.2f} and {float(b.capital):,.2f}"))
    if (x := {d: m for d, _, m in a.rows[1:] if m}) != (y := {d: m for d, _, m in b.rows[1:] if m}):
        out.append(("money", "added or taken out differently, first on "+min(d for d in {*x, *y} if x.get(d) != y.get(d))))
    if (x := {d for d, *_ in a.rows}) != (y := {d for d, *_ in b.rows}):
        out.append(("sessions", f"{len(x^y)} are in only one of them, first {min(x^y)}"))
    for what in ("costs", "inputs", "benchmark"):
        x, y = getattr(a, what), getattr(b, what)
        if x is None or y is None:
            out.append((what, "not stated for "+" or ".join(r.name for r, v in ((a, x), (b, y)) if v is None)))
        elif what == "costs" and any(type(v) is not tuple or len(v) != 2 or
                                     any(type(n) not in (F, int, float) or n < 0 or type(n) is float and not isfinite(n) for n in v)
                                     for v in (x, y)):
            out.append((what, "both rates must be stated and nonnegative"))
        elif what == "benchmark" and any(type(v) is not str or not v.strip() for v in (x, y)):
            out.append((what, "missing benchmark name"))
        elif what == "inputs" and any(type(v) is not dict for v in (x, y)):
            out.append((what, "missing input record"))
        elif x != y:
            out.append((what, f"{x} and {y}" if what != "inputs" else "different or missing, first on "+min(d for d in {*x, *y} if d not in x or d not in y or x[d] != y[d])))
        elif what == "inputs" and (lost := {d for d, *_ in (*a.rows, *b.rows) if type(x.get(d)) is not str or not x[d].strip()}):
            out.append((what, "not stated on "+min(lost)))
    return out


def windows(rows, marks):
    """The path cut at `marks`, so that every move is in exactly one window. The first one starts at the starting capital.

    A cut without a real value can't be used, so its two windows become one. What comes after the last usable cut is `partial`, with the date it reaches.
    Without any value the growth is None, which is not zero. The fall is measured from the value at the start of each window.
    """
    rows, marks = tuple(rows), tuple(marks)
    if list(marks) != sorted(set(marks)) or not set(marks) <= {d for d, *_ in rows}:
        raise ValueError("The cuts must be sessions of this path, in order")
    got = br.chain(rows)
    points = got["points"]
    at = {d: n for n, (d, _) in enumerate(points)}

    def cut(s, e, state, joined):
        level = F(1) if s < 0 else points[s][1]
        inside = [v for _, v in points[s+1:e+1]]
        known = [level, *(v for v in inside if v is not None)]
        worst = min((v/max(known[:n+1])-1 for n, v in enumerate(known) if max(known[:n+1])), default=F(0))
        return dict(start=points[s][0] if s >= 0 else None, end=points[e][0], state=state, growth=points[e][1]/level-1 if level else F(0), joined=tuple(joined), missing=inside.count(None),
                    worst=worst if None not in inside else None, at_least=worst)
    out, s, joined = [], -1, []
    for m in marks:
        if points[at[m]][1] is None:
            joined.append(m)
        else:
            out.append(cut(s, at[m], "measured", joined))
            s, joined = at[m], []
    rest = [n for n in range(s+1, len(points)) if points[n][1] is not None]
    if rest:
        out.append(cut(s, rest[-1], "partial", joined))
        s = rest[-1]
    if s+1 < len(points):                                    # Nothing real after this, so nobody knows how it went on.
        out.append(dict(start=points[s][0] if s >= 0 else None, end=points[-1][0], state="not measured", growth=None, joined=tuple(joined) if not rest else (), missing=len(points)-s-1, worst=None, at_least=None))
    return out


def errors(claimed, rows):
    """What is wrong with windows that someone else worked out. claimed = [(start or None for the starting capital, end, growth)]"""
    points = br.chain(rows)["points"]
    level, out, last = {None: F(1), **dict(points)}, [], None
    name = lambda d: d or "the starting capital"
    for n, (start, end, growth) in enumerate(claimed):
        if start not in level or end not in level or (start and start >= end):
            out.append(f"{name(start)} to {end}: not a window of this path")
            continue
        if start != last:
            out.append(f"{name(start)} to {end}: the one before ended at {name(last)}, so a move is {'counted twice' if last and (start or '') < last else 'in no window'}")
        if level[start] is None or level[end] is None:
            out.append(f"{name(start)} to {end}: no real value at {name(start) if level[start] is None else end}, so {'no growth can be given' if growth is not None else 'it stays unknown'}")
        elif growth is None or growth != (want := level[end]/level[start]-1 if level[start] else F(0)):
            out.append(f"{name(start)} to {end}: "+("not stated, although it is known" if growth is None else f"{br._pct(growth)} is stated, and the path says {br._pct(want)}"))
        last = end
    final = next((d for d, v in reversed(points) if v is not None), None)
    if last != final:
        out.append(f"The last window ends on {name(last)}, and the path is known through {name(final)}")
    return out


def compare(run, benchmark, marks):
    """One result against its benchmark, or the reasons why there is no comparison."""
    if why := unequal(run, benchmark):
        return dict(name=run.name, against=benchmark.name, state="not compared", why=why)
    a, b = br.chain(run.anchored), br.chain(benchmark.anchored)
    pairs = br.paired(run.anchored, benchmark.anchored, [run.before, *marks])
    through = min((x["through"] for x in (a, b)), default=None)
    if pairs is None:
        return dict(name=run.name, against=benchmark.name, state="not compared", why=[("values", "no two dates with a real value for both")])
    ends = [e for _, e, *_ in pairs["periods"]]
    # A later unmatched loss cannot belong to the paired reporting period.
    mine, other = (br.fall([(d, v) for d, v in side["points"] if d <= ends[-1]]) for side in (a, b))
    ahead = [(e, p-q) for _, e, p, q in pairs["periods"]]
    return dict(name=run.name, against=benchmark.name, state="compared", why=[], through=ends[-1], known=through, growth=pairs["first"], benchmark=pairs["second"], ratio=pairs["ratio"], gap=pairs["gap"], joined=pairs["joined"], left_after=len(run.rows)-1-[d for d, *_ in run.rows].index(ends[-1]),
                ahead=sum(x > 0 for _, x in ahead), behind=sum(x < 0 for _, x in ahead), best=max(ahead, key=lambda x: x[1]), worst=min(ahead, key=lambda x: x[1]), fall=mine, benchmark_fall=other)


# Results that exist already

def from_journal(history, book, case=rules.MAIN):
    """One book of the paper journal, at its monthly openings. Both books come from the same record, with the same prices."""
    done = [e for e in history if e["kind"] == "rebalance"]
    if not done or f"{book}.{case}" not in done[0]["books"]:
        raise ValueError("The journal has no such book")
    rows = tuple((e["session"], F(e["books"][f"{book}.{case}"]["value"]), F(not n)) for n, e in enumerate(done))
    return Run(f"{book} · {case}", rows, rules.CASES[case], {e["session"]: digest([e["marks"], e["actions"]]) for e in done}, ALL_500)


def from_book(calc, name, *, costs=None, inputs=None, benchmark=None):
    """A strategy of the P4 ledger, through every session. What the caller doesn't state stays unknown."""
    return Run(name, tuple(br.series(calc, name)), costs, inputs, benchmark)


def from_account(x, name, *, capital=None, costs=None, inputs=None, benchmark=None):
    """The simulated account of one_account.py, from its starting capital."""
    if not x["navs"] or (capital is not None and capital != x["navs"][0]):
        raise ValueError("Starting capital does not match the recorded account")
    capital = x["navs"][0]
    return Run(name, tuple((str(d), v, F(0) if n else F(capital)) for n, (d, v) in enumerate(zip(x["days"], x["navs"][1:], strict=True))), costs, inputs, benchmark)


def show(results):
    results, pct = tuple(results), br._pct
    rows = [("Result", "Through", "Growth", "Benchmark", "Worst fall", "Its worst fall", "Ahead, behind", "Best period", "Worst period")]
    for r in (r for r in results if r["state"] == "compared"):
        rows.append((r["name"], r["through"], pct(r["growth"]), pct(r["benchmark"]), *(pct(f["worst"]) if f["worst"] is not None else f"at least {pct(f['at_least'])}" for f in (r["fall"], r["benchmark_fall"])),
                     f"{r['ahead']}, {r['behind']}", f"{r['best'][0]} {pct(r['best'][1])}", f"{r['worst'][0]} {pct(r['worst'][1])}"))
    if len(rows) > 1:
        aligned(rows)
    for r in (r for r in results if r["state"] != "compared"):
        print(f"{r['name']} against {r['against']} · not compared · "+"; ".join(f"{k}: {v}" for k, v in r["why"]))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--demo", action="store_true", required=True, help="The paper rehearsal, with invented prices")
    parser.parse_args(argv)
    import paper_fakes
    import paper_journal
    _, history = paper_journal.rehearse(paper_fakes.Market(rules._months()[0]))
    runs = {(b, c): from_journal(history, b, c) for b in rules.BOOKS for c in rules.CASES}
    marks = [d for d, *_ in runs["momentum", "original"].rows]
    print(f"AEGIS · monthly top 100 against {ALL_500} · invented prices, no orders\n")
    show([compare(runs["momentum", c], runs["benchmark", c], marks) for c in rules.CASES]+[compare(runs["momentum", "original"], runs["benchmark", "doubled"], marks)])
    cut = windows(runs["momentum", "original"].rows, marks)
    print(f"\n{len(cut)} periods multiply to {br._pct(prod(1+w['growth'] for w in cut)-1)}, and the path says {br._pct(br.chain(runs['momentum', 'original'].rows)['total'])}")
    print("Made-up prices. This says nothing about the strategy, and the frozen test plan stays as it is.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

"""R1. Exposure, concentration, stress and a draft position size. Exact arithmetic on invented holdings.

Nothing here is a trading rule. It vetoes nothing in the monthly momentum test, and no limit has been approved.
"""
import argparse
from dataclasses import dataclass, fields
from fractions import Fraction
import sys

from study_output import aligned

UNKNOWN = "Unknown"
# What happened to a signal. Only CAPACITY means there was no room for it.
FILLED, CAPACITY = "filled", "CAPACITY"


@dataclass(frozen=True)
class Position:
    security: str
    value: Fraction              # USD. A short is negative.
    issuer: str | None = None    # None means nobody has confirmed it.
    sector: str | None = None
    strategy: str = "Momentum"


def _exact(*numbers):
    """Whole numbers or exact fractions only. "Not a number" passes most comparisons, so a float is never accepted."""
    if not all(type(n) in (int, Fraction) for n in numbers):
        raise ValueError("Every amount must be an exact number")


def positions(books, companies, sectors):
    """One day of ledger books as positions. A share with no company or sector stays unknown."""
    return [Position(s, h["value"], companies.get(s), sectors.get(s), name) for name, b in sorted(books.items()) for s, h in b["holdings"].items() if h["value"]]


def _check(positions, equity):
    _exact(equity, *(p.value for p in positions))
    if equity <= 0:
        raise ValueError("Exposure needs positive account equity")
    if len({(p.strategy, p.security) for p in positions}) != len(positions) or any(p.value == 0 for p in positions):
        raise ValueError("Each strategy needs one line for each share, and none of them empty")


def exposure(positions, equity):
    """Shares of account equity. Groups use absolute values, so a long and a short in one company never hide each other."""
    _check(positions, equity)
    doc = dict(gross=sum((abs(p.value) for p in positions), Fraction(0))/equity, net=sum((p.value for p in positions), Fraction(0))/equity)
    for field in ("issuer", "sector", "strategy"):
        groups = {}
        for p in positions:
            name = getattr(p, field) or UNKNOWN
            groups[name] = groups.get(name, Fraction(0))+abs(p.value)/equity
        doc[field] = dict(sorted(groups.items(), key=lambda g: (-g[1], g[0])))
    return doc


def effective(positions):
    """(how many equal positions this is as spread out as, whether that is only an upper limit).

    Share classes of one company count as one. This measures concentration only. Companies that move together still count
    apart. A share without a known company may belong to one already held, so the answer is then "at most".
    """
    groups = {}
    for p in positions:
        key = ("company", p.issuer) if p.issuer else ("share", p.security)
        groups[key] = groups.get(key, Fraction(0))+abs(p.value)
    total = sum(groups.values())
    if not total:
        return None, False
    return 1/sum((v/total)**2 for v in groups.values()), any(p.issuer is None for p in positions)


def gap(positions, equity, moves, planned=None):
    """Loss as a share of starting equity if prices open somewhere else, before costs.

    `moves` is {security: change}, for example -1/5. A share that is missing stops the calculation. `planned` is the loss
    each stop was meant to allow. The real loss is never capped at it, because a stop cannot sell at a price that never traded.
    """
    _check(positions, equity)
    held = {p.security for p in positions}
    _exact(*moves.values(), *(planned or {}).values())
    if set(moves) != held or any(m < -1 for m in moves.values()):
        raise ValueError("Every holding needs one price change, and no price can fall below zero")
    if planned is not None and (set(planned) != held or any(p < 0 for p in planned.values())):
        raise ValueError("Planned loss must cover exactly the shares held")
    return dict(loss=-sum((p.value*moves[p.security] for p in positions), Fraction(0))/equity,
                planned=None if planned is None else sum(planned.values(), Fraction(0)))


def liquidity(positions, volumes, share, days, fall=None):
    """How much could be sold in `days` sessions while staying within `share` of normal daily dollar volume.

    Holdings of one stock in several strategies are sold together. An unknown volume is never treated as easy to sell.
    `fall` is an assumed drop that hits whatever is left after those days. Longs lose from a fall and shorts gain.
    """
    _exact(share, *(v for v in volumes.values() if v is not None), *([] if fall is None else [fall]))
    if any(v is not None and v < 0 for v in volumes.values()):
        raise ValueError("Volume cannot be negative")
    if not 0 < share <= 1 or type(days) is not int or days < 1:
        raise ValueError("Use a share of volume from 0 to 1 and at least one day")
    totals = {}
    for p in positions:
        totals.setdefault(p.security, []).append(p.value)
    rows, unknown = {}, []
    for security, values in sorted(totals.items()):
        volume, gross = volumes.get(security), sum(map(abs, values))
        if volume is None:
            unknown.append(security)
            continue
        daily = volume*share
        left = max(Fraction(0), gross-daily*days)/gross
        rows[security] = dict(days=gross/daily if daily else None, left=left, loss=None if fall is None else sum(values, Fraction(0))*left*fall)
    return dict(rows=rows, unknown=unknown, loss=None if fall is None or unknown else sum((r["loss"] for r in rows.values()), Fraction(0)))


@dataclass(frozen=True)
class Limits:
    """Every value must be given. There are no defaults, because Stage 2 limits have not been approved."""
    loss: Fraction               # Share of equity one position may plan to lose.
    position: Fraction           # Largest position, as a share of equity.
    gross: Fraction              # Largest total exposure, as a share of equity.
    volume: Fraction             # Largest part of a normal day's dollar volume.
    distance: Fraction           # Smallest believable distance to the exit, as a share of the price.
    approved: bool = False


def size(limits, *, equity, cash, exposed, entry, exit, costs, volume, side="long"):
    """Draft whole-share size for later swing research. Each limit is worked out alone, and the smallest one decides.

    Shares = loss budget / (adverse price distance + costs per share). A short uses the same cash limit, which is stricter than
    a broker's margin. `costs` covers both sides of the trade, per share.
    `exposed` is the gross value already held. The planned loss is not the most that can be lost. See `gap`.
    """
    numbers = [getattr(limits, f.name) for f in fields(limits) if f.name != "approved"]
    _exact(*numbers, equity, cash, exposed, entry, exit, costs, *([] if volume is None else [volume]))
    if volume is not None and volume < 0:
        raise ValueError("Volume cannot be negative")
    if type(limits.approved) is not bool or limits.loss > 1 or limits.volume > 1 or limits.distance >= 1:
        raise ValueError("The loss, volume and distance limits are parts of a whole, and approval is true or false")
    if side not in ("long", "short") or not all(n > 0 for n in numbers) or equity <= 0 or entry <= 0 or exit <= 0 or costs < 0 or cash < 0 or exposed < 0:
        raise ValueError("Sizing needs a side, positive limits and prices, and no negative cash, exposure or costs")
    distance = entry-exit if side == "long" else exit-entry
    refuse = None
    if distance <= 0:
        refuse = "The exit is not on the losing side of the entry"
    elif distance < limits.distance*entry:
        refuse = "The exit is too close to the entry to be believed. A tiny distance would give a huge position"
    elif volume is None:
        refuse = "The normal trading volume is unknown"
    if refuse:
        return dict(shares=None, reason=refuse, by=None, limits=None, planned=None, approved=limits.approved)
    fee = Fraction(costs)
    allowed = dict(loss=limits.loss*equity/(distance+fee), cash=Fraction(cash)/(entry+fee), position=limits.position*equity/entry,
                   gross=max(Fraction(0), limits.gross*equity-exposed)/entry, volume=limits.volume*volume/entry)
    by = min(allowed, key=lambda k: (allowed[k], k))
    shares = int(allowed[by])
    return dict(shares=shares, reason=None if shares else f"The {by} limit leaves no room for one share", by=by, limits=allowed,
                planned=shares*(distance+fee), approved=limits.approved)


def allocate(signals, cash):
    """[(name, outcome)] for signals at the same moment, taken in the order fixed beforehand.

    `signals` is [(name, cost including fees)]. One that does not fit is CAPACITY. That is not a choice to skip it, a missing
    result or an order that never filled, so those three are never produced here. Later signals may still fit.
    """
    _exact(cash, *(c for _, c in signals))
    if len({n for n, _ in signals}) != len(signals) or any(c <= 0 for _, c in signals) or cash < 0:
        raise ValueError("Signals need separate names and positive costs")
    result = []
    for name, cost in signals:
        fits = cost <= cash
        cash -= cost if fits else 0
        result.append((name, FILLED if fits else CAPACITY))
    return result


def example():
    """USD 10,000 with four positions of 10%. Two are share classes of one company, and one company is not confirmed."""
    return Fraction(10_000), [Position("DUO.A", Fraction(1000), "Duo Corp", "Technology"), Position("DUO.B", Fraction(1000), "Duo Corp", "Technology"),
                              Position("SOLO", Fraction(1000), "Solo Inc", "Energy", "Own trades"), Position("NEWX", Fraction(1000), None, None, "Own trades")]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--demo", action="store_true", required=True, help="Four invented positions. Offline")
    parser.parse_args(argv)
    equity, held = example()
    pct = lambda x: f"{float(x)*100:.1f}%"
    doc = exposure(held, equity)
    count, most = effective(held)
    print("INVENTED ACCOUNT · USD 10,000 · offline\n")
    aligned([("Exposure", "Of account"), ("Gross", pct(doc["gross"])), ("Net", pct(doc["net"])), *((f"{field.capitalize()} · {k}", pct(v)) for field in ("issuer", "sector", "strategy") for k, v in doc[field].items())])
    print(f"\nAs spread out as {'at most ' if most else ''}{float(count):.1f} equal positions. This says nothing about whether they move together.")
    worst = gap(held, equity, {p.security: Fraction(-1, 5) for p in held}, {p.security: Fraction(1, 200) for p in held})
    print(f"Everything opens 20% lower · loses {pct(worst['loss'])} · the stops were meant to allow {pct(worst['planned'])}")
    out = liquidity(held, {"DUO.A": Fraction(50_000), "DUO.B": Fraction(1000), "SOLO": Fraction(0)}, Fraction(1, 10), 5, Fraction(1, 5))
    for security, r in out["rows"].items():
        print(f"{security} · "+("cannot be sold at all" if r["days"] is None else f"{float(r['days']):.1f} days to sell at a tenth of volume")+f" · {pct(r['left'])} left after 5 days")
    print(f"{', '.join(out['unknown'])} · volume unknown, so the total loss is withheld")
    draft = Limits(Fraction(1, 200), Fraction(1, 10), Fraction(1), Fraction(1, 100), Fraction(1, 200))
    got = size(draft, equity=equity, cash=Fraction(6000), exposed=Fraction(4000), entry=Fraction(50), exit=Fraction(48), costs=Fraction(1, 20), volume=Fraction(10_000_000))
    print(f"\nDraft size, limits invented and not approved · {got['shares']} shares, set by the {got['by']} limit · planned loss USD {float(got['planned']):.2f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

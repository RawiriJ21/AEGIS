"""P4. The whole account in New Zealand dollars, and what today's holdings would lose in a bad open. Invented data only.

Exchange rates are US dollars for one NZ dollar, in whole millionths, and must be supplied. A day without one is left out.
"""
import argparse
from fractions import Fraction
import sys

from book_ledger import Calculation, account, example, exposure
from book_returns import chain, fall, series
from study_output import aligned

FALLS = (Fraction(5, 100), Fraction(10, 100), Fraction(20, 100))
JOINT = Fraction(20, 100)
CURRENCY = Fraction(10, 100)


def _rates(rates):
    for day, r in rates.items():
        if type(r) is not int or not 300_000 <= r <= 1_000_000:
            raise ValueError(f"The rate on {day} must be US dollars for one NZ dollar, between 0.3 and 1.0")
    return {day: Fraction(r, 1_000_000) for day, r in rates.items()}


def whole(calc):
    """The account by session, summed over strategies. Unknown if any strategy is unknown."""
    days = {}
    for name in calc.books:
        for day, equity, flow in series(calc, name):
            days.setdefault(day, []).append((equity, flow))
    return [(d, None if any(e is None for e, _ in rows) else sum(e for e, _ in rows), sum(f for _, f in rows)) for d, rows in sorted(days.items())]


def in_nzd(calc, rates, converted):
    """Profit in NZD, split exactly into trading, currency and conversion.

    `converted` gives the NZ cents really paid for each deposit, or received for each withdrawal. Trading is valued at
    the last known rate before it. Currency is the change in that rate on what the account is then worth.
    """
    rates, moves = _rates(rates), {}
    needed = {first: e for first, e in calc.events if e["kind"] in ("deposit", "withdrawal")}
    if set(needed) != set(converted) or not all(type(n) is int and n > 0 for n in converted.values()):
        raise ValueError("Every deposit and withdrawal needs the NZ dollars that really changed hands, and nothing else")
    for first, e in needed.items():
        moves[e["day"]] = moves.get(e["day"], 0)+Fraction(converted[first], 100)*(1 if e["kind"] == "deposit" else -1)
    rows, usd, nzd, trading, currency, conversion, base = [], Fraction(0), Fraction(0), Fraction(0), Fraction(0), Fraction(0), None
    paid = Fraction(0)
    for day, equity, flow in whole(calc):
        usd, nzd = usd+flow, nzd+moves.get(day, 0)
        rate = rates.get(day)
        known = equity is not None and rate is not None
        rows.append((day, equity/rate if known else None, moves.get(day, Fraction(0))))
        if not known:
            continue
        worth, old = base or (Fraction(0), rate)
        trading += (equity-worth-usd)/old
        currency += equity/rate-equity/old
        conversion += nzd-usd/old
        paid, base, usd, nzd = paid+nzd, (equity, rate), Fraction(0), Fraction(0)
    if base is None:
        return dict(through=None, reason="No day has both real prices and an exchange rate")
    value = base[0]/base[1]
    if value-paid != trading+currency-conversion:
        raise ArithmeticError("The NZD parts do not add up. Nothing is shown")
    got = chain(rows)
    return dict(through=max(d for d, v, _ in rows if v is not None), last=rows[-1][0], value=value, paid=paid, profit=value-paid, trading=trading, currency=currency,
                conversion=-conversion, growth=got["total"], reason=got["reason"], fall=fall(got["points"]), left_out=got["left_out"])


def stress(books, companies, sectors, planned=None):
    """[(case, loss as a share of the account)] on today's holdings. Arithmetic, not a forecast. Long holdings only.

    `planned` is what each holding was meant to risk, as a share of the account. A stop cannot help when the open is already below it.
    """
    total = account(books)
    equity, held = total["equity"], total["market"]+total["provisional"]
    if equity <= 0:
        raise ValueError("Stress cases need positive account equity")
    rows = [(f"Every holding opens {float(f):.0%} lower", held*f/equity) for f in FALLS]
    if planned is not None:
        owned = {s for b in books.values() for s in b["holdings"]}
        if set(planned) != owned or not all(0 <= p < 1 for p in planned.values()):
            raise ValueError("Planned risk must cover exactly the shares held")
        rows.append(("Planned loss if every stop had worked", sum(planned.values(), Fraction(0))))
    for title, labels in (("company", companies), ("sector", sectors)):
        groups = exposure(books, labels)["of_account"]
        if groups:
            name = min(groups, key=lambda g: (-groups[g], g))
            rows.append((f"Largest {title} falls {float(JOINT):.0%} · {name}", groups[name]*JOINT))
    rows += [(f"Strategy {n} falls {float(JOINT):.0%}", (b["market"]+b["provisional"])*JOINT/equity) for n, b in books.items()]
    rows.append(("Every old price is worth nothing", total["provisional"]/equity))
    rows.append(("All fees so far had been double", total["fees"]/equity))
    return rows


def currency_stress(value):
    """NZD change if the NZ dollar rises or falls by a tenth. A stronger NZ dollar makes US holdings worth less."""
    return [("NZ dollar 10% stronger", value/(1+CURRENCY)-value), ("NZ dollar 10% weaker", value/(1-CURRENCY)-value)]


def terminal(calc, rates, converted, companies, sectors):
    got, books = in_nzd(calc, rates, converted), calc.days[max(calc.days)]
    pct = lambda x: f"{float(x)*100:+.2f}%"
    if got["through"] is None:
        yield "NZD account", f"Withheld · {got['reason']}"
    else:
        late = "" if got["through"] == got["last"] else f" · nothing later has both prices and a rate, up to {got['last']}"
        yield "Worth", f"NZD {float(got['value']):,.2f} on {got['through']}{late}"
        yield "Profit", f"NZD {float(got['profit']):+,.2f}"
        for label in ("trading", "currency", "conversion"):
            yield f"  {label.capitalize()}", f"NZD {float(got[label]):+,.2f}"
        yield "Return", pct(got["growth"]) if got["growth"] is not None else f"Withheld · {got['reason']}"
        worst = got["fall"]
        yield "Worst fall", pct(worst["worst"]) if worst["worst"] is not None else f"Withheld · {worst['missing']} days missing. At least {pct(worst['at_least'])}"
        for label, change in currency_stress(got["value"]):
            yield label, f"NZD {float(change):+,.2f}"
    for label, loss in stress(books, companies, sectors):
        yield label, pct(-loss) if loss else "No loss"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--demo", action="store_true", required=True, help="One invented week and invented rates. Offline")
    parser.parse_args(argv)
    calc = Calculation(example())
    rates = dict(zip(sorted(calc.days), (600_000, 598_000, 595_000, 597_000, 592_000, 590_000)))
    print("INVENTED ACCOUNT AND EXCHANGE RATES · offline\n")
    aligned([("", "Result"), *terminal(calc, rates, {"E2": 1_675_000}, {"X": "Example Inc."}, {"X": "Technology"})])
    print("\nStress cases are arithmetic on today's holdings, not forecasts. No tax.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

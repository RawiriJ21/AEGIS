"""What could hurt a whole portfolio, seen from New Zealand. Fictional holdings and generated histories only.

It explains and compares. It never says what to buy or sell, reads no account and saves nothing. See PORTFOLIO_LAB.md.
"""
import argparse
from dataclasses import dataclass, replace
from datetime import datetime, time
from fractions import Fraction
from math import fsum, sqrt
import random
import sys

from aegis import NZ
from book_risk import Position, effective, exposure
import sessions
from study_output import aligned

HOME, ABROAD = "NZD", "USD"
MIN_DAYS = 120                                               # Below this no risk figure is shown. A choice, not a law.
WINDOWS = (1, 5, 20)
CASH = "Cash"


@dataclass(frozen=True)
class Holding:
    security: str
    quantity: Fraction
    price: Fraction                                          # In its own currency.
    currency: str
    issuer: str | None = None                                # None means nobody has confirmed it.
    sector: str | None = None


@dataclass(frozen=True)
class Portfolio:
    holdings: tuple
    cash: tuple                                              # ((currency, amount), ...)
    rate: Fraction                                           # NZD for one USD.

    def __post_init__(self):
        numbers = [self.rate, *(x for h in self.holdings for x in (h.quantity, h.price)), *(a for _, a in self.cash)]
        if any(type(x) not in (int, Fraction) for x in numbers) or self.rate <= 0 or any(h.quantity <= 0 or h.price <= 0 for h in self.holdings) or any(a < 0 for _, a in self.cash):
            raise ValueError("Holdings, prices and the rate must be exact and positive, and cash exact and not negative. No shorts or loans here")
        if len({h.security for h in self.holdings}) != len(self.holdings) or len({c for c, _ in self.cash}) != len(self.cash) or ({h.currency for h in self.holdings} | {c for c, _ in self.cash}) - {HOME, ABROAD} or self.total() <= 0:
            raise ValueError("One line for each share and each currency, in NZD or USD, with a value above zero")

    def home(self, amount, currency):
        return Fraction(amount)*(self.rate if currency == ABROAD else 1)

    def total(self):
        return sum((self.home(h.quantity*h.price, h.currency) for h in self.holdings), Fraction(0))+sum((self.home(a, c) for c, a in self.cash), Fraction(0))

    def weights(self):
        return {h.security: self.home(h.quantity*h.price, h.currency)/self.total() for h in self.holdings}

    def cash_weights(self):
        return {c: self.home(a, c)/self.total() for c, a in self.cash}


@dataclass(frozen=True)
class History:
    """Daily changes on the same days: of each share in its own currency, of the market in USD, and of the USD in NZD."""
    shares: dict
    market: tuple
    dollar: tuple

    def __post_init__(self):
        n = len(self.market)
        if any(len(x) != n for x in (self.dollar, *self.shares.values())) or any(type(v) is not float or not -1 < v < 10 for x in (self.market, self.dollar, *self.shares.values()) for v in x):
            raise ValueError("Every history needs the same days, and one plain number for each. A missing day is not a zero")


def _mean(x):
    return fsum(x)/len(x)


def _cov(x, y):
    a, b = _mean(x), _mean(y)
    return fsum((p-a)*(q-b) for p, q in zip(x, y))/(len(x)-1)


def _seen(h, past):
    """The changes of one holding in NZD."""
    return past.shares[h.security] if h.currency == HOME else tuple((1+r)*(1+d)-1 for r, d in zip(past.shares[h.security], past.dollar))


def spread(book):
    """Where the money is, as shares of the whole portfolio with cash."""
    total, rows = book.total(), [Position(h.security, book.home(h.quantity*h.price, h.currency), h.issuer, h.sector) for h in book.holdings]
    doc = exposure(rows, total)
    count, most = effective(rows)
    abroad = sum((book.weights()[h.security] for h in book.holdings if h.currency == ABROAD), Fraction(0))+book.cash_weights().get(ABROAD, Fraction(0))
    return dict(total=total, issuer=doc["issuer"], sector=doc["sector"], cash=book.cash_weights(), all_cash=sum(book.cash_weights().values(), Fraction(0)), abroad=abroad, equal=count, at_most=most)


def risk(book, past):
    """How much the portfolio moved with today's weights, and which holding brings how much of it. None with a reason when a history is missing.

    A figure that has no meaning is None, with the reason in `undefined`. The others stay.
    The parts add up to the whole. `next` is what one more percent of the portfolio in this holding, paid from NZD cash, adds to the daily swing.
    """
    missing = [h.security for h in book.holdings if h.security not in past.shares]
    if missing or len(past.market) < MIN_DAYS or not book.holdings:
        return dict(withheld=f"No history for {', '.join(missing)}" if missing else "No holdings" if not book.holdings else f"Fewer than {MIN_DAYS} days")
    w = {k: float(v) for k, v in book.weights().items()}
    moves = {h.security: _seen(h, past) for h in book.holdings}
    dollars = float(book.cash_weights().get(ABROAD, 0))
    if dollars:
        w[f"{ABROAD} cash"], moves[f"{ABROAD} cash"] = dollars, past.dollar
    whole = [fsum(w[k]*moves[k][t] for k in w) for t in range(len(past.market))]
    swing = sqrt(_cov(whole, whole))
    if not swing:
        return dict(withheld="The history does not move")
    local = [fsum(float(book.weights()[h.security])*past.shares[h.security][t] for h in book.holdings) for t in range(len(past.market))]
    market, shares = _cov(past.market, past.market), _cov(local, local)
    undefined = [text for gone, text in ((not market, "The market did not move, so no reaction to it can be measured"), (not shares, "The shares did not move in their own currency, so the market explains nothing")) if gone]
    beta = {h.security: _cov(past.shares[h.security], past.market)/market if market else None for h in book.holdings}
    alone = {k: sqrt(_cov(m, m)) for k, m in moves.items()}
    pairs = sorted(((_cov(moves[a], moves[b])/(alone[a]*alone[b]), a, b) for i, a in enumerate(moves) for b in list(moves)[i+1:] if alone[a] and alone[b]), reverse=True)
    half, sides = len(whole)//2, lambda x: sqrt(_cov(x, x))
    parts = {k: w[k]*_cov(moves[k], whole)/swing for k in w}
    together = _cov(local, past.market)
    return dict(withheld=None, swing=swing, halves=(sides(whole[:half]), sides(whole[half:])), parts=parts, share={k: v/swing for k, v in parts.items()}, next={k: _cov(moves[k], whole)/swing/100 for k in w},
                beta=beta, portfolio_beta=fsum(float(book.weights()[k])*b for k, b in beta.items()) if market else None, market_share=together**2/market/shares if market and shares else None, undefined=undefined, pairs=pairs, all_together=fsum(w[k]*alone[k] for k in w), whole=whole)


def on_nz_days(days, us):
    """US changes as they were known at each NZ close: the sessions that ended since the NZ close before, taken together.

    `us` is {US session: change}. The same calendar date is never used: when Auckland closes, New York has not opened yet. The first day has
    no day before it, so the answer starts with the second. An NZ day without a new US session is a true 0.
    """
    ends = [datetime.combine(d, time(16, 45), NZ) for d in days]
    if len(days) < 2 or list(days) != sorted(set(days)):
        raise ValueError("Give at least two NZ days in order")
    out = []
    for a, b in zip(ends, ends[1:]):
        value = 1.0
        for d in (d for d in sessions.DAYS if a < sessions.close(d) <= b):
            if d not in us:
                raise ValueError(f"The US change of {d} is missing. That is not a zero")
            value *= 1+us[d]
        out.append(value-1)
    return out


def by_week(days, moves):
    """The same changes for whole ISO weeks. A reaction that differs much between days and weeks points to days that do not overlap."""
    weeks = {}
    for d, m in zip(days, moves, strict=True):
        weeks[d.isocalendar()[:2]] = weeks.get(d.isocalendar()[:2], 1.0)*(1+m)
    return [v-1 for v in weeks.values()]


def windows(whole):
    """The worst and the best stretch of 1, 5 and 20 days, and the average of the worst and best 5% of days. Today's weights on past days."""
    out = {}
    for n in WINDOWS:
        runs = []
        for i in range(len(whole)-n+1):
            value = 1.0
            for r in whole[i:i+n]:
                value *= 1+r
            runs.append(value-1)
        out[n] = min(runs), max(runs)
    days = sorted(whole)
    k = max(1, len(days)//20)
    return dict(stretch=out, tail=(_mean(days[:k]), _mean(days[-k:])))


def scenario(book, *, market=None, beta=None, sectors=None, dollar=Fraction(0)):
    """Change of the portfolio in NZD if this happens at once. Arithmetic, not a forecast, and no chance is given.

    `market` moves every share, times its `beta` when given. `sectors` = {sector: change} moves whole sectors instead. A share without a known
    sector could belong to any of them, so the answer is then a range (worst, best).
    """
    if (market is None) == (sectors is None):
        raise ValueError("Choose a market move or sector moves")
    if beta is not None and set(beta) != {h.security for h in book.holdings}:
        raise ValueError("Every holding needs a market reaction")
    if any(type(x) not in (int, Fraction) or x < -1 for x in (dollar, *([market] if sectors is None else sectors.values()))):
        raise ValueError("A move must be exact, and nothing can fall by more than all of it")
    low = high = sum((w*dollar for c, w in book.cash_weights().items() if c == ABROAD), Fraction(0))
    for h in book.holdings:
        moves = [max(Fraction(-1), Fraction(market)*(Fraction(beta[h.security]) if beta else 1))] if sectors is None else [sectors.get(h.sector, Fraction(0))] if h.sector else [Fraction(0), *sectors.values()]
        changes = [(1+m)*(1+(dollar if h.currency == ABROAD else 0))-1 for m in moves]
        w = book.weights()[h.security]
        low, high = low+w*min(changes), high+w*max(changes)
    return low, high


def against(book, target):
    """Over and under a chosen allocation: {name: (now, chosen, difference, NZD)}. Names are sectors and "Cash". The chosen shares add up to one.

    A share without a sector stays apart. It may hide an exposure that looks too small.
    """
    if any(type(x) not in (int, Fraction) or x < 0 for x in target.values()) or sum(target.values()) != 1:
        raise ValueError("The chosen allocation must be exact and add up to one")
    where = spread(book)
    now = dict(where["sector"], **{CASH: where["all_cash"]})
    return {k: (now.get(k, Fraction(0)), Fraction(target.get(k, 0)), now.get(k, Fraction(0))-target.get(k, 0), (now.get(k, Fraction(0))-target.get(k, 0))*where["total"]) for k in sorted(set(now) | set(target))}


def change(book, security, quantity, cost_bps, new=None):
    """The portfolio after buying (above zero) or selling (below zero) `quantity`, paid in the share's own currency.

    `new` is the holding to add when it is not there yet. Tax is not known here. Without enough cash there is no answer.
    """
    held = next((h for h in book.holdings if h.security == security), None)
    if type(quantity) not in (int, Fraction) or not quantity or type(cost_bps) not in (int, Fraction) or cost_bps < 0 or (held is None) == (new is None) or new and new.security != security:
        raise ValueError("Give a number of shares, a cost, and a new holding only when it is not held yet")
    base = held or new
    left = (held.quantity if held else 0)+quantity
    if left < 0:
        raise ValueError(f"You hold only {held.quantity if held else 0} of {security}")
    value, cash = quantity*base.price, dict(book.cash)
    cash[base.currency] = cash.get(base.currency, Fraction(0))-value-abs(value)*Fraction(cost_bps)/10000
    if cash[base.currency] < 0:
        raise ValueError(f"Not enough {base.currency}. Short by {float(-cash[base.currency]):,.2f}")
    kept = [h for h in book.holdings if h.security != security]
    return replace(book, holdings=tuple(sorted(kept+([replace(base, quantity=Fraction(left))] if left else []), key=lambda h: h.security)), cash=tuple(sorted(cash.items())))


def compare(before, after, past):
    """[(name, before, after)] with losses and gains side by side. What lowers a loss usually lowers a gain as well, so both are always shown."""
    out = []
    for book in (before, after):
        r, s = risk(book, past), spread(book)
        fall, rise = (scenario(book, market=x)[0] for x in (Fraction(-1, 5), Fraction(1, 5)))
        known = r["withheld"] is None
        w = windows(r["whole"]) if known else None
        out.append({"Largest company": max(s["issuer"].values(), default=Fraction(0)), "Largest sector": max(s["sector"].values(), default=Fraction(0)), "Cash": s["all_cash"], "In US dollars": s["abroad"], "Daily swing": r["swing"] if known else None,
                    "Market reaction": r["portfolio_beta"] if known else None, "All shares fall 20%": fall, "All shares rise 20%": rise, "Worst 20 days in this history": w["stretch"][20][0] if w else None, "Best 20 days in this history": w["stretch"][20][1] if w else None})
    return [(k, out[0][k], out[1][k]) for k in out[0]]


def generated(seed=7, days=500):
    """An invented history: one market, four sectors, a dollar that tends to rise when shares fall."""
    rng = random.Random(seed)
    sector = {"CHIP": "Technology", "CLOUD": "Technology", "BANK": "Finance", "DRUG": "Health", "POWER": "Energy", "KIWI": "Utilities"}
    react = dict(CHIP=1.6, CLOUD=1.2, BANK=1.0, DRUG=0.6, POWER=0.8, KIWI=0.4)
    shares, market, dollar = {k: [] for k in sector}, [], []
    for _ in range(days):
        m, groups = rng.gauss(0.0003, 0.010), {k: rng.gauss(0, 0.008) for k in sorted(set(sector.values()))}
        market.append(m)
        dollar.append(-0.2*m+rng.gauss(0, 0.005))
        for k in sector:
            shares[k].append(react[k]*m+groups[sector[k]]+rng.gauss(0, 0.011))
    return History({k: tuple(v) for k, v in shares.items()}, tuple(market), tuple(dollar)), sector


def example():
    """NZD 100,000 or so. Two classes of one company, one share nobody has placed in a sector."""
    past, sector = generated()
    f = Fraction
    rows = [("CHIP", 60, "150", ABROAD, "Chip Works"), ("CLOUD", 40, "210", ABROAD, "Cloud House"), ("BANK", 70, "80", ABROAD, "Old Bank"), ("DRUG", 50, "95", ABROAD, "Good Pills"), ("KIWI", 4000, "3.10", HOME, "Kiwi Power")]
    book = Portfolio(tuple(Holding(k, f(q), f(p), c, who, sector[k]) for k, q, p, c, who in rows), ((HOME, f(18000)), (ABROAD, f(6000))), f("1.70"))
    return book, past, Holding("POWER", f(1), f(55), ABROAD, "Deep Wells", sector["POWER"])


def _pct(x, digits=1):
    return "unknown" if x is None else f"{100*float(x):+.{digits}f}%" if x < 0 else f"{100*float(x):.{digits}f}%"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--demo", action="store_true", required=True, help="A fictional portfolio. Offline")
    parser.parse_args(argv)
    book, past, new = example()
    s, r = spread(book), risk(book, past)
    print(f"INVENTED PORTFOLIO · NZD {float(s['total']):,.0f} · offline · explains, never advises\n")
    aligned([("Where the money is", "Share")]+[(k, _pct(v)) for k, v in (*s["sector"].items(), ("Cash", s["all_cash"]), ("In US dollars", s["abroad"]), ("Largest company", max(s["issuer"].values())))])
    print(f"\nA normal day moves it by about {_pct(r['swing'], 2)}. First half of the history {_pct(r['halves'][0], 2)}, second half {_pct(r['halves'][1], 2)}.")
    print(f"If all holdings always moved together it would be {_pct(r['all_together'], 2)}. When the market moves 1%, the portfolio moves about {r['portfolio_beta']:.2f}%. The market explains {_pct(r['market_share'], 0)} of its ups and downs.\n")
    aligned([("Holding", "Money", "Risk", "One more % adds")]+[(k, _pct(book.weights().get(k, s["cash"].get(ABROAD))), _pct(v), f"{10000*r['next'][k]:.2f} bp") for k, v in sorted(r["share"].items(), key=lambda x: -x[1])])
    a, b, c = r["pairs"][0]
    print(f"\nMost alike: {b} and {c}, correlation {a:.2f}\n")
    w = windows(r["whole"])
    tenth, fifth, third = Fraction(1, 10), Fraction(1, 5), Fraction(3, 10)
    rows = [("What if, all at once", "Portfolio in NZD"), ("All shares fall 20%", _pct(scenario(book, market=-fifth)[0])), ("All shares rise 20%", _pct(scenario(book, market=fifth)[0])), ("The market falls 20%, each share as it usually reacts", _pct(scenario(book, market=-fifth, beta=r["beta"])[0])),
            ("Technology and finance fall 30%", _pct(scenario(book, sectors={"Technology": -third, "Finance": -third})[0])), ("The NZ dollar rises, US dollar down 10%", _pct(scenario(book, market=0, dollar=-tenth)[0])), ("Shares fall 20% and the US dollar rises 10%", _pct(scenario(book, market=-fifth, dollar=tenth)[0])),
            *((f"Worst and best {n} day{'s' if n > 1 else ''} in this history", f"{_pct(w['stretch'][n][0])} and {_pct(w['stretch'][n][1])}") for n in WINDOWS)]
    aligned(rows)
    target = {"Technology": Fraction(25, 100), "Finance": Fraction(15, 100), "Health": Fraction(15, 100), "Energy": Fraction(10, 100), "Utilities": Fraction(15, 100), CASH: Fraction(20, 100)}
    print()
    aligned([("Against a chosen allocation", "Now", "Chosen", "Difference", "NZD")]+[(k, _pct(n), _pct(t), f"{100*float(d):+.1f} points", f"{float(x):+,.0f}") for k, (n, t, d, x) in against(book, target).items()])
    for title, after in (("Adding 60 POWER", change(book, "POWER", 60, 10, new)), ("Selling half of CHIP", change(book, "CHIP", -30, 10))):
        print()
        aligned([(title, "Before", "After")]+[(k, *(f"{x:.2f}" if k == "Market reaction" else _pct(x, 2 if k == "Daily swing" else 1) for x in (a, b))) for k, a, b in compare(book, after, past)])
    print("\nThese are trade-offs, not advice. Tax, your plans and your other money are not known here.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

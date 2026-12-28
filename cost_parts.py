"""Every cost of a trade once, whether the price already contains it or not. Invented trades only, exact USD.

Research assumes a price and adds spread and slippage. A broker reports a price that already contains both, and a commission beside it.
Taking the second as the first charges a trade twice. Here each part says where it is. See ACCOUNT_JOIN.md.
"""
from dataclasses import dataclass
from datetime import date
from fractions import Fraction as F

from adaptive_risk import BP

PARTS = ("spread", "slippage", "commission")
INSIDE = ("spread", "slippage")                              # What a fill can contain. A commission is always beside it.


def require(ok, message):
    if not ok:
        raise ValueError(message)


@dataclass(frozen=True)
class Leg:
    """One purchase or sale. `fill` is the price that was paid, `reference` the one that the plan was measured from, or None if nobody recorded it.

    `inside` names the parts that are the distance between the two. Every other part is charged beside the price.
    """
    key: str
    session: date
    security: str
    side: str
    shares: F
    reference: F | None
    fill: F
    parts: tuple                                             # ((part, USD), ...). A part that nobody can measure is missing here, and is never zero.
    inside: tuple = ()

    def __post_init__(self):
        parts = dict(self.parts)
        require(self.side in ("buy", "sell") and type(self.session) is date and self.key and self.security, "A leg needs its key, day, security and side")
        require(all(type(x) in (int, F) and x > 0 for x in (self.shares, self.fill)) and (self.reference is None or type(self.reference) in (int, F) and self.reference > 0), "A leg needs exact shares and prices above zero")
        require(len(parts) == len(self.parts) and set(parts) <= set(PARTS) and len(set(self.inside)) == len(self.inside) and set(self.inside) <= set(INSIDE) and all(type(x) in (int, F) for x in parts.values()), "Unknown or repeated cost")
        require(all(x >= 0 for k, x in parts.items() if k not in self.inside), "A cost beside the price is never negative")
        if self.reference is None:
            require(set(self.inside) == set(INSIDE) and set(parts) == {"commission"}, "Without a reference price nobody knows what the fill contains")
        else:
            require(set(parts) == set(PARTS), "Every cost needs an amount, and zero must be said")
            gap = (self.fill-self.reference)*self.shares*(1 if self.side == "buy" else -1)
            require(gap == sum((parts[k] for k in self.inside), F(0)), "The parts inside the price are not the distance to the reference price")

    @property
    def beside(self):
        return sum((x for k, x in self.parts if k not in self.inside), F(0))

    @property
    def cash(self):
        """What the leg does to the cash. What is inside the price is in it already."""
        value = self.shares*self.fill
        return -value-self.beside if self.side == "buy" else value-self.beside


def split(policy, value, times=1):
    """The three parts of the fee that the risk rules charge on one leg, worked out apart from Policy.fee."""
    value = F(value)
    return dict(spread=times*value*F(policy.spread, 2)*BP, slippage=times*value*policy.slippage*BP, commission=times*max(F(policy.minimum), value*policy.commission*BP) if value else F(0))


def assumed(key, session, security, side, shares, price, policy, times=1):
    """A leg of the research accounts: the reference price, and every cost beside it."""
    return Leg(key, session, security, side, shares, price, price, tuple(split(policy, shares*price, times).items()))


def reported(key, session, security, side, shares, fill, commission, *, reference=None, spread=None):
    """A leg as a broker reports it. `spread` = half the quoted spread in USD a share, if somebody recorded the quote. The rest of the distance is slippage, which can be negative."""
    if reference is None:
        require(spread is None, "A spread needs the reference price that it was measured from")
        return Leg(key, session, security, side, shares, None, fill, (("commission", commission),), INSIDE)
    distance = (fill-reference)*shares*(1 if side == "buy" else -1)
    half = F(0) if spread is None else spread*shares
    return Leg(key, session, security, side, shares, reference, fill, (("spread", half), ("slippage", distance-half), ("commission", commission)), INSIDE)


class Costs:
    """All legs and all funding of one account. Each is booked once, and a second time is an error."""
    def __init__(self):
        self.legs, self.funding, self.later = {}, [], {}

    def add(self, leg):
        require(type(leg) is Leg and leg.key not in self.legs, "This leg is already booked")
        self.legs[leg.key] = leg

    def charge(self, key, part, amount):
        """A charge that arrives later on a statement. It can only fill a commission that was reported as nothing."""
        require(key in self.legs and part in PARTS and type(amount) in (int, F) and amount > 0, "A later charge needs its leg, its kind and its amount")
        leg = self.legs[key]
        require(part not in leg.inside, f"The price of this leg already contains the {part}")
        require((key, part) not in self.later and not dict(leg.parts)[part], f"The {part} of this leg is already booked")
        require(part == "commission", "Only a commission can be added later")
        self.later[key, part] = amount

    def fund(self, first, last, amount):
        """Interest for the nights from `first` up to `last`, which itself is not in it."""
        require(type(first) is date and type(last) is date and first < last and type(amount) in (int, F) and amount >= 0, "Funding needs its nights and an amount")
        require(not any(a < last and first < b for a, b, _ in self.funding), "These nights are already paid for")
        self.funding.append((first, last, amount))

    @property
    def cash(self):
        return sum((x.cash for x in self.legs.values()), F(0))-sum(self.later.values(), F(0))-sum((x for *_, x in self.funding), F(0))

    def totals(self):
        """{part: USD}, funding, and the legs whose spread and slippage nobody can measure. Their cost is in the cash and not in these sums."""
        out = {k: sum((dict(x.parts).get(k, F(0)) for x in self.legs.values()), F(0))+sum((v for (_, p), v in self.later.items() if p == k), F(0)) for k in PARTS}
        return dict(out, funding=sum((x for *_, x in self.funding), F(0)), unmeasured=sorted(k for k, x in self.legs.items() if x.reference is None))

    def explain(self):
        """The cash again, from the reference prices less every cost. Both ways must give the same, or a cost is counted twice or not at all."""
        t = self.totals()
        gross = sum(((x.reference or x.fill)*x.shares*(-1 if x.side == "buy" else 1) for x in self.legs.values()), F(0))
        require(gross-sum((t[k] for k in PARTS), F(0))-t["funding"] == self.cash, "The costs do not explain the cash")
        return dict(t, gross=gross, cash=self.cash)

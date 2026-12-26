"""Generated long-only USD sizing lab. Immutable inputs, whole shares, dollar Fractions.
No account, quote or order interface. See ADAPTIVE_RISK.md for assumptions.
"""
from dataclasses import asdict, dataclass, replace
from datetime import date
from fractions import Fraction as F
from hashlib import sha256
import json
from types import MappingProxyType
from unicodedata import normalize

import sessions

BP = F(1, 10000)
ZERO, ONE = F(), F(1)
VERSION = "paper-risk.generated.v1"
# trade, open risk, issuer, sector, day, week, drawdown, joint shock, in bp
CAPS = MappingProxyType({
    "fixed": (50, 200, 1000, 2500, 200, 400, 1000, 800),
    "conservative": (25, 100, 500, 1500, 100, 200, 500, 400),
    "balanced": (50, 200, 1000, 2500, 200, 400, 1000, 800),
    "aggressive": (100, 400, 1500, 3500, 300, 600, 1500, 1200),
    "dynamic": (100, 400, 1500, 3500, 300, 600, 1000, 1200),
})
METHODS = ("fixed", "volatility", "drawdown", "evidence", "adaptive")


def exact(*values):
    if any(type(x) not in (int, F) or x < 0 for x in values):
        raise ValueError("Nonnegative exact dollars or rates required")


def label(*texts):
    if any(type(x) is not str or not x.isprintable() or not x.strip() or x != x.strip() for x in texts):
        raise ValueError("Missing or malformed identity")


def digest(document):
    def encode(x):
        if isinstance(x, F):
            return [x.numerator, x.denominator]
        if isinstance(x, date):
            return x.isoformat()
        raise TypeError(type(x))
    raw = json.dumps(document, default=encode, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return sha256(raw.encode()).hexdigest()


@dataclass(frozen=True)
class Policy:
    profile: str
    method: str
    caps: tuple
    spread: int = 4                 # full spread in bp
    slippage: int = 3               # per side in bp
    commission: int = 0             # per side in bp
    minimum: F = ZERO               # minimum USD commission on each ticket
    scale: F = ONE                  # optional downward-only multiplier

    def __post_init__(self):
        if self.profile not in CAPS or self.method not in METHODS:
            raise ValueError("Unknown profile or method")
        if self.profile == "fixed" and self.method != "fixed":
            raise ValueError("Keep the reference method fixed")
        if type(self.caps) is not tuple or len(self.caps) != 8 or any(
                type(v) is not int or not 0 < v <= cap for v, cap in zip(self.caps, CAPS[self.profile])):
            raise ValueError("Supply all eight positive whole bp caps within the preset")
        exact(self.minimum, self.scale)
        if self.scale > 1 or any(type(x) is not int or x < 0 for x in (self.spread, self.slippage, self.commission)):
            raise ValueError("Invalid scale or transaction costs")

    @property
    def identity(self):
        return digest([VERSION, asdict(self)])

    def fee(self, value, times=1):
        exact(value)
        if type(times) is not int or times not in (1, 2):
            raise ValueError("Use baseline or double costs")
        if not value:
            return ZERO
        ticket = max(self.minimum, value*self.commission*BP)
        return times*(ticket + value*BP*(F(self.spread, 2)+self.slippage))


def preset(profile, method=None, **kwargs):
    if profile not in CAPS:
        raise ValueError("Unknown profile")
    if method is None:
        method = "adaptive" if profile == "dynamic" else "fixed"
    return Policy(profile, method, CAPS[profile], **kwargs)


@dataclass(frozen=True)
class Circuit:
    """Prior close, previous week's last close, peak, and persistent pause dates."""
    close: F
    week: F
    peak: F
    last: date | None = None
    daily: date | None = None
    weekly: date | None = None
    locked: tuple = ()
    phase: str = "close"

    @classmethod
    def start(cls, capital):
        exact(capital)
        if capital == 0:
            raise ValueError("Empty account")
        return cls(capital, capital, capital)

    def mark(self, policy, day, phase, nav):
        if day not in sessions.DAY_SET or phase not in ("open", "close"):
            raise ValueError("Expected scheduled open or close")
        if self.phase == "open":
            if phase != "close" or self.last != day:
                raise ValueError("Finish the open session")
        elif phase != "open" or (self.last and sessions.DAYS.index(day) != sessions.DAYS.index(self.last)+1):
            raise ValueError("Need the very next scheduled open")
        if type(nav) not in (int, F):
            raise ValueError("Missing account value")
        new_week = self.last is None or self.last.isocalendar()[:2] != day.isocalendar()[:2]
        anchor = self.close if new_week else self.week
        daily = self.daily if self.daily == day else None
        weekly = None if new_week else self.weekly
        d, w, peak = policy.caps[4:7]
        if nav <= self.close*(1-d*BP):
            daily = day
        if nav <= anchor*(1-w*BP):
            weekly = day
        locked = set(self.locked)
        if nav <= self.peak*(1-peak*BP):
            locked.add("drawdown")
        if nav <= 0:
            locked.add("nonpositive equity")
        return Circuit(nav if phase == "close" else self.close, anchor,
                       max(self.peak, nav) if phase == "close" else self.peak,
                       day, daily, weekly, tuple(sorted(locked)), phase)

    def reasons(self):
        return self.locked + (("daily",) if self.daily else ()) + (("weekly",) if self.weekly else ())


@dataclass(frozen=True)
class Lot:
    issuer: str
    sector: str
    quantity: int
    mark: F
    stop: F
    pending: bool = False

    def __post_init__(self):
        label(self.issuer, self.sector)
        exact(self.mark, self.stop)
        if not self.mark or not self.stop or type(self.quantity) is not int or self.quantity <= 0 or type(self.pending) is not bool:
            raise ValueError("Invalid position")


@dataclass(frozen=True)
class Budget:
    equity: F
    cash: F                        # settled cash, before pending reservations
    lots: tuple = ()
    pauses: tuple = ()

    def __post_init__(self):
        exact(self.equity, self.cash)
        if not self.equity or type(self.lots) is not tuple or type(self.pauses) is not tuple:
            raise ValueError("Invalid capital or reservations")
        if any(type(x) is not Lot for x in self.lots):
            raise ValueError("Unknown position")
        label(*self.pauses)


@dataclass(frozen=True)
class Setup:
    key: str
    issuer: str
    sector: str
    low: F
    high: F
    stop: F
    volume: F | None              # verified 60-session median dollar volume
    score: int
    regime: str
    vol_bp: int | None = None     # max of daily realised vol and ATR / close
    correlation_bp: int | None = None

    def __post_init__(self):
        label(self.key, self.issuer, self.sector)
        exact(self.low, self.high, self.stop)
        if self.volume is not None:
            exact(self.volume)
        if not 0 < self.stop < self.low <= self.high:
            raise ValueError("Invalid long stop or zone")
        if type(self.score) is not int or not 0 <= self.score <= 100 or self.regime not in ("rising", "mixed", "falling"):
            raise ValueError("Unknown score or trend")
        if self.vol_bp is not None and (type(self.vol_bp) is not int or self.vol_bp < 0):
            raise ValueError("Invalid volatility")
        if self.correlation_bp is not None and (type(self.correlation_bp) is not int or not -10000 <= self.correlation_bp <= 10000):
            raise ValueError("Invalid correlation")


@dataclass(frozen=True)
class Revised(Policy):
    """Separate generated policy. Original Policy and its receipts stay reproducible."""
    ambiguity: str = "stop"
    carry_close: bool = False

    def __post_init__(self):
        super().__post_init__()
        if self.ambiguity not in ("stop", "target") or type(self.carry_close) is not bool:
            raise ValueError("Specify exit scenario and close policy")

    @property
    def identity(self):
        return digest(["paper-risk.generated.v2", asdict(self)])


def revised(profile, method=None, *, ambiguity="stop", carry_close=False, **kwargs):
    return Revised(**asdict(preset(profile, method, **kwargs)),
                   ambiguity=ambiguity, carry_close=carry_close)


def canonical(text):
    label(text)
    key = " ".join(normalize("NFKC", text).casefold().split())
    if "".join(c for c in key if c.isalnum()) in {
            "", "unknown", "other", "unclassified", "none", "na", "null",
            "missing", "unavailable", "unassigned", "unspecified", "tbd", "notavailable"}:
        raise ValueError("Missing issuer, security or sector evidence")
    return key


def evidence_brake(history):
    """Full ordered date history. Only a positive date with a positive window releases."""
    # Scan until the most recent decisive event. A rolling sum turning positive
    # because an old loss expired is insufficient on a flat or negative day.
    for end in range(len(history), 7, -1):
        if sum(history[max(0,end-20):end]) <= 0:
            return F(1,4)
        if history[end-1] > 0:
            break
    return F(1,2)


def factors(policy, book, setup, peak, evidence):
    """Haircuts only. Prior dated net outcomes are supplied by the replay, never the current trade."""
    exact(peak)
    if peak < book.equity:
        raise ValueError("Missing equity peak")
    if type(evidence) is not tuple or any(type(x) not in (int, F) for x in evidence):
        raise ValueError("Need exact prior outcomes")
    raw = {}
    if policy.method in ("adaptive", "volatility"):
        raw["volatility"] = min(ONE, F(200, setup.vol_bp)) if setup.vol_bp else F(1, 2)
    if policy.method in ("adaptive", "drawdown"):
        raw["drawdown"] = max(ZERO, ONE-(ONE-F(book.equity, peak))/(policy.caps[6]*BP))
    if policy.method in ("adaptive", "evidence"):
        # No positive track record can remove the unvalidated half-budget ceiling.
        raw["evidence"] = F(1, 4) if len(evidence) >= 8 and sum(evidence[-20:]) <= 0 else F(1, 2)
        if isinstance(policy, Revised):
            raw["evidence"] = evidence_brake(evidence)
    if policy.method == "adaptive":
        raw["structure"] = {"rising": ONE, "mixed": F(3, 4), "falling": F(1, 2)}[setup.regime]
        raw["setup"] = F(setup.score, 100)
        if book.lots:
            rho = setup.correlation_bp
            raw["concentration"] = F(1, 2) if rho is None else ONE-max(0, rho)*BP/2
    # Avoid compounding six partly redundant penalties. Test each driver on its own too.
    driver = min((v for k, v in raw.items() if k != "evidence"), default=ONE)
    return raw, policy.scale * raw.get("evidence", ONE) * driver


def usage(policy, book, sector):
    gross = sector_value = risk = cash = shock = ZERO
    for lot in book.lots:
        value = lot.mark*lot.quantity
        gross += value
        if (canonical(lot.sector) == canonical(sector) if isinstance(policy, Revised)
                else lot.sector == sector):
            sector_value += value
        entry = policy.fee(value, 2) if lot.pending else ZERO
        stop = lot.quantity*lot.stop
        risk += max(ZERO, value-stop)+entry+policy.fee(stop, 2)
        shock += value*F(1, 5)+entry+policy.fee(value*F(4, 5), 2)
        cash += entry+policy.fee(stop, 2)+(value if lot.pending else ZERO)
    return dict(gross=gross, sector=sector_value, risk=risk, reserved_cash=cash, shock=shock)


def reserve(policy, book, setup, *, peak, evidence=(), ceiling=None):
    """Return a full decision and a new budget. Inputs are immutable. No orders."""
    if ceiling is not None and (type(ceiling) is not int or ceiling < 0):
        raise ValueError("Invalid prior reservation")
    v2 = isinstance(policy, Revised)
    if v2:
        for item in (*book.lots, setup):
            canonical(item.issuer)
            canonical(item.sector)
    used = usage(policy, book, setup.sector)
    multipliers, factor = factors(policy, book, setup, peak, evidence)
    trade, total, issuer, sector, _, _, _, gap = (c*BP*book.equity for c in policy.caps)
    flags = list(book.pauses)
    if not setup.volume:
        flags.append("unknown liquidity")
    if any(x.mark <= x.stop for x in book.lots):
        flags.append("unresolved stop")
    by_sector, by_issuer = {}, {}
    for lot in book.lots:
        for values, key in ((by_sector, lot.sector), (by_issuer, lot.issuer)):
            values[key] = values.get(key, ZERO)+lot.quantity*lot.mark
    if not v2 and max(by_sector.values(), default=ZERO) > sector:
        flags.append("sector drift")
    if not v2 and max(by_issuer.values(), default=ZERO) > issuer:
        flags.append("issuer drift")
    repeated = any(x.issuer == setup.issuer for x in book.lots)
    if v2:
        repeated = any(canonical(x.issuer) == canonical(setup.issuer) for x in book.lots)
    cap = trade*factor
    result = dict(key=setup.key, policy=policy.identity, before=used, equity=book.equity,
                  maximum=trade, limits=policy.caps, budget=cap, factors=multipliers, factor=factor, evidence_dates=len(evidence),
                  reasons=(), shares=0, planned=ZERO, after=used)
    if repeated:
        flags.append("issuer already held")
    if flags:
        state = "paused" if set(flags) <= {"daily", "weekly", "drawdown"} else "blocked"
        if flags == ["issuer already held"]:
            state = "restricted"
        return dict(result, state=state, reasons=tuple(flags)), book


    def fails(q):
        value = q*setup.high
        loss = value-q*setup.stop + policy.fee(value, 2)+policy.fee(q*setup.stop, 2)
        risk = used["risk"]+loss
        shock = used["shock"]+value*F(1, 5)+policy.fee(value, 2)+policy.fee(value*F(4, 5), 2)
        tests = {"trade": loss > cap, "aggregate": risk > total, "issuer": value > issuer,
                 "sector": used["sector"]+value > sector, "shock": shock > gap,
                 "cash": used["reserved_cash"]+loss+q*setup.stop > book.cash,
                 "gross": used["gross"]+value > book.equity,
                 "liquidity": value > setup.volume*10*BP,
                 "prior reservation": ceiling is not None and q > ceiling}
        return tuple(k for k, exceeds in tests.items() if exceeds)

    # All upper limits are monotone. The cost floor can exclude small sizes
    # because of ticket minima. Test it at the largest feasible size only.
    left, right = 0, int(issuer//setup.high)+1
    while right-left > 1:
        mid = (left+right)//2
        if fails(mid):
            right = mid
        else:
            left = mid
    reasons = fails(left+1)
    if left:
        low = setup.low*left
        fees = policy.fee(low, 2)+policy.fee(setup.stop*left, 2)
        if low-setup.stop*left < 3*fees:
            left, reasons = 0, ("stop too close to costs",)
    if not left:
        if v2 and "trade" in reasons:
            reasons += ("trade budget below one share",)
        return dict(result, state="restricted", reasons=reasons), book
    lot = Lot(setup.issuer, setup.sector, left, setup.high, setup.stop, True)
    after = replace(book, lots=book.lots+(lot,))
    totals = usage(policy, after, setup.sector)
    return dict(result, state="caution" if factor < ONE else "normal", shares=left,
                planned=totals["risk"]-used["risk"], after=totals, reasons=reasons), after

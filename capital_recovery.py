"""One account that keeps working when a price is missing, an exit is unclear or a fact is corrected. Invented USD only, no orders.

Every fact has a source and a time. Every evening uses only what was known then, and a later correction changes no earlier decision.
The strict rehearsal in capital_engine.py stays as it is. With complete prices both give the same answer. See CAPITAL_RECOVERY.md.
"""
from bisect import bisect_right
from dataclasses import dataclass, replace
from datetime import date, datetime, time, timedelta
from fractions import Fraction as F
from itertools import product
from statistics import mean

import adaptive_risk as risk
from aegis import NY
from capital_scan import HOLD, NAMES, running, screen
import pair_study
import risk_rehearsal as rr
from screening import build_report
import sessions

VERSION = "generated.recovering-account.v1"
KINDS = ("bar", "halt", "real", "first", "identity")
MODES = ("hold", "agree")                                   # What to do while two histories are possible: buy nothing, or only what fits both.
MOST = 8                                                    # More possible histories than this, and nothing new is bought in either mode.
SCREEN, TREND, SIZING = 100, 220, 61                        # Closes that the scan, the market trend and the risk engine look back on.


@dataclass(frozen=True)
class Fact:
    """bar: five whole numbers, in cents and shares. halt: no trading that day. real: this large move is a true price.
    first: (setup, "stop" or "target"), which of the two came first. identity: (issuer, sector) from that session on."""
    kind: str
    security: str
    session: date
    value: tuple
    source: str
    available: datetime

    def __post_init__(self):
        risk.label(self.security, self.source)
        rr.require(self.kind in KINDS and type(self.value) is tuple and self.session in sessions.DAY_SET, "Unknown kind of fact")
        rr.require(rr.utc(self.available), "A fact needs a time in UTC")
        numbers = len(self.value) == 5 and all(type(x) is int for x in self.value)
        texts = len(self.value) == 2 and all(type(x) is str for x in self.value)
        rr.require(numbers if self.kind in ("bar", "real") else self.value == () if self.kind == "halt" else texts, "Malformed fact")
        if self.kind == "first":
            rr.require(self.value[1] in ("stop", "target"), "Say whether the stop or the target came first")
        if self.kind == "identity":
            risk.canonical(self.value[0]), risk.canonical(self.value[1])
        else:
            rr.require(self.available >= sessions.close(self.session), "Known before the session ended")


class Evidence:
    """Everything that was ever learned. Facts are added and never replaced."""
    def __init__(self, facts=()):
        self.facts, self._at = [], {}
        for f in facts:
            self.add(f)

    @staticmethod
    def about(fact):
        """The question that it answers."""
        return "price" if fact.kind in ("bar", "halt") else fact.kind, fact.security, fact.session, fact.value[0] if fact.kind == "first" else None

    def knows(self, fact):
        return fact.available in self._at.get(self.about(fact), ())

    def add(self, fact):
        rr.require(type(fact) is Fact and not self.knows(fact), "Two answers for one question at one moment")
        self._at.setdefault(self.about(fact), {})[fact.available] = fact
        self.facts.append(fact)

    def latest(self, kind, moment, last):
        """{(security, session[, setup]): newest fact known at `moment`} for sessions up to `last`."""
        out = {}
        for (k, name, day, key), known in self._at.items():
            if k == kind and day <= last:
                times = [t for t in known if t <= moment]
                if times:
                    out[(name, day, key) if key else (name, day)] = known[max(times)]
        return out


class View:
    """What was known at one moment, about sessions up to `last`. A price is `ok`, or the reason why it cannot be used."""
    def __init__(self, evidence, moment, last, names=NAMES):
        self.moment, self.last, self.names = moment, last, tuple(names)
        prices, real = evidence.latest("price", moment, last), evidence.latest("real", moment, last)
        self.first = {k[2]: f.value[1] for k, f in evidence.latest("first", moment, last).items()}
        self.bars, self.why = {}, {}
        for name in self.names:
            days = sorted(d for n, d in prices if n == name)
            if not days:
                continue
            before = None
            for day in sessions.DAYS[sessions.DAYS.index(days[0]):sessions.DAYS.index(last)+1]:
                fact = prices.get((name, day))
                if fact is None:
                    self.why[name, day] = "missing price"
                elif fact.kind == "halt":
                    self.why[name, day] = "halted"
                else:
                    o, h, l, c, v = fact.value
                    if min(fact.value) <= 0 or not l <= min(o, c) <= max(o, c) <= h:
                        self.why[name, day] = "contradictory price"
                    elif before and 4*max(abs(x-before) for x in (o, h, l, c)) >= before and ((name, day) not in real or real[name, day].value != fact.value):
                        self.why[name, day] = "unchecked move of 25%"
                    else:
                        self.bars[name, day], before = fact.value, c       # The next day is held against the last price that could be used.
        self._who = {}
        for (name, day), f in sorted(evidence.latest("identity", moment, last).items(), key=lambda x: x[0][1]):
            self._who[name] = f.value, f.source                             # The latest effective one wins.

    def bar(self, name, day):
        x = self.bars.get((name, day))
        return x and rr.Bar(name, *(F(v, 100) for v in x[:4]), x[4])

    def problem(self, name, day):
        return None if (name, day) in self.bars else self.why.get((name, day), "missing price")

    def hole(self, name, day, count):
        """The first session of the last `count` whose price cannot be used, or None."""
        i = sessions.DAYS.index(day)
        return next((d for d in sessions.DAYS[max(0, i-count+1):i+1] if (name, d) not in self.bars), None)

    def close_before(self, name, day):
        i = bisect_right(sessions.DAYS, day)-1
        while (name, sessions.DAYS[i]) not in self.bars:
            i -= 1
        return F(self.bars[name, sessions.DAYS[i]][3], 100)

    def who(self, name):
        """(issuer, sector), or None when nobody knows or two facts disagree."""
        mine = self._who.get(name)
        if not mine:
            return None
        issuer, sector = map(risk.canonical, mine[0])
        if any(risk.canonical(x[0]) == issuer and risk.canonical(x[1]) != sector for x, _ in self._who.values()):
            return None
        return mine[0]


def decided_at(day):
    return sessions.close(day)+sessions.BUFFER+timedelta(minutes=5)


def opened_at(day):
    return datetime.combine(day, time(9, 30), NY).astimezone(sessions.close(day).tzinfo)


def after(day, n=1):
    return sessions.DAYS[sessions.DAYS.index(day)+n]


def census(view, day, now, earlier, *, relax_volume=False):
    """(market trend or None, one row for every name). A name with a bad price is unknown on its own and stops no other.

    earlier = [(session, rows)] exactly as they were saved on the last evenings.
    """
    i, out, whole = sessions.DAYS.index(day), {}, []
    for k in view.names:
        if hole := view.hole(k, day, SCREEN):
            out[k] = dict(security=k, action="unknown", reasons=[f"{view.problem(k, hole)} on {hole}"])
        elif any(4*abs(view.bars[k, b][0]-view.bars[k, a][3]) >= view.bars[k, a][3] for a, b in zip(sessions.DAYS[i-20:i], sessions.DAYS[i-19:i+1])):
            out[k] = dict(security=k, action="unknown", reasons=["opening gap of 25% within the screen"])
        else:
            whole.append(k)
    rows = lambda k, n: [[str(d), *view.bars[k, d]] for d in sessions.DAYS[i-n+1:i+1]]
    trend = None if view.hole("SPY", day, TREND) else pair_study.regime([b[4] for b in rows("SPY", TREND)])
    if not whole:
        return trend, [out[k] for k in sorted(out)]
    started = sessions.close(day)+sessions.BUFFER
    record = dict(schema=1, source="market-history", started=started.isoformat(), symbols=whole, bars={k: rows(k, SCREEN) for k in whole}, errors={})
    if trend is None or "SPY" not in whole:
        hole = view.hole("SPY", day, TREND)
        for r in build_report(1, record, now, day)["rows"]:
            out[r["symbol"]] = dict(security=r["symbol"], action="filtered", reasons=r["reasons"]) if r["reasons"] else dict(
                security=r["symbol"], action="unknown", reasons=["no market trend: SPY "+(f"{view.problem('SPY', hole)} on {hole}" if hole else "cannot be screened")])
        return None, [out[k] for k in sorted(out)]
    for r in screen(record, day, now, relax_volume=relax_volume):
        name = r["security"]
        for status in ("enter", r["action"]) if r["action"] in ("enter", "abstain") else ():
            old = next(((d, x) for d, past in reversed(earlier) for x in past if x["security"] == name and x["action"] == status), None)
            if old and open_plan(view, day, *old):
                r = dict(r, action="occupied", reasons=["earlier "+status+" plan still open"])
                break
        else:
            if r["action"] in ("enter", "abstain"):
                r = dict(r, decided=now, hold=HOLD, regime=trend)
        out[name] = r
    return trend, [out[k] for k in sorted(out)]


def open_plan(view, day, session, row):
    """Is this earlier plan still open after today's close? The same answer as in the strict scan. Only for a share without a hole in its screen."""
    days = sessions.DAYS[sessions.DAYS.index(session):sessions.DAYS.index(day)+1]
    if len(days) > HOLD:
        return False
    return running(row, [[str(d), *view.bars[row["security"], d]] for d in days], len(days)-1, 0)


@dataclass(frozen=True)
class World:
    """One possible history of the account, after one close."""
    cash: F                                                 # Settled for the next opening.
    settling: F                                             # Sold today. Counts as money, and cannot pay for tonight's reservations.
    circuit: risk.Circuit
    held: tuple = ()                                        # ((plan, shares, entry price, fee paid, first session), ...)
    outcomes: tuple = ()
    history: tuple = ()                                     # ((trend, mean result of one day), ...)
    fees: F = F(0)
    choices: tuple = ()                                     # ((setup, "stop" or "target"), ...) where nobody knows.
    unknown: tuple = ()                                     # ((setup, why), ...). While there are any, `nav` is only a guide.
    paused: tuple = ()
    nav: F = F(0)
    voided: tuple = ()
    exposure: F = F(0)                                      # Share of the money in stocks at the opening.

    def past(self, trend):
        return tuple(x for t, x in self.history if t == trend)


@dataclass(frozen=True)
class Plan:
    """A reservation as it was saved on its evening, with the facts that the opening check needs again."""
    signal: rr.Signal
    limit: int
    setup: risk.Setup
    evidence: tuple                                         # The closed results known then, one tuple for each possible history.


def _marks(view, held, day, field, unknown):
    """The price of each position. The last known one is only a guide, and doubts() then stops new entries."""
    out = {}
    for s, *_ in held:
        bar = view.bar(s.security, day)
        out[s.key] = view.close_before(s.security, day) if bar is None or s.key in unknown else getattr(bar, field)
    return out


def lots(view, held, marks):
    found = []
    for s, q, *_ in held:
        who = view.who(s.security)
        rr.require(who is not None, "No single company and sector for held "+s.security)
        found.append(risk.Lot(*who, q, marks[s.key], s.stop))
    return tuple(found)


def _day(w, view, day, policy, costs, fills, waiting):
    """Every history that one session can make of this one. `fills` = [(plan, shares)] as they were saved, `waiting` = setups whose opening is not known."""
    cash, unknown, voided, fees = w.cash+w.settling, dict(w.unknown), list(w.voided), F(0)
    marks = _marks(view, w.held, day, "opening", unknown)
    opening = cash+sum((q*marks[s.key] for s, q, *_ in w.held), F(0))
    circuit = w.circuit.mark(policy, day, "open", opening)
    held = list(w.held)
    for key in waiting:
        unknown.setdefault(key, "opening not known")
    for s, q in fills:
        bar = view.bar(s.security, day)
        if bar is None and view.problem(s.security, day) != "halted":
            unknown[s.key] = "fill rests on a price that is no longer accepted"
        elif bar is None or not s.low <= bar.opening <= s.high:
            voided.append(s.key)                             # A corrected opening shows that this entry never happened.
        else:
            fee = policy.fee(q*bar.opening, costs)
            cash, fees = cash-q*bar.opening-fee, fees+fee
            held.append((s, q, bar.opening, fee, day))
    inside = sum((q*(marks[s.key] if s.key in marks else entry) for s, q, entry, *_ in held), F(0))
    choices, stay = [], []
    for lot in held:
        s, q, entry, paid, first = lot
        bar, age = view.bar(s.security, day), sessions.DAYS.index(day)-sessions.DAYS.index(first)+1
        if s.key in unknown:
            stay.append(lot)
        elif bar is None:
            stay.append(lot)
            if view.problem(s.security, day) != "halted":
                unknown[s.key] = f"{view.problem(s.security, day)} on {day}"
        else:
            ends = {end: rr.exit_at(s, bar, min(age, s.hold), end) for end in ("stop", "target")}
            if ends["stop"] == ends["target"]:
                stay.append(lot) if ends["stop"] is None else choices.append([(lot, *ends["stop"], None)])
            elif s.key in view.first:
                price, _ = ends[view.first[s.key]]
                choices.append([(lot, price, view.first[s.key]+" (shown to be first)", None)])
            else:
                choices.append([(lot, *ends[end], end) for end in ("stop", "target")])
    out = []
    for ends in product(*choices):
        sold, paid_now, done, results = F(0), fees, [], {}
        for (s, q, entry, paid, first), price, reason, choice in ends:
            fee = policy.fee(q*price, costs)
            net = q*(price-entry)-paid-fee
            sold, paid_now = sold+q*price-fee, paid_now+fee
            done.append(dict(key=s.key, security=s.security, shares=q, entered=first, entry=entry, day=day, exit=price, reason=reason, buy_fee=paid, sell_fee=fee, net=net, regime=s.regime))
            results.setdefault(s.regime, []).append(F(net, q*entry))
        marks = _marks(view, stay, day, "close", unknown)
        nav = cash+sold+sum((q*marks[s.key] for s, q, *_ in stay), F(0))
        hits = tuple(k for k, line, cap in (("daily", circuit.close, 4), ("weekly", circuit.week, 5)) if nav <= line*(1-policy.caps[cap]*risk.BP))
        ended = circuit.mark(policy, day, "close", nav)
        paused = ended.locked
        if ended.weekly and day.isocalendar()[:2] == after(day).isocalendar()[:2]:
            paused += ("weekly",)
        if policy.carry_close:
            paused += tuple(k for k in hits if k not in paused)
        out.append(replace(w, cash=cash, settling=sold, circuit=ended, held=tuple(stay), outcomes=w.outcomes+tuple(done), history=w.history+tuple((t, mean(v)) for t, v in results.items()),
                           fees=w.fees+paid_now, choices=w.choices+tuple((e[0][0].key, e[3]) for e in ends if e[3]), unknown=tuple(unknown.items()), paused=paused, nav=nav, voided=tuple(voided),
                           exposure=F(inside, opening) if opening > 0 else F(0)))
    return out


def worlds(view, first, last, capital, policy, costs, fills=None, waiting=None):
    """Every possible history from the first evening to the close of `last`, from what `view` knows and the entries that were saved.

    fills = {session: [(signal, shares)]}, waiting = {session: [setup]}. The number of shares of a saved entry never changes.
    """
    rr.require(isinstance(policy, risk.Revised), "The single account needs the revised risk rules")
    found = [World(F(capital), F(0), risk.Circuit.start(capital), nav=F(capital))]
    for day in sessions.DAYS[sessions.DAYS.index(first):sessions.DAYS.index(last)+1]:
        found = [x for w in found for x in _day(w, view, day, policy, costs, (fills or {}).get(day, ()), (waiting or {}).get(day, ()))]
        rr.require(len(found) <= 256, "More than 256 possible histories. Settle an exit first")
    return found


def doubts(view, found, day, trend, mode):
    """Why nothing new may be bought tonight. Each reason names what would settle it."""
    out = [f"{key}: {why}" for key, why in sorted({x for w in found for x in w.unknown})]
    out += sorted({f"{s.key}: no price today, {view.problem(s.security, day)}" for w in found for s, *_ in w.held if s.key not in dict(w.unknown) and view.bar(s.security, day) is None})
    out += sorted({f"{s.key}: no single company and sector for {s.security}" for w in found for s, *_ in w.held if view.who(s.security) is None})
    if trend is None:
        out.append("no market trend")
    if any(w.cash < 0 or w.nav <= 0 for w in found):
        out.append("a correction leaves less than nothing in one possible history")
    if len(found) > (1 if mode == "hold" else MOST):
        out.append(f"{len(found)} possible histories: "+", ".join(sorted({k for w in found for k, _ in w.choices})))
    return out


def agree(policy, books, setups, peaks, evidence, ceiling=None):
    """([decision], [book]) with one number of shares that keeps every limit in every possible history."""
    while True:
        got = [risk.reserve(policy, b, s, peak=p, evidence=e, ceiling=ceiling) for b, s, p, e in zip(books, setups, peaks, evidence, strict=True)]
        least = min(d["shares"] for d, _ in got)
        if not least:
            return [d if not d["shares"] else dict(d, shares=0, state="restricted", planned=F(0), after=d["before"], reasons=("another possible history",)) for d, _ in got], list(books)
        if all(d["shares"] == least for d, _ in got):
            return [d for d, _ in got], [b for _, b in got]
        ceiling = least


def reserve(view, found, day, signals, policy, order=None):
    """({setup: (plan or None, why not or the decisions)}, books after). Nothing is bought with money that one possible history does not have."""
    marks = [_marks(view, w.held, day, "close", dict(w.unknown)) for w in found]
    books = [risk.Budget(w.nav, w.cash, lots(view, w.held, m), w.paused) for w, m in zip(found, marks)]
    i, plans = sessions.DAYS.index(day), {}
    window = sessions.DAYS[i-SIZING+1:i+1]
    bars = [{k: view.bar(k, d) for k in view.names if (k, d) in view.bars} for d in window]
    peers = {s.security for w in found for s, *_ in w.held}
    for s in order(signals) if order else sorted(signals, key=lambda s: (s.decided, s.security, s.key)):
        who = view.who(s.security)
        if who is None or view.hole(s.security, day, SIZING):
            plans[s.key] = None, "no single company and sector" if who is None else "no complete history"
            continue
        asset = rr.Asset(s.security, *who, window[0], view.moment, "evidence")
        known = peers if not any(view.hole(k, day, SIZING) for k in peers) else ()      # Without a history for each of them the correlation is unknown, and unknown halves the size.
        setup = rr.trailing(bars, SIZING-1, asset, s, known)
        past = [w.past(s.regime) for w in found]
        made, books = agree(policy, books, [setup]*len(found), [w.circuit.peak for w in found], past)
        if q := made[0]["shares"]:
            peers.add(s.security)
        plans[s.key] = Plan(s, q, setup, tuple(past)), made
    return plans, books


def fill(view, now, found, before, plans, policy, mode):
    """{setup: (shares, status, opening)} for the plans of the evening `before`, or None for a setup that cannot be decided yet.

    `view` and `found` hold what was known just before the opening. `now` only adds the prices of the day itself.
    """
    day = after(before)
    stopped = bool(doubts(view, found, before, "known", mode))
    held = {s.security for w in found for s, *_ in w.held}
    stopped |= any(now.problem(k, day) == "halted" for k in held)
    blind = any(now.bar(k, day) is None for k in held)
    books, peaks = [], []
    for w in found if not stopped and not blind else ():
        marks = _marks(now, w.held, day, "opening", ())
        cash = w.cash+w.settling
        value = cash+sum((q*marks[s.key] for s, q, *_ in w.held), F(0))
        circuit = w.circuit.mark(policy, day, "open", value)
        books.append(risk.Budget(min(circuit.close, value), cash, lots(view, w.held, marks), circuit.reasons()))
        peaks.append(circuit.peak)
    out = {}
    for p in plans:
        s, bar = p.signal, now.bar(p.signal.security, day)
        price = bar and bar.opening
        if now.problem(s.security, day) == "halted":
            out[s.key] = 0, "halted", None
        elif bar is None:
            out[s.key] = None if p.limit else (0, "nothing reserved", None)
        elif not s.low <= price <= s.high:
            out[s.key] = 0, "no entry", price
        elif not p.limit:
            out[s.key] = 0, "nothing reserved", price
        elif stopped:
            out[s.key] = 0, "withheld", price
        elif blind:
            out[s.key] = None                                # The money at this opening is not known yet.
        else:
            made, _ = agree(policy, books, [replace(p.setup, low=price, high=price)]*len(books), peaks, [w.past(s.regime) for w in found], p.limit)
            q = made[0]["shares"]
            out[s.key] = q, "entered" if q else made[0]["state"], price
        if p.limit:                                          # A slot stays taken for the whole opening, also after a gap.
            lot = risk.Lot(p.setup.issuer, p.setup.sector, p.limit, p.setup.high, s.stop, True)
            books = [replace(b, lots=b.lots+(lot,)) for b in books]
    return out


class Account:
    """The account as a list of events. An evening is calculated from the events before it and from nothing else, so it can always be calculated again."""
    def __init__(self, capital=10000, policy=None, costs=1, mode="hold", names=NAMES, *, relax_volume=False, order=None):
        policy = policy or risk.revised("balanced", carry_close=True)
        rr.require(isinstance(policy, risk.Revised) and mode in MODES and costs in (1, 2), "Unknown risk rules, mode or costs")
        risk.Circuit.start(capital)
        self.capital, self.policy, self.costs, self.mode, self.names = capital, policy, costs, mode, tuple(names)
        self.relax_volume, self.order = relax_volume, order
        self.evidence, self.events = Evidence(), [dict(kind="start", version=VERSION, capital=capital, policy=policy.identity, costs=costs, mode=mode, names=self.names, relax_volume=relax_volume)]
        self.first = self.last = self.moment = None
        self.plans, self.fills, self.open, self.rows = {}, {}, {}, []

    def learn(self, facts):
        """Save what was learned, with the time at which this account learned it. Nothing can be slipped in before a decision that is already saved."""
        facts = list(facts)
        rr.require(facts and all(type(f) is Fact and (self.moment is None or f.available > self.moment) for f in facts), "A fact needs a time after the last saved evening")
        rr.require(not any(self.evidence.knows(f) for f in facts), "Two answers for one question at one moment")
        Evidence(facts)                                       # All of them or none.
        for f in facts:
            self.evidence.add(f)
        self.events.append(dict(kind="facts", facts=facts))

    def _next(self, day):
        rr.require(day in sessions.DAY_SET and (self.last is None or day == after(self.last)), "Every session needs its own record, in order")

    def miss(self, day, reason):
        """No decision was made that evening. Open positions and reservations go on."""
        self._next(day)
        rr.require(self.first is not None, "The first record is a decision")
        risk.label(reason)
        self.last, self.moment = day, decided_at(day)
        self.rows.append((day, []))
        self.events.append(dict(kind="missed", session=day, reason=reason))

    def state(self, view, last):
        waiting = {after(d): keys for d, keys in self.open.items() if keys and after(d) <= last}
        return worlds(view, self.first or last, last, self.capital, self.policy, self.costs, self.fills, waiting)

    def _openings(self, now, day):
        """Settle every opening up to today that can be settled. What is settled is never changed."""
        out = []
        for before in [d for d, keys in self.open.items() if keys and after(d) <= day]:
            opening, view = after(before), View(self.evidence, opened_at(after(before)), before, self.names)
            keys = self.open[before]
            earlier = Account.__new__(Account)               # The state just before that opening, without what was settled for it since.
            earlier.__dict__.update(self.__dict__, open={d: k for d, k in self.open.items() if d < before}, fills={d: f for d, f in self.fills.items() if d < opening})
            got = fill(view, now, earlier.state(view, before), before, self.plans[before], self.policy, self.mode)
            for p in self.plans[before]:
                key = p.signal.key
                if key in keys and got[key] is not None:
                    q, status, price = got[key]
                    self.open[before] = self.open[before]-{key}
                    if q:
                        self.fills.setdefault(opening, []).append((p.signal, q))
                    out.append(dict(key=key, security=p.signal.security, session=opening, shares=q, status=status, opening=price, reserved=p.limit, late=opening != day))
        return out

    def evening(self, day, given=None):
        """Settle the openings, look at every name, reserve what is safe, and save the whole evening. `given` = (trend, rows) from a journal."""
        self._next(day)
        now = decided_at(day)
        view = View(self.evidence, now, day, self.names)
        previous = next((e for e in reversed(self.events) if e["kind"] == "evening"), None)
        self.first = self.first or day
        restated = None
        if previous:
            again = self.state(view, previous["session"])    # Yesterday, with today's knowledge.
            if again != previous["worlds"]:
                restated = dict(session=previous["session"], before=sorted({w.nav for w in previous["worlds"]}), after=sorted({w.nav for w in again}), voided=sorted({k for w in again for k in w.voided}-{k for w in previous["worlds"] for k in w.voided}))
        openings = self._openings(view, day)
        found = self.state(view, day)
        trend, rows = given or census(view, day, now, self.rows[-HOLD:], relax_volume=self.relax_volume)
        rr.require(sorted(r["security"] for r in rows) == sorted(self.names), "Every name needs one row")
        why, signals = doubts(view, found, day, trend, self.mode), []
        for r in rows:
            if r["action"] == "enter" and r["side"] == "long":
                signals.append(rr.Signal(r["key"], r["security"], r["decided"], r["low"], r["high"], r["stop"], r["target"], r["hold"], r["score"], r["regime"]))
        plans, books = ({}, None) if why else reserve(view, found, day, signals, self.policy, self.order)
        lines = []
        for r in rows:
            plan, made = plans.get(r.get("key"), (None, None))
            line = dict(r, instruction="unknown" if r["action"] == "unknown" else "pass" if r["action"] != "enter" else "short research only" if r["side"] == "short" else "withheld")
            if line["instruction"] == "withheld":
                line.update(withheld=why or [made]) if plan is None else line.update(instruction="reserve" if plan.limit else "no capacity" if made[0]["state"] == "restricted" else made[0]["state"], shares=plan.limit, decisions=made, setup=plan.setup)
            lines.append(line)
        self.plans[day] = [plans[s.key][0] for s in sorted(signals, key=lambda s: (s.decided, s.security, s.key)) if plans.get(s.key, (None,))[0]]
        self.open[day] = {p.signal.key for p in self.plans[day]}
        self.rows.append((day, rows))
        self.last, self.moment = day, now
        self.events.append(dict(kind="evening", session=day, decided=now, trend=trend, rows=lines, openings=openings, worlds=found, doubts=why, restated=restated,
                                given=given is not None))
        return self.events[-1]


def bars_of(prices, names=NAMES):
    """Plain facts for made-up prices, each known at the end of its own session."""
    return [Fact("bar", k, d, tuple(row[1:]), "invented", sessions.close(d)+sessions.BUFFER) for k in names for row in prices[k] for d in [date.fromisoformat(row[0])]]

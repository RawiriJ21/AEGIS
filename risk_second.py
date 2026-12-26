"""A second calculation of the risk engine, written from PAPER_RISK_LIMITS.md, ADAPTIVE_RISK.md and RISK_REHEARSAL.md. For checking only.

It shares no arithmetic with adaptive_risk.py or risk_rehearsal.py, and finds every size by trying one share after another.
With `v2` in the settings it follows the corrected rules of RISK_REVIEW.md, and without it the first version, unchanged.
"""
from datetime import date, timedelta
from fractions import Fraction as F
from math import ceil, sqrt
import random
import unicodedata

import risk_rehearsal as rr                                  # For its input types only.
import sessions

LIMITS = dict(conservative=(25, 100, 500, 1500, 100, 200, 500, 400), balanced=(50, 200, 1000, 2500, 200, 400, 1000, 800), aggressive=(100, 400, 1500, 3500, 300, 600, 1500, 1200), dynamic=(100, 400, 1500, 3500, 300, 600, 1000, 1200))


def bp(x):
    return F(x, 10000)


def leg(p, value, times=2):
    """One side of a trade: half the spread, slippage, and the larger of the ticket minimum and the commission."""
    return times*(value*(bp(p["spread"])/2+bp(p["slippage"]))+max(F(p["minimum"]), value*bp(p["commission"]))) if value else F(0)


def name(text):
    """One name whatever its capitals, width or spaces. A word that says nobody knows is refused."""
    plain = " ".join(unicodedata.normalize("NFKC", text).lower().split())
    if not any(c.isalnum() for c in plain) or "".join(filter(str.isalnum, plain)) in ("unknown", "other", "none", "na", "null", "missing", "unclassified", "unassigned", "unavailable", "notavailable", "unspecified", "tbd"):
        raise ValueError("Nobody knows this name")
    return plain


def same(p, a, b):
    return name(a) == name(b) if p.get("v2") else a == b


def record(p, evidence):
    """The quarter brake. In the corrected rules it is a switch: on by a sum that is not positive, off only by a day of profit with a positive sum."""
    if not p.get("v2"):
        return F(1, 4) if len(evidence) >= 8 and sum(evidence[-20:]) <= 0 else F(1, 2)
    strict = False
    for n in range(8, len(evidence)+1):
        total = sum(evidence[max(0, n-20):n])
        strict = True if total <= 0 else False if evidence[n-1] > 0 else strict
    return F(1, 4) if strict else F(1, 2)


def brakes(p, book, s, peak, evidence):
    vol = min(F(1), F(200, s["vol"])) if s["vol"] else F(1, 2)
    fall = max(F(0), 1-(1-F(book["equity"])/peak)/bp(p["caps"][6]))
    past = record(p, evidence)
    near = F(1) if not book["lots"] else F(1, 2) if s["corr"] is None else 1-F(max(0, s["corr"]), 20000)
    return dict(fixed=F(1), volatility=vol, drawdown=fall, evidence=past, adaptive=past*min(vol, fall, dict(rising=F(1), mixed=F(3, 4), falling=F(1, 2))[s["regime"]], F(s["score"], 100), near))[p["method"]]


def broken(q, p, book, s, peak, evidence):
    """Every limit that q shares would break."""
    e, caps, lots = F(book["equity"]), p["caps"], book["lots"]
    high, low, stop = (F(s[k]) for k in ("high", "low", "stop"))
    worth, costs = (lambda x: x["q"]*x["mark"]), (lambda x: leg(p, x["q"]*x["mark"]) if x["pending"] else F(0))
    risk = sum((max(F(0), x["q"]*(x["mark"]-x["stop"]))+costs(x)+leg(p, x["q"]*x["stop"]) for x in lots), F(0))
    shock = sum((worth(x)/5+costs(x)+leg(p, worth(x)*F(4, 5)) for x in lots), F(0))
    taken = sum(((worth(x) if x["pending"] else 0)+costs(x)+leg(p, x["q"]*x["stop"]) for x in lots), F(0))
    value, both = q*high, leg(p, q*high)+leg(p, q*stop)
    loss = q*(high-stop)+both
    checks = dict(trade=loss > e*bp(caps[0])*F(p["scale"])*brakes(p, book, s, peak, evidence), open=risk+loss > e*bp(caps[1]), issuer=value > e*bp(caps[2]),
                  sector=sum(worth(x) for x in lots if same(p, x["sector"], s["sector"]))+value > e*bp(caps[3]), gross=sum(map(worth, lots))+value > e,
                  shock=shock+value/5+leg(p, value)+leg(p, value*F(4, 5)) > e*bp(caps[7]), cash=taken+value+both > book["cash"], liquidity=value > s["volume"]/1000,
                  floor=q*(low-stop) < 3*(leg(p, q*low)+leg(p, q*stop)))
    return {k for k, wrong in checks.items() if wrong}


def shares(p, book, s, peak, evidence=(), ceiling=None):
    """The largest number of shares that breaks nothing."""
    lots, caps, sums = book["lots"], p["caps"], {}
    for x in lots:
        for key in (("issuer", x["issuer"]), ("sector", x["sector"])):
            sums[key] = sums.get(key, 0)+x["q"]*x["mark"]
    if book["paused"] or not s["volume"] or any(x["mark"] <= x["stop"] or same(p, x["issuer"], s["issuer"]) for x in lots) or not p.get("v2") and any(v > book["equity"]*bp(caps[2 if kind == "issuer" else 3]) for (kind, _), v in sums.items()):
        return 0
    best = q = 0
    while ceiling is None or q < ceiling:
        q += 1
        wrong = broken(q, p, book, s, peak, evidence)
        if wrong-{"floor"}:
            break
        best = best if wrong else q
    return best


def monday(day):
    return day-timedelta(days=day.weekday())


class Pauses:
    """Kept from the plain list of closes, without any state that a restart could lose."""
    def __init__(self, caps, capital):
        self.caps, self.capital, self.closes, self.weeks, self.locked = caps, F(capital), [], set(), False

    def look(self, day, value):
        last = self.closes[-1][1] if self.closes else self.capital
        week = next((v for d, v in reversed(self.closes) if monday(d) < monday(day)), self.capital)
        if value <= week*(1-bp(self.caps[5])):
            self.weeks.add(monday(day))
        self.locked |= value <= self.peak()*(1-bp(self.caps[6]))
        return value <= last*(1-bp(self.caps[4]))

    def peak(self):
        return max([self.capital, *(v for _, v in self.closes)])


def _spread(x):
    m = sum(x)/len(x)
    return sqrt(sum((a-m)**2 for a in x)/(len(x)-1))


def _together(x, y):
    a, b = sum(x)/len(x), sum(y)/len(y)
    return sum((p-a)*(q-b) for p, q in zip(x, y))/sqrt(sum((p-a)**2 for p in x)*sum((q-b)**2 for q in y))


def account(tape, p, capital, times):
    """({day: (equity, settled cash, (daily, weekly, drawdown))}, {setup: (reserved, bought)})."""
    who, bars = {a.security: a for a in tape.assets}, [{b.security: b for b in d.bars} for d in tape.days]
    cash, own, waiting, past, days, sizes = F(capital), {}, [], {}, {}, {}
    pauses = Pauses(p["caps"], capital)
    lot = lambda s, q, mark, pending=False: dict(issuer=who[s.security].issuer, sector=who[s.security].sector, q=q, mark=mark, stop=s.stop, pending=pending)
    for i in range(60, len(tape.days)):
        day, last = tape.days[i].day, pauses.closes[-1][1] if pauses.closes else F(capital)
        lots = [lot(s, q, bars[i][s.security].opening) for s, q, *_ in own.values()]
        value = cash+sum(x["q"]*x["mark"] for x in lots)
        hit = pauses.look(day, value)
        book = dict(equity=min(value, last), cash=cash, lots=lots, paused=hit or pauses.locked or monday(day) in pauses.weeks)
        left = cash
        for s, setup, known, limit in waiting:
            x, q = bars[i][s.security].opening, 0
            if limit:
                q = shares(p, book, dict(setup, low=x, high=x), pauses.peak(), known, limit) if s.low <= x <= s.high else 0
                book = dict(book, lots=[*book["lots"], lot(s, limit, s.high, True)])
            if q:
                left -= q*x+leg(p, q*x, times)
                own[s.key] = (s, q, x, i)
            sizes[s.key] = limit, q
        cash, sold, ended = left, F(0), {}
        for key, (s, q, entry, first) in list(own.items()):
            b = bars[i][s.security]
            both = b.low <= s.stop < b.opening < s.target <= b.high
            price = b.opening if b.opening <= s.stop else s.stop if both and p.get("end") == "stop" else s.target if max(b.opening, b.high) >= s.target else s.stop if b.low <= s.stop else b.close if i-first+1 == s.hold else None
            if price is not None:
                sold += q*price-leg(p, q*price, times)
                ended.setdefault(s.regime, []).append((q*(price-entry)-leg(p, q*price, times)-leg(p, q*entry, times))/(q*entry))
                del own[key]
        for regime, values in ended.items():
            past.setdefault(regime, []).append(sum(values)/len(values))
        lots = [lot(s, q, bars[i][s.security].close) for s, q, *_ in own.values()]
        value = cash+sold+sum(x["q"]*x["mark"] for x in lots)
        before = next((v for d, v in reversed(pauses.closes) if monday(d) < monday(day)), F(capital))
        ended = pauses.look(day, value)
        carried = bool(p.get("carry")) and (ended or value <= before*(1-bp(p["caps"][5])))
        hit |= ended
        pauses.closes.append((day, value))
        week = monday(day) in pauses.weeks
        days[day] = value, cash, (hit, week, pauses.locked)
        book, peers, waiting = dict(equity=value, cash=cash, lots=lots, paused=pauses.locked or carried or week and i+1 < len(bars) and monday(tape.days[i+1].day) == monday(day)), {s.security for s, *_ in own.values()}, []
        for s in sorted(tape.days[i].signals, key=lambda s: (s.decided, s.security, s.key)):
            b = [bars[j][s.security] for j in range(i-60, i+1)]
            moves = lambda name: [float(bars[j][name].close/bars[j-1][name].close-1) for j in range(i-59, i+1)]
            ranges = sum(max(y.high, x.close)-min(y.low, x.close) for x, y in zip(b[-15:], b[-14:]))/14/b[-1].close
            money = sorted(x.volume*x.close for x in b[1:])
            series = [moves(k) for k in [s.security,*sorted(peers)]]
            corr = None
            if peers and all(len(set(x)) > 1 for x in series):
                corr = min(10000,ceil(10000*max(_together(series[0],x) for x in series[1:])))
            setup = dict(issuer=who[s.security].issuer, sector=who[s.security].sector, low=s.low, high=s.high, stop=s.stop, score=s.score, regime=s.regime, volume=(money[29]+money[30])/2,
                         vol=ceil(10000*max(_spread(moves(s.security)[-20:]), float(ranges))), corr=corr)
            known = tuple(past.get(s.regime, ()))
            q = shares(p, book, setup, pauses.peak(), known)
            waiting.append((s, setup, known, q))
            if q:
                peers.add(s.security)
                book = dict(book, lots=[*book["lots"], lot(s, q, s.high, True)])
        cash += sold
    return days, sizes


def market(seed, count=45, drift=0.0, wild=0.008, own=0.015, gap=0.0, rate=0.5, names=8, both=False):
    """An invented tape. Two securities share one issuer. Setups whose stop and target would be touched on one day are left out, unless `both`, since the first version refuses them."""
    r, first = random.Random(seed), sessions.DAYS.index(date(2024, 1, 3))
    calendar, cents = sessions.DAYS[first:first+60+count], lambda x: F(round(x*100), 100)
    issuer = {f"S{k}": "I0" if k < 2 else f"I{k}" for k in range(names)}
    assets = tuple(rr.Asset(s, x, "XYZ"[int(x[1:]) % 3], calendar[0], sessions.close(calendar[0]), "invented") for s, x in issuer.items())
    last, rows = {s: r.uniform(8, 220) for s in issuer}, []
    for _ in calendar:
        common, bars = r.gauss(drift, wild), {}
        for s in issuer:
            opening = last[s]*(1+r.gauss(0, 0.006)+(r.choice((-1, 1))*gap if gap and r.random() < 0.02 else 0))
            close = opening*(1+common+r.gauss(0, own))
            o, h, l, c = map(cents, (opening, max(opening, close)*(1+abs(r.gauss(0, 0.004))), min(opening, close)*(1-abs(r.gauss(0, 0.004))), close))
            bars[s], last[s] = rr.Bar(s, o, max(o, h, c), min(o, l, c), c, r.choice((20_000, 300_000, 5_000_000))), float(c)
        rows.append(bars)
    days = []
    for i, day in enumerate(calendar):
        found = []
        for s in issuer if 60 <= i < len(rows)-6 else ():
            if r.random() > rate/2:
                continue
            c, hold = float(rows[i][s].close), r.randint(1, 5)
            low, high = cents(c*0.988), cents(c*1.012)
            stop, target = cents(float(low)*(1-r.uniform(0.008, 0.06))), cents(float(high)*(1+r.uniform(0.01, 0.08)))
            if stop < low and high < target and (both or not any(rows[k][s].low <= stop and rows[k][s].high >= target for k in range(i+1, i+1+hold))):
                found.append(rr.Signal(f"{i}-{s}", s, sessions.close(day)+timedelta(minutes=r.randint(0, 300)), low, high, stop, target, hold, r.choice((50, 70, 85, 100)), r.choice(("rising", "mixed", "falling"))))
        r.shuffle(found)
        days.append(rr.Day(day, tuple(rows[i].values()), tuple(found)))
    return rr.Tape("invented", assets, tuple(days))

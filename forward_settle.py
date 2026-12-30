"""What one frozen plan came to: the first of two calculations, and the tougher views beside it. No decision reads any of this.

A path is walked session by session with the frozen fill rules: the regular opening inside the zone, then the target, the invalidation or the
fifth close. Costs, borrowing and SPY come after that, each once. `forward_check` works the same result out again in another way.
"""
from fractions import Fraction

import forward_rules as rules
from forward_prices import CLOSE, HIGH, LOW, OPEN

FILL = "assumed at the regular opening. No order was in the auction"
TEN = Fraction(1, 1000)                                      # Ten more basis points for each hurried fill, in the tougher view.
UNKNOWN, NO_ENTRY, TRADED, STILL_OPEN = "unknown", "no entry", "traded", "open"


def _cents(x):
    return Fraction(x)


def walk(plan, path, *, trust=False, strict=False):
    """The path of one plan through these sessions, on prices alone. `path` comes from `View.path`, and may stop before the last session.

    `trust`  a second look at an unknown result: a jump of 25% counts as real when no notice explains it, and a split is converted by its ratio
    `strict` a target must be passed by a cent, and of two touched levels the bad one came first
    """
    sign, factor = 1 if plan["side"] == "long" else -1, Fraction(1)
    stop, target = _cents(plan["stop"]), _cents(plan["target"])
    past, reached = (lambda x: sign*(x-stop) <= 0), (lambda x: sign*(x-target) >= 0)
    before, entry, out = _cents(plan["close"]), None, dict(state=STILL_OPEN, reason=None, doubt=None, closes=[], dividends=[], halts=[])
    unknown = lambda why, **more: dict(out, state=UNKNOWN, reason=why, doubt="participation" if entry is None else "payoff", entry=entry, **more)
    for n, row in enumerate(path, 1):
        day = row["day"]
        if row["why"]:
            return unknown(f"{day} · {row['why']}", cause="missing")
        if row["block"]:
            if not (trust and row["ratio"]):
                return unknown(f"{day} · {row['block']}", cause="action")
            factor *= row["ratio"]
        o, h, l, c = (x*factor for x in row["bar"][:4])
        jump = abs(o-before)*4 >= before
        if jump and not trust:
            return unknown(f"{day} · The opening moved by at least 25%. Check for a corporate action", cause="jump")
        if jump and factor != 1:
            return unknown(f"{day} · The prices do not fit the split", cause="action")
        if row["halt"]:
            out["halts"].append(str(day))
        if n == 1:
            out["gap_bp"] = 10000*(o-before)/before
            if not _cents(plan["entry_low"]) <= o <= _cents(plan["entry_high"]):
                return dict(out, state=NO_ENTRY, reason=f"Opened {'above' if o > plan['entry_high'] else 'below'} the entry zone", opened=o)
            entry = out["entry"] = o
        else:
            out["closes"].append((before, (day-path[n-2]["day"]).days))        # A night held, for the borrowing.
            out["dividends"].append(None if row["dividend"] is None else row["dividend"]*100*factor)
        done = lambda how, at, moment: dict(out, state=TRADED, exit=at, how=how, exited=day, moment=moment, sessions=n)
        if n > 1 and past(o):
            return done("opened past the invalidation", o, "open")
        if n > 1 and reached(o):
            return done("opened past the target", target, "open")              # The order rests at the target. A better price is not assumed.
        bad, good = l if sign > 0 else h, h if sign > 0 else l
        touched = reached(good-sign) if strict else reached(good)
        if past(bad) and touched and not strict:
            nights, paid = list(out["closes"]), list(out["dividends"])
            return dict(unknown(f"{day} · The invalidation and the target were both touched. The order is not known", cause="both"), closes=nights, dividends=paid, either=(stop, target), exited=day, moment="during", sessions=n)
        if past(bad):
            return done("invalidation", stop, "during")
        if touched:
            return done("target", target, "during")
        if n == plan["hold"]:
            return done("fifth close", c, "close")
        before = c
    return dict(out, entry=entry, last=before, seen=len(path))


def money(plan, w, at, costs=rules.COSTS, borrow=rules.BORROW, times=1, worse=Fraction(0)):
    """Everything that one filled trade earned and cost, in basis points of its entry value."""
    entry, sign, bp = w["entry"], 1 if plan["side"] == "long" else -1, lambda x: 10000*x/w["entry"]
    gross = sign*(at-entry)
    spread = times*(entry+at)*Fraction(costs["spread_bps"], 20000)
    slippage = times*(entry+at)*Fraction(costs["slippage_bps"], 10000)+worse
    lending = sum(c*days for c, days in w["closes"])*Fraction(str(borrow))/365 if sign < 0 else Fraction(0)
    net = gross-spread-slippage-lending
    risk = _cents(plan["entry_high"]-plan["stop"] if sign > 0 else plan["stop"]-plan["entry_low"])
    paid = None if None in w["dividends"] else sum(w["dividends"], Fraction(0))
    return dict(gross_bp=bp(gross), spread_bp=bp(spread), slippage_bp=bp(slippage), borrow_bp=bp(lending), net_bp=bp(net), r=net/risk,
                dividend_bp=None if paid is None else sign*bp(paid), net_with_dividends_bp=None if paid is None else bp(net+sign*paid))


def market(spy, w, first):
    """SPY over the same time, in bp: from the same opening to the same exit. During a day only the close is known. None when a price is missing."""
    bars = {row["day"]: row["bar"] for row in spy}
    start, end = bars.get(first), bars.get(w["exited"])
    if not start or not end or any(row["ratio"] or row["block"] for row in spy if first < row["day"] <= w["exited"]):
        return None
    return 10000*Fraction((end[OPEN] if w["moment"] == "open" else end[CLOSE])-start[OPEN], start[OPEN])


def plain(x):
    """Exact fractions as numbers with six decimals, for the journal."""
    if isinstance(x, Fraction):
        return float(round(x, 6))
    if isinstance(x, dict):
        return {k: plain(v) for k, v in x.items()}
    return [plain(v) for v in x] if isinstance(x, (list, tuple)) else str(x) if hasattr(x, "isoformat") else x


def first(plan, path, spy):
    """The result as the frozen experiment defines it. Unknown stays unknown, with its reason, its limits and what the prices suggest."""
    w = walk(plan, path)
    out = dict(result=w["state"], reason=w["reason"], entry=w.get("entry"), exit=w.get("exit"), side=plan["side"], gap_bp=w.get("gap_bp"), fill=FILL if w.get("entry") is not None else None, halts=w["halts"])
    if w["state"] == NO_ENTRY:
        return plain(dict(out, opened=w["opened"]))
    if w["state"] == UNKNOWN:
        out.update(doubt=w["doubt"], cause=w["cause"], limits=None, indicated=None)
        if w["cause"] == "both":
            out["limits"] = sorted(money(plan, w, at)["net_bp"] for at in w["either"])
        elif w["cause"] in ("jump", "action") and (again := walk(plan, path, trust=True))["state"] == TRADED:
            out["indicated"] = dict(net_bp=money(plan, again, again["exit"])["net_bp"], r=money(plan, again, again["exit"])["r"], how=again["how"], basis="a real move" if w["cause"] == "jump" else "converted by the split ratio")
        return plain(out)
    if w["state"] != TRADED:
        raise ValueError("The trade is not over yet")
    m, spy_bp = money(plan, w, w["exit"]), market(spy, w, path[0]["day"])
    sign = 1 if plan["side"] == "long" else -1
    return plain(dict(out, how=w["how"], entered=path[0]["day"], exited=w["exited"], moment=w["moment"], sessions=w["sessions"], **m, spy_bp=spy_bp, beyond_spy_bp=None if spy_bp is None else m["net_bp"]-sign*spy_bp))


def tougher(plan, path):
    """The same trade under harder assumptions. Reports only. None where a view cannot be worked out."""
    w, short = walk(plan, path), plan["side"] == "short"
    if w["state"] not in (TRADED, UNKNOWN) or w.get("entry") is None:
        return None
    if w["state"] == TRADED:
        views = dict(doubled_costs=money(plan, w, w["exit"], times=2)["net_bp"], dividends=money(plan, w, w["exit"])["net_with_dividends_bp"])
        for rate in ("0.10", "0.30"):
            views[f"borrow_{rate[2:]}"] = money(plan, w, w["exit"], borrow=rate)["net_bp"]
    else:
        views = dict.fromkeys(("doubled_costs", "dividends", "borrow_10", "borrow_30"))
    hard = walk(plan, path, strict=True)
    if hard["state"] == TRADED:                              # Only a resting target order is filled at its own price.
        hurried = hard["entry"]*TEN+(0 if hard["how"] in ("target", "opened past the target") else hard["exit"]*TEN)
        views["harder_fills"] = money(plan, hard, hard["exit"], worse=hurried)["net_bp"]
    else:
        views["harder_fills"] = None
    return plain(dict(views, borrow_shown=False if short else None))


def open_now(plan, path):
    """(state, details) of a plan up to the last session given. For the daily page, and to know which securities are taken."""
    w = walk(plan, path)
    if w["state"] != STILL_OPEN or w.get("entry") is None:
        return w["state"], w
    at = w["last"]
    return STILL_OPEN, dict(w, **money(plan, w, at), at=at, left=plan["hold"]-w["seen"])

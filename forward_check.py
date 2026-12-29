"""The second calculation of every trade, written apart from the first. It reads the saved batches itself and follows the cash.

Nothing is imported from `forward_settle`, `forward_prices`, `payoffs` or the shadow programs, and the assumptions are typed again below. The first
calculation walks the sessions one by one and adds up fractions. This one makes a table of the first day of every kind of event, takes the
earliest, and then counts the dollars that would leave and enter an account for one share.
"""
from datetime import date, datetime
from decimal import Decimal, ROUND_HALF_UP, localcontext

import sessions

HALF_SPREAD, SLIPPAGE, LENDING = Decimal("0.0002"), Decimal("0.0003"), Decimal("0.03")
NEAR = 2e-6                                                  # Both are rounded to six decimals of a basis point.
NEVER = 99
MONEY = ("gross_bp", "spread_bp", "slippage_bp", "borrow_bp", "net_bp", "r", "dividend_bp", "net_with_dividends_bp", "spy_bp", "beyond_spy_bp")
FACTS = ("result", "entry", "exit", "side", "how", "entered", "exited", "sessions")
ENDS, SPLITS = ("ending", "other"), "split"


def _dollars(text):
    return Decimal(text).quantize(Decimal("0.01"), ROUND_HALF_UP)


def _read(batches, name, sources):
    """{day: (open, high, low, close)} in dollars, without any day that a source contradicted. Both price sources are read in the order they came."""
    seen, bad = {sources["prices"]: {}, sources["second"]: {}}, set()
    for b in batches:
        if b["kind"] != "prices" or (row := b["rows"].get(name)) is None:
            continue
        try:
            bar = tuple(_dollars(x) for x in row[:4])
            fine = len(row) == 5 and isinstance(row[4], int) and row[4] > 0 and 0 < bar[2] <= min(bar[0], bar[3]) and max(bar[0], bar[3]) <= bar[1]
        except (ArithmeticError, TypeError, ValueError):
            fine = False
        if fine:
            for other in [seen[b["provider"]].setdefault(b["session"], bar), *(s[b["session"]] for s in seen.values() if b["session"] in s)]:
                if any(1000*abs(x-y) > min(x, y) for x, y in zip(other, bar)):
                    bad.add(b["session"])
    return {d: v for d, v in seen[sources["prices"]].items() if d not in bad}


def _notices(batches, name, days, sources):
    """({day: kinds that end the comparison}, {day: dividend in dollars, None if unclear}, days that nobody checked)."""
    wanted = [p for p in (sources["actions"], sources["actions_second"]) if p]
    stop, paid, unchecked = {}, {}, set()
    for day in days:
        finished, views = sessions.close(date.fromisoformat(day)), []
        for p in wanted:
            asked = [b for b in batches if b["kind"] == "actions" and b["provider"] == p and name in b["securities"] and b["first"] <= day <= b["last"]]
            if not any(datetime.fromisoformat(b["received"]) >= finished for b in asked):
                unchecked.add(day)
            for b in asked:
                views.append((p, [r for r in b["rows"] if r["security_id"] == name and r["ex"] == day]))
        for r in (r for _, rows in views for r in rows):
            if r["kind"] in (*ENDS, SPLITS):
                stop[day] = r["kind"]
        cash = [(p, sorted(Decimal(r["amount"]) for r in rows if r["kind"] == "cash dividend")) for p, rows in views]
        if any(c for _, c in cash):
            # A notice may appear late. Once it was there, every later answer of the same source must repeat it, and the sources must agree.
            clear = True
            for p in wanted:
                mine = [c for q, c in cash if q == p]
                begun = next((i for i, c in enumerate(mine) if c), len(mine))
                clear = clear and all(c == mine[begun] for c in mine[begun:]) and (begun < len(mine) or not mine)
            finals = {tuple(c) for _, c in cash if c}
            paid[day] = sum(next(iter(finals)), Decimal(0)) if clear and len(finals) == 1 else None
    return stop, paid, unchecked


def _first(tests):
    return next((i for i, hit in enumerate(tests) if hit), NEVER)


def second(plan, batches, sources):
    """The same facts and money as the first calculation gives, or only its result when that is unknown or not entered."""
    with localcontext() as ctx:
        ctx.prec = 50
        return _second(plan, batches, sources)


def _second(plan, batches, sources):
    start = sessions.DAYS.index(date.fromisoformat(plan["session"]))+1
    days, name, short = [str(d) for d in sessions.DAYS[start:start+plan["hold"]]], plan["security_id"], plan["side"] == "short"
    bars, (stop_days, paid, unchecked) = _read(batches, name, sources), _notices(batches, name, days, sources)
    level = {k: Decimal(plan[k])/100 for k in ("stop", "target", "entry_low", "entry_high", "close")}
    known = [bars.get(d) for d in days]
    earlier = [level["close"], *(b[3] if b else None for b in known)]
    below = lambda x, y: x >= y if short else x <= y          # On the losing side of a level.
    beyond = lambda x, y: x <= y if short else x >= y
    losing, winning = (1, 2) if short else (2, 1)
    # The first day of each kind of event. A day that is missing cannot have any other.
    events = dict(blind=_first(b is None or d in stop_days or d in unchecked for b, d in zip(known, days)),
                  jump=_first(b is not None and e is not None and abs(b[0]/e-1) >= Decimal("0.25") for b, e in zip(known, earlier)),
                  loss_open=_first(i and b is not None and below(b[0], level["stop"]) for i, b in enumerate(known)), win_open=_first(i and b is not None and beyond(b[0], level["target"]) for i, b in enumerate(known)),
                  loss=_first(b is not None and below(b[losing], level["stop"]) for b in known), win=_first(b is not None and beyond(b[winning], level["target"]) for b in known))
    doubt = min(events["blind"], events["jump"])
    base = dict(result="unknown", side=plan["side"], entry=None, exit=None)
    if doubt == 0:
        return base
    begin = known[0][0]
    if not level["entry_low"] <= begin <= level["entry_high"]:
        return dict(base, result="no entry")
    base["entry"] = float(begin*100)
    end = min(events["loss"], events["win"], events["loss_open"], events["win_open"], len(days)-1)
    if doubt <= end:
        return base
    last = known[end]
    if events["loss_open"] == end:
        how, price, moment = "opened past the invalidation", last[0], "open"
    elif events["win_open"] == end:
        how, price, moment = "opened past the target", level["target"], "open"
    elif events["loss"] == events["win"] == end:
        return base
    elif events["loss"] == end:
        how, price, moment = "invalidation", level["stop"], "during"
    elif events["win"] == end:
        how, price, moment = "target", level["target"], "during"
    else:
        how, price, moment = "fifth close", last[3], "close"
    # The cash of one share, first without any cost and then with each cost taken from it.
    out, back = (price, begin) if short else (begin, price)
    clean = back-out
    spread, slip = (begin+price)*HALF_SPREAD, (begin+price)*SLIPPAGE
    lending = Decimal(0)
    if short:
        lending = sum((known[i-1][3]*LENDING*(date.fromisoformat(days[i])-date.fromisoformat(days[i-1])).days/Decimal(365) for i in range(1, end+1)), Decimal(0))
    kept = back-out-spread-slip-lending
    risk = level["stop"]-level["entry_low"] if short else level["entry_high"]-level["stop"]
    owed = [paid.get(d, Decimal(0)) for d in days[1:end+1]]
    cash = None if None in owed else sum(owed, Decimal(0))*(-1 if short else 1)
    bp = lambda x: None if x is None else float((x/begin*10000).quantize(Decimal("0.000001"), ROUND_HALF_UP))
    index = _read(batches, "SPY", sources)
    blocked, _, dark = _notices(batches, "SPY", days[1:end+1], sources)
    move = None
    if index.get(days[0]) and index.get(days[end]) and not blocked and not dark:
        move = (index[days[end]][0 if moment == "open" else 3]/index[days[0]][0]-1)*10000
    net = kept/begin*10000
    return dict(base, result="traded", exit=float(price*100), how=how, entered=days[0], exited=days[end], sessions=end+1, gross_bp=bp(clean), spread_bp=bp(spread), slippage_bp=bp(slip), borrow_bp=bp(lending), net_bp=bp(kept), r=float((kept/risk).quantize(Decimal("0.000001"), ROUND_HALF_UP)),
                dividend_bp=bp(cash), net_with_dividends_bp=None if cash is None else bp(kept+cash), spy_bp=None if move is None else float(move), beyond_spy_bp=None if move is None else float(net+move if short else net-move))


def differences(one, two):
    """[(field, first, second)] wherever the two calculations do not say the same. Empty means that the result may be used."""
    out = [[k, one.get(k), two.get(k)] for k in FACTS if one.get(k) != two.get(k)]
    if one["result"] == two["result"] == "traded":
        for k in MONEY:
            a, b = one[k], two[k]
            if (a is None) != (b is None) or a is not None and abs(a-b) > NEAR:
                out.append([k, a, b])
        # Every cost once: what was earned, less the three costs, is what is left.
        if abs(one["gross_bp"]-one["spread_bp"]-one["slippage_bp"]-one["borrow_bp"]-one["net_bp"]) > 5e-6:
            out.append(["sum of the parts", one["gross_bp"], one["net_bp"]])
    return out

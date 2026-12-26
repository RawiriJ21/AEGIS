"""A second calculation of one result of the sizing study, from the prices and the bought shares alone. For checking a future runner only.

It knows no engine and no sizing method, starts nothing, and opens no study year. See SIZING_CALIBRATION.md.
"""
from fractions import Fraction as F
from math import isfinite

WARMUP, CAPITAL = 60, F(10_000)
NAMES = ("method", "fixed", "smaller", "lent one", "lent two")
LEG = F(5, 10_000)                                           # Half of 4 bp spread and 3 bp slippage.
ROUGH = F(25, 1000)                                          # An opening this far from the last closes is a rough one.


def leave(rows, i, s, end):
    """(session, price, whether a stop did it) for a share bought at opening i."""
    for n in range(i, i+s.hold):
        b = rows[n][s.security]
        if b.opening <= s.stop:
            return n, b.opening, True
        if b.opening >= s.target:
            return n, s.target, False
        if b.low <= s.stop and (end == "stop first" or b.high < s.target):
            return n, s.stop, True
        if b.high >= s.target:
            return n, s.target, False
    return i+s.hold-1, rows[i+s.hold-1][s.security].close, False


def rough(rows, i):
    """Whether the average share opens more than 2.5% away from its last close."""
    moves = [rows[i][k].opening/rows[i-1][k].close-1 for k in rows[i]]
    return abs(sum(moves)/len(moves)) > ROUGH


def leg(value, case, hard):
    if case == "normal":
        return value*LEG
    if case == "doubled":
        return value*LEG*2
    if case != "stressed":
        raise ValueError("Unknown cost")
    return max(F(1), value*LEG*(5 if hard else 2))


def account(tape, bought, case, end, caps=(1000, 2500)):
    """One account from {setup key: shares}. Refuses what no account could have done."""
    if case not in ("normal", "doubled", "stressed"):
        raise ValueError("Unknown cost")
    rows, who = [{b.security: b for b in d.bars} for d in tape.days], {a.security: a for a in tape.assets}
    setups = {s.key: (i, s) for i, d in enumerate(tape.days) for s in d.signals}
    enter, quit_, trades, fees = {}, {}, {}, F(0)
    if end not in ("stop first", "target first") or set(bought) - set(setups):
        raise ValueError("Unknown exit order or setup")
    for key, q in bought.items():
        i, s = setups[key]
        price = rows[i+1][s.security].opening
        if type(q) is not int or q < 1 or not s.low <= price <= s.high:
            raise ValueError("Bought outside its zone, or not in whole shares")
        last, out, stopped = leave(rows, i+1, s, end)
        # Only a target at the opening price can be a non-stop opening fill.
        # A timeout at the close may print the same price as the open.
        target_at_open = out == s.target == rows[last][s.security].opening
        paid = leg(q*price, case, rough(rows, i+1))
        given = leg(q*out, case, stopped or (target_at_open and rough(rows, last)))
        enter.setdefault(i+1, []).append((key, s, q, q*price+paid))
        quit_.setdefault(last, []).append((key, q*out-given))
        trades[key], fees = (q, q*(out-price)-paid-given), fees+paid+given
    cash, own, values, used, broken = CAPITAL, {}, [CAPITAL], [], 0
    for i in range(WARMUP, len(tape.days)):
        before = cash+sum(q*rows[i][s.security].opening for s, q in own.values())      # As in the engine: at the opening, before anything is bought.
        for key, s, q, cost in enter.get(i, ()):
            if any(who[x.security].issuer == who[s.security].issuer for x, _ in own.values()):
                raise ValueError("One company twice")
            cash, own[key] = cash-cost, (s, q)
        if cash < 0:
            raise ValueError("More money spent than there was")
        parts = [(who[s.security], q*rows[i][s.security].opening) for s, q in own.values()]
        used.append(sum(v for _, v in parts)/before)
        groups = {}
        for a, v in parts:
            for name, cap in (("company "+a.issuer, caps[0]), ("sector "+a.sector, caps[1])):
                groups[name] = groups.get(name, (0,))[0]+v, cap
        broken += any(v > before*cap/10_000 for v, cap in groups.values())
        back = F(0)
        for key, money in quit_.get(i, ()):
            back += money
            del own[key]
        values.append(cash+back+sum(q*rows[i][s.security].close for s, q in own.values()))
        cash += back                                         # It buys nothing before the next opening.
    if own or values[-1]-CAPITAL != sum(net for _, net in trades.values()):
        raise ValueError("The trades do not explain the money")
    high, fall, start, under = CAPITAL, F(0), F(0), 0
    for v in values[1:]:
        high = max(high, v)
        fall, start, under = max(fall, 1-v/high), max(start, (high-v)/CAPITAL), under+(v < high)
    moves = sorted(b/a-1 for a, b in zip(values, values[1:]))
    worst = moves[:-(-len(moves)//20)]                       # The worst 5% of sessions, rounded up.
    return dict(net=(values[-1]/CAPITAL-1)*10_000, fall=fall*10_000, fall_start=start*10_000, used=sum(used)/len(used), tail=sum(worst)/len(worst)*10_000, days_under=under, breaches=broken, fees=fees, trades=len(trades), each=trades)


def cell(tape, accounts, case, end):
    """All numbers of one year that the decision rule reads, from the bought shares of the five accounts."""
    if set(accounts) != set(NAMES):
        raise ValueError("Five accounts, complete")
    a = {k: account(tape, v, case, end) for k, v in accounts.items()}
    avoided = missed = added = F(0)
    for key in a["fixed"]["each"].keys() | a["method"]["each"].keys():
        (q, x), (n, y) = a["fixed"]["each"].get(key, (0, F(0))), a["method"]["each"].get(key, (0, F(0)))
        if n > q:
            added += y-x
        elif y > x:
            avoided += y-x
        else:
            missed += x-y
    m, s = a["method"], a["smaller"]
    return dict(method=m["net"], fixed=a["fixed"]["net"], smaller=s["net"], avoided=avoided, missed=missed, added=added, fall=m["fall"], fall_smaller=s["fall"], used=m["used"], used_smaller=s["used"],
                timing=(a["lent one"]["fall"], a["lent two"]["fall"]), **{k: (m[k], s[k]) for k in ("fall_start", "tail", "days_under", "breaches", "fees", "trades")})


def differences(row, tape, accounts, case, end):
    """Every number of a runner's year that this calculation does not confirm, to a millionth of a basis point."""
    mine, out = cell(tape, accounts, case, end), {}
    for name, value in mine.items():
        pairs = list(zip(value, row[name], strict=True)) if type(value) is tuple else [(value, row[name])]
        if any(type(b) not in (int, float, F) or not isfinite(b) or abs(float(a)-float(b)) > 1e-6 for a, b in pairs):
            out[name] = value, row[name]
    return out

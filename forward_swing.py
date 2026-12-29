"""The frozen strategy `swing.daily.v1` on the forward view: one verdict for every company, from what was saved before the next opening.

Every score, level and limit comes from the frozen files. This adapter only hands them the prices, and applies the same frozen order as
`swing_adapter`: parked setups, invalidated setups, one trade for each security, then the two limits. The market label for reports is worked
out apart from the decisions and never reaches them.
"""
from archive import History
import forward_rules as rules
import forward_settle
import sessions
from swing.levels import cents
from swing.report import build_swing
import swing_adapter

NO_SETUP, INELIGIBLE, UNKNOWN = "no setup", "not eligible", "unknown"
KINDS = (NO_SETUP, INELIGIBLE, UNKNOWN)
UNSEEN = swing_adapter.UNSEEN


class Daily(History):
    """Checked bars in the shape that the frozen screen reads. The security ID stands where the screen expects a ticker."""
    def __init__(self, started, series, errors):
        names = sorted([*series, *errors])
        dict.__init__(self, symbols=names, errors=errors, started=started.isoformat())
        self.universe = {n: "ETF" if n == rules.BENCHMARK else "stock" for n in names}
        self.name, self.series = "forward-daily", series
        self.dates = {n: tuple(b.session for b in bars) for n, bars in series.items()}


def record(view, members, day, started):
    """The daily record of one session. A company without usable prices keeps its place, with the reason."""
    series, errors = {}, {}
    for name in (rules.BENCHMARK, *(m["security_id"] for m in members)):
        bars, why = view.history(name, day)
        if bars:
            series[name] = bars
        else:
            errors[name] = "".join(c if c.isprintable() else " " for c in why or "no prices")[:120]
    return Daily(started, series, errors)


def running(plan, view, day):
    """Does this earlier plan still take the place of its security after today's close? After a break in the data it does, until its last possible exit."""
    first = rules.index(plan["session"])+1
    days = [d for d in sessions.DAYS[first:first+plan["hold"]] if d <= day]
    if not days or len(days) == plan["hold"]:
        return not days
    state, w = forward_settle.open_now(plan, view.path(plan["security_id"], days))
    return state == forward_settle.STILL_OPEN or state == forward_settle.UNKNOWN and w["cause"] != "both"


def identity(run, session, name, side):
    return rules.digest([rules.EXPERIMENT, run, session, name, side])[:20]


def verdicts(view, members, day, started, now, earlier, run):
    """(plans, passed, SPY as the score sees it). `earlier` holds the plans of the last sessions, exactly as they were frozen."""
    daily, iso = record(view, members, day, started), str(day)
    docs = {side: build_swing(1, daily, now, min_rr=rules.FROZEN["min_rr"], direction=side) for side in ("long", "short")}
    if any(doc["session"] != iso for doc in docs.values()):
        raise ValueError("The frozen screen looked at another session")
    found, spy = {side: {r["symbol"]: r for r in doc["rows"]} for side, doc in docs.items()}, docs["long"]["regime"]
    busy = {}
    for plan in earlier:
        if running(plan, view, day):
            busy.setdefault(plan["security_id"], {})[plan["action"]] = plan["session"]
    plans, passed = [], {}
    for m in members:
        name = m["security_id"]
        rows = {side: found[side][name] for side in found}
        states, ranked = {r["state"] for r in rows.values()}, [side for side, r in rows.items() if r["state"] == "ranked"]
        if not ranked:
            kind = UNKNOWN if states & UNSEEN else INELIGIBLE if "filtered" in states else NO_SETUP
            passed[name] = [kind, "; ".join(dict.fromkeys(f"{side.capitalize()}: {', '.join(r['reasons'])}" if kind == NO_SETUP else ", ".join(r["reasons"]) for side, r in rows.items()))[:500]]
            continue
        if len(ranked) > 1:
            passed[name] = [UNKNOWN, "A long and a short setup on one day. That should not be possible"]
            continue
        side, r = ranked[0], rows[ranked[0]]
        levels, entry = r["levels"], r["entry"]
        if levels["setup"] in rules.FROZEN["parked"]:
            passed[name] = [INELIGIBLE, "Breakout setup. Breakouts are parked"]
            continue
        if entry["group"] == "invalidated":
            passed[name] = [NO_SETUP, "The close is already beyond the invalidation"]
            continue
        failed = [text for wrong, text in ((r["score"] < rules.FROZEN["min_score"], f"Score below {rules.FROZEN['min_score']}"), (not entry["passes_min_rr"], f"Target 1 below {rules.FROZEN['min_rr']}R")) if wrong]
        held = busy.get(name, {})
        if "enter" in held:
            passed[name] = [INELIGIBLE, f"Already in a trade from the signal of {held['enter']}"]
            continue
        if failed and "abstain" in held:
            passed[name] = [INELIGIBLE, f"The skipped setup of {held['abstain']} is still running"]
            continue
        c = {k: cents(levels[k]) for k in ("close", "entry_low", "entry_high", "invalidation", "target1", "target2", "atr")}
        plans.append(dict(id=identity(run, iso, name, side), security_id=name, session=iso, side=side, action="abstain" if failed else "enter", why=" and ".join(failed) or "Passed every rule", score=r["score"], components=r["components"], setup=levels["setup"],
                          close=c["close"], entry_low=c["entry_low"], entry_high=c["entry_high"], stop=c["invalidation"], target=c["target1"], target2=c["target2"], atr=c["atr"], reward_risk=levels["reward_risk"], hold=rules.HOLD,
                          cautions=r["cautions"], turnover_usd=turnover(daily.series[name]), spy=spy))
    return plans, passed, spy


def turnover(bars):
    """The mean daily turnover of the 20 sessions before, in whole dollars. For the reports on concentration only."""
    seen = bars[-21:-1]
    return sum(b.close*b.volume for b in seen)//(100*len(seen))


def decide(view, members, day, started, now, earlier, run):
    """Everything one session decides. The label is added at the end, and nothing above it can read it."""
    plans, passed, spy = verdicts(view, members, day, started, now, earlier, run)
    return dict(session=str(day), plans=plans, passed=passed, spy=spy, label=rules.label(day, view.closes(rules.BENCHMARK, day)), decided=now.isoformat())

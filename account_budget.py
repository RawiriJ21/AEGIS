"""One budget for the whole account, over every strategy's own limit. DESIGN ONLY. Nothing imports this file and no number in it is chosen. See ACCOUNT_BUDGET.md.

Each increase of risk gets the smallest amount that any limit allows. The budget never sells anything.
PYTHONPATH=. python3.13 -B account_budget.py --table
PYTHONPATH=. python3.13 -B account_budget.py --practice 8        # invented prices, open seeds, two to three minutes
"""
import argparse
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, replace
from fractions import Fraction as F
from statistics import fmean, stdev
import sys

import account_limits as al
import adaptive_risk as risk
import momentum_parts as mp
import one_account as oa
import profile_overlay as po

VERSION, STATUS = "aegis.account-budget.design1", "DESIGN. Not connected to any account, no budget chosen, nothing approved"
STALE = 1                                                    # Months that a carried vote may be old before it stops allowing purchases of momentum.


@dataclass(frozen=True)
class Shock:
    """One morning without a way out: every long opens `fall` lower and every short opens `jump` higher."""
    fall: F
    jump: F = F(0)

    def __post_init__(self):
        if type(self.fall) is not F or type(self.jump) is not F or not 0 <= self.fall < 1 or self.jump < 0:
            raise ValueError("Use exact fractions, a fall below 100% and any nonnegative jump")


SHOCK = Shock(F(1, 5), F(1, 5))                              # The one that limits. Longs and shorts go wrong together, so a short never pays for a long.
SHOWN = {"all 20% lower, shorts no help": Shock(F(1, 5)), "longs 20% lower, shorts 20% higher": SHOCK, "all 35% lower, shorts no help": Shock(F(35, 100)),
         "shorts double": Shock(F(0), F(1)), "shorts triple": Shock(F(0), F(2))}      # The others are shown beside it. They limit nothing.


@dataclass(frozen=True)
class Budget:
    stress: F                                                # Part of the account that the shock may cost, everything closed at doubled costs.
    shock: Shock = SHOCK

    def __post_init__(self):
        if type(self.stress) is not F or not 0 < self.stress <= 1 or type(self.shock) is not Shock:
            raise ValueError("A budget is an exact part of the account, and a shock")
        if self.shock != SHOCK:
            raise ValueError("Only the joint 20% shock can authorise risk. Other scenarios are for reporting")


def _rate(policy, moved):
    """Costs of closing one dollar after its price moved, doubled. Only costs in proportion to the money can be planned like this."""
    if policy.minimum:
        raise ValueError("The budget needs costs in proportion to the money")
    return policy.fee(moved, 2)


def loss(policy, longs, shorts, shock=SHOCK):
    """USD that the shock costs. Nothing is set against anything else."""
    risk.exact(longs, shorts)
    return longs*(shock.fall+_rate(policy, 1-shock.fall))+shorts*(shock.jump+_rate(policy, 1+shock.jump))


def room(budget, policy, equity, longs, shorts, side="long"):
    """USD of new longs or shorts for which the budget has room, their buying costs included. `equity` is the lower of the last close and now."""
    risk.exact(equity)
    if side not in ("long", "short"):
        raise ValueError("Long or short")
    each = loss(policy, F(side == "long"), F(side == "short"), budget.shock)+policy.fee(F(1), 2)
    return max(F(0), budget.stress*equity-loss(policy, longs, shorts, budget.shock))/each


def _smallest(limits):
    """(the smallest amount, the names of the limits that stand there)"""
    least = min(limits.values())
    return least, tuple(sorted(k for k, v in limits.items() if v == least))


def spendable(held, cash):
    """Money that a new position may use. A short needs its own value set aside, and what its sale brought in is not ours to spend."""
    risk.exact(cash)
    return max(F(0), min(F(cash), held.worth-held.core-held.longs-held.shorts))


def _equity(held, close):
    if close is None:
        return held.worth
    risk.exact(close)
    return min(close, held.worth)


def swing(budget, profile, decision, held, cash, policy, side="long", equity=None):
    """(USD that new swing trades may still use, which limits stand there). Four limits, and the tightest decides."""
    po._check(profile, decision)
    equity = _equity(held, equity)
    own = min(policy.caps[7], risk.CAPS[profile.name][7])    # The limits of a bolder profile never apply to a more careful one.
    left = max(F(0), own*risk.BP*equity-loss(policy, held.longs, held.shorts, budget.shock))
    kept = (profile.most-decision.target)*held.worth
    return _smallest({
        "cash": max(F(0), spendable(held, cash)-kept)/(1+policy.fee(F(1), 2)),
        "swing limit": left/(loss(policy, F(side == "long"), F(side == "short"), budget.shock)+policy.fee(F(1), 2)),
        "account budget": room(budget, policy, equity, held.core+held.longs, held.shorts, side)})


def momentum(budget, profile, decision, held, cash, policy, age=0, equity=None):
    """(USD that momentum may be worth after its monthly trades, which limits stand there).

    The profile's own target may be lower than what is held. That is the ordinary monthly trade. The budget only ever stops an increase.
    `age`: months since the votes were counted. A vote that is too old allows no increase.
    """
    po._check(profile, decision)
    if type(age) is not int or age < 0 or bool(age) != decision.carried:
        raise ValueError("A carried decision needs its age in months, and only that one has an age")
    equity = _equity(held, equity)
    up = {"cash": held.core+spendable(held, cash)/(1+policy.fee(F(1), 2)), "account budget": held.core+room(budget, policy, equity, held.core+held.longs, held.shorts)}
    # Only named profiles have a momentum allocation. A tighter policy
    # can restrict additions without imposing an extra sale.
    if policy.profile in po.MOST:
        other = po.Profile(policy.profile, profile.dynamic)
        if other.most < profile.most:
            ceiling = po.decide(other, decision.votes).target*held.worth
            up["policy profile"] = max(held.core, ceiling)
    if age > STALE:
        up["old votes"] = held.core
    return _smallest(dict(up, profile=decision.target*held.worth))


def fits(stress, swings=F(0), policy=None, shock=SHOCK):
    """The largest momentum part whose shock, together with `swings` points kept for swing trades, stays inside `stress`."""
    if type(stress) is not F or type(swings) is not F or not 0 <= swings <= stress:
        raise ValueError("Exact parts of the account, and no more for swings than there is")
    rate = loss(policy or risk.preset("balanced"), F(1), F(0), shock)
    if not rate:
        raise ValueError("A scenario with zero long loss cannot size momentum")
    return min(F(1), (stress-swings)/rate)


# Practice

MATCHED = {"conservative": 12, "balanced": 15, "aggressive": 18}     # What the profile's momentum needs, and about four points for swing trades. Not a choice, only what fits.


def plans(name):
    whole = lambda points, breach: oa.Budget(stress=100*points, breach=breach)
    base = oa.Plan(po.MOST[name])
    return {"profile alone": base, f"with {MATCHED[name]}%": replace(base, budget=whole(MATCHED[name], "hold")), "with 8%": replace(base, budget=whole(8, "hold")),
            "with 8%, sells back": replace(base, budget=whole(8, "reset"))}


def one(job):
    world, seed, count = job
    if type(seed) is not int or seed not in mp.PRACTICE:
        raise ValueError("Practice seeds only")
    data, out = al.prepare(world, seed, count), {}
    for name in po.MOST:
        for k, plan in plans(name).items():
            for costs in (1, 2):
                x = oa.run(*data, risk.revised(name, carry_close=True), replace(plan, costs=costs))
                out[name, k, costs] = dict(mp.measure(x), strain=max(map(float, x["strain"])), trades=len(x["trades"]), last=float(x["strain"][-1]))
    return world, out


def practice(seeds, count):
    found = defaultdict(list)
    with ProcessPoolExecutor(8) as pool:
        for world, x in pool.map(one, [(w, s, count) for w in al.WORLDS for s in mp.PRACTICE[:seeds]]):
            found[world].append(x)
    return dict(found)


def show(found, count):
    print(f"AEGIS · {VERSION}\n{STATUS}\nInvented prices, {count} sessions, swing trades on. Momentum was given something to earn, so only differences between rows mean something.")
    for world, rows in found.items():
        print(f"\n{world} · {len(rows)} markets\n{'':35}{'a year':>8}{'2x costs':>10}{'worst fall':>12}{'worst day':>11}{'most at risk':>14}{'in shares':>11}{'swing trades':>14}")
        for name in po.MOST:
            for k in plans(name):
                m, d = [r[name, k, 1] for r in rows], [r[name, k, 2] for r in rows]
                print(f"{name:13}{k:22}{100*fmean(x['year'] for x in m):+7.1f}%{100*fmean(x['year'] for x in d):+9.1f}%{100*fmean(x['worst'] for x in m):11.1f}%{100*min(x['day'] for x in m):10.1f}%{100*max(x['strain'] for x in m):13.1f}%{100*fmean(x['use'] for x in m):10.0f}%{fmean(x['trades'] for x in m):14.1f}")
            for k in list(plans(name))[1:]:
                for costs in (1, 2):
                    each = [mp.split(r[name, k, costs]["months"], r[name, "profile alone", costs]["months"])["capital"] for r in rows]
                    gaps = [e["difference"] for e in each]
                    print(f"  {k}, {costs}x costs, against the profile alone: "+", ".join(f"{s.replace('_', ' ')} {fmean(e[s] for e in each):.1f}" for s in mp.SIDES)+f", together {fmean(gaps):+.1f} ± {1.96*stdev(gaps)/len(gaps)**.5:.1f}")


def table():
    policy = risk.preset("balanced")
    points = lambda x: f"{100*float(x):.1f}%"
    print(f"AEGIS · {VERSION}\n{STATUS}\n\nWhat a morning costs, in parts of the account\n{'':37}"+"".join(f"{n:>14}" for n in po.MOST))
    for label, longs, shorts in (("momentum alone", 0, 0), ("and swings, 20% long", 20, 0), ("and swings, 10% long and 10% short", 10, 10)):
        print(label)
        for k, s in SHOWN.items():
            if shorts or not s.jump:
                print(f"  {k:35}"+"".join(f"{points(loss(policy, F(po.MOST[n]+longs, 100), F(shorts, 100), s)):>14}" for n in po.MOST))
    print(f"\nLargest momentum part inside a budget\n{'budget':10}"+"".join(f"{f'{p} points for swings':>22}" for p in (0, 2, 4)))
    for b in (8, 10, 12, 15, 18, 20):
        print(f"{b:>5}%    "+"".join(f"{points(fits(F(b, 100), F(p, 100), policy)):>22}" for p in (0, 2, 4)))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--table", action="store_true")
    group.add_argument("--practice", type=int, choices=range(2, 33), metavar="2-32")
    parser.add_argument("--sessions", type=int, default=504, choices=range(63, 901), metavar="63-900")
    args = parser.parse_args(argv)
    if args.table:
        table()
    else:
        show(practice(args.practice, args.sessions), args.sessions)
    return 0


if __name__ == "__main__":
    sys.exit(main())

"""Dynamic as an optional layer inside a risk profile. DESIGN ONLY. Nothing imports this file, and no profile is chosen. See PROFILE_OVERLAY.md.

A profile sets the most that momentum may hold. The layer can only lower it, once a month, by the five averages of S21.
PYTHONPATH=. python3.13 -B profile_overlay.py --table
PYTHONPATH=. python3.13 -B profile_overlay.py --practice 8        # invented prices, open seeds, about a minute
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
from steady_brake import votes as steady

VERSION, STATUS = "aegis.profile-overlay.design1", "DESIGN. Not connected to any account, no profile chosen, nothing approved"
MOST = {"conservative": 40, "balanced": 55, "aggressive": 70}   # Percent of the account in momentum. A PROPOSAL. Rawiri named the sizes, nobody has joined them to the profiles.
VOTES, LEAST = 5, F(1, 3)
CONTROL = F(76, 100)                                            # The same share of each maximum as the fixed comparison of S21. Chosen before, for every profile.
FALL = F(1, 5)


@dataclass(frozen=True)
class Profile:
    name: str
    dynamic: bool = False                                       # Off unless a person switches it on.

    def __post_init__(self):
        if self.name not in MOST or type(self.dynamic) is not bool:
            raise ValueError("Choose conservative, balanced or aggressive, and Dynamic on or off")

    @property
    def most(self):
        return F(MOST[self.name], 100)


def factor(votes):
    """One third for no vote, all of it for five. Never more than one, so nothing that happened before can lift a profile above its maximum."""
    if type(votes) is not int or not 0 <= votes <= VOTES:
        raise ValueError("Zero to five votes")
    return LEAST+(1-LEAST)*F(votes, VOTES)


@dataclass(frozen=True)
class Decision:
    target: F
    votes: int | None                                           # None if the layer is off.
    carried: bool = False                                       # The votes of an earlier month, because this one had no valid decision.


def _check(profile, decision):
    """A decision must be possible under the profile which will use it."""
    if not isinstance(decision, Decision) or type(decision.carried) is not bool or type(decision.target) is not F:
        raise ValueError("Expected an exact profile decision")
    if profile.dynamic:
        expected = profile.most*factor(decision.votes)
    else:
        if decision.votes is not None or decision.carried:
            raise ValueError("A fixed profile cannot carry a vote")
        expected = profile.most
    if decision.target != expected:
        raise ValueError("The saved target does not match the profile and votes")


def decide(profile, votes=None, last=None):
    """The part of the account for momentum at one monthly rebalance. `last` is the decision before. A missing one is carried and marked, never filled in later."""
    if not profile.dynamic:
        return Decision(profile.most, None)
    if votes is None:
        if last is None:
            raise ValueError("No valid decision yet. The layer cannot begin with a guess")
        _check(profile, last)
        return Decision(last.target, last.votes, True)
    return Decision(profile.most*factor(votes), votes)


def control(profile):
    """The fixed account that Dynamic must beat: 76% of the same maximum, every month."""
    return profile.most*CONTROL


def drifted(part, grew, rest=F(0)):
    """What a part has become after its own growth and that of the rest, before anybody trades."""
    return part*(1+grew)/(part*(1+grew)+(1-part)*(1+rest))


@dataclass(frozen=True)
class Holdings:
    """USD at the prices of one moment. Shorts are the value sold, as a positive amount."""
    worth: F
    core: F
    longs: F = F(0)
    shorts: F = F(0)

    def __post_init__(self):
        risk.exact(self.worth, self.core, self.longs, self.shorts)
        if not self.worth:
            raise ValueError("An account needs money")

    @property
    def gross(self):
        return (self.core+self.longs+self.shorts)/self.worth

    @property
    def net(self):
        return (self.core+self.longs-self.shorts)/self.worth


def stress(held, policy, fall=FALL, jump=FALL):
    """Parts of the account, signed, if everything opens `fall` lower, and if only the shorts open `jump` higher. Closing at doubled costs.

    A short earns in the first case only if it falls as well. That is why the second stands beside it and is never set against the first.
    """
    if type(fall) is not F or not 0 <= fall < 1 or type(jump) is not F or jump < 0:
        raise ValueError("Use exact fractions, a fall below 100% and any nonnegative jump")
    each = dict(core=-held.core*fall, longs=-held.longs*fall, shorts=held.shorts*fall)
    each["costs"] = -policy.fee((held.core+held.longs+held.shorts)*(1-fall), 2)
    legs = {k: v/held.worth for k, v in each.items()}
    alone = (-held.shorts*jump-policy.fee(held.shorts*(1+jump), 2))/held.worth
    # If the shorts do not help, their prices stay flat. Cover at that price.
    costs = policy.fee((held.core+held.longs)*(1-fall)+held.shorts, 2)
    return dict(legs, together=sum(legs.values()), without_shorts=legs["core"]+legs["longs"]-costs/held.worth, short_jump=alone)


def swing_room(profile, decision, held, cash, policy, free=True):
    """USD that new swing trades may still buy.

    `free=True`: what the layer took out of momentum stays in cash. Otherwise swing trades could buy with it, and the whole account would be as
    full as before, just when the layer says less. The stress limit of the swing trades (the eighth cap) stays what it is.
    """
    _check(profile, decision)
    risk.exact(cash)
    if type(free) is not bool:
        raise ValueError("An explicit cash reservation flag is required")
    kept = (profile.most-decision.target)*held.worth if free else F(0)
    used = policy_stress(policy, held.longs+held.shorts)
    room = max(F(0), policy.caps[7]*risk.BP*held.worth-used)/policy_stress(policy, F(1))
    return max(F(0), min(cash-kept, room))


def policy_stress(policy, value):
    """A fall of 20% and closing at doubled costs, as `one_account.stressed`."""
    return value/5+policy.fee(value*F(4, 5), 2)


# Practice

def plans(name):
    most = MOST[name]
    return {"fixed": oa.Plan(most, swing=False), "Dynamic": oa.Plan(most, swing=False, brake=steady), "76% of it": oa.Plan(most, swing=False, brake=lambda seen: [float(CONTROL)]*len(seen)),
            "fixed, swing": oa.Plan(most), "Dynamic, swing": oa.Plan(most, brake=steady)}


def one(job):
    world, seed, count = job
    if type(seed) is not int or seed not in mp.PRACTICE:
        raise ValueError("Practice seeds only")
    tape, core, market, dates = al.prepare(world, seed, count)
    shift, out = dates.index(tape.days[0].day), {}
    other, days = al.prepare(world, mp.lender(seed), count)[2:]
    for name in MOST:
        policy = risk.revised(name, carry_close=True)
        every = plans(name)
        every["Lent"] = replace(every["Dynamic"], brake=mp.lent(other, days, shift+59, seed, every["Dynamic"]))
        for k, plan in every.items():
            x = oa.run(tape, core, market, dates, policy, plan)
            m = mp.measure(x)
            navs = [float(v) for v in x["navs"]]
            inside = [sum(q*core[c][shift+60+i][4] for c, q in units.items())/(100*oa.UNIT)/navs[i+1] for i, units in enumerate(x["units"])]
            m.update(core=inside, all=[float(u) for u in x["use"]], strain=max(map(float, x["strain"])), target=[float(oa.part(plan, market, dates, j)) for j in range(shift+59, len(dates)-1) if oa.month_end(dates, j)])
            out[name, k] = m
    return world, out


def practice(seeds, count=mp.SESSIONS):
    found = defaultdict(list)
    with ProcessPoolExecutor(8) as pool:
        for world, x in pool.map(one, [(w, s, count) for w in al.WORLDS for s in mp.PRACTICE[:seeds]]):
            found[world].append(x)
    return dict(found)


def show(found):
    print(f"AEGIS · {VERSION}\n{STATUS}\nInvented prices. Momentum was given something to earn, so only differences between rows mean something.")
    print("Momentum is measured at each close, all shares after each opening's trades.")
    for world, rows in found.items():
        print(f"\n{world} · {len(rows)} markets\n{'':28}{'a year':>8}{'worst fall':>12}{'made good':>12}{'never':>7}{'momentum':>10}{'all shares':>12}{'most at risk':>14}{'costs':>8}")
        for name in MOST:
            for k in (*plans(name), "Lent"):
                m = [r[name, k] for r in rows]
                waits = [x["up"] for x in m]
                print(f"{name:13}{k:15}{100*fmean(x['year'] for x in m):+7.1f}%{100*fmean(x['worst'] for x in m):11.1f}%{mp.usual(waits):>12}{waits.count(None):>7}{100*fmean(fmean(x['core']) for x in m):9.0f}%"
                      f"{100*fmean(fmean(x['all']) for x in m):11.0f}%{100*max(x['strain'] for x in m):13.1f}%{100*fmean(x['costs'] for x in m):7.2f}%")
            for other in ("fixed", "76% of it", "Lent"):
                each = [mp.split(r[name, "Dynamic"]["months"], r[name, other]["months"])["capital"] for r in rows]
                gaps = [e["difference"] for e in each]
                interval = " (descriptive only)" if other == "Lent" else f" ± {1.96*stdev(gaps)/len(gaps)**.5:.1f}"
                print(f"  Dynamic against {other}: "+", ".join(f"{s.replace('_', ' ')} {fmean(e[s] for e in each):.1f}" for s in mp.SIDES)+f", together {fmean(gaps):+.1f}{interval}")


def table():
    print(f"AEGIS · {VERSION}\n{STATUS}\n")
    print(f"{'':14}{'votes':>6}{'momentum':>10}{'opens 20% lower':>17}{'opens 35% lower':>17}")
    for name in MOST:
        p, policy = Profile(name, True), risk.preset(name)
        for v in range(VOTES+1):
            part = decide(p, v).target
            hit = [100*float(stress(Holdings(F(1), part), policy, f)["together"]) for f in (FALL, F(35, 100))]
            print(f"{name:14}{v:6}{100*float(part):9.1f}%{hit[0]:16.2f}%{hit[1]:16.2f}%")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--table", action="store_true")
    group.add_argument("--practice", type=int, choices=range(2, 33), metavar="2-32")
    args = parser.parse_args(argv)
    if args.table:
        table()
    else:
        show(practice(args.practice))
    return 0


if __name__ == "__main__":
    sys.exit(main())

# A fairer test of an exit rule

[The exit comparison](EXIT_ATTRIBUTION.md) holds every trade to its last day. That
control stays in the market longer. Exits placed without any skill then gain
about 260 bp for longs in a market that falls 1% a day, only by leaving sooner.

`exit_control.report(journal)` asks a fairer question: **was it better to leave
when the price said so than after the same usual time without looking?**

1. Note when each trade of one side and horizon was closed, for example during
   its second session.
2. Close every trade at each moment at which the *others* were closed, and
   take its mean. Nothing is drawn at random, so nobody can pick a lucky draw.
3. Benefit = the plan − this control, after costs, one vote per date.

A touch during a day has no known time. It counts half at that day's open and
half at its close. Below 20 trades of one side and horizon it says `too few
trades`. One unresolved trade withholds its whole group. It looks back at a
finished book, so it is a judgement of a rule and never a signal.

## Registered before the only run

Rawiri approved registering this control on 26 December 2026 NZ. Written,
committed and pushed before the run. Seed 20261228, 37 cases, 60,000 generated
trades each. Before it, only the arithmetic was tested, by hand examples. No
rate or mean of these cases was looked at. It is run once.

Prices move in steps of 20 bp, 64 a day, about 1.6% a day. Stops and targets lie
on that grid, so a fill never jumps past its level. No costs. Shorts are the
exact mirror, so only longs are generated.

| Kind | Cases | Truth | Mark |
| --- | --- | --- | --- |
| No skill | Drift −1%, −0.5%, 0, +0.5%, +1% a day · three pairs of levels · 5 and 10 sessions | No exit rule can add anything beyond its time in the market | Mean within 5 bp, or 10 bp at 1% a day |
| Skill | Each trade has its own hidden trend of ±1% a day, so a stop finds the bad ones | Positive | At least +10 bp |
| Harm | The price returns to its entry, so a stop sells low | Negative | At most −10 bp |
| Gaps | Jumps overnight. A target gap is filled at its limit, never better | The fill model costs a little | Shown only |

**It passes only if all 34 marked cases pass.** The three gap cases have no mark. Otherwise the
control is not used, and this page says so. A pass means that the comparison is
fair on average. It gives no range and proves nothing about a real rule.

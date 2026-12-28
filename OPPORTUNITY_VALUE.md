# What did staying out cost?

Rāwiri's decision, 26 December 2026 NZ. A win percentage is a diagnostic.
There is no target win percentage. A higher hit rate can leave less money.
AEGIS must explain the instrument, entry, exit and reasons to stay out.
The frozen monthly test stays separate.

Run `python3.13 -B opportunity_value.py --demo` or add `--json`.
Only generated M1 decisions are accepted. Nothing is fetched or saved.

## Read the two questions separately

1. What did the average filled trade make? Compare the known baseline and
   kept payoffs. Both report net expectancy, average wins and losses,
   profit factor and non-flat win rate beside break-even. All-win and
   all-loss samples have no observed break-even estimate.
2. What did the decision to skip contribute? Keep each original fill's
   weight fixed, including hypothetical trades the rule skipped. Give each
   filled date equal weight and divide it evenly across that date's
   executable fills. A skipped slot earns zero in the filtered book,
   with no substitution, interest or reuse. Dates with no fills do not
   receive a return. A date where every fill was skipped stays in both books.

For a date with n fills and net results x in basis points, baseline is
sum(x)/n and filtered is sum(kept x)/n. Benefit is the date average of
filtered minus baseline. An avoided loss contributes positively and a
missed winner negatively. Raw skipped counts and sums are unweighted.
The largest missed gain is one fill. They cannot be read as a portfolio return.

The demo drops one loss and a larger gain. The hit rate rises from 75% to
100% while the fixed allocation loses 69.9625 bp relative to taking all four.
Both legs pay the M1 assumed spread and slippage, plus supplied carry once
per trade. The doubled case doubles every cost. The cent floor is a stress
assumption applied to the full spread on each leg. No extra filter fee,
commissions or market impact are modelled. If these differ, this comparison
is insufficient.

**Two weights.** `delta` gives every date the same weight. `per_slot` gives every fill the same weight. A loss avoided on a thin day can outweigh
several winners missed on a busy one, so the two can have opposite signs. `sign_depends_on_weight` then says so, and neither may be quoted alone.

## Evidence required

Use the full frozen roster for one experiment and rule. A ledger alone
cannot detect a candidate omitted before ingestion. Pass `roster`, the candidate IDs
frozen before any outcome, and a missing or extra one is refused. Without it the report says `not checked`.
`repeated` counts candidates that share an instrument and session with another, and `standard_costs` is false if other costs were given.
The report refuses mixed stages and rules. Missing or unknown outcomes and capacity exclusions
suppress the affected paired estimate. Missing shadow results never count
as a win. A known no-entry is distinct from a lost opportunity. There is no
estimate without an executable skip. The overall status takes precedence
over any complete subgroup. The group rows overlap.

The random control skips the same count uniformly within each date and side.
Its expected benefit is minus that count times the cell mean, divided by
the original date's total fills, averaged over all filled dates. Withhold it
if any skipped cell has no alternative. The omit-one-date span describes
sensitivity, never a confidence interval.

Every side and regime also carries `overall`, the status of the whole ledger.
A complete long side beside an unresolved short side is not a result.

## Before any change in behaviour

A positive point estimate cannot enable a filter. Require fresh, separately
authorised decisions, realistic costs, the original benchmark, and validated
lower bounds above zero for both retained net expectancy and paired benefit.
Report stress results, sample coverage, regime and side, concentration,
unknowns and invalidated checks. Check portfolio effects separately wherever
allocation changes. See AGENTS.md and ABSTENTION.md. Persistence validation
and a complete recorded roster are outstanding. No model or probability here.

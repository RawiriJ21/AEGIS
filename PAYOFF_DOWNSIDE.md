# How fragile is average payoff?

Run `python3.13 -B payoff_downside.py --demo` and add `--json` for the
date counts, individual security omissions and overlapping subgroups.
The library entry point is `payoff_downside.report(ledger)`. It accepts one
experiment and rule with generated M1 records. No account access or trading.

## Read the result

Take net basis points for each filled trade using M1. Each decision date
gets one vote, divided equally among its fills. A date with five names has
the same weight as a date with one. Trades may overlap. This is a sample of
decisions and does not track calendar portfolio returns or drawdown.

- The mean must match M1's date-weighted expectancy exactly before display.
- The median describes the middle date. Mean loss is a positive magnitude
  conditional on a negative date. Missing loss history has no estimate.
- Worst fill is an individual trade. Worst date is the lowest within-date
  average. Keep both so diversification cannot conceal a large single loss.
- Bottom tenth takes exactly 10% of the sorted date mass, worst first.
  For 12 dates use the lowest date plus 0.2 of the next, divided by 1.2.
  Below ten dates this descriptive statistic is withheld. Ten dates can
  still mean just one observation in the tail. No inference follows.
- Drop one best date removes only one copy even when several dates tie.
  For each security remove all its trades, reweight surviving dates and
  drop dates left empty. An empty remainder has no estimate. These are
  sensitivity checks. Never use them to pick exclusions on the same data.

The four existing cost cases include carry. No extra costs are inferred.
A single unresolved entry or exit suppresses the affected distribution.
Where every unknown has justified bounds, M1 can still bound the mean.
An unresolved overall group takes precedence over a complete subgroup.
Abstentions, capacity and no entry are counted outside the taken sample.
Use M3 to examine skipped trades. The ledger cannot reveal a missing
candidate never submitted by its caller.

## Added in the independent review

- `per_fill` gives every fill one vote. Ten losers on one date and eleven
  single winners show +14 bp by date and −60 bp by fill. Read both. If their
  signs differ, `sign_depends_on_weight` is true and neither may be quoted alone.
- Pass the frozen candidate IDs as `roster`. A trade that is missing is then
  refused. Without it the report says `not checked`.
- Every part carries `overall`, the status of the whole ledger. A complete
  long side beside an unresolved short side is not a result.
- `repeated` counts entries of one security on one date. `standard_costs`
  is false when other costs than the standard ones were used.

## Independent check for Claude

Ten dates gain 40 bp gross, one loses 120 bp and one loses 150 bp. At a
USD 100 entry, the M1 baseline charges 5 bp on each leg at its own price.
The three net values are +29.98, −129.94 and −159.925 bp. Rebuild the mean,
the worst tenth, the result without one best date and the doubled cost mean
without calling the implementation. Then duplicate a whole date's fills
under unique IDs and check that the date average carries the same weight.
Try removing the only stock on several dates and only one of three stocks
on another. Test a short and an unbounded loss. No threshold or forecast
is selected by this report.

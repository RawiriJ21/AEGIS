# M3 · What did we give up by staying out?

Run the offline example with Python 3.13. All prices, labels and decisions in
these commands are fictional. There is no file input, provider or order path.

```sh
python3.13 -B abstention.py --demo
python3.13 -B abstention.py --demo --format json
python3.13 -B regime_check.py
```

## Which rows count?

Use the M1 Ledger. Freeze each decision and its reason before the outcome.
Call `ledger.resolve(key, ...)` for attempted entries. Only an **abstain**
decision can take `ledger.shadow(key, ...)`. The shadow is the trade that
the same engine would have modelled without the filter. Replay the same
entry, exit, costs and holding convention. Supply the same outcome fields
as M1. The caller must establish the source and timing of that replay.
A ledger alone cannot verify those facts.

The separate `aegis.shadow.v1` event refers to the exact decision. Only
a later record can settle an unknown. Event replay preserves both histories.
The original rows, actual net results and M2 ranges exclude every shadow.
An older reader must be upgraded before reading a stream with shadow events.

Pass the ledger, a fixed M2 plan and cost assumptions to `abstention.report`.
The report separates experiment, rule, evidence stage and side. Coverage is
traded divided by traded plus abstained. Capacity, no entry and unknown
actual results are separate. The shadow counts reconcile to all abstentions,
including a replay that would have had no entry or has yet to arrive.
The four cost cases keep the same fills. Unknowns receive no invented return.

## Did the filter help?

- Avoided losses and missed gains are counts and positive sums in basis points
  of entry value across known shadow fills. Neither sum is a portfolio return.
- Stay out is the negative of the average net shadow outcome. Give each
  decision date equal weight, then weight known shadow fills equally within
  that date. JSON also includes the simple per-skip value. Missing outcomes
  can bias this description in either direction.
- Match within a US decision date and side. If k of n possible fills were
  skipped, every fill has chance k/n of being skipped at random. Thus the
  expected benefit per random skip is minus the mean of all n net outcomes,
  including the k known shadows. No Monte Carlo is needed.
- Exclude a group from **both** matched means if an actual outcome or shadow
  is missing or unknown, or if no taken trade provides a comparison. Count
  excluded known skips separately. Confirmed no-entry and capacity rows are
  outside the choice set. Give the two sides weight proportional to matched
  skips within each date, then weight dates equally.
- Advantage is actual matched benefit minus random benefit. With no match it
  is unavailable. Staying out can save money yet do worse than random.
  This comparison does not model the use of freed capital or prove causality.

## Regime comparisons

The single primary label is `spy.sma200_slope.v1` as frozen at decision time.
Only falling, mixed and rising are accepted. Missing labels remain visible
and outside the contrasts. Conflicting labels for a date in one group fail.
Only taken trades enter the state means. Terminal output shows baseline
and doubled costs, with the two spread stresses also in JSON.

The difference is the first state's date mean minus the second's. Delete
the same calendar block from both means together to retain their covariance.
Scale each change as in M2, using its state's occupied count. Use the smaller
degrees of freedom when blocks overlap and Welch degrees of freedom for
disjoint blocks. A contrast needs eight occupied blocks per state and
measurable variation. These are approximate pointwise 95% ranges. Persistent
market shocks, missing results and multiple comparisons limit interpretation.

The predeclared check at `4db3c3b` used seed 20261225 and 6,000 repetitions
per case. All 18 required cells were within 93–97% (94.48–96.85% observed).
These synthetic cases assume independent blocks. They test the interval
calculation only. The historical strategies and the reserve remain untouched.

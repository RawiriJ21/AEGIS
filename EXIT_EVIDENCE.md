# How do interrupted exits affect both baskets?

Run the fictional example offline from the repository root.

```sh
python3.13 -B exit_evidence.py --demo
python3.13 -B exit_evidence.py --demo --format json
```

The example holds three shares of A against one share each of A, B and C.
All cost $100 per share. A sells for $98 and B pays $110. C stops trading.
At June end the strategy has lost 2%. The benchmark has received $208 and
still has $100 of original capital unresolved. Its final return is unknown.

If C eventually pays nothing, the strategy leads by 28.67 percentage points.
If C pays the $100 purchase price, the strategy trails by 4.67 points.
Under the fictional $180 announced terms, the strategy would trail by
31.33 points. No proceeds are confirmed in June. The July example records
a $40 final payment. This leaves the strategy ahead by 15.33 points even
though both baskets lost money. The June result remains unresolved.

## Contract for a research caller

Pass two frozen long allocations together to `exit_evidence.audit`. Each
`Holding` has a stable security ID, a single common entry price in raw USD
cents and a whole share count for each basket. Include every original
position. The caller must resolve identities, including reused tickers,
and verify the completeness of the inventory before calling the audit.

An `Evidence` record carries that same ID, an event date, the first date
the evidence was available and a source reference. Both dates must fall
on or before the observation cutoff for the event to count. Use end-of-day
dates in the same calendar. A payment known later cannot settle an earlier
report. The caller must verify the source and any actual sale. The function
never infers an execution from a price bar.

- A documented sale or a completed, final cash payment resolves the entire
  position at the provided gross cents per share. Confirmed cancellation
  with no recovery explicitly records zero.
- A halt, missing bar, delisting, bankruptcy, cash announcement, stock
  exchange or absent evidence leaves proceeds unknown. A final event can
  resolve a prior interruption. Multiple final events require reconciliation
  before replay. Do not pass partial distributions as final payments.
- The calculation retains each basket's original cost. Confirmed results
  are withheld separately for each incomplete basket, and the comparison
  requires both baskets to be complete.

## Sensitivity to recovery

Pass an optional sequence of `RecoveryScenario` records to `audit` as
`scenarios=`. Supply one assumption per unresolved security, using the
same raw cents per share for both baskets. For example, a $180 announced
deal can establish a scenario above the $100 purchase price.

```python
terms = RecoveryScenario("C", as_of=end, known=end,
                         source="sample announced terms", upper_cents=18000)
report = audit(lots, events, entered=start, through=end, scenarios=[terms])
```

Use the date of the reference value and the date it was first known.
The reference must fall on or after entry. Both dates must be through
the cutoff. Future assumptions are ignored. Reconcile duplicate sources
before calling. A reference such as a last valid price or announced
payment sets a hypothetical endpoint only. Even a zero assumption
leaves the holding unresolved. Documented final cash takes precedence.

For each pending security, increasing recovery from zero by one cent
moves the spread by strategy shares divided by original strategy cost
in cents, less benchmark shares divided by original benchmark cost in
cents. For the minimum spread, use the stated upper values only for
negative differences. For the maximum, use them only for positive
differences. Identical normalised exposures cancel in the spread.

JSON schema `aegis.exit_evidence.v2` records each applied assumption
beside the holding. A missing upper value withholds the affected
`scenario_min_bp` or `scenario_max_bp` as null. The corresponding
`missing_min_ids` and `missing_max_ids` list the blockers. Zero and
purchase-cost recovery remain separate reference cases. The cost case
can lie outside the chosen range when an upper value is below entry.

These scenarios have no probability interpretation. Actual proceeds
can exceed the supplied values. Returns are gross
on initial invested capital, without fees, funding, dividends, reinvestment,
splits, currency conversion, partial exits or share conversions. Use only
consistent share units. This isolated prototype does not read the archives,
modify the draft study, or affect any scanner or backtest.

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
If C pays $100, the strategy trails by 4.67 points. The July example records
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

For each pending security, assume a recovery from zero to its original
entry cost. Apply the same per-share recovery to both baskets. Starting
from zero recovery, moving a security to full cost changes the spread by
its initial strategy weight minus its initial benchmark weight.

The JSON includes both uniform assumptions and the minimum and maximum
spread within this scenario. For the minimum, move only negative weight
differences to full cost. For the maximum, move only positive differences.
This matters when different pending names are overweight in opposite
baskets. Equal treatment of every name can hide that exposure.

This interval is conditional on the assumed recovery range. Actual proceeds
can exceed cost. It has no probability interpretation. Returns are gross
on initial invested capital, without fees, funding, dividends, reinvestment,
splits, currency conversion, partial exits or share conversions. Use only
consistent share units. This isolated prototype does not read the archives,
modify the draft study, or affect any scanner or backtest.

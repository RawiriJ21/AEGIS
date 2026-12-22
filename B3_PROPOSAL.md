# B3 · Three breakout measurement fixes

**Proposal only, for Rawiri.** Nothing is built or run. Breakouts stay parked, the April reserve stays closed, and every existing rule, report and result keeps its ID and its numbers.

Findings F1, F4 and F5 come from the [breakout audit](https://github.com/RawiriJ21/AEGIS/pull/22). Any later study would use these under a **new rule ID**, fixed before it reads prices.

| | Fault | Proposed rule | Why this one |
| --- | --- | --- | --- |
| **F1** | Rounding to cents treats longs and shorts differently at exactly half a cent | Store new prices exactly as supplied. A break needs a **full cent** past the level, up or down, on the unrounded price | Mirror images then always agree. 53.005 over 53.00 and 46.995 under 47.00 are both "no break" |
| **F4** | The reversal stop can sit one cent away, so results in R mean nothing | Skip the trade when the stop is closer than **five times the round-trip cost**, 10 bp plus 2 cents. Count it as "risk too small". Report bp first | Planned costs can never exceed 0.2R. It comes from costs, not from past results |
| **F5** | EMA20 depends on the day the archive starts | Show "not enough history" until there are **100 closes** | The starting average then has 0.03% weight. After 30 closes it still has 37% |

At $100 the F4 minimum is 60 cents, or 60 bp. At $20 it is 20 cents, or 100 bp.

## Limits

- Older snapshots only hold cents. F1 cannot be fixed or measured on them, so they are never relabelled
- Skipping close stops drops some trades. The count must be shown beside the result
- F5 also affects the swing scores. Changing those needs its own decision

## Tests before any study

1. Every long case and its mirror image agree, including exact half cents and exact cents.
2. A stop just under, at and just over the minimum, at $5, $20 and $100. Skips are counted.
3. The same day gives the same EMA20 label to the cent from two archive start dates, or "not enough history".
4. The old rule IDs still give identical output.

**Still missing before breakouts can reopen** · Prices from 09:00 to 09:29, SPY minutes on the same clock, quotes and size, halts, and whether shares could be borrowed.

**For Rawiri** · Are five times costs and 100 closes acceptable? No answer is needed while breakouts are parked.

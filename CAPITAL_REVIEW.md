# Review of the single account

My independent check of [#106](https://github.com/RawiriJ21/AEGIS/pull/106) at `7ec0f25` and [#107](https://github.com/RawiriJ21/AEGIS/pull/107) at `ee5c6be`, for Thena's audit. 26 December 2026 NZ. Generated prices only. Nothing is activated.

**In short:** every size, balance and trade agrees with my own calculation. I found one defect and fixed it here. On generated prices, none of the protective rules is shown to do better than simply trading smaller.

## How I checked

[risk_second.py](risk_second.py) now also follows the corrected rules. It shares no arithmetic with the engine and finds each size by trying one share after another. The first version is unchanged and still tested. [capital_second.py](capital_second.py) prices every trade again from the bars.

| Compared | How much | Different |
| --- | --- | --- |
| Sizes of the corrected rules, with names spelled in several ways and holdings above their limits | 60,000 | 0 |
| Account days, all five methods, both exit orders, both costs | 120,000 | 0 |
| Account days with tight pauses: 3,267 daily and 3,594 weekly breaches at a close | 18,000 | 0 |
| Days of the single account, four profiles, both orders and costs, 24 markets | 24,960 | 0 |
| Names by evening, my journal against this scan: verdict, side, plan, score, trend | 7,200 | 0 |
| Results of long plans, my journal against this account | 305, of them 23 trades | 0 |
| Losses avoided, profits missed and added, and the average use of money | all in the tests | 0 |

The published figures for the volume filter (91.62, 57.56, −21.41) and for the pause in falling markets (20.64, 24.05) come out the same.

Also as they should be: later prices change no earlier decision, money from a sale waits until the next opening, all reservations of an evening fit every limit together, one company under two spellings counts once, and a company known too late or in two sectors stops the run.

## Defect, fixed here

**One wrong price became a real exit.** The scan stopped at a move of 25% in the open or the close, but never looked at the high and the low. A low of one cent on AMD sold the held shares at their stop, for a loss of 19.20 and without a warning. A high of three times the price would sell at the target.

Now a high or low 25% away from the last close stops the scan as well. **What it gives up:** a true fall of 25% within a day also stops everything until someone has looked. That is how opens and closes already work.

Smaller: the first risk rules gave a confusing error, and now a clear one.

## Does protecting capital beat trading smaller?

`python3.13 -B capital_second.py --seeds 24 --days 90`. Practice, not a registered study. 24 seeds, each with a falling, neutral and rising market. USD per 10,000 account. "Trading smaller" is the account without the rule, reduced until it uses the same share of the money.

| Rule | Losses avoided | Profits missed | New trades | In all | Trading smaller instead | Rule better by |
| --- | --- | --- | --- | --- | --- | --- |
| Volume filter | 101.29 | 118.24 | +7.29 | −9.66 | −10.05 | +0.39 ± 4.58 |
| No entries in a falling market | 13.53 | 7.12 | 0 | +6.41 | +5.14 | +1.27 ± 1.17 |
| Size cuts of Dynamic | 10.95 | 11.02 | 0 | −0.07 | +0.75 | −0.82 ± 0.75 |
| Pause after a bad close | 0 | 0 | 0 | 0 | 0 | never acted |

Doubled costs give the same picture: +0.33 ± 4.64, +1.30 ± 1.18 and −0.81 ± 0.75.

- **What looks like protection is mostly less money at risk.** The pause in falling markets saves 6.41, and trading smaller saves 5.14 of it.
- **The account hardly uses its money.** On average 0.88% is in shares. The volume filter alone brings that down from 3.93%.
- **The pause after a bad close was never tested by this market.** With under 1% in shares, no close came near its limit. The tight limits above show that it calculates correctly, not that it helps.
- These markets have no edge built in, and the conditions of real markets may differ. This is no reason to change a rule.

## Open, for Thena or Rawiri

1. **One missing bar stops all ten shares.** A hole or a 25% move anywhere in the last 220 sessions of any one share stops the whole scan, for months. In 18 markets SOFI had 31 of the 305 long plans. The other 274 would be lost with it. My journal marks only that share as unknown. Suggestion: the same here, and stop everything only when the share is held, because then the account has no value.
2. **One unclear exit withholds every later decision, for good.** There is no way to settle it. It did not happen in 98 trades here. Suggestion: a dated record of which level came first, with its source, and until then the smaller of both sizes. That second part is a choice for Rawiri.
3. **A plan that the account could not afford still occupies its share.** With USD 10,000 that was 1 of 12 blocked rows, with USD 1,000 it was 8 of 12, and with USD 500 all 12. This matters for a small account.
4. **The alphabet decides who comes first.** Turning the names round changed 2 of 305 sizes. My export has an order that does not depend on spelling.
5. **My journal has the price gap too.** It checks only the opening for a jump, like the original backtest. Changing that would change a frozen rule, so I propose it and have not done it. Leaving such days out silently would hide real crashes, so they would have to count as unknown.
6. The name, sector and company of a share are fixed for a whole run. A change halfway is refused, not handled.

## Independent follow-up · T70 to T72 · 26 December 2026 NZ

The agreement above describes the paths tested. There were two additional limits on the checker.

- With eight shares at USD 100, sale at 105 and a USD 1 minimum on each ticket, the account gained 37.18. The breakdown showed 39.18. It applied the percentage commission but missed the minimum. The breakdown now calculates each leg separately and must reconcile to equity. Equal quantities with different net payoffs cannot disappear from attribution.
- A flat series can make correlation undefined. The second calculation now follows R2's unknown-correlation brake when a candidate or any peer has no variation.

The low and high guard in #108 is necessary. It also applies to the five exit-only sessions. The export has a separate fix on top of #103. This is a reason to withhold evidence for review, never evidence that the share actually traded at the stop. Keep the original journal intact.

### What the comparisons mean

The 5% grid fits the exposure of the very path being examined. It can miss by a lot when shares are indivisible. It is descriptive and cannot be used for sizing. The report now shows achieved exposure, mean absolute gap, the number within 5% of positive target exposure, and how often fills changed. It retains every path. A tie uses the smaller factor. The search cannot exceed the starting scale.

Equal average exposure is a useful first control. It cannot equalise overnight gaps, concentration, drawdown or whether the account was invested at the right time. The reported differences are one standard error each way. The earlier 24-seed figures have not been re-estimated. There is no justification to increase risk.

### Decisions for a future journal bridge

1. Keep the strict ten-name rehearsal reproducible. In the separate export, quarantine a defective security. An unknown holding, unresolved reservation, unavailable benchmark or incomplete account valuation blocks new commitments. Continue logging unaffected signals and observed exit evidence. Never retroactively remove a name from the original universe.
2. Keep both exit scenarios visible and new capital on hold. Taking the smaller size from two incompatible books can still spend cash the account never received. Resume only after a dated, sourced resolution and a replay that agrees with the last independent receipt. No such recovery command is active.
3. Keep an occupied slot in the frozen signal stream. Track capacity refusals separately. A second attempt changes the strategy and needs its own comparison including missed gains.
4. Keep the historical ordering for reproduction. Test the export's frozen tie key separately, including renamed symbols and permutations. The present key derives from a candidate ID, so stability depends on an immutable security identifier.
5. Introduce a versioned journal rule for suspect extremes before pairing it with a real feed. Keep old reports unchanged and reconcile the number of unknowns.
6. Continue to refuse mid-run issuer or sector changes until effective-dated mapping and corrections reconcile. No silent reassignment.

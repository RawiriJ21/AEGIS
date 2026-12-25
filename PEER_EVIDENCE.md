# Does AEGIS choose better than its peers?

A second try after [PERSISTENCE.md](PERSISTENCE.md), where no range for money results passed. Generated numbers only. No model is trained, no price is read, and no probability is shown.

## Why the first try failed

A range needs to know how many separate pieces of evidence there are. When a rising market lasts for a year, two hundred trades are not two hundred pieces. They are one. No longer block and no larger number of trades repairs that.

So the question changes. Not "did these trades make money?", which a rising market answers for us, but **"did AEGIS choose better than its peers?"** Each trade is compared only with others of the **same day, same side and same sector**. What lifts all of them cancels.

| Measure | In words |
| --- | --- |
| **Better pairs** | Of two setups in one group, how often did the one with the higher score do better? 50% is luck |
| **Gain** | A trade taken, minus the skipped trades of its group, in bp |

What can still last belongs to one share: AEGIS may like one share for a year while it happens to rise. So the range treats every block of sessions as one observation, **and all trades of one share as one as well**.
A range is withheld below eight blocks, below 50 different shares, or when one share is in over a quarter of the comparisons. Unknown results count once as good and once as bad.

## What it can never say

- **That a strategy makes money.** The best of ten losing trades still loses. This is why "average profit" stays off the screen.
- **A chance of winning for one trade.** The most it could support is "higher scores beat their peers 56 times in 100".

## Registered before the only run

Written on 26 December 2026 NZ. Seed 20261229, 5,000 generated tests in each of 104 cases. Script: [scripts/peer_assessment.py](scripts/peer_assessment.py). Nothing is run again for a better number.

**Looked at before, in the open.** I tried about 90 practice cases with other seeds and 400 to 1,500 tests each, to find this method. They led to four choices: compare within a sector, treat a share as one observation, write the gain as pairs, and refuse short lists. Lists of 12 and 20 shares gave up to 6.2% false alarms and are now withheld. So a pass here confirms a method that was chosen with such numbers. It is no surprise by itself.

| Part | Cases | Mark |
| ---: | --- | --- |
| 1 to 3 | 160, 400 and 800 sessions. Market, sectors, shares and the habits of the filter last 1 to 252 sessions, and end after a fixed time, a random time, or fade | yes |
| 4 and 5 | 60 and 252 sessions, with: short or long lists, many candidates, holds of 5 and 10 sessions, sectors wrong for 10% and 30%, strong habits, long and short, wild results, wild periods, weaker effects | yes |
| 6 | Real skill of 10, 20 and 30 bp. How often is it found? | shown only |
| 7 | The old question, "did it make money?", with a market that drifts 0 to 55 bp a session for months | shown only |

**Marks**, the same as before: false alarms at most **3.5%**, and the range holds the truth in 93% to 97%. `PASS` is both. `SAFE` has few false alarms and a range wider than it promises. It is listed apart. Fewer than 500 ranges is `WITHHELD`.
**The method is accepted for review only if no case with a mark fails.** One failure is a failure. Even then nothing is switched on: `VALIDATED` stays 0 until Thena and Rawiri decide.

## Result

Not run yet.

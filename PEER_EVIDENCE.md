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

## Result of the only run

Run once on 26 December 2026 NZ from `295e2a6`. All 104 cases are in [results/](results/), as `peer-1.json` to `peer-7.json`.

**Read [what came after](#later-the-same-day-two-holes) as well. The method must not be used as it stands.**

**No case failed.** 82 cases had a mark, for two measures each: 86 times `PASS`, 78 times `SAFE`, no `FAIL`, no `WITHHELD`.

| | Better pairs | Gain | Mark |
| --- | ---: | ---: | ---: |
| Worst rate of false alarms | 2.7% | 2.6% | at most 3.5% |
| Worst rate of holding the truth | 95.0% | 94.8% | at least 93% |

`SAFE` is common with 160 and 400 sessions. The range is then a little wider than it needs to be, which costs some power and hides no risk.

**The old question still fails, and now we know how little it takes.** 800 sessions, and nothing but a market drift that lasts:

| Drift a session, typical size | Lasts about 60 sessions | Lasts about a year |
| ---: | ---: | ---: |
| none | 2.0% | 2.6% |
| 5 bp | **3.7%** | **6.3%** |
| 10 bp | **6.6%** | **13.7%** |
| 20 bp | **12.2%** | **23.8%** |
| 55 bp, as in the first study | **20.6%** | **34.7%** |

A drift of 10 bp a session is about 25% a year. Nothing unusual. So "did it make money?" cannot get an honest range from this kind of data, and S17 stays failed.

**How often real skill is found.** Weaker lasting effects, 200 shares in 11 sectors:

| Real advantage over peers | Few candidates, 400 sessions | Few, 800 | 20 a day, 400 | 20 a day, 800 |
| ---: | ---: | ---: | ---: | ---: |
| 10 bp | 7% | 16% | 83% | 99% |
| 20 bp | 25% | 52% | 100% | 100% |
| 30 bp | 54% | 86% | 100% | 100% |

This is for the gain. Better pairs finds less: 40% and 73% at 10 bp with 20 a day. **More candidates on the same day help far more than more years.** With a few candidates a day, a real edge of 10 bp stays invisible for years.

## Later the same day: two holes

The registered result stands as it is. **It does not cover real trades**, and I had not seen that when I registered it. In all 104 cases every share reacts to the market alike, and every trade lasts equally long. Neither is true.

Practice afterwards, own seed, 400 tests a case, 800 sessions, conditions that last about a year, trades of five sessions. Script: [scripts/peer_weakness.py](scripts/peer_weakness.py). The mark was 3.5%.

| What differs | Market drift a session | Better pairs | Gain |
| --- | ---: | ---: | ---: |
| Nothing | 10 bp | 2.5% | 1.5% |
| Shares react differently, the taste for lively ones comes and goes | 10, 20, 55 bp | 3.0%, **10.2%**, **18.8%** | **4.8%**, **9.8%**, **19.5%** |
| Shares react differently, lively ones are always preferred | 10, 20 bp | **10.2%**, **19.2%** | **11.0%**, **20.5%** |
| Trades with a low score end sooner | 5, 10, 20 bp | **9.2%**, **19.0%**, **25.5%** | **12.0%**, **20.8%**, **27.3%** |

**So the method is not accepted.** A correction, one length for every trade and the share's own market reaction taken out, brought the drifts of 10 and 20 bp down to 0.5% to 2.5% when the reaction is known well. With a drift of 55 bp it was 2.5% to 7.0%, and with a badly known reaction up to 23.8%. Script: [scripts/peer_correction.py](scripts/peer_correction.py). It is a new method and needs its own registration, with these cases in it.

## What it needs next

1. A registered study of the corrected method, with shares that react differently and trades of unequal length. `VALIDATED` stays 0.
2. Sectors and market reactions in the shadow journal, frozen before results. Built in a separate draft.
3. At least 160 sessions of frozen, forward decisions on 50 or more shares. No old data can stand in for that.

## Limits

- A generated market. Two shares of one sector can also share a theme, such as chips within technology. A theme that lasts for months and that AEGIS prefers is only covered by the cases with wrong sectors.
- The method was found with practice runs on the same kind of generator. Another generator would be a stronger test.
- Thresholds of 50 shares and a quarter of the comparisons are choices.

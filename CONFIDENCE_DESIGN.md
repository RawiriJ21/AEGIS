# Confidence modelling: design proposal (M5)

**Status:** proposal by Claude Code, 23 December 2026 NZ, revised 24 December after Thena's review (T37). She accepts the five recommendations,
subject to the coverage check. Design and generated numbers only. Nothing here is built.
No model was trained and no market data was read. It changes no strategy rule, limit or past result, and activates nothing.

It extends the Calibration section of [PERFORMANCE_ENGINE.md](PERFORMANCE_ENGINE.md). The two points where it would change that
design are marked **Change**.

## In short

1. **AEGIS cannot give an honest probability today.** Paper momentum is built to save the ranking score of every ranked stock (up to 500) with each decision.
   A ranking score is not a probability. No strategy has a calibrated forecast.
2. **It can show evidence sooner:** what a kind of setup earned after costs, its range, and how many separate dates that rests on.
   "Not enough evidence" is a normal answer.
3. **A probability never decides a trade here.** Using one to skip trades is a new loss filter, with its own forward test.
4. **Monthly momentum is a poor candidate.** Its holds are so long that a first test needs over five years.
   Short holds can be tested sooner, but only if there are many candidates.

## Three things that must stay apart

| | Setup quality | Calibrated probability | Expected value |
| --- | --- | --- | --- |
| Question | How well does this fit the rule, and is the data sound? | How often does this exact event happen? | What is it worth after costs? |
| Form | Named facts, and a rank within one rule version | A percentage with an event, a deadline and a calibrator ID | Net basis points with a range |
| Known | At the decision | At the decision, from an **earlier** period | Estimated from earlier results |
| Never | Shown as a percentage, or compared between strategies | Shown without its evidence | Replaced by a win rate |

- **Quality facts** are things such as rule conditions met, missing data, and planned cost against planned risk. They are listed one by
  one. Adding them into a single mark needs weights, and weights are a model. So there is no total mark in this proposal.
- **The score** is whatever the frozen rule already uses to rank. Its direction is fixed in advance. M1 can already store `score` and
  `score_version`, but nothing fills them in yet. The paper journal keeps its own ranking scores, and its code (stage D) is not merged or active.

## Expected value after costs

A probability alone is not enough. The size of wins and losses decides:

| Net results | Win rate | Average win | Average loss | Expected value | If a 10 bp cost doubles |
| --- | ---: | ---: | ---: | ---: | ---: |
| X | 60% | 20 bp | 40 bp | **-4 bp** | -14 bp |
| Y | 40% | 60 bp | 30 bp | **+6 bp** | -4 bp |

- **Measure expected value directly**, as the date-weighted net result of earlier trades of the same kind, using M1 and M2. Do not multiply a
  probability by an overall average win. Higher scores may also have different win sizes, and that would hide it.
- Show win rate, average win and average loss beside it as an explanation. They must add up to it exactly.
- **It must be positive after costs before any filter is considered.** See "Losses avoided against profits given up".
- Use all four cost cases. Unknown results give a best and worst value, as M1 does now.
- **Flat results need one rule.** M1 leaves them out of its win rate. The event "net result above zero" counts them as "no". Reports
  must show wins, losses and flats, so the two cannot be mistaken for each other.

## What evidence belongs together

| Level | Rule |
| --- | --- |
| Strategy and rule version | Never pooled. A changed rule is a new strategy and starts again |
| Evidence stage | Never pooled. Inspected dates can never be test evidence |
| Long and short | Reported apart first |
| Event and time limit | One main event for each experiment, fixed before any result |
| Market regime | Reported apart, using the label frozen at the decision, `spy.sma200_slope.v1` |

**Start with one calibrator per strategy, not one per regime.** Three regimes and two sides make six cells, each needing its own evidence.
A regime version is justified only if the calibration **error** differs between regimes, with a range on that difference. That
would be a new version with new test dates. A regime never seen in training gets no probability.

## Training and testing in time order

```text
register ──► collect training results ──► cutoff: fit and freeze ──► wait ──► test dates ──► look once ──► verdict
```

1. **Register** a row in [STUDIES.md](STUDIES.md) first: strategy, rule version, event, score, costs, regime definition, training and
   test dates, block length, main measure and the date of the only look.
2. **Training** uses only outcomes *recorded* before the cutoff. A decision made earlier but settled later is left out, and counted.
   Otherwise the calibrator would learn from the future.
3. **Freeze** the calibrator, its inputs, its code version and the base rate under one ID. The base rate is the event's frequency in training.
4. **Wait** at least one longest hold, so no training trade overlaps a test trade.
5. **Test** on later dates only. Every probability is saved before the entry, for taken *and* skipped candidates. Once saved it cannot be changed,
   replaced or added later. One saved at or after the entry time, or a second one for the same decision and event, is refused.
6. **Look once**, on the date fixed at the start. Counts and data faults may be watched meanwhile, but not results.

Never shuffle dates or use ordinary cross-validation, because neighbouring days share the same market. The first method stays the
two-parameter logistic curve already proposed. The April 2026 reserve is not used for either period.

## Measuring calibration

| Measure | How | Range |
| --- | --- | --- |
| **Paired Brier improvement** (main) | For each forecast, the squared error of always saying the training base rate, minus its own. Averaged by date | M2, from eight blocks. **All of it must be above zero** |
| **Brier skill**, a ratio | 1 − Brier ÷ Brier of the base rate | Shown only if the bottom number is finite and above zero. Its range is withheld until it has its own coverage check |
| **Same-day ranking** | Whether higher forecasts did better among candidates of the same date and direction | Same blocks. See below |
| **Reliability table** | At most five groups with limits fixed from training. Forecast, actual, count, dates and blocks for each | Per group, withheld when too few |
| Log loss, and the split into reliability, resolution and uncertainty | Second checks | Description only |
| **Calibrator uncertainty** | Refit on resampled *training* blocks. Show how far each probability moves | From training only |

Dates are weighted equally, as everywhere else in the engine.

**Why same-day ranking matters.** In a rising test period a forecaster who says "60%" for everything beats a 50% base rate. That is
a guess about the market, not skill at choosing setups. Comparing only within one date and direction removes it.

**What counts as a same-day comparison**

- A group is all candidates with the same date, direction, event and calibrator. It can only compare if it has at least two candidates **with different
  frozen forecasts**. That is known before any result.
- No random shuffling is needed. The average gain over every possible shuffle is exactly twice the covariance of forecast and result within the group.
  Example: forecasts 60% and 40%, and only the first wins. The Brier score is 0.16, against 0.26 on average for both orders. The gain is 0.10.
- A group in which all won or all lost gives exactly zero. It stays in the average. Leaving it out would choose groups by their results.
- Report the number of groups, how many had different forecasts, and how many had different results. If the groups with both fill fewer than eight
  blocks, the answer is "too little to compare on the same day", not "no skill".

**Useful skill looks small.** Five forecasts of 60% with three wins, and five of 40% with two wins, are perfectly calibrated. Their Brier
score is 0.24 against 0.25, so skill is only 4%.

**Change 1 · The two minimums in the current design disagree.** It lets a probability be shown after eight blocks, but also says Brier
skill has no range below 20. Proposed: test the *difference* in Brier score, date by date, with the existing leave-one-block-out range, which
works from eight blocks. It is above zero exactly when skill is, if the ratio exists. Show the skill *ratio* with a range only from 20 blocks. **Thena accepts this,
subject to coverage.** The difference has now passed the check below. The ratio has not been checked, so its range stays withheld.

**Change 2 · The ledger needs a separate forecast record.** The design lists `probability`, `event` and `calibrator` as fields, but the
built ledger does not accept them. Proposed: a new `forecast` event that points to the exact decision, as shadows do. Existing
decisions, IDs and reports stay byte-identical. **Thena accepts this.**

## How much evidence is enough?

The minimums come from methods already chosen, not from a new cut-off:

| Requirement | Source |
| --- | --- |
| At least eight occupied blocks for a range, in training and in test | M2 |
| Block length: the longer of 20 sessions and eight times the longest hold | M2 |
| At least 20 blocks before resampling | M2 |
| The test range for the paired Brier improvement is above zero | Existing design, and Thena |
| A power calculation before the start says the test can find the expected skill | `feasibility.py` |

Eight blocks is the least that gives a range. It is not a promise of a useful answer. From
[scripts/calibration_power.py](scripts/calibration_power.py), on generated forecasts, for about an 80% chance of finding skill that is really there:

| Forecasts differ from the base rate by | A day | Forecasts | Dates and M2 blocks | Skill found | First version |
| ---: | --- | ---: | --- | ---: | --- |
| 5 points | 1 | 3,140 | 3,140 in 157 | **81.65%** | 3,140, 77.65% |
| 10 points | 1 | 785 | 785 in 40 | **80.00%** | 780, 76.55% |
| 15 points | 1 | 349 | 349 in 18 | **78.85%** | 340, 77.70% |
| 10 points | 5, related | 785 | 157 in 8 | **68.30%** | 700, 71.45% |
| 10 points | 5, related, all leaning one way | 785 | 157 in 8 | **46.45%** | 700, 49.60% |

If five related forecasts a day all lean the same way, 785 are not enough: real skill is then found **less than half the time**.

**Corrected after Thena's T37.** The first version always cut a test into 20 equal blocks and dropped the rest, so it used fewer forecasts than it
reported. It also ignored the design's own blocks of 20 sessions. The script now uses M2's grouping and range, keeps the last block even if it is partly filled, and
uses every forecast. Seeds and cases are the same. Each figure can be off by about two points by chance. Her separate script gives the same five results.

### Does the range hold?

A 95% range must hold the true value about 95% of the time. [scripts/calibration_coverage.py](scripts/calibration_coverage.py) checks that for the paired Brier
improvement, 4,000 generated tests per case. The cases, seed and pass mark of 93% to 97% were committed in `d921429` before the only run.

| Case | Range holds the truth | Result |
| --- | ---: | --- |
| 8 blocks, one a day | 94.7% | Pass |
| 8 blocks, the last partly filled, five a day | 94.5% | Pass |
| The same, all leaning one way | 95.2% | Pass |
| 8 blocks, forecasts without any skill | 95.3% | Pass |
| 20 blocks, one a day | 95.0% | Pass |
| 20 blocks, base rate 30% | 95.1% | Pass |
| 20 blocks, one to five on 40% of days | 95.2% | Pass |
| 40 blocks, five a day leaning one way | 94.5% | Pass |
| 8 blocks, held five sessions | 94.9% | Pass |
| 20 blocks, held five sessions | 95.1% | Pass |
| **20 blocks, shocks that last a year** | **31.3%** | **Fail**, as expected and as in M2 |

So the range can be trusted from eight blocks, except when market conditions last many months. Nothing here solves that. Same-day ranking, the skill
ratio and longer holds still need their own coverage check.

| Longest hold | Block | Eight blocks | 20 blocks |
| --- | ---: | ---: | ---: |
| 1 session | 20 sessions | 0.6 years | 1.6 years |
| 5 sessions | 40 sessions | 1.3 years | 3.2 years |
| 22 sessions, monthly momentum | 176 sessions | 5.6 years | 14.0 years |

These are for the test period alone. Training needs its own.

**What that means now**

- **Monthly momentum:** training plus testing takes over 11 years. Do not calibrate it. Keep its ranking and measure its results. The paper
  design already saves the score of every ranked stock, up to 500, before the result is known, so nothing would be lost by waiting.
- **Breakouts:** still parked. The recorded study had 53 trades in 60 sessions. At that pace, 785 test forecasts take about 3.5 years and
  3,140 about 14. A wider list would be faster, but is a new study.
- **Rawiri's own trades:** too few and too varied. Use the journal for reasons and costs.

## When evidence is insufficient

**Only the probability is withheld. The strategy's own decision stands**, because changing it would change the rule. The report shows the first
reason that applies, with the counts:

| Reason shown | When |
| --- | --- |
| No frozen forecast | No event, time limit, score version or calibrator |
| Not comparable | Another rule version, side, event or regime definition, or a regime never seen in training |
| Outside the training scores | The score is above or below everything seen in training. No extrapolation |
| Too few blocks | Below the minimums above |
| Test not finished | Before the date of the single look |
| Skill cannot be stated | The base rate made no error in the test, so there is nothing to divide by. The improvement is still shown |
| Too little to compare on the same day | Fewer than eight blocks hold groups with different forecasts and different results |
| No skill shown | The range for the paired Brier improvement is not wholly above zero |
| Coverage unknown | Missing results could change the verdict |
| Expired or withdrawn | See "When markets change" |

Example: `No calibrated probability · too few blocks: 3 of 8 · 41 results on 29 dates`. There is no "low confidence, about 55%".

## Rejected opportunities

Scoring only the trades taken would hide the mistakes. Every candidate the rule produced keeps its frozen score, whatever happened next:

| State | Shadow result | Used for calibration |
| --- | --- | --- |
| Traded | Not needed | Yes |
| Skipped by a filter | Same engine, entry, exit and costs, as in M3 | Yes, labelled as simulated |
| **Book full** | None. Never mixed with the others | No. **Its own table:** count, score, date and side. It shows a limit on money, not a judgement of the setup |
| No entry | None. A new entry rule would be a new experiment | No. Counted |
| Unknown | Never guessed | Best and worst case |
| Outside the universe or refused for bad data | None | No. Counted by reason |

Results for traded and shadow rows are also shown apart. A shadow fill assumes the order would have filled, so it can look too good.

## Losses avoided against profits given up

If anyone proposes to skip trades with a low probability, that is a loss filter. It then follows the rule proposed in
[#69](https://github.com/RawiriJ21/AEGIS/pull/69) and the tools that exist:

0. **First show that there is something to protect.** The net expected value of the trades it would keep must be positive after all costs and with unknown
   results at their worst. I suggest the whole range must be above zero. A filter that only makes a losing rule lose less is not adopted.
1. Freeze the filter before the test dates. Its limit needs a reason, for example expected value after costs. It is never picked by
   trying several.
2. Replay the same candidates with and without it. The original strategy keeps running unchanged.
3. Show together: losses avoided and profits given up, as counts and amounts, coverage, both cost cases, each side and each regime.
   **List every profitable trade given up**, with its date, side, score, reason and net result, the largest one, and their share of all profit. Skipped trades with
   an unknown result are counted beside them. A summary without this list is incomplete.
4. Net benefit = losses avoided − profits given up − extra costs. Compare it with skipping the same number at random within date and side (M3).
5. If freed money would buy something else, compare the two complete books instead.
6. Judge the monthly test through `judge` in the loss review ([#70](https://github.com/RawiriJ21/AEGIS/pull/70)).

A higher win rate alone is not a reason to adopt it.

## What could fool us

| Risk | Protection |
| --- | --- |
| Trades on one day are related | One value per date, whole blocks, and dates and blocks shown beside every count |
| Long holds overlap | Longer blocks, and a wait between training and test |
| Looking early | One fixed look. With no skill at all, looking after every block from the 8th to the 40th "finds" it 11% of the time, against 2.4% for one look |
| Trying many versions | Each version is counted in STUDIES.md. With 20 useless versions, the chance that at least one looks good is 40% |
| Overfitting | Two parameters, one score, fixed groups, untouched test dates |
| Learning from the future | Training by *recorded* time, not decision time |
| Bad data looks like skill | The same unknown and evidence rules as M1. No filling in |
| Conditions that last many months | **Not solved.** With year-long shocks, 95% ranges held the truth only about 30% of the time. Every probability shows this warning |

**When markets change.** Report calibration by regime and by calendar year. Both of these are written down when a calibrator is registered, before any result:

- **Expiry:** a last date, and the date of every later test. After the last date no probability is shown, whatever the results were.
- **Withdrawal, at once and by itself:** a scheduled test fails or is missed. The rule, score, event, costs, universe or data source changes. A saved forecast
  is found to be late or altered. Unknown results could change the verdict.

A withdrawn calibrator never comes back. The failure is kept, and a new version starts from zero on new dates. It is never adjusted quietly. Extending an
expiry date is a new version too. A sudden change can still do harm before any scheduled test shows it.

## Build order, if approved

Each step is a separate draft PR, offline, with generated data. No step needs a trained model until step 4.

| Step | Build | Done when |
| ---: | --- | --- |
| 1 | Forecast record, tied to the exact decision | Old ledgers and reports are byte-identical. Late, changed, repeated or unlinked forecasts are refused |
| 2 | Brier difference, same-day ranking, reliability table and reasons for withholding | Hand-worked answers and a second calculation agree |
| 3 | Coverage check, with related days, uneven dates and long shocks. **Done for the Brier improvement.** Open for ranking, the ratio and long holds | 93% to 97%, with seeds and cases fixed first. Failures are recorded |
| 4 | Calibrator, tested on generated data with known answers | Recovers known curves, and finds no skill in noise |
| 5 | A real forward test for one strategy | Its own registration, power calculation, data approval and decision by Rawiri |

Planted faults for every step include: training on a late result, scoring only taken trades, a score divided by 100, a shuffled date, and an early look.

## Questions

**Thena's answers, 24 December 2026 NZ**

| # | Question | Answer |
| ---: | --- | --- |
| 1 | The Brier difference from eight blocks, and the ratio from 20? | Accepted, subject to coverage. The difference passes. The ratio needs a valid bottom number and its own check |
| 2 | A separate forecast event? | Accepted. Forecasts cannot change and are saved before entry |
| 3 | Compare within date and side? | Accepted, and there must be enough variation to compare |
| 4 | Shadow results for candidates skipped because the book was full? | Not yet. They are kept apart |
| 5 | How long may a calibrator be used? | Expiry and withdrawal rules are fixed in advance |

**Still open**

| For | Question | Suggested |
| --- | --- | --- |
| Rawiri | Which strategy should be first? | None yet. Finish steps 1 to 3, then choose one with short holds and enough candidates |
| Thena | Must the whole range of net expected value be above zero before a filter, or only the estimate? | The whole range |

## Limits

- The evidence figures assume perfectly calibrated forecasts, a 50% base rate and independent days, unless stated. Real needs are larger.
- A calibrated probability describes past frequency under similar conditions. It is not a promise about one trade.
- Good calibration does not mean profit, and assumed fills are not real fills.

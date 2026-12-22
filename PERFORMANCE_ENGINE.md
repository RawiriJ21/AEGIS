# Performance measurement engine: design proposal

**Status:** proposal for review by Rawiri and Thena. Nothing here is built. It changes no rule, archive
or past result, and does not open the April 2026 reserve.

## Purpose

Answer one question the same way for every strategy: **what did it earn after costs, how sure are we,
and what did it give up by staying out?**

The engine reads finished decisions and outcomes. It never picks trades, tunes a rule or sets a target.

**No win-rate targets.** A win rate means nothing without the size of wins and losses:

| Strategy | Win rate | Average win | Average loss | Result per trade |
| --- | ---: | ---: | ---: | ---: |
| A | 70% | 10 bp | 30 bp | **-2 bp** |
| B | 40% | 30 bp | 15 bp | **+3 bp** |

Win rate is always shown beside the break-even rate, never ranked, and no option accepts it as a goal.

## The ledger

One row per candidate, written once. Every measure comes from these rows, so all reports share the same
counts.

| Field | Notes |
| --- | --- |
| Experiment, rule version, strategy, evidence stage | Stage is `inspected`, `reserve` or `forward`. Stages are never pooled |
| Stable security ID, side, decision time, decision date | Longs and shorts are reported separately first |
| `state` | `traded`, `abstained`, `no_entry`, `unknown` or `capacity`. Exactly one, with a reason |
| Entry, exit, stop, times | Prices and times exactly as the strategy engine produced them |
| Costs per leg, funding, borrow | Kept apart, so any cost case can be recomputed on the same trades |
| `score` and `score_version` | Research score. Ordering only |
| `probability`, `event`, `calibrator` | Optional, and only as described under Calibration |
| Regime label and its definition ID | Fixed at decision time |
| Shadow outcome | For abstained rows only, from the same engine and costs |

`no_entry` uses the corrected classification from `breadth.py --measure`. `capacity` means the rule
wanted the trade but had no room for it.

## Weights and units

- **Main unit:** basis points of entry value. R is shown second, because a one-cent stop can make R
  meaningless (finding F4 in the breakout audit).
- **Main weight:** each decision date counts once, and trades share their date equally. Several trades
  on one day are not independent evidence. The plain per-trade average is shown beside it.
- One set of weights is used for expectancy, win rate, average win, average loss and profit factor, so
  they always agree with each other.

## Measures

Let `w` be the weights (adding to 1) and `x` the net result of each trade.

| Measure | Definition | Rules |
| --- | --- | --- |
| **Net expectancy** | Sum of `w·x` | The main result. Always with its range |
| **Average win, average loss** | Weighted mean of positive `x`, and of negative `x` as a positive number | Flat trades counted apart |
| **Win rate** | Weight of wins / weight of wins and losses | Beside break-even, never alone |
| **Break-even win rate** | average loss / (average win + average loss) | Descriptive. It uses the same trades, so beating it says exactly what positive expectancy says |
| **Profit factor** | Weighted gains / weighted losses | No losses means "undefined", not infinity |
| **Maximum drawdown** | Largest fall from a peak in the daily marked value of the book | See below |
| **Consecutive losses** | Longest run of losing dates, and of losing trades by exit time | Beside what luck would give |
| **Risk-adjusted return** | Mean daily return above cash / its standard deviation, yearly | Idle days count as zero positions, and earn cash |

**Drawdown** needs a book, not a list of trades: starting capital, position size, overlapping holdings
and daily marks, including open trades. Without a sizing rule the engine reports "not available". The
existing `max_closed_drawdown_r` stays under its current name, because it ignores open losses.

**Luck comparisons.** These show why the raw numbers mislead:

- With 250 independent trades that each lose half the time, the typical longest losing run is 7, and 1
  year in 20 reaches 11. At a 60% loss rate they are 9 and 14.
- A book with no edge and 1% daily moves typically falls about 17% at some point in a year, and 34% in 1
  year in 20.

**Sharpe ratios are weak evidence here.** After three years, a true yearly value of 0.5 has a 95% range
of about ±1.2. Use the block method below when daily returns are related. The square root of 252 is used
only for display. Also report how many versions were tried, since the best of many looks good by chance.

**Worked example**, six dates and ten trades, each costing 10 bp:

| Date | Net bp | | Date | Net bp |
| --- | --- | --- | --- | --- |
| 1 | +60, -40 | | 4 | +80 |
| 2 | +30 | | 5 | -45 |
| 3 | -50, -20, +40 | | 6 | -15, +25 |

| Measure | Normal costs | Doubled costs |
| --- | ---: | ---: |
| Net expectancy, by date | +11.7 bp | +1.7 bp |
| Per-trade average | +6.5 bp | -3.5 bp |
| Average win / average loss | 49.7 / 35.9 bp | 39.7 / 45.9 bp |
| Win rate / break-even rate | 55.6% / 41.9% | 55.6% / 53.6% |
| Profit factor | 1.73 | 1.08 |

The win rate does not move when costs double. Expectancy nearly disappears. The two averages also
disagree on sign, which is why the weight must be chosen before the run. Six dates are far too few for
a range.

## Costs

Every measure is computed four times on the **same trades and prices**: baseline, doubled baseline,
one-cent spread stress, and doubled one-cent stress. Doubling covers spread, slippage, funding and
borrow. The report also gives the cost multiple at which expectancy reaches zero.

Doubling is a stress test. It does not model orders that would not have filled.

## Confidence ranges that respect dependence

100 trades taken five a day, with a correlation of 0.3 inside each day, carry about as much information
as 45 independent trades.

1. Combine trades into one value per decision date.
2. Group dates into fixed 20-session calendar blocks. Use longer blocks if holds exceed ten sessions.
3. **Expectancy:** the existing block range in `regimes.estimate`, with a Student t range on the blocks.
   No range below eight blocks.
4. **Profit factor, risk-adjusted return, Brier skill:** resample whole blocks, keeping empty ones. No
   range below 20 blocks, because resampling is unreliable with few.
5. **Drawdown and losing runs:** no confidence range. Show where the result falls among reshuffled
   blocks, labelled as a comparison with luck.
6. Before use, each method must pass a check like `range_coverage.py`: on generated data with known
   answers, 95% ranges must hold the truth 93% to 97% of the time.

`feasibility.py` runs before any new study. Unknown outcomes are never dropped quietly: the report shows
the count, and expectancy with every unknown at its best and worst possible result. If a trade's worst
case has no limit, as with an open short, the worst case is "not available".

## Research scores are not probabilities

A score of 80 means "ranked above 60". It does not mean an 80% chance. The two are kept apart by design:

- `score` and `probability` are different fields with different types. A score cannot be read by
  probability code, even after dividing by 100.
- A probability is accepted only with an exact event, a time limit and the ID of a frozen calibrator
  whose training data ended before the decision.
- Without all three, the report says **"No calibrated probability"**. That is the right answer for
  every AEGIS strategy today.

**Calibration.** The event must be precise, such as "net result after baseline costs is above zero at
the 30-minute exit". A calibrator maps scores to chances. It is fitted on an earlier period, frozen, then
tested only on later dates. Use a two-parameter logistic curve first. Flexible curves need far more data.

- **Reliability table:** forecast against actual frequency, in at most five groups with fixed limits.
  Checking one group to within 5 points needs about 385 independent forecasts.
- **Brier score:** the average of (probability - outcome)², where the outcome is 1 or 0. Lower is better.
  Always forecasting 50% scores 0.25.
- **Brier skill:** 1 - Brier / Brier of a constant forecast. The constant is the event's frequency in the
  **training** period. Zero means no better than knowing the average.
- Show the split into reliability, resolution and uncertainty, and log loss as a second check.
- Score every forecast, including abstained candidates through their shadow outcomes. Scoring only the
  trades taken would hide the misses. Unknown outcomes give a best and worst Brier score.

A probability may be shown to users only when the test period has at least eight blocks and the range for
Brier skill is above zero. **Good calibration is not profit:** strategy A above can be perfectly
calibrated at 70% and still lose money.

## Abstention and missed opportunities

A rule that stays out must be judged on both sides of that choice.

| Measure | Definition |
| --- | --- |
| **Coverage** | Traded / (traded + abstained) |
| **Losses avoided** | Sum of negative shadow results |
| **Gains missed** | Sum of positive shadow results. Never shown without the row above |
| **Value of abstaining** | Minus the average shadow result of skipped trades. Positive means staying out helped |
| **Better than chance** | That value less skipping the same number at random within each date and side |

- Shadow outcomes use the same engine, entry, exit and costs, and never enter the main result.
- `no_entry` and `unknown` rows have no shadow result. They are counted, not guessed. A break that gapped
  past its level needs a new entry rule, which is a new experiment.
- `capacity` rows are reported apart, because a full book is not a decision about quality.
- Trading less can look better only because the strategy loses. The random comparison catches that. It
  extends the method already in `quant_study.py`.

## Market regimes

- Use the label known at the decision, never a later one.
- Name each definition. AEGIS has three that share words: `spy.sma20_ema20.v1`, `spy.sma200_slope.v1` and
  `market.10_month.v1`. Results under different definitions are never put in one table.
- Each experiment names one primary definition in advance. Others are description only.
- Show trades, dates, blocks, net and doubled-cost expectancy and unknowns for every state, including
  empty ones. Below eight blocks, no range.
- "Works in rising markets" needs a range on the **difference** between states, not one state that passes
  and another that fails. State results never rescue a failed main result.

## What exists and what is missing

| Need | Today | Plan |
| --- | --- | --- |
| Win, loss, break-even | `setup_study`, in R, per trade | New shared version by date. Old one stays |
| Profit factor, closed drawdown | `backtest/report.py`, in R | Keep. Add the marked-book version |
| Losing runs | `backtest/diagnostics.py`, by exit date | Add the luck comparison |
| Block ranges, feasibility | `regimes.py`, `feasibility.py` | Reuse |
| Abstention | `quant_study.py`, one filter | Generalise |
| Daily marked book | None. `forward_paper.py` (PR #21) values its book at rebalances | Needs daily marks to give a true drawdown |
| Probabilities, Brier score | None | New, last |

## Build order

Each step is its own PR, offline and tested on generated data.

1. **Ledger and payoff measures**, with the four cost cases and unknown bounds.
2. **Ranges**, with the coverage check.
3. **Abstention and regimes.**
4. **Book measures:** drawdown, losing runs, risk-adjusted return. Needs a sizing rule and daily marks.
5. **Calibration.** Wait until frozen forecasts exist. No strategy produces any today.

Existing reports stay byte-identical. The engine is reached through new commands only. Past studies are
not re-scored. If someone later wants that, it needs its own request and an `inspected` label.

**Tests for every step:** answers worked out by hand; a second independent calculation; mirrored longs
and shorts; empty, flat, all-win, all-loss and unknown cases; identities (expectancy equals gains less
losses, doubled costs equal net less cost); no-edge data that must show no edge; and planted faults that
must be caught.

## Decisions needed

| | Question | Recommendation |
| --- | --- | --- |
| 1 | Main weight | Equal by decision date, in basis points |
| 2 | Primary regime definition | `spy.sma200_slope.v1` for daily and monthly work. Choose an intraday one before any intraday test |
| 3 | Cash rate for risk-adjusted returns | One-month Treasury bill, with its source and date recorded |
| 4 | Forward paper adapter | Thena owns the journal. The engine reads a frozen export and never writes to it |
| 5 | Start building | Steps 1 and 2 only. Review before step 3 |

## Limits

These measures describe assumed fills. They cannot repair hand-picked stock lists, inspected dates or
missing data. More measures also means more chances to find something that looks good, so each
experiment still has one main measure, chosen before the run.

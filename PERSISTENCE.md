# Do our ranges survive long market conditions?

Steps 1 to 3 of [CONFIDENCE_DESIGN.md](CONFIDENCE_DESIGN.md), with generated numbers only. No model is trained, no price is read and no probability is shown.

| Step | Where |
| --- | --- |
| 1 · Frozen forecasts, tied to the exact decision | [forecasts.py](forecasts.py) |
| 2 · Brier improvement, same-day ranking, reliability table, reasons for withholding | [calibration.py](calibration.py) |
| 3 · This assessment | [scripts/persistence_assessment.py](scripts/persistence_assessment.py) |

## Registered before the only run

Written and committed on 26 December 2026 NZ. The seed is 20261227, with 10,000 generated tests for each of 214 cases. Nothing is run again to get a better number.
Before this, only the generator was tested, with other seeds. I timed 20 tests in eight cases and looked at no rates.

**What is measured.** Thena requires a positive lower bound for two things, so both are tested where the truth is exactly zero:

1. **Kept trades**: the average result by date of the trades a filter keeps.
2. **Benefit**: the filter against taking every trade, by date, on the same slots. A skipped trade counts as zero.

The Brier improvement and the same-day ranking are tested in the same way.

**The generated market.** Trades of one day share 30% of their variance. A day has 0 to 9 candidates. Market conditions last 1, 5, 20, 60, 126 or 252 sessions. They end
after a fixed time, after a random time, or fade. The market lasts, or the filter's habit of skipping, or both. Tests are 160, 400 and 800 sessions, and 2,016 and 4,032 for long conditions.
Extra cases have holds of 5 and 10 sessions, one or five trades every day, and wild periods with twice as many candidates and 2.5 times the movement.

| Method | A block is |
| --- | --- |
| M2 | As now: 20 sessions, or eight holds if longer |
| 1x, 2x, 4x | At least one, two or four times the declared condition |
| conditions | Whole conditions, joined until they are as long as an M2 block. It is told the true limits, which nobody knows in reality |
| widest | The widest of M2, 1x and conditions |

**Marks.** False alarms at zero: at most **3.5%**, agreed by Thena. The range holds the truth: 93% to 97%, as registered before.

- `PASS`: both. `FAIL`: too many false alarms, or below 93%. `WITHHELD`: fewer than 500 of 10,000 tests could give a range.
- `SAFE`: few false alarms, but above 97%. The range is wider than it promises. It is listed apart and does not count as a pass.
- A method is **validated up to N sessions** for one test length if every case of that test length with conditions up to N passes, in both measures. `SAFE` is reported beside it, for Thena to judge.
- Below eight blocks there is no range, as in M2.
- **Adopting a filter** needs both lower bounds above zero. How often that happens is shown for a useless filter on good trades, a useful filter on worthless trades, both useless, and both real at 10 bp.
  Real ones have no mark. A method that never finds anything must be visible.

**Where this differs from the design, decided before the run.** Two money measures were added, because Thena asked for them. The Brier and ranking cases use random ends only. Block sizes 2x and 4x, longer tests and the word `SAFE` are new.
The counts are uneven in the main cases, with one or five a day as extra cases.

## Results of the only run

Run once on 26 December 2026 NZ from commit `078343f`. All 214 cases are in [results/](results/). `python3.13 -B scripts/persistence_summary.py` prints the tables again.

**No range for money results is validated beyond conditions of one session.** So no calibrated probability, confidence range or predictive filter can be used. The code keeps `VALIDATED = 0`.

Worst rate of false alarms over all ways a condition can end and last, for the two money measures. The mark is 3.5%.

| Condition lasts | M2 today, 800 sessions | Four times longer blocks, 800 | Told the true conditions, 800 | M2, 4,032 sessions (16 years) |
| ---: | ---: | ---: | ---: | ---: |
| 1 | 3.0% pass | 3.0% pass | 2.9% | |
| 5 | **5.0%** | **5.0%** | 2.8% | |
| 20 | **13.6%** | **5.0%** | 2.8% | |
| 60 | **26.1%** | withheld | 3.4% | **24.3%** |
| 126 | **32.7%** | withheld | 3.4%, holds the truth 92.6% | **32.8%** |
| 252 | **37.7%** | withheld | withheld | **37.1%** |

1. **More data does not help.** With conditions of a year, M2 is wrong 37% of the time after 3 years and still after 16.
2. **Longer blocks help, but not enough.** Even four times the condition gives 5% to 5.5%, because blocks still cut conditions in two, and the lengths vary.
3. **Knowing the true start and end of each condition works, up to 60 sessions.** Nobody knows them. It cannot work at all when conditions fade slowly, so it is not validated either.
4. **What does harm is a lasting market, not a lasting habit of the filter.** All cases where only the habit lasts pass.
5. **The same-day ranking passes at every length, up to 252 sessions.** Comparing within one day and side removes the shared market. This is the most promising direction.
6. **The Brier improvement** passes with M2 for conditions up to 5 sessions, and up to 20 with four times longer blocks and 800 sessions.
7. **Holds of 5 and 10 sessions, one or five trades a day, and wild periods** fail with M2 as well, at 3.5% to 21.9%.

**How often a filter would be adopted**, with both lower bounds above zero, 800 sessions and random ends:

| Condition lasts | Method | Useless filter, good trades | Useful filter, worthless trades | Both real, at 10 bp |
| ---: | --- | ---: | ---: | ---: |
| 1 | M2 | 1.3% | 1.3% | **38.0%** |
| 5 | M2 | 0.1% | 0.1% | 4.0% |
| 20 | M2 | 0.0% | 0.0% | 0.7% |
| 60 | True conditions | 0.0% | 0.0% | 0.0% |

Asking for both is safe, but it almost never finds a real edge of this size. The low rates of wrong adoption are not a validation. They are low because a 10 bp edge rarely shows here.
With 4,032 sessions and year-long conditions, M2 already adopts a useless filter in 4.1%.

## What I propose next, for Thena

1. Keep every probability and range for money results withheld.
2. Register a new assessment for the **benefit against skipping at random on the same day and side** (M3). It should be as safe as the ranking, for the same reason. It can show that a filter chooses well. It cannot show that a strategy makes money.
3. For "does it make money", report results with their number of separate conditions, and no range. Rawiri and Thena decide whether that is enough for any later step.

## Limits

- A generated market. The share of 30%, the noise of 100 bp and the forms of the conditions are choices, not measurements.
- The ranking and Brier cases use random ends only. The ranking was tested without lasting differences **between** shares, such as one sector doing well for months. Those could break it. That needs its own case before it is trusted.
- With this many cases, some miss or pass a mark by chance. Results near 3.5% decide nothing alone.

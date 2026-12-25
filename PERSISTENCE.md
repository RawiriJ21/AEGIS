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

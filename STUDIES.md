# Every study AEGIS has run

One row per question, so a parked idea is not retested by accident. Update this file in the same pull
request as any new study, before its result is known. Checked against the README and pull requests on
23 December 2026.

**Status words:** `passed` met a mark set in advance. `failed` missed it. `parked` was stopped and needs a new
reason to reopen. `exploratory` had no mark set in advance, so it proves nothing either way. `paused` is
unfinished. `audit` tested the software or data, not a strategy.

| ID | Question | Data | Versions | Status | Result |
| --- | --- | --- | ---: | --- | --- |
| S01 | Do swing pullbacks and retests make money? | Hand-picked stocks, 2022-24, then 2025 | 3 entry rules, 2 sides | exploratory | On an invented USD 10,000, 2025 ended at 10,301 long and 9,919 short. 84 closed trades in all. [#8](https://github.com/RawiriJ21/AEGIS/pull/8) |
| S02 | Which of five intraday entries works best? | A few hand-picked stocks, late 2025 | 5 entry rules | exploratory | Figures not recorded in Git. [#8](https://github.com/RawiriJ21/AEGIS/pull/8) |
| S03 | Do other entries and exits help? | Same stocks, Nov-Dec 2025 | 4 more rules | exploratory | Figures not recorded in Git. [#8](https://github.com/RawiriJ21/AEGIS/pull/8) |
| S04 | Does skipping quiet breaks help? | 36 sessions, Nov-Dec 2025 | 1 | exploratory | Unfiltered: 42 candidates, 12 trades for +3.547R in the first 20 sessions, then 2 for -0.513R in the last 16. The filter skipped two winners worth 2.415R and avoided no losses. It skipped neither later trade. See note. [#8](https://github.com/RawiriJ21/AEGIS/pull/8) |
| S05 | Does a tighter stop help the 30-minute exit? | Same 36 sessions | 1 | exploratory | On the 53 trades from S06, 12 stops tightened and the net change was 0.000R, also at doubled costs. No figure is recorded for the 36 sessions alone. See note. [#8](https://github.com/RawiriJ21/AEGIS/pull/8) |
| S06 | Does the breakout travel to other stocks and dates? | 24 stocks, 60 sessions in 2023, 2024 and 2025 | 1 rule, 4 views | exploratory | 159 candidates: 56 no entry, 50 unknown, 53 trades. +0.193R in total, mean +0.004R, or -0.043R at doubled costs. Without PLTR -2.426R in total. See note. April 2026 is held in reserve, unopened. [#8](https://github.com/RawiriJ21/AEGIS/pull/8) |
| S07 | Do related stocks converge? | 6 pairs, 2021-25 | 2 fits | exploratory | Eligible pairs clustered in rising markets. [#8](https://github.com/RawiriJ21/AEGIS/pull/8) |
| S08 | Do falling-market breakdown shorts beat the market and the stock list? | 12 hand-picked stocks, 2021-25 | 1 | failed | At doubled costs the hedged result was -6.18 bp. At normal costs its range ran from -116 to +176 bp. [#11](https://github.com/RawiriJ21/AEGIS/pull/11) |
| S09 | Does prior strength help choose between signals? | Same 12 stocks | 1 | parked | Seven blocks against a minimum of eight. 14 of 16 dates were in 2022. [#12](https://github.com/RawiriJ21/AEGIS/pull/12) |
| S10 | How much does S09 lean on one year or stock? | Same results | 0 | parked | Rawiri ran it once at `5400fc6`. In falling markets, the gap between the strongest longs and all longs went from +68.95 bp to -167.17 bp without 2022, and to -31.12 bp without XOM. It leaned on one year and one stock. [#13](https://github.com/RawiriJ21/AEGIS/pull/13) |
| S11 | Why does tech have more unknown trades? | S06 discovery dates | 0 | audit | 49 of 50 unknowns had different daily and first-minute opens. Mostly a Nasdaq pattern. [#14](https://github.com/RawiriJ21/AEGIS/pull/14) |
| S12 | Can Alpaca supply stocks that no longer trade? | Six delisted names, 2016-25 | 2 probes | paused | Bars exist, but its inactive list misses five of six names. [#19](https://github.com/RawiriJ21/AEGIS/pull/19) |
| S13 | Can SEC files rebuild a past stock list? | One quarter of 2023 | 0 | paused | 89.9% of stocks identified. Six of the busiest 500 were not. [#18](https://github.com/RawiriJ21/AEGIS/pull/18) |
| S14 | Has momentum beaten the US market? | Published portfolios, 1927-2025 | 1 | passed | +6.46% a year before costs, range +4.09% to +8.84%. Since 2000 it is +2.21%, range -2.33% to +6.75%. [#20](https://github.com/RawiriJ21/AEGIS/pull/20) |
| S15 | Is the breakout engine correct? | Generated prices | 0 | audit | Arithmetic is right, with five discrepancies. No edge on random prices. Breakouts stay parked. Fixes are proposed in [#25](https://github.com/RawiriJ21/AEGIS/pull/25), and nothing is built. [#22](https://github.com/RawiriJ21/AEGIS/pull/22) |
| S16 | Does monthly momentum work going forward? | Prices that do not exist yet | 1 | paused | Rehearsed with made-up prices only. Not activated and not approved. The rules are now draft 4: [#21](https://github.com/RawiriJ21/AEGIS/pull/21), then [#35](https://github.com/RawiriJ21/AEGIS/pull/35) to [#61](https://github.com/RawiriJ21/AEGIS/pull/61) |
| S17 | Do our 95% ranges stay honest when market conditions last? | Generated numbers, 214 cases | 6 methods | failed | For money results no method passes beyond conditions of one session. False alarms reach 5.0% at 5 sessions and 37.7% at a year, against a mark of 3.5%. The same-day ranking passes up to a year. Registered at `078343f`, run once. [#89](https://github.com/RawiriJ21/AEGIS/pull/89) |
| S18 | Can we test an exit without rewarding it for leaving early? | Generated prices, 37 cases | 1 | audit | Yes, on average. All 34 marks passed: without skill within 3.3 bp, where the old control was wrong by up to 840 bp. It says nothing about a real stop. Registered at `c24e797`, run once. [#93](https://github.com/RawiriJ21/AEGIS/pull/93) |
| S19 | Can we test how well AEGIS chooses, in markets that last? | Generated numbers, 104 cases | 1 | audit | Not yet. In the registered cases, against peers of the same day, side and sector, no failure in 82 cases with a mark: worst false alarms 2.7%, mark 3.5%. About 90 practice cases shaped the method. **Not accepted:** later practice with shares that react differently and trades of unequal length gave up to 27% false alarms. Registered at `295e2a6`, run once. [#98](https://github.com/RawiriJ21/AEGIS/pull/98) |
| S20 | Does a ten-month trend brake on the momentum core avoid big losses, keep the profit, and beat holding less? | Saved history of S14, 1928-2025 | 1 | failed | Four of five marks. +1.76 points a year over holding less at doubled costs, range -1.21 to +4.73. It kept 82% of the profit, and the worst fall was 54.5% against 76.5%. Practice found a mild brake in 44% of tries. Registered at `15570df`, run once. [#126](https://github.com/RawiriJ21/AEGIS/pull/126) |
| S21 | Does a steadier trend brake, chosen on invented markets, help the momentum core in markets AEGIS had not seen? | Europe, Japan, Asia Pacific, 1992-2025 | 1 | passed | All five marks. A score of +3.15 points a year over holding less at doubled costs, range +0.52 to +5.78. Of it 2.50 is return and 0.66 credit for smaller large losses. Against no brake the return is 0.20 better. The average of three regional worst falls was 38.4% against 62.6%. Second trend brake tested, after S20 failed. The brake of S20 did about as well here. Registered at `4291613`, run once. [#127](https://github.com/RawiriJ21/AEGIS/pull/127) |

**Designed and not run:** when does a smaller position help, and what does it cost? Ten invented markets, five sizing methods. [#105](https://github.com/RawiriJ21/AEGIS/pull/105) waits for Thena. It gets a row before it runs.

**S20, failed:** a ten-month trend brake on the momentum core, registered at `15570df` and run once on 27 December 2026. See [CORE_BRAKES.md](CORE_BRAKES.md). Its row is in the shared register of [#80](https://github.com/RawiriJ21/AEGIS/pull/80), beside S17 to S19.

**S21, passed:** a steadier brake in Europe, Japan and Asia Pacific, 1992 to 2025, registered at `4291613` and run once on 27 December 2026. See [STEADY_BRAKE.md](STEADY_BRAKE.md). Its row is in the shared register of [#80](https://github.com/RawiriJ21/AEGIS/pull/80).

## What this adds up to

- **Two studies in 21 passed a mark set in advance.** S14 is a published result about broad portfolios, before costs. S21
  is about foreign regions, after costs, and followed a failure of the same idea in the US. Neither is evidence about any
  AEGIS trade list.
- Versions counts the rule variants looked at. With about 20 looked at, roughly one would clear a
  1-in-20 bar by luck alone, even if none worked.
- **Note on S04 to S06.** These figures come from section 4 of Rawiri's 0.7.3 handoff, copied from his Terminal
  output on 22 December 2026. Nobody else has reproduced them.
- The software work of 22 and 23 December, #26 to #62, added no study and no result about any strategy.
- No figures were found for S02 or S03. They can be replayed offline from saved data. That needs its own request, and
  would not turn them into fresh evidence.

## Before adding a study

1. Give it a new ID, the question and the pass mark, and commit that first.
2. Run `feasibility.py`. If the data cannot find a realistic edge, do not run the study.
3. Record the result even when it fails, and count every version tried.
4. Never reopen a `failed` or `parked` row. Start a new one with a new reason and unseen dates.

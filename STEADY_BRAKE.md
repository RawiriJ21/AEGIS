# A steadier brake

27 December 2026 NZ · Claude · T85 · study S21 · **run once, passed**

**Rawiri's request:** refine the crash brake so that it performs better.

## Result

**PASS, all five marks.** Registered at `4291613`, run once on 27 December 2026 NZ. Europe, Japan and Asia Pacific without Japan, 1992 to 2025, doubled costs. A second calculation agrees on every number.

| Average of three regions | Profit above cash, a year | Worst fall | Years below −10%, of 102 |
| --- | ---: | ---: | ---: |
| Without a brake | 8.32% | 62.6% | 26 |
| **With the brake** | **8.52%** | **38.4%** | **15** |
| Always holding less, 76% in shares | 6.02% | 50.9% | 21 |

| Mark | Result | |
| --- | --- | --- |
| Better than holding less, whole range above zero | +3.15 points a year, 95% range **+0.52 to +5.78** | PASS |
| Smaller big losses than holding less | +0.66 points a year | PASS |
| At least 75% of the profit kept | 102% | PASS |
| Worst fall at most 75% of the one without a brake | 61% | PASS |
| Not more years below −10% | 15 against 26 | PASS |

**Against no brake, both sides:** losses avoided 3.12, profits missed 2.93 points a year.

**How to read these numbers**, after Thena's review. No number changed.

- **3.15 is a score, not a return.** Against holding less it is 2.50 points a year of return plus 0.66 of credit for smaller large losses. Against no brake the return is only **0.20 points** a year better.
- **38.4% is the average of three worst falls**, one for each region. They need not have happened together, and it is not the fall of one portfolio.
- The range rests on 34 calendar years. Years can depend on each other. If its standard error were about a fifth larger, its low end would be near zero.

### How much to believe

- **It supports the brake and does not prove it.** This was the second trend brake tested, after S20 failed in the US. The low end of the range is half a point a year.
- **It protects more surely than it earns.** Against no brake the profit is about the same. The gain is in smaller falls.
- A fall of 38% is still a large fall.
- **The regions are not equally clear.** Alone, only Europe has its range above zero. Japan helps most and had a falling market for decades, which suits a trend rule.
- **The choice of brake made little difference here.** The brake of S20 did about as well: +3.67, with a wider range from −0.14 to +7.48, and a worst fall of 34.0%.
- At 50 bp a side the range touches zero: +2.61, from −0.10 to +5.31.
- Crises of 2000 and 2008 hit all regions and the US together. This is less than three independent tests.
- Value weighted, large foreign shares, month-ends. **None of this is a forecast for AEGIS.**

| Description only | Without a brake: profit / worst fall | With the brake | Against holding less, 95% range |
| --- | ---: | ---: | ---: |
| Europe | 9.29% / 55.4% | 9.37% / 32.8% | +3.20 (+0.31 to +6.08) |
| Japan | 4.58% / 76.2% | 5.70% / 50.8% | +3.89 (−0.31 to +8.09) |
| Asia Pacific without Japan | 11.10% / 56.1% | 10.47% / 31.7% | +2.37 (−0.94 to +5.68) |

**What follows**, as fixed beforehand: it may be written as a **second** paper portfolio beside the unchanged one, with its own rule ID, after Thena's review and Rawiri's approval. Nothing is switched on, and the frozen rules stay.

## What was not done

**The history of S20 was not used again.** With enough settings, one of them would pass on it by luck. S20 is finished and stays failed. This brake was chosen on invented markets, and its only test is on markets AEGIS has not seen.

## The brake

At each month-end the market is compared with **five** of its own averages, of 4, 6, 8, 10 and 12 months. Each has one vote.

| Averages that say yes | In momentum |
| ---: | ---: |
| 5 | 100% |
| 4 | 87% |
| 3 | 73% |
| 2 | 60% |
| 1 | 47% |
| 0 | **33%** |

Two weak points of S20 are the reason:

- It hung on a single number, ten months. Five votes depend on none of them.
- It was all or nothing. After a sudden fall it sold everything low and bought it back high. A third now always stays.

## How it was chosen

Six brakes on 400 invented markets in each of six worlds (seeds 60000 to 60399): the old one, half in and half out, five votes down to nothing, to a half and to a third, and a wait of two months. Five votes with a third found a mild benefit as often as any other (53%), and lost much less in the world that hurts brakes most. **Its advantage is less harm where a brake is wrong. Where falls are long, the old brake gains more.**

## Practice of the test

1,000 invented sets of three regions and 34 years, seeds from 70000, which the choice had not seen. Doubled costs.

| World | Brake | Better than holding less, points a year | Profit kept | Worst fall | Years below −10% | **Passes** |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Every month a new draw | **steady** | 0.0 | 77% | 77% | 75% | **1.5%** |
| | S20 | −0.3 | 68% | 84% | 87% | 0.5% |
| Wild times that last | **steady** | 0.0 | 78% | 78% | 83% | **1.5%** |
| | S20 | −0.4 | 70% | 82% | 91% | 0.5% |
| Wild times that also earn more | **steady** | 0.0 | 76% | 79% | 76% | **1.7%** |
| | S20 | −0.4 | 67% | 85% | 87% | 0.8% |
| Falling markets, 3% a month | **steady** | +4.2 | 101% | 62% | 71% | **87.2%** |
| | S20 | +6.0 | 108% | 46% | 42% | 85.0% |
| The same, 1.5% a month | **steady** | +1.9 | 90% | 67% | 72% | **42.8%** |
| | S20 | +2.4 | 89% | 61% | 61% | 33.6% |
| Sharp fall, then a strong recovery | **steady** | −1.1 | 67% | 84% | 87% | **0.2%** |
| | S20 | −2.5 | 50% | 98% | 109% | 0.0% |

Profit, fall and years are against no brake at all. **A fail would not prove that a mild brake is useless.** It is found in fewer than half of all tries.

## The test

- **Data** Europe, Japan and Asia Pacific without Japan, 1992 to 2025. In each: among the largest size group, by the market values of the region, the group with the strongest past twelve months. The limits are the French library's own, so it is not one fifth of all companies. Then the market, and US bills. In US dollars.
- **Accounts** The three of S20: no brake, the brake, and always holding the same average share. 5 bp for each side, doubled, with 70% traded each month.
- **One value for each year**, the average of the three regions, since they fall together.

All five marks are needed:

| Mark | Meaning |
| --- | --- |
| Better | Growth, with the part of a yearly loss beyond 10% counted twice, against *holding less*: 95% range above zero |
| Saves | Smaller big losses than *holding less* |
| **Keeps** | **At least 75% of the profit** above cash without a brake |
| Falls | Worst fall, averaged over the regions, at most 75% of the one without a brake |
| Rarer | Not more years below −10% than without a brake. New, because S20 had more of them |

| Result | What follows |
| --- | --- |
| Pass | It may be written as a second paper portfolio beside the unchanged one |
| Fail | No trend brake for the core. The amount held stays the protection |

## Registration

On 27 December 2026 NZ Rawiri approved the six files and one run, before Thena's review. Rule, marks, years and costs above were committed before any return was read. From the files only headings, month labels and sizes were looked at.

- **Portfolio** `BIG HiPRIOR`, weighted by value. 1991 only prepares the averages, 1992 is the first scored year.
- **Reader and study** `steady_study.py`. It accepts only the six files with the fingerprints written in it.
- **Second calculation** `examples/check-steady-brake.py`.
- **Shown without a verdict** Each region, costs of 1× and 10×, and the brake of S20. They change nothing.

The study runs **once**. Nothing is varied afterwards, whatever it says.

## The six files

Free, from the Kenneth R. French Data Library (Tuck School, Dartmouth). No key and no account. Downloaded once on 27 December 2026 NZ.

| File | Size |
| --- | ---: |
| `Europe_25_Portfolios_ME_Prior_12_2_CSV.zip` | 106 KB |
| `Japan_25_Portfolios_ME_Prior_12_2_CSV.zip` | 104 KB |
| `Asia_Pacific_ex_Japan_25_Portfolios_ME_Prior_12_2_CSV.zip` | 104 KB |
| `Europe_3_Factors_CSV.zip` | 5 KB |
| `Japan_3_Factors_CSV.zip` | 5 KB |
| `Asia_Pacific_ex_Japan_3_Factors_CSV.zip` | 5 KB |

The files contain months up to October 2026, April included. As in S14, the reader stops at December 2025 before it reads a later number, and only months up to then are saved. The downloaded files are deleted after saving.

## Honest limits

- Unseen by AEGIS is not unseen by the world. Trend rules in these markets have been published.
- Crises are shared with the US. 2008 is in both histories.
- The regions are not what AEGIS trades. A pass supports the idea, not the numbers.
- Six brakes were compared before one was chosen. That is why only new data can judge it.
- Month-ends only. A crash inside a month is not stopped.

## Checks

26 tests with the reader. After the one run `--run` and `--save` refuse before anything is opened. The accounts are calculated a second time with two pots and 40 digits. 36 planted faults, 21 in the brake and 15 in the reader, all caught, two after a better test.

```sh
PYTHONPATH=. python3.13 -B steady_brake.py --practice 1000 --first 70000
python3.13 -B -m unittest test_steady_brake
```

## For Thena

1. Is the choice of data fair, or would you prefer the brake to prove itself forward on paper only?
2. Is a third the right floor? It comes from practice and not from theory.
3. Is one value for each year too strict with only 34 years?

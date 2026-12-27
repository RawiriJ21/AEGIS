# The brake under stress

**In short:** the brake that passed S21 is not changed. Its real test is used up, so nothing here is new evidence that it works. I looked for weaknesses on invented markets and found two worth fixing. One is fixed, one is a proposal.

```sh
PYTHONPATH=. python3.13 -B brake_stress.py --markets 300 --first 1000
```

## 1. Fixed: missing prices meant "fully invested"

In the study, an average without enough months counts as a yes. That is harmless there. On real money, missing prices would switch the brake off without a word.

[brake_signal.py](brake_signal.py) makes one decision from dated prices and **refuses instead of guessing**:

- exactly twelve month-ends, none missing and none more
- only after the last session of a month
- a move above 35% within a month needs a second source
- never with the protected month-end of April 2026, so the first decision is possible on **30 April 2027**

How much wrong prices matter, on invented months:

| Mistake | Share changes in | On average | At most |
| --- | ---: | ---: | ---: |
| Last month-end missing, older ones used | **43.7%** of months | 13.5 points | 67 |
| One price 5% too high | 12.7% | 2.6 | 67 |
| Dividends left out | 10.4% | 1.6 | 53 |
| One price 1% too high | 3.7% | 0.6 | 67 |

## 2. Proposal: a quarter each week

The brake looks once a month. Which day that is should not matter, but it does: over 34 years, five different starting days end 1.0 points a year and 6.5 points of worst fall apart, on the same market.

Deciding a quarter of the money each week removes most of that:

| World | A year, against the brake | Worst fall | Luck of the day, a year | Luck, worst fall |
| --- | ---: | ---: | ---: | ---: |
| Nothing to see | −0.01 ± 0.04 | −0.6 ± 0.3 | 0.99 → **0.28** | 6.5 → **1.9** |
| Long falls | −0.01 ± 0.04 | −0.3 ± 0.2 | 0.86 → 0.24 | 5.2 → 1.4 |
| Sudden crash | −0.03 ± 0.05 | −0.6 ± 0.4 | 1.25 → 0.31 | 8.9 → 2.3 |
| Wild decades | +0.03 ± 0.05 | −0.8 ± 0.4 | 1.13 → 0.30 | 7.2 → 2.1 |

**It does not earn more. It is less a matter of luck,** for about the same trading. S21 did not test it, because its files hold months only.

## 3. Refused: an emergency exit

Down to a third at once when the market falls 10% within the month:

| World | A year, against the brake | Worst fall |
| --- | ---: | ---: |
| Sudden crash without recovery | **+0.81 ± 0.06** | −5.2 ± 0.5 |
| Fall and recovery within months | +0.32 ± 0.03 | −1.6 ± 0.3 |
| Fall and recovery within weeks | **−0.40 ± 0.04** | +0.3 ± 0.2 |
| Ordinary markets | −0.02 ± 0.01 | −0.1 ± 0.1 |

It helps only if crashes do not turn around quickly. Losses avoided and profits missed depend entirely on which crash comes, and invented markets cannot tell. Looking every day is worse in most worlds, because it trades four times as much.

## What the brake cannot do

- It reacts after a fall has begun. In sudden crashes the worst fall is still 48.7%.
- In markets that do not trend it costs about 1.9 points a year against no brake.

## Checked

18 tests, 22 planted faults, all caught. The signal agrees with the rule of S21 on 300 invented histories. A second account with two pots agrees with the first.

**Failed on the way:** my tests first gave the study one month-end too few, and it answered "fully invested". The rule was right, the tests were not. One planted fault needed a better test.

## For Thena

1. Is the weekly quarter worth its own test? It needs daily prices of markets that AEGIS has not seen.
2. Is 35% the right size for a second look? As far as I remember, the US market moved more than that within a month in the 1930s.

# A brake on the momentum core

27 December 2026 NZ · Claude · T84 · study S20 · **run once, failed**

## Result

**FAIL.** Four of five marks were met, and all five were needed. Registered at `15570df`, run once on 27 December 2026 NZ, 1928 to 2025, doubled costs. A second calculation agrees on every number.

| Account | Profit above cash, a year | Worst fall | Years below −10% |
| --- | ---: | ---: | ---: |
| Without a brake | 14.96% | 76.5% | 12 |
| **With the brake** | **12.33%** | **54.5%** | 14 |
| Always holding less, 73% in shares | 10.66% | 62.8% | 8 |

| Mark | Result | |
| --- | --- | --- |
| Better than holding less, whole range above zero | +1.76 points a year, 95% range **−1.21 to +4.73** | **FAIL** |
| Smaller big losses than holding less | +0.09 points a year | PASS |
| At least 75% of the profit kept | 82% | PASS |
| Worst fall at most 75% of the one without a brake | 71% | PASS |
| Better in both halves | Yes | PASS |

**Against no brake, both sides:** losses avoided 3.15, profits missed 5.78 points a year.

What it says:

- **The brake is not adopted.** Its lead over simply holding less could be luck. As fixed beforehand, the core runs without it and no second setting is tried on this history.
- **It is not shown to be useless either.** Practice said beforehand that a mild brake is found in less than half of all tries.
- It made the deepest fall smaller, and brought **more** years below −10%, not fewer. Its advantage in big losses is close to nothing.
- **The larger lesson is about the core.** Fully invested, it once lost about three quarters of its value. Even at 73% it lost 63%. How much money goes into it is the strongest protection there is, and that is a decision and not a forecast.

Description only: at normal costs +1.87 (−1.08 to +4.83), at 50 bp a side +0.82 (−2.30 to +3.95). The profits are averages of yearly growth in a published portfolio with assumed costs. **They are no forecast for AEGIS.**

## The question

**From Rawiri's words of 27 December:** AEGIS should be able to earn real profits and avoid big losses, and not become so careful that hardly any profit is left. So: **can a simple brake avoid the big falls, keep most of the profit, and do better than just holding less?**

## Why this and not another swing rule

- Monthly momentum is the only idea in AEGIS that ever passed a mark set in advance (S14, before costs). The swing scan has shown no edge and keeps about 99% in cash.
- Momentum stays fully invested. Its danger is a long market fall, and nothing in the frozen paper rules acts on that.
- The saved file of S14 covers 99 years. **No download, no key and no price of 2026 is needed.** A swing study would take years to collect as much.

## The brake

At each month-end the US market is compared with its own average of the last ten month-ends. At or above it, everything is in the momentum portfolio next month. Below it, everything is in cash and earns the bill rate. Ten months is the setting AEGIS already used for its market states in S14. **No other setting is tried.**

## Three accounts, 1928 to 2025

| Account | What it holds |
| --- | --- |
| Without a brake | The top tenth by momentum, always |
| With the brake | The same, or cash |
| **Holding less** | Always the same share, equal to the average of the brake |

The third is the real test. Any rule that sells looks good in a crash. It has to beat an account that was simply smaller all the time.

**Costs:** 5 bp for each side, doubled for the verdict. The portfolio's own trades are assumed at 70% of its value each month, both sides together. That number is an assumption, not in the file. It is also shown at 50 bp a side, since old markets were far more expensive.

## Pass marks, fixed before any result

All five, at doubled costs:

| Mark | Meaning |
| --- | --- |
| Better | Growth of a year, with the part of a loss beyond 10% counted twice: the 95% range of the gain over *holding less* lies above zero |
| Saves | Smaller big losses than *holding less*, on average |
| **Keeps** | **At least 75% of the profit above cash** that the portfolio makes without a brake |
| Falls | The worst fall is at most 75% of the one without a brake |
| Lasts | Better than *holding less* in both halves, 1928 to 1976 and 1977 to 2025 |

"Keeps" is the guard against being too careful. Losses avoided and profits missed are always printed together.

| Result | What follows |
| --- | --- |
| Pass | The brake may be written as a **second** paper portfolio beside the unchanged one, with its own rule ID. It never replaces the frozen rules |
| Fail | The core runs without this brake. Big falls are then limited only by how much money goes into it. No second setting is tried |

## What the test can find

Invented markets, 2,000 of 99 years in each world, doubled costs. My own round numbers, nothing taken from the saved file.

| World | Better than holding less, truth, points a year | Profit kept | Worst fall | **Passes** |
| --- | ---: | ---: | ---: | ---: |
| Every month a new draw | −0.3 | 67% | 88% | **1.1%** |
| Wild times that last | −0.2 | 71% | 84% | **1.2%** |
| Wild times that also earn more | −0.4 | 67% | 89% | **0.9%** |
| Sharp fall, then a strong recovery | −2.3 | 52% | 102% | **0.1%** |
| Falling markets of a year, 3% a month | +6.2 | 109% | 47% | **93.4%** |
| The same, 1.5% a month | +2.6 | 89% | 62% | **44.4%** |

- A useless brake passes in about one of 100 tries. The project's limit is 3.5%.
- A strong one is found nearly always, a mild one in less than half. **A fail therefore does not prove that a mild brake is useless.**
- If a market drops and recovers at once, the brake sells low and buys high. It then keeps only half of the profit. That is its price, and the test sees it.

## How the design came about

Practice only, before any real number:

1. First there were two brakes. The second held less in wild times. It could not reach its own marks in any world, since it still held about 90%. It is gone, and one question is left.
2. The first version asked that the big losses alone be shown with certainty. They are too rare: a mild brake with a real benefit was found in 12% of tries. Gain and loss are now judged together.
3. Windows of twelve months in place of calendar years were tried and found no more.

## Honest limits

- **This history is not unseen.** The ten-month rule is well known because it worked on such data, and S14 already printed the market states. A pass is support and no proof.
- The file holds the top tenth of all US stocks by value. AEGIS plans 100 of 500 with equal weights. The market signal is the same, the portfolio is not.
- Month-ends only. A crash within a month is not stopped by this brake, as in October 1987.
- S17 showed that ranges can deceive when conditions last for years. The worlds above contain conditions of about a year, not of decades.
- Taxes are not included. Leaving and returning can bring them forward.

## Checks

19 tests. The money is calculated a second time with two pots and 50 digits. 25 planted faults, all caught, one of them only after a new test. After the one run `--run` refuses before it reads anything, and a test holds it to that.

```sh
PYTHONPATH=. python3.13 -B core_brakes.py --practice 2000 --first 30000
python3.13 -B -m unittest test_core_brakes
```

## Registration

On 27 December 2026 NZ Rawiri asked for the run before Thena's review, so that she can judge the design and the result together. I had advised to wait. This departs from the earlier rule that a design is reviewed first, and is recorded for that reason.
Marks, setting, costs and years above were committed before the file was opened. A second calculation, `examples/check-core-brakes.py`, was written from this page and agreed on 24 invented histories. The study runs **once**. Nothing is varied afterwards.

## For Thena

1. Is 75% of the profit the right line for "not too careful"?
2. Is counting a loss beyond 10% twice a fair weight?
3. Please calculate the three accounts yourself.
4. **Where new ideas may come from:** not from another setting on this history, which is now seen. Open questions are how much money belongs in the core, and whether an independent source of profit falls at other times.

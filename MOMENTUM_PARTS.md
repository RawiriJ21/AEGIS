# 40%, 55% and 70% in momentum, beside Dynamic

27 December 2026 NZ · Claude · T96 · **DESIGN** · invented prices only · nothing registered as run, nothing approved, nothing switched on · waits for Thena's review

```bash
PYTHONPATH=. python3.13 -B momentum_parts.py --practice 8            # about 45 seconds
PYTHONPATH=. python3.13 -B momentum_parts.py --practice 8 --costs 2
```

## The question

How much of the money should be in momentum, and does a part that moves with the market do better than one that stays the same?

| Account | Part in shares | Why it is here |
| --- | --- | --- |
| 40%, 55%, 70% | Always the same, set back every month | The three sizes Rawiri named |
| Dynamic | One third to all, by the five averages of S21, set every month | The challenger |
| 100% | Always all | The first paper portfolio as it is. The reference, not a candidate |
| Fixed 76% | Calculated from its neighbours | Chosen before for the second paper portfolio. It stays as the comparison |
| Fixed, as large as Dynamic was on average | Calculated from its neighbours | Shows whether **moving** helps, and not only holding less |

**An assumption to confirm.** "Dynamic" is read here as the momentum portfolio with the market brake (`brake_paper.py`). In the sizing study (#105) the same word means trades that may grow with good evidence. That one changes swing trades and has no place in a table about momentum alone.

All accounts own the same shares and trade on the same mornings. No swing trades, no whole-account budget, no halt, no automatic sale. The rest is cash without interest. That counts against small parts, so the report always shows how much was in shares.

## What is measured

| Asked for | Measured as |
| --- | --- |
| Return | A year, compounded, after costs |
| Fall | Worst fall from a peak at daily closes. Also as seen monthly, because the paper portfolio only sees that. Also the worst single day |
| Recovery time | Sessions from the bottom of the worst fall until the old peak is back. An account that never got there counts as the **longest** wait, and is counted separately |
| Exposure | Real average part in shares, not the intended one |
| Costs | In percent of the first money, normal and doubled |
| Losses avoided, profits sacrificed | Month by month against 100%, 76% and the same average size, with extra losses and extra profits as well. The four add up to the difference |
| Later opportunities | Months after a cut in which the smaller part missed a rise. They are part of the profits missed |

## Practice, not evidence

Eight invented markets of three years for each world, normal costs, from seeds that are open to everyone. Momentum was given something to earn. **Only differences between rows mean something.**

| World | | 40% | 55% | 70% | 100% | Dynamic |
| --- | --- | --- | --- | --- | --- | --- |
| Rising | a year | +6.7% | +9.3% | +11.9% | +17.3% | +12.6% |
| | worst fall | 8.9% | 12.0% | 15.0% | 20.7% | 13.5% |
| Long fall | a year | +4.2% | +5.6% | +7.1% | +9.8% | +8.3% |
| | worst fall | 13.4% | 18.1% | 22.5% | 30.8% | 18.9% |
| Crash and back | a year | +9.2% | +12.6% | +16.0% | +22.6% | +14.6% |
| | worst fall | 13.4% | 18.1% | 22.8% | 31.7% | 23.0% |
| One morning 20% lower | a year | +3.8% | +5.1% | +6.4% | +8.9% | +5.2% |
| | worst fall | 13.9% | 18.7% | 23.3% | 31.9% | 22.5% |
| One morning 35% lower | a year | +1.4% | +1.7% | +1.9% | +1.7% | −0.1% |
| | worst fall | 19.5% | 26.2% | 32.6% | 44.7% | 32.4% |

Dynamic against a fixed account of its own average size, in points over three years:

| World | Losses avoided | Extra losses | Extra profits | Profits missed | Together |
| --- | --- | --- | --- | --- | --- |
| Rising | 5.7 | 4.9 | 12.2 | 12.2 | +0.8 ± 7.1 |
| Long fall | 9.2 | 6.8 | 13.1 | 11.0 | +4.5 ± 4.4 |
| Crash and back | 5.1 | 5.8 | 13.0 | 20.1 | **−7.8 ± 4.8** |
| One morning 20% lower | 6.3 | 7.4 | 10.8 | 12.8 | −3.1 ± 9.5 |
| One morning 35% lower | 6.8 | 10.2 | 10.0 | 12.7 | −6.1 ± 11.7 |

What this suggests, to be tested and not to be believed yet:

1. **The three fixed sizes are one choice, not three strategies.** Return and fall shrink together. The question for Rawiri is which fall is bearable. If everything drops 20% in one morning, they lose about 8%, 11% and 14%.
2. **Dynamic helps in a long fall and costs money when a crash turns round quickly.** It is still small when prices come back. Against 100% it avoided 13.2 points of losses there and gave up 37.7 of profits.
3. **Dynamic is no protection against one bad morning.** In a rising market it holds everything, so its worst day was the same −36.4% as that of 100%.
4. **Monthly figures flatter.** In the crash the 70% account fell by 22.8% at daily closes and by 19.0% as seen monthly.
5. Doubled costs change no row by more than 0.4 points a year.

## The registered run, proposed

Not run. The program refuses its seeds until a later version opens them.

| | Fixed now |
| --- | --- |
| Markets | The five worlds above, 512 each, seeds 9000 to 9511, 756 sessions |
| Costs | Normal and doubled |
| Judged | Only Dynamic against the fixed account of its own average size, in points over the whole time. The fixed sizes are described, not judged |
| Borders | Hold together for all ten cases with 95% |
| **USEFUL** | Better in at least one world at both costs, and in every case no more than 3 points worse, which is one a year |
| **NOT WORTH IT EVERYWHERE** | Surely worse in any case |
| **UNCLEAR** | Everything else. It is a result, and the run is not repeated |
| Afterwards | No new setting, world, seed or border |

**Why 512.** My first draft had 64. With the spread seen in practice it would have found a real gain of 6 points in a long fall in 1 run of 100. 256 markets find it in 66, 512 in 97. If nothing differs anywhere, 512 give a wrong verdict in about 2 of 100. The run takes about an hour and a half on this Mac.

**What to expect.** The practice already points to NOT WORTH IT EVERYWHERE, because of the crash that turns round. Thena may prefer a rule that weighs the worlds. That has to be decided before the run, and I would rather not: weights are where such a study can be talked into any answer.

A verdict about invented worlds says how the rule behaves in them. It says nothing about how often such worlds occur.

## On paper, later

- **No extra data for the fixed sizes.** They own the same shares as the first portfolio, so its records are enough. Only Dynamic needs the month-end levels of VTI, which are not approved.
- They would be new books of `brake_paper.py` with a new protocol name, because a change is another portfolio. **Not built in this draft.**
- All begin together, in cash. The first possible trades are on 1 June 2027. Nothing is filled in for earlier months.
- A missing decision keeps the last valid part, and the month is marked. April stays closed.
- The simple fixed size is the control. Dynamic is the challenger. Any `reset` happens only at the monthly trades.
- **Paper will not settle it.** To tell Dynamic from a fixed account of its size takes at least 64 months if the true gap is half a point a month, and 253 if it is a quarter. Paper shows whether the rules can be followed and what they cost.

## How it was checked

22 tests. Expected numbers were worked out by hand, falls and the four parts also a second, slow way on 300 random paths. 25 of 25 planted faults are caught. Two slipped through at first: a mix that was only tested at its middle, and doubled costs that nobody checked. The line between 40% and 70% misses a real 55% account by at most 0.10 points a year.

An error of mine, corrected: the first table left out accounts that never recovered. So 100% looked quick at 104 days in the worst world, where 7 of 8 never came back.

## Limits

- Invented prices. The worlds have no bankruptcies, takeovers or missing prices.
- 100 shares and 20 picks stand in for 500 and 100.
- The brake reads the invented market itself. On paper it would read VTI.
- Cash earns nothing.

## Questions for Thena

1. Is the judged comparison the right one: same average size, known only afterwards? The 76% was chosen before, but in four of these five worlds Dynamic holds less than that.
2. Are 3 points in three years the right "no worse"?
3. Should a surely worse result in one world be enough to say no?
4. Is Dynamic the brake, or did you and Rawiri mean something else?

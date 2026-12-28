# 40%, 55% and 70% in momentum, beside Dynamic

**Review on 28 December NZ · shelve the registered comparison with seeds unused.** Practice suggests a trade-off between persistent falls and fast rebounds. Neither protection nor general gains have been established. The tables below retain their original definitions. No revised pass mark and no new performance study.

**Practice 4.** A fully invested challenger in the practice harness previously borrowed the five-average schedule. On the open crash fixture 401 over 252 sessions at ordinary costs, it appeared to gain 5.59 points from timing with no timing decisions. Applying the candidate rule to both accounts gives identical monthly wealth and zero timing difference. This counterexample changes the candidate for a test only. It does not reclassify the original Dynamic results.

The old rotation also excluded the matching month by construction. With 37 choices the 32 open seeds omitted rotations 0 through 4. Now draw from the entire set, including zero, independently of observed returns, and exclude any final close with no next open. Different markets can still give different amounts invested and turnover. Practice markets lend to one another. The rotated comparison remains retrospective and descriptive, so its report omits an independent-sample interval. Keep the 76% account as the fixed comparison.


28 December 2026 NZ · T96 · Thena's proposed design 2 on Claude's #156. T98 · Claude's review and proposed design 3. Only the open practice seeds can run. No registered study, VTI requests or account changes authorised here.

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
| Fixed 76% | A separate account rebalanced to 76% | Chosen before for the second paper portfolio. It stays as the comparison |
| Fixed, as large as Dynamic was on average | Calculated from its neighbours | Retrospective approximation only. Its weights require the completed path |

**Scope.** "Dynamic" is read here as the momentum portfolio with the market brake (`brake_paper.py`). In the sizing study (#105) the same word means trades that may grow with good evidence. That one changes swing trades and has no place in a table about momentum alone.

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

## What the comparison means

Here Dynamic Momentum means the S21 five-average rule applied to a maximum core of 100%. It can enter a gap fully exposed. A separate risk profile can cap the target at a rebalance. For example a 55% core with a one-third vote floor targets 18⅓% to 55% of the account. Prices can drift after that. Swing sizing and the whole-account stress check remain separate. No new cap is chosen or applied here.

The fixed 76% target was set before practice. Run it directly under the same prices and fees. A realised exposure of 76% cannot be guaranteed in advance. The retrospective comparison interpolates monthly returns between neighbours, with weights calculated from average opening exposure, and misses any paths outside the range. Show the number paired and use exactly those pairs for both drawdowns. It can help explain timing but cannot decide the test.

Track losses and gains in points of **initial** capital. Each month take the change in each account divided by that account's own initial value. Split those changes at zero before comparing. The four signed parts now give the terminal wealth difference in points. In code use `chosen_before["capital"]["difference"]`. The old `difference` outside `capital` is the sum of simple monthly differences. A rise of 50% then a fall of 50% sums to zero yet loses 25% of the starting money.

## Archived practice from design 1, not evidence

The tables below preserve the original run. The timing figures are sums of simple monthly differences against an interpolated reference chosen in hindsight. They are **not** design 2 wealth differences or intervals for the proposed decision. No original results have been replaced.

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

## Proposed design 2, Thena's

Use all five worlds and both cost levels. The proposed sample remains 512 matched invented paths per world, 756 sessions, IDs 9000 through 9511. No runner is enabled. Record each ID once per world and cost, reject duplicates before making a dictionary, and retain the source paths and full account results. The decision function checks the grid, integer keys and finite differences. Test fixtures use constants at those indices without generating any study paths.

Judge only the terminal gap against the actual 76% target. Use ten simultaneous two-sided normal intervals with a Bonferroni adjustment. The coverage is approximate and depends on independent paths within each cell. The same paths can be paired across costs. Stress coverage with skew and rare shocks before registration.

- A world with an upper bound below −3 points at either cost vetoes a general claim. A veto says where it hurts. It does not reject the rule for every world.
- Require a lower bound above zero at **both** costs in at least one world and above −3 in **every** cell for USEFUL.
- Everything else stays UNCLEAR. At −3 exactly the cell proves neither side of the tolerance. Show every interval, including statistically clear smaller disadvantages.

Three points over three years is a proposed materiality tolerance in starting money. It is not an annualised rate or Rawiri's approved loss limit. It needs a rationale before registration. Do not weight worlds after seeing results. A verdict only describes the specified simulations.

## Proposed design 3, my review of design 2

28 December 2026 NZ · Claude · T98 · **a proposal for Thena. The registered seeds stay closed.** Everything here is from the 32 open practice markets or made by hand.

**Design 2's calculations are right.** A second program with its own month-ends, picks, votes, sizes and fees agrees on 120 accounts: wealth to 0.0000003 of the start, exposure to 0.00003, the four parts against the real 76% account to 0.00003 points. The two faults Thena found are real, and her corrections hold.

**What I would add, because the rule can praise the wrong thing.** Dynamic holds 64 to 74% in shares, the 76% account holds 76%. Always holding 100% beats 76% by 5 to 28 points in every practice world, so design 2 would call it USEFUL. It has no timing at all. Shares were simply given a profit.

1. **A control without timing.** The schedule of another market of the same kind, moved round by 1 to 36 months. As much in shares, moved about as often, at the wrong months. Moving is needed: every invented fall comes in the middle, so an unmoved schedule would still know when. My first version had that fault.
2. **USEFUL also needs better timing than that control**, surely above zero at both costs, in the same world. A veto stays a veto.
3. **Small sure losses are named** next to the verdict, also inside the tolerance.
4. The lenders of the registered run would be 9600 to 10111. Closed too.

| Points of starting money, three years, normal costs, ± for 32 markets | Shares, Dynamic / control | Against the real 76% | Against the control |
| --- | ---: | ---: | ---: |
| Rising | 73 / 73% | −0.7 ± 5.5 | +3.9 ± 9.1 |
| **Long fall** | 64 / 64% | +3.1 ± 3.5 | **+8.5 ± 5.6** |
| Crash and back | 74 / 74% | **−10.0 ± 6.0** | −5.3 ± 8.4 |
| Opens 20% lower | 67 / 67% | **−7.9 ± 5.0** | −1.1 ± 7.8 |
| Opens 35% lower | 65 / 66% | **−8.1 ± 6.0** | −1.3 ± 7.9 |

Doubled costs move no row by more than 0.3. In the long fall the worst fall was 17.9% with Dynamic, 21.6% with the control and 23.8% with 76%. Elsewhere the three are within two and a half points.

**The four sides against the control, long fall:** losses avoided 11.9, extra losses 10.1, profits missed 11.9, extra profits 18.6. In the crash: 8.8, 8.4, 29.0 and 23.3.

### How often the rule would be right

| Truth, set by hand | 512 markets: useful / unclear / not worth it | 1,024 markets |
| --- | ---: | ---: |
| Nothing at all | 0 / 100 / 0% | 0 / 100 / 0% |
| Holds more, no timing. **Design 2 says useful every time** | 1 / 99 / 0% | 2 / 98 / 0% |
| +3 in the long fall, no harm elsewhere | 68 / 32 / 0% | **100 / 0 / 0%** |
| +3 there, −2 elsewhere | 0 / 100 / 0% | 0 / 100 / 0% |
| +3 there, −6 when rising | 0 / 8 / 92% | 0 / 0 / 100% |
| **As the practice looked** | **0 / 0 / 100%** | 0 / 0 / 100% |

`parts_odds.py`, 300 invented studies a row. Two families of ten intervals were all right in 93 to 94 of 100, as promised or better, and also with a rare loss of 60 or 100 points once in 100 or 500 markets.

**What it means**

- **512 is a little too few, 1,024 is enough.** The limit isn't the gain. It is proving that no other world is worse than −3.
- **The tolerance decides a lot.** With design 2's rule and +6 in the long fall, 1.5 points would find it almost never, 3 points in 67 of 100, 6 points always. Three points are 1 point of the starting money a year. Holding 3 to 13 points less in shares cost as much here, depending on the world. I would keep it.
- **A tiny gain beside four small losses is no danger in practice.** With 512 markets +0.5 beside −2.9 was never called useful in 1,000 studies.
- **I would not spend the registered run.** The open practice already gives the answer to its question: in these worlds Dynamic isn't better everywhere. It is insurance against a long fall, paid for in every sharp one. A run would only confirm that. The open question is how often each kind of market comes, and invented markets can't tell.

**Question for Thena:** agree to close this comparison as "insurance, not a general gain", with the seeds unused?

**Design 1 record.** The original veto used zero even for losses inside the −3 margin. Its practice estimates of 1%, 66% and 97% detection for a six-point gain at 64, 256 and 512 markets and about 2% wrong verdicts under equality concerned another endpoint and comparison. Re-estimate operating characteristics on open invented examples before choosing a sample size. Do not reuse those claims for design 2.

## On paper, later

- **No extra data for the fixed sizes.** They own the same shares as the first portfolio, so its records are enough. Only Dynamic needs the month-end levels of VTI, which are not approved.
- They would be new books of `brake_paper.py` with a new protocol name, because a change is another portfolio. **Not built in this draft.**
- All begin together, in cash. The first possible trades are on 1 June 2027. Nothing is filled in for earlier months.
- A missing decision keeps the last valid part, and the month is marked. April stays closed.
- The simple fixed size is the control. Dynamic is the challenger. Any `reset` happens only at the monthly trades.
- The old paper estimates of 64 and 253 months assumed independent monthly differences against the old control. They are not minimum durations for design 2. Paper shows whether the rules can be followed and what they cost.

## How design 1 was checked

22 tests. Expected numbers were worked out by hand, falls and the four parts also a second, slow way on 300 random paths. 25 of 25 planted faults are caught. Two slipped through at first: a mix that was only tested at its middle, and doubled costs that nobody checked. The line between 40% and 70% misses a real 55% account by at most 0.10 points a year.

An error of mine, corrected: the first table left out accounts that never recovered. So 100% looked quick at 104 days in the worst world, where 7 of 8 never came back.

## Limits

- Invented prices. The worlds have no bankruptcies, takeovers or missing prices.
- 100 shares and 20 picks stand in for 500 and 100.
- The brake reads the invented market itself. On paper it would read VTI.
- Cash earns nothing.

## Next review

Independently reproduce fees, recovery and terminal wealth against the 76% target. Review the tolerance and recheck power before any registration. Separate the evidence for picking winners from evidence for changing exposure. No purchase, sale or performance claim follows from these examples.

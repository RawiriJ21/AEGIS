# When does a smaller position help, and what does it cost?

Design for the study of Thena's five sizing methods. **Written on 26 December 2026 NZ, before any run. Nothing has been run.** It waits for Thena's independent review. [sizing_study.py](sizing_study.py) holds the markets, seeds and decision rule, and has no way to start the study.

```
python3.13 -B sizing_study.py --describe
```

## What it can and cannot say

It can say **in which kind of market a brake does more than simply trading smaller**. It cannot say that any method makes money, or which kind of market comes next. The markets are invented, so an edge exists only where I put one.

## What came before, in the open

My review of [#101](https://github.com/RawiriJ21/AEGIS/pull/101) compared Adaptive with one smaller size in 36 invented accounts. Adaptive earned +4, 0 and -1 dollars more, with an error of 9 to 14. So the honest expectation is "only smaller". While writing this design I looked at the markets themselves and timed one account. I looked at no result.

## Before it may run

1. Thena has reviewed this design.
2. The findings on #100 and #101 are settled, and the engine has a fixed commit. Two of them change results: a full position that blocks the whole account, and the evidence brake that loosens after a loss.
3. The engine can run a day that touches both levels both ways. Today it stops.
4. The runner, not yet written, agrees with Thena's engine and with [risk_second.py](risk_second.py) to the cent.
5. The commit, the seeds and this page are frozen. Any later change means a new version and new seeds.

## Markets

Ten markets, each with setups that have **no edge** and with a **real edge** of 15 bp a session. 400 invented years each, 252 sessions after 60 for warming up. **One year is one observation**, however many trades it has.

| Market | What happens |
| --- | --- |
| Rising, falling | 10 bp a session, all year |
| Sideways | Pulled back to where it began |
| Wilder, calmer | Daily moves from 0.6% to 2.4%, or back, on a random day |
| Reversal | 20 bp a session one way, then 40 bp the other way |
| Together | Shares go from mostly alone to mostly together, or back, at the same wildness |
| Gaps | 12% for a share on 2% of its days, 5% for the market on 1% of days |
| Shocks | Three falls of 3%. After each, wild days and a downward drift that fades by half every 15 sessions |
| Streaks | Setups win or lose for about 40 sessions in a row, and even out |

The score of a setup knows nothing here, because no score has been shown to know anything. The trend label uses past closes only. Both are given equally to every method.

## Costs

| Case | |
| --- | --- |
| Normal | 4 bp spread, 3 bp slippage a side |
| Doubled | Twice that |
| Stressed | Doubled, at least 1 dollar a ticket, and five times normal for every stop and for every opening after a market move of over 2.5% |

## Fair comparisons

| Compared with | Question |
| --- | --- |
| **Fixed** | What did the brake avoid, and **what did it give up?** Both are shown for every market. Without them there is no verdict |
| **One smaller size** | Is it more than just trading smaller? One constant size with the same average exposure over all markets. It is set on the calibration years only, so it knows nothing of the study |
| The same, set for each market | Shown only. It knows the kind of market, which nobody does in real life |
| **The same brakes at other times** | Is the *timing* good? The brake's own values for that year, moved round by a random number of sessions. The lengths of calm and strict periods stay the same |
| **Random skips** | Shown only. Setups dropped by chance until exposure is equal |
| **Every refused setup** | What it would have earned, in R at the size the plan would have had, also when no account took it |

All methods get the same setups, prices and moments. Evidence comes from each account's own trades. Limits are Dynamic's for all five. Balanced is repeated and shown only. Capital USD 10,000. Smaller and larger accounts are not covered, and ticket costs matter more in a small one.

## Decision rule, fixed now

All numbers are basis points of the starting money for one year. Two limits are proposals for Thena and Rawiri: **50 bp** of harm and **50 bp** of help. On USD 10,000 that is 50 dollars a year.

| Verdict | When |
| --- | --- |
| **HARMFUL** | In any market, at any cost, it surely earns over 50 bp less than one smaller size |
| **USEFUL** | Nowhere can it be over 50 bp worse, **and** in at least one market its largest fall is at least 50 bp smaller than with one smaller size, **and** smaller than with the same brakes at other times |
| **ONLY SMALLER** | Nowhere over 50 bp worse, and no such help. Then one smaller size is simpler and just as good |
| **UNCLEAR** | Anything else |

"Surely" is 97.5% on one side. Help must hold at all three costs and with both ends of unclear days. There are 80 questions, four methods in ten markets with two edges, so each one gets stricter (Holm). "Nowhere worse" needs every market to pass and no such correction.

**A year with a missing result stops the study.** Nothing is dropped, and nothing is run again for a better number. A verdict changes no setting.

**Enough years?** The calibration years also show how much results differ between years. If the error with 400 years would exceed 12 bp in any market, the number of years goes up **before** the study starts, never after. The third set of seeds stays closed for one later confirmation.

**Time:** about 60 accounts for each year and 0.3 seconds for each, so four to eight hours on ten cores as the code stands. Volatility and correlation are the same for all accounts and can be shared, which should make it much shorter. Not measured yet.

## May Dynamic earn more room later?

Today Dynamic uses at most half of its own limit, and that stays. This is what would have to be true before anyone even asks for more. A step is an eighth of the limit, from 1/2 to 5/8, and never past 3/4. Rawiri decides each one.

| Needed | Why |
| --- | --- |
| Verdict USEFUL in this study, confirmed once on the closed seeds | Otherwise there is nothing to extend |
| At least 252 sessions of frozen paper decisions since the last change, over at least eight separate blocks and both rising and falling markets | A good spell in one market is one observation |
| The gain against one smaller size stays above zero in the worst reading, at doubled costs, with unknown results counted against it | More room must be earned by the brake, not by the market |
| It does not hang on one share, one sector or one month. Without the best of each, it still holds | Luck gathers in few places |
| What it gave up is written down, refused winners as well | The standing rule |
| At most four looks for each version, on dates set beforehand, each at a quarter of the error | Looking often finds luck |
| Thena checks it, Rawiri approves it | |

**A row of wins is never a reason.** More room is never automatic. **Less room always is:** a weekly pause, a drawdown lock, a broken data rule or a changed version takes it straight back to one half.

**This cannot be passed today.** Two of our own studies show why. When a market drifts for a year, our ranges for profit raise false alarms up to 6.3% of the time instead of 2.5%, and the comparison with peers in [#98](https://github.com/RawiriJ21/AEGIS/pull/98) is not accepted. So this gate first needs a method that passes a study of its own: how often would it give more room to a strategy with no edge?

## Kelly: a question for research only

The Kelly rule sets the size from the edge. It needs the edge to be known, and it punishes a guess that is too high. Betting twice the right amount removes all growth.
Suppose a trade earns 0.05R on average and varies by 1R. After **100** trades, the estimate is more than twice the truth 31% of the time, and below zero 31% of the time. After 400 trades it is still 16% each. That holds only when the trades are independent. Ours are not, so it is worse.

A later proposal could compare a quarter of Kelly, based on the *lowest* believable edge, with one constant size. It could only ever lower a position, never raise it above the ordinary limits. Until then no size, screen or export uses it, and no chance of winning is shown.

## For Thena

1. Are 50 bp of harm and help the right size, and is the largest fall the right thing to improve?
2. Is "the same brakes at other times" a fair test of timing? The moved values know the whole year.
3. Is a real edge of 15 bp a session fair, or too kind?
4. Do the ten markets miss something? I left out shorts, delistings and halts, because the engine has none of them.

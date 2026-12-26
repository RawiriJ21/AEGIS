# When does a smaller position help, and what does it cost?

Design for the study of Thena's five sizing methods. **Version 2, 26 December 2026 NZ, before any run. Nothing has been run.** It waits for Thena's independent review. [sizing_study.py](sizing_study.py) holds the markets, seeds and decision rule, and has no way to start the study.

```
python3.13 -B sizing_study.py --describe
```

## What it can and cannot say

It can say **in which kind of market a brake does more than simply trading smaller**. It cannot say that any method makes money, or which kind of market comes next. The markets are invented, so an edge exists only where I put one.

## What changed from version 1

Thena reviewed version 1 and held it. She was right on every point, and three of her invented results got a verdict that they did not deserve. They are now permanent tests.

| She found | Now |
| --- | --- |
| A gain of 50 ± 10 bp counted as "at least 50" | Help is tested against 50 bp itself, not against zero |
| Wide results counted as "just as good" | **ONLY SMALLER** needs proof from both sides. Wide results are UNCLEAR |
| Negative losses avoided and profits missed passed | Refused. The amounts must also explain the difference from Fixed, year by year |
| Harm could come from one chance finding | One family of questions across all methods, markets, costs and ends |
| Fall from the peak and fall from the start were mixed | From the peak, in bp of that peak. The other one is shown |
| The timing control knew its whole year | A schedule lent by another year, chosen before the study year exists |
| "Together" also changed how wild some shares were | Each share now stays as wild as before |

New markets: setups that turn against you, a sector that gaps together, and turnover that dries up. New seeds. The seeds of version 1 are spent, because its tests had drawn a few of those years. **Tests can no longer open a study year at all.**

## What came before, in the open

My review of [#101](https://github.com/RawiriJ21/AEGIS/pull/101) compared Adaptive with one smaller size in 36 invented accounts. Adaptive earned +4, 0 and -1 dollars more, with an error of 9 to 14. So the honest expectation is "only smaller". While writing this design I looked at the markets themselves and timed one account. I looked at no result.

## Before it may run

1. Thena has reviewed this version.
2. R2 of [#106](https://github.com/RawiriJ21/AEGIS/pull/106) stays as it is. Its two engine files are pinned by digest, and the rule refuses results from any other. [#107](https://github.com/RawiriJ21/AEGIS/pull/107) adds an evening view to one of the two files. A runner built on top of that needs its digest instead, before registration.
3. The runner, not yet written, agrees with R2 and with the [second calculation](https://github.com/RawiriJ21/AEGIS/pull/108) to the cent, for both exit orders, all fees, pauses and missed gains.
4. The runner's own digest, the number of years and this page are frozen. Any later change means a new version and new seeds.

## Markets

Thirteen markets, each with **no**, a **weak** (5 bp) and a **favourable** (15 bp a session) drift added while a setup lasts. No added drift does not mean a profit of zero, because the market, the stops and the costs are still there. 400 invented years each, 252 sessions after 60 for warming up. **One year is one observation**, however many trades it has.

| Market | What happens |
| --- | --- |
| Rising, falling | 10 bp a session, all year |
| Sideways | Pulled back to where it began |
| Wilder, calmer | Daily moves from 0.6% to 2.4%, or back, on a random day |
| Reversal | 20 bp a session one way, then 40 bp the other way |
| Together | Shares go from mostly alone to mostly together, or back. Each share stays as wild as before. All of them as a group get wilder, which is the point |
| Gaps | 12% for a share on 2% of its days, 5% for the market on 1% of days |
| Shocks | Three falls of 3%. After each, wild days and a downward drift that fades by half every 15 sessions |
| Streaks | Setups win or lose for about 40 sessions in a row, and even out |
| Adverse | Every setup loses 10 bp a session after its signal, as if others knew more |
| Sector gaps | A whole sector opens 8% lower on 1.5% of days |
| Drought | Turnover falls to a fiftieth for 60 sessions |

**Not covered:** halts, delistings, unresolved corporate actions, shorts and other currencies. The engine cannot run them, so no verdict speaks about them.

The score of a setup knows nothing here, because no score has been shown to know anything. The trend label uses past closes only. Both are given equally to every method.

## Costs

| Case | |
| --- | --- |
| Normal | 4 bp spread, 3 bp slippage a side |
| Doubled | Twice that |
| Stressed | Doubled, at least 1 dollar a ticket, and five times normal for every stop and for every opening after a market move of over 2.5% |

A size is reserved with the engine's own doubled cost. The stressed cost is known only when the trade is done, and **no size may use it**. A loss can therefore be larger than planned, and that is part of the result.

## Fair comparisons

| Compared with | Question |
| --- | --- |
| **Fixed** | What did the brake avoid, and **what did it give up?** Both are shown for every market. Without them there is no verdict |
| **One smaller size** | Is it more than just trading smaller? One constant size with the same average exposure over all markets. It is set on the calibration years only, so it knows nothing of the study |
| The same, set for each market | Shown only. It knows the kind of market, which nobody does in real life |
| **A schedule from another year** | Is the *timing* good? Two calibration years, from any market, lend the factors they gave out. They are chosen before the study year exists, so nothing knows the future. Sessions without setups keep the last factor. The account multiplies its own budget and checks every limit again with its own holdings |
| The same brakes at other times | Shown only. The brake's own year moved round. It knows the whole year |
| **Random skips** | Shown only. Setups dropped by chance until exposure is equal |
| **Every refused setup** | What it would have earned, in R at the size the plan would have had, also when no account took it |

All methods get the same setups, prices and moments. Evidence comes from each account's own trades. Limits are Dynamic's for all five. Balanced is repeated and shown only. Capital USD 10,000. Smaller and larger accounts are not covered, and ticket costs matter more in a small one.

## Decision rule, fixed now

Basis points for one year. **50 bp** of harm, **50 bp** of help and **25 bp** from timing are proposals for Thena and Rawiri. The largest fall is measured from a peak, in bp of that peak.

| Verdict | When |
| --- | --- |
| **HARMFUL** | In any market, at any cost, it is proven to earn over 50 bp less than one smaller size, or to fall over 50 bp further |
| **USEFUL** | Proven nowhere over 50 bp worse, in money or in fall, **and** in at least one market its fall is proven over 50 bp smaller than with one smaller size **and** over 25 bp smaller than with schedules from other years |
| **ONLY SMALLER** | Proven within 50 bp of one smaller size in every market, both ways, in money and in fall |
| **UNCLEAR** | Anything else. Also when the smaller size did not use the same money, within a twentieth |

**The chance of any wrong claim in the whole study is at most 5%**, as far as the approximations below hold. Three families share it equally: harm (1,872 questions), help (156) and "nowhere worse" (four methods). The first two get stricter with every question (Holm). For the third, every market must pass, so only the number of methods counts.

**One year is one observation.** All methods get the same years. The three costs and two ends of a year are never counted as more years, and the two schedules are averaged inside their year.

**Lopsided years.** A few very bad years can make a method look safe. Every chance is calculated twice, once in the usual way and once with Hall's correction for lopsided results, and the worse one counts. In a test where every claim is false, 100 years and a limit of 2% gave under 3.2% false claims for even, rare-loss, rare-gain and long-tail results. That test cannot reach the much stricter steps used here, so **how well the rule holds far out in the tail is not proven**. A run of the whole rule on invented years without any difference belongs in the calibration, before the study.

**Shown for every market, without a verdict:** losses avoided, profits missed, new trades, the fall in starting money, the worst 5% of days, days under water, broken limits, costs paid and trades taken.

**A year with a missing result stops the study.** Nothing is dropped, and nothing is run again for a better number. A verdict changes no setting.

**Enough years?** With an error of 8 bp in every market, a method that truly is the same gets ONLY SMALLER about 98% of the time. With 10 bp it is only about a quarter. So 8 bp is needed, not the 12 of version 1. If the calibration years show that 400 are too few, the number goes up **before** the study starts, never after. The calibration also has its own error in the smaller size. That is why the study itself checks that both used the same money. The third set of seeds stays closed for one later confirmation.

**Time:** about 170 accounts for each of 15,600 years at 0.3 seconds, so about a day on ten cores as the code stands. Only price changes and pair correlations can be shared, since each account holds different shares. If that is not enough, the grid gets smaller before registration.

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

1. Are 50, 50 and 25 bp the right sizes?
2. Is a lending year from *any* market right? One from the same kind of market would be a harder test, but it would know which kind it is.
3. The seal shows that numbers moved after the runner wrote them. It cannot show that the runner was right. That is what the second calculation is for. Enough?
4. Is there a better answer for the far tail than a trial of the whole rule in the calibration?

## T69 follow-up · review only · 26 December 2026 NZ

**Hold registration.** The v2 thresholds of 50, 50 and 25 bp can remain engineering hypotheses for calibration. They have no claim to economic optimality. Keep the lending schedule drawn from any calibration market. A same-market donor would condition on information unavailable at the start of a year. Use it only as a labelled sensitivity check.

The judge now binds each summary to its method, market, edge, cost and exit order as well as its paths and values. Reusing an intact seal across columns fails. Use the updated seal format before any run. A seal detects movement relative to the supplied record. A person who can replace the whole record can also recompute it. Archive the signed-off manifest independently and require the second calculator to reconcile the runner and its inputs.

A global mismatch above the stated tolerance overrides even apparent harm. Zero exposure in either account cannot establish equivalence. A method with an unmatched global control has no comparative claims. The result reports the two means and names individual cells outside tolerance, so users can inspect compensating mismatches. A match across all markets cannot establish equal exposure in a particular market. Counts must be whole and underwater sessions cannot exceed the year.

Before registration, demonstrate the whole decision procedure on calibration-only null and boundary cases including persistent and rare shocks. Report a conservative upper uncertainty bound on the family-wise error rate across independent repeats. An inconclusive check keeps the study closed. Do not infer extreme-tail control from the previous 2% example. Lock the runner, input provenance, cost conventions, control scale, donor schedule and actual engine revision before opening a study path. No study or reserve run is authorised here.

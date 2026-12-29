# Daily swing, long and short, in the shadow journal

The first strategy adapter. Invented prices only. It uses the existing swing models without changing them and sends no order.

Run `python3.13 -B swing_adapter.py --demo`. It takes about five seconds and keeps nothing.

## The four questions

| Question | Answer, saved after the volume is final, 1 am in New York, and before the next open |
| --- | --- |
| **What to trade?** | A long pullback or a short breakdown retest that scores at least 60 and offers 1.5R to target 1 |
| **When to enter?** | At the next open, only inside the frozen zone. Otherwise there is no trade |
| **When to exit?** | Target 1, the invalidation, or the close of session 5. Whichever comes first |
| **When to do nothing?** | Every other share gets a reason. A day without any trade is a normal answer |

## Frozen first

[swing_freeze.json](swing_freeze.json) was committed before the adapter. It holds the rule, its limits and the checksum of every strategy file. If one changes, the adapter refuses to run. A changed strategy needs a new name and a new journal.
The limits of 60 and 1.5R are the ones in the README's example commands, and five sessions is the backtest's default. I tuned nothing. Whether they are right is for Rawiri and Thena.

| Point | Decision |
| --- | --- |
| Breakouts | Parked. A `breakout_retest` is counted as "not eligible" and never followed, so this is not a performance test of breakouts |
| The short side | Its only existing setup is a breakdown. A related breakdown short **failed** its pass mark in an earlier study. This rehearsal says nothing about whether it works |
| One trade per share | As in the backtest, until the exit. A share cannot be long and short at once |
| Repeated skips | A skipped setup is followed once until its end. Otherwise one missed move would count again every day |
| Both levels touched in a day | Unknown, with the best and worst case. The old backtest assumes the stop |
| A gap of 25% or more, or a missing day | Unknown, as in the backtest. It could be a split |
| Market label | `spy.sma200_slope.v1` for the reports. The score still uses its own SPY check |
| Costs | 4 bp spread and 3 bp slippage on each side, as in M1. That equals 5 bp a side in the backtest. Shorts also pay an assumed 3% a year |

## What was checked

- **The same strategy.** In four invented markets, the original backtest ran on its own and gave the same signals, scores, levels, fills and exits. The only differences are breakouts, and shares already held on the other side.
- **The same costs.** Every settled plan runs through the original backtest again. Gross, spread, slippage, borrowing and net add up exactly.
- **The same decisions.** The frozen strategy makes every saved decision again. It also checks that each decision knew the true earlier trades.
- **What skipping costs.** For each reason: losses avoided, profits given up, and a list of every profitable trade that was skipped.

## What the rehearsal shows

In the demo, 76 of 82 setups never opened inside their entry zone. So this rule hardly trades, and most skipped setups would not have traded either. That is how the existing rule works. I changed nothing, but a real test would need a long time to collect enough trades.

## Limits

- Invented prices with no edge. Profits and losses here mean nothing.
- The first filters of the scan, such as volume, are counted as "not eligible". Their missed profits are **not** followed yet.
- If a share is entered while a skipped setup in it is still running, the plain strategy would have been in the earlier trade instead. Such cases are counted. An exact answer needs two complete books.
- Whether shares can be borrowed, and at what price, is an assumption.
- There is no calibrated probability. The score is a ranking within one side, not a chance of winning.

## Review of #180 · 29 December 2026 NZ

- **The volume must be final.** The screen asks for 1.5 times the usual volume, and the adapter decided one hour after the close, while the day's volume still grows until midnight in New York. On 1,600 invented verdicts, with a tenth of the volume missing, 93 changed and 65 of 201 plans were lost. It now refuses before `sessions.volume_final`. No rule of the strategy changed, and with complete volume every decision is the same.
- **One unreadable row stops one share.** An impossible price in one share left the whole session without a decision. That share is now `unknown` with the reason, and the journal keeps the row as it came.
- **Nobody is no source.** A large move could be released with *unknown* as the second source, or as the person who decided it.

What the first two cost: a decision has 8.5 hours instead of 16.5, and a share with a bad row has no verdict. Nothing else is given up.

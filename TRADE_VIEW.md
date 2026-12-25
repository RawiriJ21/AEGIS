# The trade table

```sh
python3.13 -B trade_view.py --demo ~/Desktop/aegis-trades.html
```

A prototype of the screen Rawiri asked for on 26 December 2026. Invented data only. It works offline, opens no account and has no button that trades.

| Tab | Shows |
| --- | --- |
| Active | Long and short together: entry, price now, result now, active stop, what a stop or target would mean, sessions left |
| Completed | The trades that ended in one session, with totals, best, worst and costs |
| Opportunities | Setups for the next open, best first: entry, stop, target, loss, profit, the most you can lose. A skipped setup stays visible with its reason |
| Journal by date | Every trade that was made, with entry, exit, how it ended, costs, result against the risk, score and reason |

One switch shows long, short or both in every tab. Every column sorts. Every total for every choice is worked out in Python with the fill rules and costs of the engine, and compared with the journal's own result. The page never calculates.

## What the numbers mean

- **Size** is $1,000 in each trade, an example. `--size` changes it. No rule for the real size is approved.
- **Profit at target and loss at stop** are what happens *if* that price is reached. They are no forecast.
- **Average profit is not shown.** Our confidence method failed its test (S17). The page says so instead of guessing.
- **Break-even wins** is how often such a trade must reach its target before its stop, only to pay for the losers. It needs no forecast.
- **The most you can lose:** all of the money for a long, and **no limit** for a short. The loss after a 25% overnight move stands beside it.
- **Unclear and unfilled trades** are in the journal and in no total.
- **Skipped trades** never appear as trades. The engine follows them apart, to learn what its filters cost.

## Before it can show real trades

1. Live or delayed prices. It uses the last daily close now, and no source for that is approved.
2. The real fills, sizes and fees of your own trades, from [the trade journal](trade_journal.py). It reads the invented shadow journal now.
3. A rule for the size of a trade and the most to risk at once.
4. A stop that moves is not in the frozen strategy, so the active stop is the first one. A moving stop would be a new rule with its own test.

The demo is market 23, the first one that has long and short trades in every tab. It was not chosen for its result, which is a loss.

# The trade table

```sh
python3.13 -B trade_view.py --demo ~/Desktop/aegis-trades.html
```

The screen Rawiri asked for on 26 December 2026. This command shows the engine with invented data. It works offline, opens no account and has no button that trades.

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

## Your own trades

```sh
python3.13 -B trade_view.py --demo-mine ~/Desktop/my-trades-example.html
```

The first page uses invented trades. With your own, the order is: log the decision *before* you trade, then the fill, then the exit. Nothing is sent to a broker.

```sh
python3.13 -B trade_journal.py enter NVDA --reason "Pullback to the 20-day line"
python3.13 -B trade_journal.py filled ID --entry 181.20 --entered "2026-12-30 04:15" --shares 5 --stop 174 --target 196 --fees-usd 1
python3.13 -B trade_journal.py stop ID 178
python3.13 -B trade_journal.py result ID --entry 181.20 --exit 190 --entered "2026-12-30 04:15" --exited "2027-01-05 05:00" --fees-usd 2
python3.13 -B trade_view.py --mine ~/Desktop/my-trades.html --price NVDA=185.40
```

- **Real fills and fees** in US dollars. An open trade counts the fee of the entry twice, because leaving costs about as much.
- **Every stop stays in the journal.** The table shows the one of today, warns when the price is past it, and says when it was moved further away. The result against the risk always uses the *first* stop.
- **A price from before your entry says nothing about that trade.** It gives no result and no stop warning, and the table says why. An update without a trade time can describe an older price even hours later. It cannot set a position value or warn about a stop. If it is the only update, a real stop crossing goes unreported, and the table says that your stop is not watched.
- **A trade with a saved entry cannot become "no entry".** If the entry was a mistake, save the result as unknown with the reason. The saved shares stay visible.
- **Without a price there is no result**, and the total says how many trades it covers. Prices are typed by you until a source is approved, see [PRICE_SOURCES.md](PRICE_SOURCES.md).
- **Opportunities stay empty** on this page. The engine may not suggest real trades yet.
- The page is private: only your user can read the file, and it refuses to be written into a Git repository.

## Not there yet

1. A connection to delayed prices.
2. Selling a part, or adding to a trade. One entry and one exit only.
3. A rule for the size of a trade and the most to risk at once. Rawiri is making the limits.
4. Conversion to NZD, borrowing costs of a short, and dividends.
5. A stop that moves by a rule. The engine's own strategy has none, and a new one would need its own test.

The demo is market 23, the first one that has long and short trades in every tab. It was not chosen for its result, which is a loss.

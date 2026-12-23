# Book accounting and performance: design for M4 and P4

**Status: reviewed by Thena on 23 December 2026. P4 can be built with invented data. Real daily prices still need Rawiri's approval.**
Every number below is invented.

P4 keeps the money right: cash, holdings, costs and corporate actions. M4 reads P4's daily values and measures results. M4 never
changes a book, a decision or a rule.

## The short version

1. **Accounts first.** No return is shown for a day whose books do not reconcile exactly.
2. **Daily numbers need daily prices.** Drawdown, volatility, Sharpe and Sortino cannot come from monthly values. This needs a new approval.
3. **Every estimate carries a range or is withheld.** A Sharpe ratio of 0.5 after one year has a 95% range of about -1.6 to +2.6.
4. **A stale price is not a zero return.** Days with a missing price are shown as provisional and left out of the statistics.

## What needs what

| Measure | Monthly paper values | Daily values | Also needs |
| --- | :---: | :---: | --- |
| Cash, holdings, realised and unrealised result | At rebalances | Every day | Nothing |
| Time-weighted return | Per holding period | Per day | Dated deposits and withdrawals |
| Gap to the benchmark | Per holding period | Per day | A benchmark book on the same dates |
| Turnover and trading costs | Yes | Yes | Nothing |
| Exposure by company, sector and strategy | At rebalances | Every day | Dated company and sector labels |
| Drawdown, recovery time, time underwater | **"At rebalances only", understated** | Yes | Nothing |
| Volatility, Sharpe, Sortino | **Withheld** | Yes, once there is enough | Dated one-month Treasury bill returns |
| Overnight gap and joint-loss cases | At rebalances | Every day | Nothing. They are invented shocks |
| Currency and broker costs | At rebalances | Every day | Dated exchange rates and Rawiri's fee schedule |

**Three separate approvals are needed before real daily values:** daily closing prices for the names each book holds, a dated Treasury bill
series and a dated exchange rate series. The first book value would be 5 January 2027 NZ, so none of these needs 2026 results.
Daily values must never feed back into the monthly ranking.

## P4 · Accounting rules

**One list of events, in order.** Deposit, withdrawal, fill, fee, funding, dividend, split, spin-off, merger, takeover, currency
conversion, missed rebalance and price. Each has a stable ID, the time it happened, the time it was known and its evidence.
Books are recalculated from the list. Nothing is edited. A correction is a new event that names the one it replaces.

**Exact money.** Whole cents and fractions, never rounded floats. Any rounding goes to a visible rounding line. `book_statement.py`
shows a day in whole cents, and compares it with an outside statement: settled cash, sales not yet settled, money owed to the
account, liabilities, equity and shares. Both sides of our own statement must agree exactly before anything is rounded. One cent
of difference blocks a clean result. Equity is not compared while a holding has an old price, and the statement says so.

**Two checks that must balance every day, to the cent:**

> Equity = settled cash + sales not yet settled + payments owed + market value of holdings − money owed
>
> Change in equity = deposits less withdrawals + realised + change in unrealised + dividends − fees − funding

The strategy books are in USD. Currency is a separate step for the NZD account, so it never enters these two checks.

| Topic | Proposed rule |
| --- | --- |
| Realised result | Average cost for each strategy and share class. This is for performance, not tax |
| Dividend | Owed from the ex-date. It becomes cash only when a payment is recorded with evidence. Until then it stays owed and cannot be spent |
| Split | Changes shares and cost per share. Equity must not move |
| Merger or takeover | The cash part is owed until its payment is recorded. Its share of the cost is the cash divided by the old holding's last real value. The rest of the cost moves to the new shares |
| Spin-off | New shares, never cash. Cash appears only from a recorded payment or a simulated sale at a real price. Until the new shares have a price, both holdings together stay at the last value before the split, marked provisional, and the old shares cannot be traded. Cost is then shared by value. Shares of a company that already trades are refused for now |
| No price today | Carry the last real price with its date, on a separate **provisional** line, with a zero-value case. The day is left out of statistics, so a stale price never becomes a 0% return |
| Two company events for one share on one day | Refused. Their order would change who is paid, and the record does not say what it was. Two dividends are the exception, because their order does not matter. Both count only with separate references and separate evidence |
| Equal dividends within ten sessions | Refused unless both have a reference and separate evidence. They may be one payout recorded twice. Equal means the same money: USD 1 on 10 shares and USD 0.50 on 20 shares are equal after a 2-for-1 split or merger, also through several of them and when the new amount is rounded, to whole cents at most |
| One payout reference used twice | Refused, for any share and any date, also after a merger. Capitals make no difference. Spaces and hidden characters are refused. A correction keeps its reference |
| Merger terms | All of it together, the cash plus the new shares at their price, is compared with the old share's last price. A buyer that already has a price is checked at once. Otherwise the terms wait for its first price, through any split, dividend or further merger. A total that loses 40% or gains 70% stays provisional until someone confirms it |
| Prices after a spin-off | Both shares together are compared with the old price, with the same limits, on the first day both have traded |
| Takeover for cash only | The cash is compared with the last price, with the same limits. The amounts are shown but the days are left out until someone confirms the takeover |
| A price 40% down or 70% up with no event to explain it | Provisional, and the share is named, until someone confirms that price or adds the missing event. The days are left out. This also holds after the shares are sold. The limits are a judgement call. The nearest common split ratio is named, either way, but only as words. The ledger never creates a company event. A confirmed crash keeps its whole loss |
| A smaller move within 2% of a split ratio, such as 3-for-2 or its reverse | The price counts, and the move is pointed out on its day. Real moves of that size are far more common than those splits. A missed dividend can still slip through |
| Return before costs | Each period's own fees and funding are added back. It is the return on the money actually invested, not what a free account would have earned |
| Missed rebalance | Holdings carry on. The holding period gets longer. It is one result, not two |
| Shorts | Out of scope until borrow costs have a dated source |

**How terms are followed.** A merger, takeover or spin-off turns one old share into cash and shares. All of it is followed through every later
split, dividend, merger and spin-off, in any order, until each part has a real price. Then the total is compared with the old price. The question
names the company event and the old share, and reaches only the strategies that held that share. So two companies that become one are judged apart.
A confirmation covers exactly the prices and events the comparison was made of when it was given, also for a plain price after a split or
dividend. If one of them is corrected, added or moved to another day or share later, it is asked again. An unrelated event changes nothing.

**Known limits of the price check.** How the value divides between the parts is not on record, so one wrong price can hide behind another.
A share nobody holds is not checked. A buyer that already has a price is judged at its latest one, however old it is.

**Relation to the paper rules.** `paper_rules.py` stays the frozen calculation for the monthly experiment. P4 recalculates both of its
books independently from the journal's saved prices and events. Any difference above 0.0000001% stops the report.

## P4 · Several strategies in one account

- **Each strategy keeps its own book and cash.** The account total is their sum. The first version has no shared cash, because
  shared cash mixes results: one strategy's skipped trade would depend on another's luck.
- **Every lot belongs to one strategy.** If two strategies hold the same share, each keeps its own cost. The account shows one combined position.
- **Exposure always names its denominator.** Money in a company, across strategies and share classes, is divided by **account** equity. The same
  money divided by one strategy's own equity is shown separately and never added up across strategies.
- **Not enough cash:** earliest decision first, then lowest stable ID. A trade that does not fit is recorded as `CAPACITY`. It is
  never a skip, never resized and never filled later.
- **Unknown sector or company** is its own group and is never shared out among the others.

## M4 · Measures

| Measure | Definition |
| --- | --- |
| Time-weighted return | Chain each day's return, with each deposit or withdrawal counted from the start of its day. Withheld from any point where money moves while a price is missing |
| Money result | Final equity less net deposits. Always shown beside the return, because the two can disagree |
| Gap to benchmark | Main figure: average paired gap for each period. Also the ratio of the two final values |
| Drawdown | Close-to-close fall from the highest earlier close, starting value included |
| Time underwater | Sessions from the peak to the first close at or above it. If not recovered, say "still open" |
| Recovery time | Sessions from the lowest close to that recovery |
| Turnover | Half of purchases plus sales, over average equity. Total traded is shown too, because costs apply to it |
| Sharpe | Mean of daily return less cash, over its standard deviation, times √252 |
| Sortino | The same mean over downside deviation from cash. Every day counts in the average, not only losing days |
| Currency split | Price move at the opening rate, then currency move on the closing value. Same as [#31](https://github.com/RawiriJ21/AEGIS/pull/31) |

Results are shown separately for original, doubled and no-funding costs. There is no combined quality score and no win-rate target.
Win rate, profit factor and expectancy stay in M1, which counts trades. M4 counts days.

### How much data is enough

| Measure | Shown when | Until then |
| --- | --- | --- |
| Return, drawdown, turnover, exposure | From the first reconciled day | - |
| Range for the monthly gap | 64 monthly results, about 5.3 years, from M2's eight-block rule | "Withheld · n of 64" |
| Volatility | 60 daily returns with no gap | "Withheld · n of 60" |
| Sharpe and Sortino | At least 20 M2 blocks, and always with a range | "Withheld · n of 20 blocks" |

M2 blocks are the longer of 20 sessions and eight times the longest hold. So 20 blocks take about 1.6 years for a strategy that closes
within two sessions, but **about 13 years for the monthly momentum rule.** In practice the monthly experiment will not earn a Sharpe
ratio. That is a finding, not a fault.

| Years of daily data | 95% range when the true Sharpe is 0.5 |
| ---: | --- |
| 1 | -1.6 to +2.6 |
| 3 | -0.7 to +1.7 |
| 5 | -0.4 to +1.4 |
| 10 | -0.2 to +1.2 |

These use the textbook formula for independent days. Real returns cluster, so true ranges are wider. M2 also showed that ranges fail
when conditions last many months.

### Stress cases

These are arithmetic on current holdings, not forecasts. No probability is attached.

1. **Overnight gap.** Every holding opens 5%, 10% and 20% lower. Stops do not help, because the open is already below them.
2. **Joint loss.** The largest company, the largest sector and each strategy fall 20% on their own, then all together.
3. **Correlation goes to one.** Uses the existing [risk audit](PORTFOLIO_RISK.md), which needs 60 daily returns per holding.
4. **Stale prices.** Every carried holding is worth nothing.
5. **Costs double**, and the exchange rate moves 10% each way.

## Acceptance tests

Write these first. Each has an answer that can be checked by hand, and each needs a second, separate calculation.
**Corrected 23 December:** test 15 first said 20%, because it added percentages of two different totals. Thena found this.

| # | Case | Expected |
| ---: | --- | --- |
| 1 | Start with 10,000. Buy 50 at 100, fee 1. Price goes to 104 | Cash 4,999. Equity 9,999, then 10,199 |
| 2 | Then sell 20 at 104, fee 1 | Cash 7,078. Equity 10,198. Realised +80, unrealised +120, fees -2, total +198 |
| 3 | Then a dividend of 1.00 a share on the 30 left. Price falls to 103 | Equity 10,198. 30 owed until the pay date, then cash |
| 4 | Then a 2 for 1 split at 51.50 | 60 shares, cost 50 each, equity 10,198 |
| 5 | 40 shares become 0.5 of a partner at 36, plus 3.00 cash each | Worth 840: 720 in shares and 120 in cash |
| 6 | The same merger, but the partner has no price | Old holding keeps its last real value and date, marked provisional |
| 7 | 10,000 grows to 11,000. Deposit 11,000. The 22,000 falls to 19,800 | Return -1.0%. Money result -1,200 |
| 8 | Closes 100, 110, 99, 104.5, 110, 121 | Worst fall -10%. Underwater 3 sessions. Recovery 2 sessions |
| 9 | The same path with only the first and last values | "At rebalances only" fall of 0%. Daily fall withheld |
| 10 | Strategy +10%, -5%. Benchmark +6%, -8% | +4.50% against -2.48%. Average paired gap +3.5 points. Ratio +7.16% |
| 11 | Buy 2,000 and sell 3,000 on average equity of 10,000, at 5 bp | Traded 50%, turnover 25%, cost 2.50 |
| 12 | USD 1,000 bought at 0.60, sold for USD 1,100 at 0.55, no fees | NZD +333.33: price +166.67 and currency +166.67 |
| 13 | Four positions of 10% open 20% lower, each planned to risk 0.5% | Loss 8%, against a planned 2% |
| 14 | Cash 1,000 and two signals of 800 | First fills. Second is `CAPACITY`, with no skip counted |
| 15 | Two strategies start with 10,000 each. Each puts 1,000 in the same company through different classes | 10% of each strategy. 2,000 of 20,000, so **10% of the account** |
| 15b | The same, but one strategy has 10,000 and the other 30,000, each with 10% of its own equity | 4,000 of 40,000, so 10% of the account. If only the smaller one holds it, 2.5% |
| 15c | Two strategies of 5,000 each hold 500 of the same company | 1,000 of 10,000, so **10% of the account** |
| 16 | One holding has no price for three days | Those days, and the first day back, are left out of volatility. No zero returns |
| 17 | A missed rebalance between two good ones | One paired result covering two months |
| 18 | The whole monthly rehearsal | P4 matches `paper_rules.py` in every cost case |
| 19 | One cent changed anywhere, an event repeated, or an event out of order | Refused, with nothing shown |
| 20 | 10,000 random event lists | Both checks balance exactly in all of them |
| 21 | Constant returns, all gains, or a missing Treasury bill date | Ratio withheld with a reason. No infinity |
| 22 | Generated returns with a known Sharpe, with and without clustering | The 95% range holds the truth 93-97% of the time, or it is not used |

## Build order

1. P4 ledger and checks, tests 1-6, 14-15 and 19-20. **Built with invented data** in `book_ledger.py`.
2. Independent match with the paper rehearsal, tests 17-18. **Built** in `book_match.py`. It needs the paper branches, and is skipped without them.
   Every amount in the invented rehearsal matches within 0.0000001%: value, value before trading, amount traded, funding, cash, fees and each
   holding. An empty comparison is refused, and so are an amount that is not a real number and a book that is not expected. If only
   some books are asked for, the others are named as not checked. Funding is charged on the value at the rebalance, so daily closing
   prices never change it. With closes, a total that holds a halted share is shown as partly compared. Each comparison left out is listed with its reason. Dates of company events are marked as
   documented or reconstructed, because the results of the paper record do not hold them. Payment and spin-off dates are always reconstructed.
   Large moves and merger terms are taken from the paper record and listed. With daily closes and a reconstructed date the match stops instead, because a
   split on the wrong day looks the same.
   One known difference: the paper rule carries a halted share at its last rebalance price. A daily ledger has a newer closing price for it.
3. Returns, drawdown and turnover, tests 7-11 and 16. **Built with invented data** in `book_returns.py`.
4. Currency, joining #31, test 12. **Built with invented data** in `book_account.py`. Rates must be supplied.
5. Stress cases, test 13. **Built** in `book_account.py`, without the correlation case.
6. Ratios and ranges last, tests 21-22. They are the least useful for the first years.

## Decisions

Thena recommended these on 23 December and Rawiri passed them on for the synthetic build.

| # | Question | Decision |
| ---: | --- | --- |
| 1 | Realised result | Average cost. For performance, not tax |
| 2 | Cash | One account for each strategy |
| 3 | Smallest sample for Sharpe and Sortino | 20 blocks, **provisional** |
| 4 | Reports | USD for each strategy, NZD for the account |
| 5 | Daily prices, Treasury bill returns and exchange rates | **Not approved.** Each needs Rawiri's separate decision |

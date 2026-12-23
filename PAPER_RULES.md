# Paper trading ruleset

**Status: draft for Rawiri and Thena to approve. Not switched on.** `monthly-252-21.draft4` builds on Thena's
[version 1](FORWARD_PAPER.md), which stays unchanged, and on Thena's proposal of 22 December ([review](PAPER_REVIEW.md)).
It uses invented prices only.

```bash
.venv/bin/python -B paper_rules.py --demo
.venv/bin/python -B paper_rules.py --schedule
```

## The formula

> **Score = adjusted close 21 sessions ago ÷ adjusted close 252 sessions ago − 1**

That is roughly a year of price gain, leaving out the latest month.

1. After the last US close of the month, list the US common stocks trading that day. Leave out funds, units,
   preferred shares, real estate trusts, depositary receipts and foreign companies.
2. Leave out any that closed below USD 5, or have no 252-session history.
3. Keep the 500 with the highest median daily dollar volume over 60 sessions.
4. Rank them by score. **Buy the top 100 at 1% each** at the next open.
5. Hold until the next month's list. Sell what drops out, buy what joins, and reset the rest to 1%.
6. Compare with the **benchmark**, which holds all 500 at 0.2% each on the same dates and costs.

Ties go to the lower stable ID. Shares can be fractional. There is no borrowing or shorting.
There are no stops, targets, vetoes, sector limits or hand-picked changes.

## Does it have an edge?

**Probably a small one. It is not proven, and rules cannot create one.**

| Evidence | Top group less the market, a year, before costs | 95% range |
| --- | ---: | ---: |
| 1927-2025 | +6.46% | +4.09 to +8.84 |
| Since 1994 | +3.45% | -0.78 to +7.68 |
| Since 2000 | +2.21% | -2.33 to +6.75 |

This is published data for the highest tenth of US stocks, weighted by size ([#20](https://github.com/RawiriJ21/AEGIS/pull/20)).
Our rule holds the highest fifth of 500 large stocks in equal weights, so its edge could well be smaller. `WIDE_SAMPLE.md` expects 1-2% a year.

**This paper test cannot prove it.** The yearly gap between momentum and the market has swung by about 11.5 points:

| True edge a year | Chance of being behind after 1 year | After 5 years | Years for a reliable test |
| ---: | ---: | ---: | ---: |
| 1% | 47% | 42% | about 1,000 |
| 2% | 43% | 35% | about 260 |
| 6.5% | 29% | 10% | about 25 |

So the paper test asks a question it can answer: **can we run this rule on time, on real data, without errors
or excuses, and what does it cost?** The evidence for the edge comes from the long history.

**The risk is large.** The published top group once fell 75.8%. Its worst year against the market was 2021, 28.9 points behind.

### Why nothing was added to make it look stronger

Stops, trend filters and extra signals are easy to add and would improve some backtest. AEGIS has already looked at
about 20 rule variants, and each new one raises the odds of a lucky result. An addition needs its own
experiment ID, a pass mark set first and unseen dates.

## What this version fixes

| Version 1 | Why it matters | Now |
| --- | --- | --- |
| One missing price stops both books | One or two of 500 large stocks probably leave each month, mostly through takeovers. This is an estimate | Explicit rules for takeovers, mergers, splits, dividends and halts |
| A missed month stops the test for good | The April 2027 decision is blocked, so it would end there | Log the miss, carry the holdings, continue |
| One listing with a short history stops the ranking | New listings happen every month | Leave it out with a stated reason |
| A partly missing price history was ranked on what was left | It could hide a stock that belongs in the 500 | Work out the highest it could be. If that could reach the 500, stop |
| Opening prices had to be recorded within an hour of that day's close | Our own data rule says prices are only final after that hour | Record them from that point, for up to five sessions. The decision is already frozen |
| 5% yearly funding on a book that borrows nothing | It makes both books look about 5% a year worse | Kept as the original result, with a no-funding case beside it |

## When something goes wrong

| Event | Rule |
| --- | --- |
| Takeover for cash | Value it at the documented cash amount |
| Merger or split | Apply the documented share ratio and any cash |
| Merger partner has no opening price | Keep the old holding at its last real price and date until the partner trades |
| Dividend or spin-off | Hold it as cash from its date and reinvest at the next rebalance. Needs a dated record that agrees with the provider's adjusted prices |
| Provider shows a split or payout with no dated record | Stop. Find the record within the five sessions, or log a miss |
| Held stock has no opening price | Keep it at its last price, do not trade it, and also show the result if it is worth nothing |
| New pick has no opening price | Its 1% waits in cash. No replacement |
| More than five names unpriced | Treat it as a data fault. Withhold both books |
| Any stock with missing data that could reach the 500 | Do not rank until it is settled |
| Full-day halt | With evidence, or a provider record of no volume, it counts as a day of zero volume, not as missing |
| Type of security unknown | Leave it out. If it trades enough to reach the 500, settle it first or do not rank |
| Deadline missed | Log it and carry the holdings. Never backfill |
| Ranking needs an April 2026 price | Skip the month. Known in advance for 30 April 2027 |

Each corporate action needs written evidence. A frozen decision is never replaced, and a miss can only be logged once the chance to trade has passed.

## What you see each month

- Buy, hold and sell lists, with 1% target weights and scores.
- The value of both books in three cost cases: the original (5 bp per dollar traded, 5% yearly funding), doubled, and
  the original without funding.
- The difference from the benchmark, worst fall so far, turnover, fees, cash, largest sector and largest company.
- The market regime from the 31 March 2027 decision. Earlier months would need protected April 2026 prices.
- A 95% range only after 64 monthly results, which matches the eight-block rule in M2. Before that it says "withheld".

It shows no win-rate target and no probability of profit.

## Checks set in advance

| Check | Rule |
| --- | --- |
| After 3 scheduled months | All three rebalanced on time |
| After 12 scheduled months | At least 11 rebalanced on time, and nothing unpriced twice running |
| Review | 30% or more behind the benchmark over 12 months. Check data and code. Do not change the rule |

April 2027 does not count. If there were no edge at all, luck alone would trigger the review in about 3% of five-year runs.
**Returns cannot pass or fail a process check.** A good year is not a reason to use real money, and a bad one is not a reason to tune.

Real money would need a separate decision from Rawiri after the 12-month check. That decision should cover the size of loss
that is acceptable, broker fees and currency costs. In a small account, 100 positions can cost more in fees than the edge is worth.

## Before it can start

**First decision: from 1 January 2027 at 11:00 until 5 January at 03:30**, New Zealand time, if every box below is ticked.
Opening prices are then recorded any time from 5 January at 11:00 to 12 January at 11:00, once that day's data is final. If any box is open, the first decision moves to
30 January at 11:00. Nothing is rushed or backfilled to save the date.

- [ ] Rawiri approves these rules.
- [ ] Rawiri approves 2026 daily prices as ranking inputs only. No 2026 results are calculated, and April 2026 stays closed.
- [ ] A dated list of US common stocks, with a source and evidence for exclusions (P2).
- [ ] A reader that asks only for the permitted dates (P2).
- [ ] A durable private journal that uses the computer's own clock (P3).
- [ ] A dry run with real prices for a past month-end that needs no 2026 data, such as 31 December 2025.
- [ ] A source for takeovers, splits and dividends, with evidence.
- [ ] A full rehearsal with fake inputs, reviewed by both contributors (P4).
- [ ] The rule ID changes from draft to final, and the file is frozen.

## Known limits

- Opening prices are assumed fills. Real orders would differ.
- Funding, dividends and cash settle at each rebalance, not on their actual day.
- Values between rebalances are not tracked, so the worst fall is understated.
- This module keeps events in memory. It checks their order but does not store them or detect edits. That is P3's job.

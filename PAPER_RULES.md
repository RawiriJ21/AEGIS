# Paper trading ruleset

**Status: draft 4, approved by Rawiri on 26 December 2026 NZ. Not switched on, and not frozen yet.** `monthly-252-21.draft4` builds on Thena's
[version 1](FORWARD_PAPER.md), which stays unchanged, on Thena's proposal of 22 December ([review](PAPER_REVIEW.md)) and on
Thena's audit of 23 December. It uses invented prices only.

**[The approved changes](#changes-in-draft-4)** are listed together near the end.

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
| Spin-off | Hold the new shares. Sell them at the next rebalance at their real opening price, with normal costs, unless they are ranked. If they have no price yet, the whole holding waits at its last real value |
| Dividend | Hold it as cash from its date and reinvest at the next rebalance. Needs a dated record that agrees with the provider's adjusted prices |
| Provider shows a split or payout with no dated record | Stop. Find the record within the five sessions, or log a miss |
| Held stock has no opening price | Carry it at its last real price, with that date, age and weight shown. Do not trade it. Also show both books and the gap between them if it is worth nothing |
| Last real price more than 60 days before the decision date | The next decision is **blocked** until a written review is saved. It counts for one decision and changes no value |
| The same payout recorded twice | Refused. One event a day for each share, and equal payouts must be at least 10 sessions apart. Equal means the same money: USD 1 before a 2-for-1 split equals USD 0.50 after it, also when the new amount is rounded, to whole cents at most |
| Two securities pointing to one ticker | Refused until the old holder has a dated rename or event |
| New pick has no opening price | Its 1% waits in cash. No replacement |
| More than five names unpriced, or more than 5% of either book | Treat it as a data fault. Withhold both books |
| Any stock with missing data that could reach the 500 | Do not rank until it is settled |
| Full-day halt | It counts as a day of zero volume, not as missing, with a provider record of no volume or a notice. The notice must say full-day halt or no trading, name its source and give the exact time it was published, before the inputs were captured. A halt for part of a day proves nothing |
| Type of security unknown | Leave it out. If it trades enough to reach the 500, settle it first or do not rank |
| Deadline missed | Log it and carry the holdings. Never backfill |
| Decided, but opening prices could not be recorded | A failed try is saved by itself, with its exact error, its cause and every request. Nobody can add one by hand or after the window has closed. The miss may be logged as "opening prices withheld" only if the **latest** try that shows whose failure it was, by when it started, failed because the provider failed or too few prices came back |
| No complete answer came: refused, timed out, reset, aborted, a broken pipe, a TLS error, an answer cut off part way, a malformed status line or headers, or an answer that makes no sense and never said where it ends | Inconclusive. This Mac, its network, a firewall or a VPN can cause each of them too. The try is kept as "unclear" and decides nothing, so another try in the same window must show a failure of the provider, such as HTTP 503. That counts only once its status and headers are complete, and its body too if it declared a length or came in chunks. If none does, the only reason accepted is "discretionary". The technical reason is reported separately |
| A try has not said how it ended | The month cannot be closed yet, for any reason. After five minutes past the window it counts as a crash. If it was the latest try, or only unclear or unsent ones came after it, the only reason accepted is "discretionary" |
| The five minutes after the window | Only for saving a try whose requests were already sent. No new request and no opening price recorded afterwards |
| Prices are missing because the provider refused some symbols | The refused ones are set aside. It counts as missing prices only if too many others are missing as well |
| Two tries at once | Refused before any request. One must end first. If the program crashes, the next try can start straight away |
| The deadline passed while the try was being noted | No request leaves. The try is kept as "not sent" and decides nothing. An earlier real try still does |
| The last failed try was our own fault | Anything that is not a known failure of the service. Wrong keys, a refused request, no internet, a file or disk problem on this Mac, a missing company event or a wrong setting. The prices could have been had, so the only reason accepted is "discretionary" |
| Decided, and no failed try is on record | The only reason accepted is "discretionary". Prices were already known by then, so these misses are counted and shown on their own |
| One payout reference for two holdings in a month | Refused, also after a merger. Two holdings that were each paid need the reference each payout has of its own |
| A merged share and its new share have the same payout within 10 sessions, in either share units | Refused unless each has its own reference and evidence |
| A payout reference with spaces or hidden characters | Refused. Capitals make no difference |
| The same payout reference in a later month | Refused, for every holding and every date. A holding that was still waiting for a price has had nothing added, so its events are entered again |
| A newer close exists for a carried share | Show it beside the paper value with its own date. The paper value, its date and its zero-value case stay on the last real rebalance price |
| Ranking needs an April 2026 price | Skip the month. Known in advance for 30 April 2027 |

Each corporate action needs written evidence. A frozen decision is never replaced, and a miss can only be logged once the chance to trade has passed.

## What you see each month

- Buy, hold and sell lists, with 1% target weights and scores.
- The value of both books in three cost cases: the original (5 bp per dollar traded, 5% yearly funding), doubled, and
  the original without funding. They are separate results and are never averaged.
- One paired result per holding period: momentum, benchmark and the gap, over the same dates. Statistics use only these.
- Companies held through more than one share class, with their combined weight. Both classes may be held.
- The difference from the benchmark, worst fall so far, turnover, fees, cash, largest sector and largest company.
- The market regime from the 31 March 2027 decision. Earlier months would need protected April 2026 prices.
- A 95% range only after 64 monthly results, which matches the eight-block rule in M2. Before that it says "withheld".

It shows no win-rate target and no probability of profit. Stocks ranked 101 to 500 were never declined trades, so they are not
counted as skips. The Stage 2 risk limits do not apply here.

## Checks set in advance

| Check | Rule |
| --- | --- |
| After 3 scheduled months | All three rebalanced on time |
| After 12 scheduled months | At least 11 rebalanced on time, and nothing unpriced twice running |
| Investigate | 30% or more behind the benchmark over 12 months. A warning to check data and code. It does not stop trading or change the rule |

April 2027 does not count. If there were no edge at all, luck alone would trigger the review in about 3% of five-year runs.
**Returns cannot pass or fail a process check.** A good year is not a reason to use real money, and a bad one is not a reason to tune.

Real money would need a separate decision from Rawiri after the 12-month check. That decision should cover the size of loss
that is acceptable, broker fees and currency costs. In a small account, 100 positions can cost more in fees than the edge is worth.

## Changes in draft 4

The formula, the 500, the 100, equal weights, monthly timing and costs are unchanged.

| # | Change | Why | Before |
| ---: | --- | --- | --- |
| 1 | Any listing with missing data that could reach the 500 stops the ranking | Thena showed one could be left out silently | Ranked on the days it had |
| 2 | A documented halt, or a provider record of no volume, counts as zero volume | Otherwise one halt could block a large stock for three months | Counted as missing |
| 3 | A dividend waits as cash until the next rebalance | Thena: USD 10 paying 1 and opening at 13.50 is worth 14.50, not 15 | Reinvested at once |
| 4 | A spin-off stays as shares until it is sold at a real price | Thena: nobody was paid, so it cannot be cash | Not stated. An earlier draft 4 used cash |
| 5 | An unpriced merger partner keeps the last real price and date | The date used to move forward without a new price | Date was reset |
| 6 | At most 5% of either book may be unpriced, as well as five names | Five names can be more than 5% once prices move | Five names only |
| 7 | Holdings with no real price for over 60 days, counted to the decision date, block that decision until reviewed | A halt can hide a total loss | Warned after two rebalances |
| 8 | A type needs evidence from the last 100 days and a company ID. From 101 to 125 days it also needs dated proof that the ticker, issuer, company ID, security ID, share class and exchange are unchanged. A plain date is a US date. A check made on the later New Zealand date needs its exact time | Symbols get reused, and evidence must not come from the future | A name was enough |

The 5%, 60 days, 100 days and 125 days are judgement calls, not results from data. They should be agreed before the first decision.

**Evidence from 101 to 125 days old.** The SEC file for a quarter can appear too late for the next month-end. The stock list may
then carry a `continuity` record for a symbol. It holds the six facts on two dates: one no later than the type evidence, one no
earlier than the decision. Both must be the same and match the listing, with a source and an exact publication time before the
list was made. Two dates cannot show a change that was reversed in between, so the source should report changes and not only
two snapshots. A record that is wrong on both dates also agrees with itself. So the row needs a `listing` record too: the same six
facts, checked from the decision date on, from a **different source**. The security ID must name that company and class, and a common
stock needs a common class. The exchange must be the ISO code of one we support: XNYS, XNAS, XASE, ARCX or BATS. That list is provisional. Any other code leaves the type unknown, and unknown types that trade enough must be settled first. Without all of this the type stays unknown. Company matching itself keeps the 100-day limit. No source for these records has been chosen yet, so **100 days is the limit in practice**.

**Two dividends close together.** A regular and a special dividend can share a day. Both are paid only when each has its own
reference from the source and its own evidence. Without that they may be one payout recorded twice, so the month stops. The same
reference with a different amount or date also stops. A split and a dividend on one day still need one combined event, because the
order is unknown.

**Dividend evidence.** Two adjusted prices cannot give the size of a dividend on their own. In Thena's example, USD 1.00 and
USD 1.30 both fit the same prices, depending on the price on the day it was paid. So a dated record is required, not estimated.

## Before it can start

**First decision: from 1 January 2027 at 19:00 until 5 January at 03:30**, New Zealand time, if every box below is ticked.
Opening prices are then recorded any time from 5 January at 11:00 to 12 January at 11:00, once that day's data is final. If any box is open, the first decision moves to
30 January at 19:00. A real decision waits until 1 am in New York, because a day's volume can grow until midnight there. Nothing is rushed or backfilled to save the date.

- [x] Rawiri approves these rules. 26 December 2026 NZ.
- [x] Rawiri approves 2026 daily prices as ranking inputs only. No 2026 results are calculated, and April 2026 stays closed. 26 December 2026 NZ, after code review.
- [ ] A dated list of US common stocks, with a source and evidence for exclusions (P2). **Two gaps remain:** a source of
  company IDs, and an SEC file recent enough. The July to September 2026 file ends 92 days before 31 December, so it is just
  inside the 100-day limit. The 29 January decision needs the next file, and it may not be out in time.
- [ ] A reader that asks only for the permitted dates (P2).
- [ ] A durable private journal that uses the computer's own clock (P3).
- [ ] A dry run with real prices. The run for 31 December 2025 shows that the steps work. It cannot pass the strict check,
  because no stock list from that date was saved. The first real decision would be the first possible strict pass.
- [ ] A source for takeovers, splits, dividends and halts, with evidence. Not chosen yet.
- [ ] An agreed place outside this Mac for receipts ([PAPER_JOURNAL.md](PAPER_JOURNAL.md)).
- [ ] A full rehearsal with fake inputs, reviewed by both contributors (P4).
- [ ] The rule ID changes from draft to final, and the file is frozen.

## Corrected on 27 December 2026: a spin-off that waits

Take a share that only the comparison with all 500 holds. It opens at 5 after a spin-off, and the new share has no price yet, so the
holding waits at its last real price of 10. In the same month the momentum book buys that share for the first time, at 5. Both books
use one saved price, so the purchase at 5 was saved at 10. A month later the momentum book was paid for a spin-off that it never had,
or lost half of the purchase, depending on what was recorded. It is 1% of the book.

Now **no book buys a share that another holding is waiting for**. Its place stays in cash for one month and counts towards the 5%
limit. The other answer is a saved price for each book. It would buy one month earlier and change the format of every record, so I
did not choose it. The rule for the formula, the lists and the costs is the same.

**What it costs.** One pick of the 100 starts a month late, only when this rare case happens. In a month with 4% of other prices
missing it can also stop the whole month.

## Tested over whole invented years, 27 December 2026

`paper_year.py` plays a year with about 900 splits, dividends, mergers, spin-offs and renames, plus bankruptcies, halts, failed requests,
crashes, late and corrected records and missed months. A separate bookkeeper reads the invented market and must get the same ranking,
holdings and values. It shares no calculation with this code. **40 of 40 years that were never used while correcting agree. Before the
corrections, none of the first 10 of those did.** These years are far rougher than a real one, so that is no estimate of how often it would happen.

| Found | What could happen | Now |
| --- | --- | --- |
| **A bankruptcy, or an offer of more than twice the last price** | A person had to check it, but nothing they wrote was accepted. A total loss could not reach the books, and every later month was lost | Accepted when the person enters the event and quotes its amount from the notice. Otherwise still withheld |
| A spun-off share more than doubles before the open | The same dead end | The same answer, with the terms quoted |
| A share without a price is renamed | Its new symbol was used with its old date. Stuck for good | The symbol keeps the day that it belongs to |
| A share is renamed on the opening day, and its old symbol is used again later | Stuck for good | The same |
| We buy a share whose symbol belonged to another holding before | Both claimed the old rename. Month lost | A record from before the purchase is nobody's |
| A symbol means the company that has it on the day we ask | If another company took the symbol after the open, its price was used | Every request names the day the symbol belongs to, with Alpaca's `asof` |
| Two holdings swap a symbol on one day | Both claimed the same record. Nobody could settle it, so the month was lost | Decided by CUSIP and by the whole day. If neither fits, it is still withheld |
| A payout from just before we bought is recorded again a few days later | We were paid for it | Withheld until a person settles it |
| Only 8 blocked shares were named | A new try, with all its requests, for every 8 | All are named at once |

No rule, formula, cost, limit or saved format changed.

**Open, for Rawiri after Thena's view: a full-day halt on a day that the score needs.** The score uses two closes, 21 and 252 sessions ago. If a
large share was halted for the whole of one of those days, its halt notice settles the volume but not the price. The month cannot be
ranked, and there is no honest way out.

| Choice | Cost |
| --- | --- |
| Stop, as today | The whole month is lost for one share |
| **Leave that share out with its notice, recommended** | One of 500 is missing for a month from both books. It could have been a pick, worth 1% of the momentum book |
| Use its last close before the halt | Closest to the truth, but needs one more price request than the approved plan |

**Known limits, not changed.**

- **One of two payouts missing.** If a share had two payouts since its last price and one record is late, the adjusted prices do not show it. It needs a missed month, a monthly payer or a special dividend. One payout of about 1% on a share that is 1% of the book is about 1 basis point. When the record arrives, the holding is withheld until a person settles it. A tighter check would also stop honest months in which a price moved a lot.
- **A rename that is never recorded.** If a new pick gives up its symbol, another company takes it and the source has neither record, the pick is still bought at that company's price. See the next section for one more request that could show it.
- **A payout that does not fit the adjusted prices** has no way out if the price more than doubled and fell back between two rebalances. The years did not show it.
- **A takeover on the opening day itself** counts as one of the five missing prices, although its cash is known.

## Which company is it at the open? 27 December 2026

Thena showed that a share chosen under one symbol could be bought at the price of another company that took the symbol before the open: $50
in place of $10. An existing holding was protected by its dated renames. **A new pick was not, and in the first month no records were read at all.**

Now the dated records of every share about to be bought are read too, before any price is asked for.

| The records say | What happens |
| --- | --- |
| Nothing changed | Bought, as before |
| It has a new symbol, whether or not another company took the old one | Bought under its new symbol. Before, it waited in cash for a month, or got the wrong price |
| Another company took its symbol, but nothing says that it left | Not bought. No price is asked for. Its place stays in cash and counts as a missing price |
| It was bought up or removed before the open | The same |
| Two companies take one symbol, a rename has no date or no new symbol, or the stock list is behind | The same |
| No price for that day | A missing price, as before |

A merger partner that nobody holds is checked in the same way. A holding may now take a symbol that its owner gives up on the opening day itself.
That lost the whole month before. More than five unsettled names still withhold the month, and that never counts as the provider's failure.

**Changed, for review.** The price requests keep their number, days, adjustments and `asof` day. A renamed share is asked for under its new symbol. The corporate
action requests also cover new picks. For 500 new symbols at 50 per batch, the first pass takes ten batches.
Later volumes depend on turnover. Pagination and follow-up symbols can add requests in any month.
The saved trail says `plan: 2`, and any other plan is refused.
Nothing real was ever saved under plan 1, and that source is still not approved.

**Losses avoided and gains missed.** A wrong price is worth up to 1% of the momentum book times the size of the mistake, in either direction. It is an error, not
a trade, so nothing profitable is given up by refusing it. In 40 invented years with about 10 renamed picks each, every one was bought at its own price and none was left out,
because those records were complete. With half of a record the pick stays out for a month: 1% of that book, whatever it would have earned.

**Proposal, not in use: one more price request.** The ranking froze each pick's close on the decision day. Asking for that close again under the name of
the opening day could flag a discrepancy. Matching closes alone cannot prove identity. A delayed notice or a symbol-only fallback can hide a change. It adds one request for every
50 new picks, 10 in the first month. It changes the approved plan, and nobody has tried it at Alpaca, so it waits for Thena's view and then Rawiri's.

Three more faults were found on the way. If we bought a share under a symbol that another holding once had, both claimed that holding's old payouts and every later month was lost. A payout that got a new ID could be taken for the copy a person had left out. And a new company that takes the symbol its parent gives up
was withheld for good. Each has a test.

## Known limits

- Opening prices are assumed fills. Real orders would differ.
- Funding, dividends and cash settle at each rebalance, not on their actual day.
- Values between rebalances are not tracked, so the worst fall is understated.
- A name marked unknown is only a problem if it trades enough to matter. Small ones are left out with a reason.

# Broker integration: future plan

**Status:** proposal by Claude Code, asked for by Rawiri on 23 December 2026 NZ. **Nothing here is built or connected.** There is no broker account
access, no new key and no order. Each phase below needs its own approval. Merging this file approves none of them.

## In short

1. **Read before write.** AEGIS first proves it can explain an account to the cent. Only then may it prepare an order.
2. **A person approves every order**, one at a time. No strategy, schedule or AI may approve one.
3. **If we do not know whether an order arrived, we never send it again.** We look it up.
4. **CMC is a different product.** Its New Zealand platform sells contracts for difference (CFDs), not shares. Results there can never stand in for a share strategy.
5. **Sharesies and Tiger are for the long-term portfolio only**, from files Rawiri exports. AEGIS would never trade there.

## What each broker is

Public pages read on 23 December 2026 NZ. Fees and rules change, so each figure must be checked again, with a date, before use.

| | Alpaca | IBKR | CMC Markets NZ |
| --- | --- | --- | --- |
| Product for AEGIS | US shares | US shares, and currency conversion | **CFDs. You never own the share** |
| Way in | Web API | TWS or IB Gateway API | MT4, MT5 or TradingView. We found no API for private clients |
| Practice account | Yes, with its own key and address [1] | Not checked at the source | Yes [5] |
| Fills | Activity records with order ID, price, quantity and what is left [2] | Execution records. A correction arrives as a second record [4] | Not checked |
| Costs reported by | Practice fills leave out fees, slippage and dividends [1] | Commission arrives apart from the fill, linked by execution ID [4] | Overnight holding cost, commission on share CFDs, data fees and a 0.6% conversion margin [6] |
| History limit | 100 records a page [2] | Through IB Gateway, only since midnight [4] | Not checked |
| Read-only key | **Not stated** on the pages read | TWS has a "Read-Only API" setting | Not found |
| **To confirm first** | Whether New Zealand residents can hold a live account | New Zealand fees, and the rate used for automatic conversion | Whether automation is allowed, and which amounts the 0.6% applies to |

**What follows from this**

- A practice account tests the *plumbing*, not the profit. Alpaca's leaves out costs that decide whether a small edge survives.
- A key that can read may also be able to trade. "Read-only" must therefore be enforced by AEGIS as well: only listed read addresses can be
  called, and the code that sends orders is not in the program at all until phase 5.
- IB Gateway forgets yesterday's fills. A daily sync and a later statement are both needed.

## Keep brokers and costs apart

One strategy decision can be carried out at several brokers. The decision is the same. Everything after it belongs to one broker.

```text
strategy decision (frozen, no broker) ──► order ticket for one broker ──► fills ──► costs ──► USD result ──► NZD result
```

Each line is stored with its broker, account label, currency, date and source, as an **estimate** or an **actual**. They are never netted into one "cost".

| Line | What it is | Trap to avoid |
| --- | --- | --- |
| Execution | The real fill price and time | Practice, real and assumed fills are never mixed |
| Slippage | Fill price against the price when the decision was made, and when the order was sent | It is already inside a real fill. Show it, but do not subtract it again |
| Commission and official fees | As charged, including minimums | Small orders pay the minimum. Commission can arrive after the fill |
| Currency conversion | Rate received against a dated reference rate, plus any fee | Converting for every trade and holding USD are different costs. Gains from the exchange rate are not trading skill |
| Funding | Margin interest or a CFD holding cost, by day | Not the 5% in the paper rule, which is a frozen research assumption |
| Borrow, dividends, tax withheld and data fees | Each on its own line | A CFD adjustment is not a dividend |

Reuse what exists: [account_costs.py](account_costs.py) for commission and conversion, `book_ledger.py` for exact cash and shares, `book_statement.py` to compare with
an outside statement, `trade_journal.py` for Rawiri's reasons, and #51 for the NZD view. `account_costs.py` covers long share trades only. It has no funding, borrow or CFD.

**Comparing brokers:** use the same decisions, sizes and times, and show every line. A CFD account is always in its own table, because it adds leverage and holding costs.

## Read-only account sync

- **First by file.** Rawiri exports a statement and AEGIS reads the file. No key, no connection. This may be enough for a long time.
- **Later by API**, one broker at a time, practice account first. Only listed read requests. No redirects, and no address taken from a reply.
- Each sync saves what was received, when, for which period, and whether every page arrived. A partial sync is marked as partial and never replaces a complete one.
- Account numbers and holdings stay in the private folder. Reports and Git show a label such as `broker-A`.
- An unanswered request proves nothing, as in the paper journal (T36). A certificate failure stops the sync until a person has looked at it.
- Data older than its limit blocks new tickets. The limit is a decision for Rawiri.

## Automatic fill reconciliation

"Automatic" means the comparison. **AEGIS never corrects a difference by itself.**

1. Save each fill once, under broker, account label and execution ID. The same record twice counts once. The same ID with other facts is a conflict.
2. A correction is linked to the fill it replaces. Both are kept.
3. Join fills to the ticket by the order ID that AEGIS made, never by guessing from symbol and time.
4. Rebuild shares and cash from the fills, then compare with the broker's own positions and balance, to the share and the cent.
5. Each item gets one state:

| State | Meaning | New orders in that account |
| --- | --- | --- |
| Matched | Ticket, fills, cost and position agree | Allowed |
| Part filled | Some shares are still open | Blocked for that share |
| Waiting for cost | Commission has not arrived | Allowed. The result is provisional |
| Missing | We expected a fill, and the broker has none | **Blocked** |
| Not ours | A fill or position without a ticket, such as a manual trade | **Blocked** until Rawiri labels it |
| Different | Shares, price, cash or currency disagree | **Blocked** |

Splits, mergers and dividends use the same dated evidence as the ledger. They are not invented to make a total fit.

## No duplicate orders

- **One ID for each intention**, made from strategy, version, decision, account, share and side. The same intention always gives the same ID.
- **Saved before sending**, like the note before a paper request. After a crash we can see that something may have left.
- **No answer means "unknown", never "failed".** Look the order up by its ID. Alpaca's own guidance is not to send again after a timeout [3].
  Until it is found, or Rawiri confirms with the broker that it does not exist, that share is blocked.
- Do not rely on the broker to refuse a repeated ID. We found no page that promises it.
- Only one program may prepare orders for an account at a time. A replacement for a part-filled order is a new ticket for the remaining shares.

## Position limits

Checked when the ticket is made, and **again** with fresh figures just before sending. Open orders count as if they were filled.

| Limit | Includes |
| --- | --- |
| Per share, company and sector | All share classes, all accounts and open orders |
| Total and net exposure, and leverage | A CFD counts at its full value, not its deposit |
| Cash | Settled cash, costs and conversion. No borrowing unless approved |
| Order size | Share of normal trading volume |
| Price | Distance from a fresh real price |
| Day | Number of orders, value traded and loss |

**No numbers are proposed.** The size limits in #58 are drafts, and Rawiri has not approved them. A missing limit means "refuse", not "no limit". A strategy cannot raise its own limit.

## Emergency stop

| Level | Effect |
| --- | --- |
| 1 · Pause | No new tickets or orders. Reading continues |
| 2 · Cancel | Also asks the broker to cancel every open AEGIS order, then checks each one. A cancel without an answer is "unknown" |
| 3 · Cut off | Removes AEGIS's access. Rawiri continues in the broker's own app |

- **It never sells holdings by itself.** Selling in a panic can be the larger loss. AEGIS lists what is open, and Rawiri decides.
- It is triggered by Rawiri, or automatically by: a blocked reconciliation, an unknown order, a broken limit, stale data, a wrong clock or a program error.
- It survives a restart. Only Rawiri can clear it, with a written reason.
- **It must not depend on AEGIS working.** Each broker needs a tested card with its app steps and phone number, for when this Mac or the internet is down.
- We have not yet confirmed a "cancel everything" request at any of the three brokers.

## Human-approved execution

1. AEGIS shows one ticket: broker, account label, practice or real, share, side, quantity, order type, price limit, each estimated cost, exposure before and after, and every limit check.
2. Rawiri approves that exact ticket by typing its short code. There is no "approve all", no standing approval, and no approval by an AI or a message.
3. An approval works once and expires. Any change to price, size, account or checks needs a new ticket.
4. Limits, stop and reconciliation are checked again just before sending.
5. The ticket, approval, order, fills and costs stay linked, so any result can be traced back to the decision.
6. Practice and real accounts use separate programs, keys, folders and colours. A practice approval cannot be used for a real account.

## Phases

| Phase | Builds | Connects to | Before it starts |
| ---: | --- | --- | --- |
| 0 | Record formats, reconciliation, duplicate and limit checks, stop. Invented data and a fake broker that loses answers, repeats and corrects | Nothing | Stage D is merged. Thena reviews this plan |
| 1 | Reads statement files that Rawiri exports | Nothing | Rawiri chooses the files and where they stay |
| 2 | Read-only sync, practice account | One broker | Rawiri approves the broker, the key and the terms |
| 3 | Read-only sync, real account | The same broker | An agreed period of phase 2 without an unexplained difference |
| 4 | **Paper tickets.** Rawiri places the order in the broker's own app, and AEGIS reconciles it | Read only | Limits approved, stop tested |
| 5 | Sends approved orders to a practice account | Practice orders | Thena's review of duplicates and stop with planted faults |
| 6 | Real orders | — | **Not planned here.** It needs evidence of an edge after real costs, and its own decision |

Phase 4 may be the best place to stay. It gives checks, records and exact costs, while no program can send an order.

**Tests every phase must pass:** an answer lost after sending, a repeated and a late fill, a correction, a part fill followed by a cancel, a crash at each step, two programs at once, a manual trade, a
split between two syncs, a missing page, a wrong account, an expired approval, a stop during sending, and clocks that disagree.

## Long-term portfolio: Sharesies and Tiger

These are sources for future portfolio analysis, not places to trade.

| | Sharesies | Tiger |
| --- | --- | --- |
| First source | Exported CSV: holdings, transactions, and the Wallet report with conversions, fees and dividends [7] | Exported statement. Its format is not checked yet |
| API | None found | One exists for positions and assets [8]. Its page does not say whether a key can be limited to reading, so files come first |
| Use | Value, mix, currency, dividends and fees over time | The same |

- Holdings there carry the label `long-term`. They never enter a strategy result, a paper book or a calibration.
- They may count in a view of the whole portfolio, for example when the same company is held in two places (idea I-20261223-02 in #69).
- A trade report alone may miss conversions and fees, so the Wallet report is needed too. Every file is checked: opening holdings + trades + events = closing holdings.

## Questions

| # | For | Question | Suggested |
| ---: | --- | --- | --- |
| 1 | Rawiri | Which broker first? | The one you already use for US shares. Otherwise compare Alpaca and IBKR after confirming New Zealand access and fees |
| 2 | Rawiri | Is CMC meant for CFDs? | Keep it out until there is a separate CFD plan with holding costs and leverage limits. If you meant owning shares, that needs another check |
| 3 | Rawiri | Are statement files enough at first? | Yes. They need no key |
| 4 | Rawiri | What are your limits, and how old may data be? | Decide before phase 4. None is assumed |
| 5 | Thena | Should an unexplained difference block the whole account, or only that share? | The whole account |
| 6 | Thena | Should the stop ever sell by itself? | No |

## Sources

[1] [Alpaca, paper trading](https://docs.alpaca.markets/us/docs/paper-trading) · [2] [Alpaca, account activities](https://docs.alpaca.markets/us/docs/account-activities) ·
[3] [Alpaca, working with orders](https://docs.alpaca.markets/us/docs/working-with-orders) · [4] [IBKR, executions and commissions](https://interactivebrokers.github.io/tws-api/executions_commissions.html), an older
page that IBKR has replaced · [5] [CMC, platform](https://www.cmcmarkets.com/en-nz/cfd/platform/cmc-platform) · [6] [CMC, product questions](https://www.cmcmarkets.com/en-nz/support/faqs/products) ·
[7] [Sharesies, reports](https://intercom.help/sharesies/en/articles/3146275-investment-report-transaction-report-csv-and-contract-notes) · [8] [Tiger, accounts and assets](https://docs.itigerup.com/docs/accounts-assets-ts)

IBKR's newer pages refused automated reading. Its read-only setting comes from a search summary of its API documents, not from the page itself. This plan is about software. It is not financial or tax advice.

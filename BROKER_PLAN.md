# Broker integration: future plan

**Status:** proposal by Claude Code, asked for by Rawiri on 23 December 2026 NZ, revised 24 December after Thena's reviews (T39 and T42). She supports the design. Building any of it still needs Rawiri's approval. **Nothing here is built or connected.** There is no broker account
access, no new key and no order. Each phase below needs its own approval. Merging this file approves none of them.

## In short

1. **Read before write.** AEGIS first proves it can explain an account to the cent. Only then may it prepare an order.
2. **A person approves every order**, one at a time. No strategy, schedule or AI may approve one.
3. **If we do not know whether an order arrived, we never send it again.** We look it up.
4. **CMC is a different product.** Its New Zealand platform sells contracts for difference (CFDs), not shares. Results there can never stand in for a share strategy.
5. **An unexplained difference blocks the whole account it is in.** AEGIS never sells holdings by itself, for any reason.
6. **Order of work:** Alpaca practice account, then IBKR reports for reconciliation, then CMC as a separate CFD model.
7. **Sharesies and Tiger are for the long-term portfolio only**, from files Rawiri exports. AEGIS would never trade there.

## What each broker is

Public pages read on 23 and 24 December 2026 NZ. Fees and rules change, so each figure must be checked again, with a date, before use.

| | Alpaca | IBKR | CMC Markets NZ |
| --- | --- | --- | --- |
| Product for AEGIS | US shares | US shares, and currency conversion | **CFDs. You never own the share** |
| Way in | Web API | **Flex Web Service for reports** [10], or the TWS or IB Gateway API | MT4, MT5 or TradingView. We found no API for private clients |
| Practice account | Yes, with its own key and address [1] | Yes, simulated. See below | Yes [5] |
| Fills | Activity records with order ID, price, quantity and what is left [2] | Execution records. A correction arrives as a second record [4] | Not checked |
| Costs reported by | Practice fills leave out fees, slippage and dividends [1] | Commission arrives apart from the fill, linked by execution ID [4] | Overnight holding cost, commission on share CFDs, data fees and a 0.6% conversion margin [6] |
| History limit | 100 records a page [2] | Through IB Gateway, only since midnight [4]. Flex reports go back further | Not checked |
| Read-only access | **Yes, by OAuth without a scope** [9]. Ordinary keys: not stated | Flex only fetches reports that were set up beforehand [10]. TWS has a "Read-Only API" setting | Not found |
| **To confirm first** | Whether New Zealand residents can hold a live account | New Zealand fees, and the rate used for automatic conversion | Whether automation is allowed, and which amounts the 0.6% applies to |

**What follows from this**

- A practice account tests the *plumbing*, not the profit. Alpaca's leaves out costs that decide whether a small edge survives.
- A key that can read may also be able to trade. "Read-only" must therefore be enforced by AEGIS as well: only listed read addresses can be
  called, and the code that sends orders is not in the program at all until phase 5.
- IB Gateway forgets yesterday's fills. Flex reports fill that gap, so IBKR can start with reports and no trading connection at all.

### Alpaca: read-only by OAuth, practice account only

Alpaca's OAuth guide says that read-only access is assumed when no scope is asked for [9]. The three scopes add to it:

| Scope | Adds | AEGIS asks for it |
| --- | --- | --- |
| None | Read-only access | **Yes, this one** |
| `account:write` | Changing account settings and watchlists | Never |
| `trading` | Placing, changing and cancelling orders | Not before phase 5, with its own approval and its own token |
| `data` | The market data API | No. Market data stays separate |

- **Always send `env=paper`.** If it is left out, the person is asked to allow a live **and** a practice account, and one token can cover both [9]. A missing or
  different value must stop AEGIS before the approval page opens.
- **Refuse every permission that is unexpected or unknown.** The allowed list is exact: read-only, one practice account, nothing else. AEGIS compares the reply with it.

| The token reply shows | AEGIS |
| --- | --- |
| Exactly what a read-only request is documented to return | Accepts it |
| `trading`, `account:write` or `data` | Refuses |
| A word it does not know, also a new or misspelt one | Refuses. Unknown is never treated as harmless |
| No scope at all, an empty reply or one it cannot read | Refuses |
| A live account, or more than one account | Refuses |

  Refusing means: nothing is read with the token, it is not saved, and Rawiri is told to withdraw it at Alpaca. The same check runs every time a saved token is loaded or renewed. A
  permission that appears later stops the sync. **Alpaca does not say what the reply looks like when no scope was asked for.** That must be known first. If it says nothing, this route cannot be used.
- **Practice address only:** `paper-api.alpaca.markets`, with a fixed list of read requests. The live address is not in the program.
- It needs an app registered in Alpaca's dashboard, a fixed return address, and a client secret as well as the token [9]. Those are two secrets to protect. Rawiri would do this, not AEGIS.
- An ordinary practice key can place practice orders. So it is the second choice, not the first.
- **Not stated on the pages:** which read requests the default covers (orders, positions and activities must be confirmed), how long a token lasts, how to
  withdraw it, and whether the safer PKCE method is supported. All four must be answered before phase 2.

### IBKR: reports first

Flex Web Service fetches reports that were set up in Client Portal beforehand [10]. Nothing on the pages we could read describes an order.

| Topic | What we found | Basis |
| --- | --- | --- |
| Token | Made in Client Portal, with an expiry and an optional IP address. A new one cancels the old one | IBKR guide [10] |
| Limits | One request a second and 10 a minute for each token | IBKR guide [11] |
| Not ready | Codes 1001, 1004 to 1008, 1019 and 1021 mean "try again shortly". Nothing was proven either way | IBKR guide [11] |
| Refused | 1012 expired, 1013 wrong IP, 1015 invalid. These are ours, and stop the sync | IBKR guide [11] |
| Too many | 1018. Wait, and do not repeat at once | IBKR guide [11] |
| Two steps | Ask for the report, get a reference, then collect it | Search summary only |
| Freshness | Activity report: once a day after the close. Trade confirmations: about 5 to 10 minutes after a fill, and not for constant polling | Search summary only [12] |
| Token length | From 6 hours to a year | Search summary only |

- **Two reports, two jobs.** Trade confirmations show the day's fills early. The daily activity report settles commission, conversion and cash. The second one decides.
- A token in the wrong hands shows the whole account history. Use the shortest expiry that works, an IP limit, and hide the token in errors and saved addresses.
- **Practice account:** IBKR's pages, by search summary, describe a simulator. It does not trade or settle, stops and other complex orders are always simulated, some
  part-filled orders may be rejected, and a statement is made each day. It opens only after a real account is funded [13].
- **Open:** whether Flex works for a practice account. Only pages by others say so. Whether practice fills carry real commissions. Sources disagree. So practice costs never count as evidence of real ones.

## Keep brokers and costs apart

One strategy decision can be carried out at several brokers. The decision is the same. Everything after it belongs to one broker.

```text
strategy decision (frozen, no broker) ──► order ticket for one broker ──► fills ──► costs ──► USD result ──► NZD result
```

Each line is stored with its broker, account label, currency, date and source, as an **estimate** or an **actual**. They are never netted into one "cost".

| Line | What it is | Trap to avoid |
| --- | --- | --- |
| Execution | The real fill price and time | Practice, real and assumed fills are never mixed |
| Slippage | Fill price against the price when the decision was made, and when the order was sent | **It is already inside a real fill.** Show it, but never subtract it again. See the example |
| Commission and official fees | As charged, including minimums | Small orders pay the minimum. Commission can arrive after the fill, so a reserve stands in until then |
| Currency conversion | Rate received against a dated reference rate, plus any fee | Converting for every trade and holding USD are different costs. Gains from the exchange rate are not trading skill |
| Funding | Margin interest or a CFD holding cost, by day | Not the 5% in the paper rule, which is a frozen research assumption |
| Borrow, dividends, tax withheld and data fees | Each on its own line | A CFD adjustment is not a dividend |

**Slippage counts once.** Buy 100 shares at 100.05 when the decision price was 100.00. Sell at 100.96 when it was 101.00. Commission is $1 each way.

| Way of working it out | Sum | Result |
| --- | --- | ---: |
| From the real fills | (100.96 − 100.05) × 100 − $2 | **$89** |
| From the decision prices | (101.00 − 100.00) × 100 − $9 slippage − $2 | **$89** |
| Wrong: real fills, then slippage again | $89 − $9 | $80 |

Both correct ways must agree for every trade. Only assumed fills, as in research, may have slippage added as a cost.

**A reserve for costs that have not arrived.** A result must not look better because a bill is late.

- Use the highest commission and fees the broker's dated price list allows for that order, including minimums, and no hoped-for discount. The same goes for conversion and funding.
- It is an **estimate**, shown beside the result, which stays provisional. It lowers the cash available for new tickets.
- When the actual cost arrives it **replaces** the reserve. The two are never added.
- No dated price list means no reserve, so no result is shown and no new ticket is made.
- If an actual cost is above its reserve, report it and correct the price list. A cost still missing from the daily report is an unexplained difference.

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
3. Join fills to the ticket by the order ID that AEGIS made, never by guessing from symbol and time. A trade that Rawiri places by hand has no such ID. See "Trades placed by hand".
4. Rebuild shares and cash from the fills, then compare with the broker's own positions and balance, to the share and the cent.
5. Each item gets one state:

**Unexplained differences block the whole account they are in**, not only that share, as Thena recommends. A wrong balance or an unknown trade can mean the account itself is
misread. Other accounts carry on. Reading continues, and the block ends only when the cause is found and written down.

| State | Meaning | New orders in that account |
| --- | --- | --- |
| Matched | Ticket, fills, cost and position agree | Allowed |
| Part filled | Some shares are still open | Blocked for that share |
| Waiting for cost | Commission has not arrived | Allowed, with the reserve held back. The result is provisional |
| Missing | We expected a fill, and the broker has none | **Whole account blocked** |
| Not linked | A fill or position without a ticket, such as a trade placed by hand | **Whole account blocked** until Rawiri links or labels it |
| Different | Shares, price, cash, cost or currency disagree | **Whole account blocked** |

Splits, mergers and dividends use the same dated evidence as the ledger. They are not invented to make a total fit.

### Trades placed by hand

In phase 4 Rawiri places the orders, so the link between a recommendation and a trade needs evidence. AEGIS may **suggest** a link. Only a person makes it.

**A link stores:** the ticket and its version, the broker's order and execution IDs, the shares it covers, the evidence, who made it and when.

| Check | If it fails |
| --- | --- |
| Same account, share, side and currency | No link is possible |
| The recommendation was saved before the order was placed | No link is possible. Advice cannot follow the trade |
| Shares do not exceed what is left on the ticket | The rest is a trade of its own |
| Each execution is linked at most once | Refused |
| Price limit and expiry were respected | Linked, but marked "outside the ticket" |

**Evidence, strongest first**

1. The ticket's short code, typed into the broker's order note, where the broker has one and shows it in its report.
2. The broker's order ID, entered in AEGIS when the order is placed, before the result is known.
3. A link made later, with a written reason. It is marked **"linked afterwards"** and its results are shown apart, because it is tempting to claim the winners.

- A similar time or price is a reason to suggest a link. It is never evidence by itself.
- **Every recommendation stays in the list:** carried out, partly carried out, changed, or not carried out, each with its result where one can be known. Otherwise only the good ones would seem to be followed.
- A trade that belongs to no recommendation is labelled "Rawiri's own". It counts in the account and in no strategy.
- Links are never edited. A correction is a new entry, and both are kept. Until each trade is linked or labelled, the whole account stays blocked.

## No duplicate orders

- **One ID for each intention**, made from strategy, version, decision, account, share and side. The same intention always gives the same ID. Each ticket under it adds a number: `…-v1`, `…-v2`.
- **Saved before sending**, like the note before a paper request. After a crash we can see that something may have left.
- **No answer means "unknown", never "failed".** Look the order up by its ID. Alpaca's own guidance is not to send again after a timeout [3].
  Until it is found, or Rawiri confirms with the broker that it does not exist, the whole account is blocked.
- Do not rely on the broker to refuse a repeated ID. We found no page that promises it.
- Only one program may prepare orders for an account at a time.

### Replacing an order

A new price or size is a **new version under the same intention**, never a new intention. That way the total can never grow by accident. The order of the steps is fixed:

1. Ask the broker to cancel the old version.
2. **Wait until the broker confirms that it is closed.** "Cancel requested" is not closed. No answer means "unknown", and nothing replaces it.
3. Collect every fill of the old version and reconcile shares and cash. A cancel and a fill can cross.
4. Work out what is left: intended shares − all fills under this intention.
5. Make the next version for at most that number. It needs its own limit checks and its own approval by Rawiri. The old approval is void.

| Example: 100 shares intended | Filled so far | Left | Allowed |
| --- | ---: | ---: | --- |
| v1 fills 60, then the cancel is confirmed | 60 | 40 | v2 for up to 40 |
| A late fill of 10 for v1 arrives before v2 is sent | 70 | 30 | v2 is void. v3 for up to 30 |
| The cancel is not answered | 60 or more | Unknown | Nothing. The whole account is blocked |

- At most one version may be open. All versions stay on record with what happened to them.
- A fill for a version that was confirmed closed is an unexplained difference. It blocks the whole account.
- Brokers may offer to change an open order in one step. AEGIS does not use that, because we have not confirmed what happens to fills in between.
- If more was bought than intended, AEGIS reports it. It never sells the surplus by itself.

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

- **It never sells holdings by itself**, and nor does a limit, a difference, stale data or an expired approval. Selling in a panic can be the larger loss. AEGIS lists what is
  open, and Rawiri decides. The broker can still close positions under its own margin rules, above all with CFDs. AEGIS cannot prevent that.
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
| 2 | **Alpaca practice account**, read-only by OAuth with `env=paper` | Alpaca, practice only | The four open points above are answered. Rawiri approves the app, the token and the terms |
| 3 | **IBKR reconciliation** from Flex reports, first as exported files, then by the service | IBKR, reports only | An agreed period of phase 2 without an unexplained difference. Rawiri approves the token |
| Apart | **CMC CFD model:** leverage, overnight cost, margin calls and conversion, with invented data and its own tables | Nothing | A separate design. It shares no result with the share strategies |
| 4 | **Paper tickets.** Rawiri places the order in the broker's own app, and AEGIS reconciles it | Read only | Limits approved, stop tested |
| 5 | Sends approved orders to a practice account | Practice orders | Thena's review of duplicates and stop with planted faults |
| 6 | Real orders | — | **Not planned here.** It needs evidence of an edge after real costs, and its own decision |

Phase 4 may be the best place to stay. It gives checks, records and exact costs, while no program can send an order.

**Tests every phase must pass:** an answer lost after sending, a repeated and a late fill, a correction, a part fill followed by a cancel, a fill that crosses a cancel, two open versions, a link to a later recommendation, one trade linked twice, an unknown permission, a crash at each step, two programs at once, a manual trade, a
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
| 1 | Rawiri | Which broker first? | **Thena's order:** Alpaca practice, IBKR reconciliation, then a separate CMC model. Connecting any of them still needs your approval |
| 2 | Rawiri | Is CMC meant for CFDs? | Keep it out until there is a separate CFD plan with holding costs and leverage limits. If you meant owning shares, that needs another check |
| 3 | Rawiri | Are statement files enough at first? | Yes. They need no key |
| 4 | Rawiri | What are your limits, and how old may data be? | Decide before phase 4. None is assumed |
| 5 | Thena | Should an unexplained difference block the whole account, or only that share? | **Answered: the whole account** |
| 6 | Thena | Should the stop ever sell by itself? | **Answered: never** |

## Sources

[1] [Alpaca, paper trading](https://docs.alpaca.markets/us/docs/paper-trading) · [2] [Alpaca, account activities](https://docs.alpaca.markets/us/docs/account-activities) ·
[3] [Alpaca, working with orders](https://docs.alpaca.markets/us/docs/working-with-orders) · [4] [IBKR, executions and commissions](https://interactivebrokers.github.io/tws-api/executions_commissions.html), an older
page that IBKR has replaced · [5] [CMC, platform](https://www.cmcmarkets.com/en-nz/cfd/platform/cmc-platform) · [6] [CMC, product questions](https://www.cmcmarkets.com/en-nz/support/faqs/products) ·
[7] [Sharesies, reports](https://intercom.help/sharesies/en/articles/3146275-investment-report-transaction-report-csv-and-contract-notes) · [8] [Tiger, accounts and assets](https://docs.itigerup.com/docs/accounts-assets-ts)
[9] Alpaca, [OAuth guide](https://docs.alpaca.markets/us/docs/using-oauth2-and-trading-api) and [Connect](https://docs.alpaca.markets/us/docs/about-connect-api) ·
[10] [IBKR guide, Flex Web Service](https://www.ibkrguides.com/clientportal/performanceandstatements/flex-web-service.htm) · [11] [IBKR guide, Flex codes](https://www.ibkrguides.com/clientportal/flex3.htm) ·
[12] [IBKR, Flex introduction](https://www.interactivebrokers.com/docs/web-api/flex-web-service/flex-web-service/introduction), not read directly ·
[13] [IBKR, practice account limits](https://www.interactivebrokers.com/support/faq/content/limitations-paper-trading-account-35807733), not read directly

IBKR's main site refused automated reading, so facts from [12] and [13] and its read-only setting come from search summaries. Check them on the page before relying on them. This plan is about software. It is not financial or tax advice.

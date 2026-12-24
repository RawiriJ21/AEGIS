# Paper trading readiness checklist

**24 December 2026 NZ · by Claude Code · not yet reviewed by Thena.** Nothing here switches anything on. `ACTIVE = False`, April 2026 stays closed, and there is no broker connection.

## Answer: not ready yet

The rules, the journal and the rehearsals work with invented data: 1,333 tests pass, the paper rehearsal passes 18 of 18 and the recovery drill 11 of 11. Three things are missing:

1. **Decisions from Rawiri**, on the rules, the data and where receipts are kept.
2. **Some code.** AEGIS can rehearse a decision, but no command takes a real one. See [what must be built](#3-what-must-be-built).
3. **One check with real 2026 inputs.** It has never been done, because those prices are not approved.

**Recommended start: the 29 January decision, 30 January to 2 February NZ.** Use 1 to 5 January only for the check with real inputs. It is not a decision and does not count. Rushing the first decision would mean new code, new data and a real deadline in the same few days.
Waiting costs one month. If the SEC's next type file is late (item 7), start with the 26 February decision instead.

| Decision for | Decide between (NZ) | Record opening prices between (NZ) | Type evidence |
| --- | --- | --- | --- |
| 31 December | Fri 1 Jan 11.00 am to Tue 5 Jan 3.30 am | Tue 5 Jan 11.00 am to Tue 12 Jan 11.00 am | The July to September file is 92 to 96 days old. The limit is 100 |
| **29 January, recommended** | Sat 30 Jan 11.00 am to Tue 2 Feb 3.30 am | Tue 2 Feb 11.00 am to Tue 9 Feb 11.00 am | That file is too old alone (121 days). Needs the October to December file |
| 26 February | Sat 27 Feb 11.00 am to Tue 2 Mar 3.30 am | Tue 2 Mar 11.00 am to Tue 9 Mar 11.00 am | The October to December file should be out |

## 1. Permissions, all from Rawiri

- [ ] **1 · The paper rules, draft 4.** Recommended: approve. Thena has checked it. The rule ID then becomes final and the file is frozen.
- [ ] **2 · 2026 daily prices, for ranking and recording only.** Recommended: approve by **31 December**, so the check can run from 1 January. A ranking may ask for only three things: raw close and volume for 60 sessions, and one adjusted close on each of two days.
  For the check: 7 October to 31 December 2026, 30 December 2025 and 1 December 2026. For the 29 January decision: 3 November 2026 to 29 January 2027, 28 January 2026 and 29 December 2026.
  Recording also needs opening prices on the rebalance day, and on the day each holding was last priced. April 2026 is refused in the code.
- [ ] **3 · The SEC files** for company types and company IDs, and halt notices looked up by hand (items 7, 8 and 10). The type files also hold 2026 volumes, which are not used. Recommended: approve. Rawiri downloads the files in a browser, so no contact address is sent.
- [ ] **4 · Dividends, mergers, splits and name changes from Alpaca**, for held shares and their successors only (item 9). This is a new kind of 2026 data, so it needs its own yes.
- [ ] **5 · Where receipts go, and who posts them** (item 17).
- [ ] **6 · Switching on.** Last, separate, and only when the [final check](#5-final-check-before-switching-on) is complete. None of the approvals above includes it.

**Text Rawiri can copy, change or shorten.** It covers 1 to 5 and leaves the switch off:

> I approve paper rules draft 4, and 2026 daily prices from Alpaca for the monthly ranking and for recording opening prices only. April 2026 stays closed. I approve the SEC's type files for July to September and October to December 2026, and its company list, for types and IDs only. Halt notices may be looked up by hand on the exchanges' public pages. I approve Alpaca's corporate actions for held shares and their successors only. Receipts go to one private GitHub issue, and I post them myself. The first decision is for 29 January 2027.
> A check with real inputs may run before that, and does not count. Paper trading stays switched off until I approve that separately.

## 2. Data sources

| # | Needed | Recommended | What it settles | Still open |
| ---: | --- | --- | --- | --- |
| 7 | Company types | [SEC, metrics by individual security](https://www.sec.gov/opa/data/market-structure/marketstructuredownloadshtml-by_security.html) [1] | Common stock or fund | **The July to September 2026 file is out.** No release dates are given. One earlier file took 27 days, which would mean about 27 January for the next one |
| 8 | Company IDs | [SEC company list](https://www.sec.gov/search-filings/edgar-search-assistance/accessing-edgar-data) [2] | Which company a ticker belongs to | The SEC does not promise accuracy or scope. The names must match the stock list. The file has no date, so note the exact time it was saved |
| 9 | Dividends, splits, mergers, spin-offs, renames | [Alpaca corporate actions](https://docs.alpaca.markets/us/reference/corporateactions-1) [3], then a company or SEC notice for every merger, takeover and spin-off | Dates and amounts | Alpaca says records can be late, names no source, and searches by processing date and not ex-date. Its prices and events are not independent of each other |
| 10 | Full-day halts | [Nasdaq halt notices](https://nasdaqtrader.com/Trader.aspx?id=TradeHaltRSS) [4], looked up by hand for a share that blocks the ranking. [NYSE's page](https://www.nyse.com/trade/trading-halts) as second source | A missing day in the 60 sessions | It covers other exchanges too. It gives halt and resumption times, so a person must show that the halt covered the whole session |
| 11 | Proof that a share is unchanged, from 101 to 125 days | None yet. Alpaca's name changes are a candidate, with the SEC list as second source | Lets an older type file be used | Not needed if the newer type file is out in time. Do not build it first |
| 12 | Ranking and opening prices | Alpaca, already built and locked. Its free plan allows this once prices are 15 minutes old [5] | The ranking and the books | Rawiri checks that the agreement allows private storage for personal research. We found no clear statement. Never share the prices or put them in Git |

**For reports only, not blocking:** Treasury four-week bill rates [6] for risk-adjusted returns, the Federal Reserve's weekly NZD rates [7], and daily closes. Each is a separate approval. No source gives sectors yet, so the sector line would show "Not checked" as 100% of the book, with a warning.

**Not recommended now:** a paid data service. Try the free sources first and count the gaps that remain.

## 3. What must be built

All of this can be built and tested with invented data, without any approval of real data. None of it is built.

- [ ] **13 · A command for a real decision and a real recording.** Today the code runs only from tests and the rehearsal. The command must build the dated stock list from the files in items 7 and 8, keep a copy, show every unresolved share, ask for the keys at the hidden prompt, and refuse while `ACTIVE` is false.
  The check with real inputs comes before the switch, so it needs a narrow opening of its own, as the dry run has for past dates: only the planned requests of one month, only after permission 2 is recorded, and with no way to save a decision.
- [ ] **14 · A reader for corporate actions.** The current one knows splits only. **An Alpaca ID must not count as proof that two payouts are different.** Its [forum](https://forum.alpaca.markets/t/duplicates-in-stock-dividend-corporate-actions/18004) shows one stock dividend listed twice under two IDs. Those were removed, but it shows the risk.
- [ ] **15 · Bars dated on a day without a session.** US exchanges have traded overnight since 6 December 2026, starting on Sunday evenings [8]. Alpaca dates each trade by the New York calendar day [5]. **If it sends one bar dated on a Sunday, AEGIS throws away the whole answer and no ranking is possible.** I confirmed this with an invented bar. We do not know whether Alpaca sends such bars.
  Suggested: set such a bar aside visibly, never add its volume to another day, and never use it as a price. Thena should agree first.
- [ ] **16 · The final switch**, as its own small change: final rule ID, first date, settled items removed from `readiness.py`, and `ACTIVE`. `readiness.py` cannot say READY before the first decision, because an empty journal counts as "unknown". Correct that, or a green light will never come.

**Overnight trading, the rest.** Trades outside 9.30 am to 4 pm do not set the opening or closing price, but they do count as volume [5, 8]. So the prices we use keep their meaning. Volume keeps growing until 8 pm New York time, three hours after our window opens. **Decide at least four hours after the window opens**, so the list of the 500 can be repeated.
Volume since 6 December also includes night trading, which early reports put at about 1% [9]. That is unlikely to change the 500 much. It has not been measured.

## 4. Operations

- [ ] **17 · Receipts outside this Mac.** Recommended: one private GitHub issue used for nothing else. Rawiri posts the 64-character receipt before the US market opens, and Thena keeps a second copy elsewhere. GitHub comments can be edited, so one place is not enough. A public timestamp service could replace the second copy later.
- [ ] **18 · Update the main AEGIS folder.** It is 214 commits behind and does not have the backup, journal or readiness commands. It had no local changes on 24 December: `git pull --ff-only`.
- [ ] **19 · First real backup.** An external drive, formatted as **APFS (Encrypted)**. exFAT fails. Then create a backup and check it:

  ```bash
  .venv/bin/python -B backup.py create --to "<folder on the drive>"
  ```

  ```bash
  .venv/bin/python -B backup.py verify "<backup folder>"
  ```

- [ ] **20 · Practised restore**, into a new folder. The live data is not touched. Repeat items 19 and 20 after the first decision, because that is when the journal exists.

  ```bash
  .venv/bin/python -B backup.py restore "<backup folder>" --into "<new folder>"
  ```

- [ ] **21 · The Mac.** Automatic date and time on, FileVault on, awake and online during the run. One Mac and one journal, never a shared or synced folder. The keys are Alpaca **paper** keys, typed at the hidden prompt and not saved.
- [ ] **22 · People.** Rawiri runs it. Agree who tells whom when a month is at risk. If nobody is there, the month is logged as missed. It is never filled in later.
- [ ] **23 · Broker fee page**, to check the assumed 5 bp a side. Recommended: useful, but not blocking. The result at doubled costs is always shown. `readiness.py` lists it as blocking, so Rawiri should say which it is.
- [ ] **24 · Marsh, corrected.** Its ticker MRSH does **not** change. Only the legal name becomes "Marsh, Inc." on 1 January, shown from 4 January [10]. For some days the SEC and Nasdaq may use different names. AEGIS would then refuse to match it, and a share that large can stop the ranking. Have a dated note ready.

### One month, step by step

| When (NZ, for the 29 January decision) | What | Evidence |
| --- | --- | --- |
| By Thu 28 Jan | Newest SEC files saved, backup made, `readiness.py` read | Dates and times of both files |
| Sat 30 Jan from **3 pm** | Stock list, prices, check of blocked shares, decision | The journal record |
| Straight after, before Tue 2 Feb 3.30 am | `--verify`, post the receipt, backup | Receipt with GitHub's own time |
| Tue 2 Feb from 11 am, by Tue 9 Feb 11 am | Dated events, opening prices, recording | The second record and receipt |
| Then | `--report`, notes on anything odd, handoff entry | No change to the rules because of results |

If a deadline passes, log the month as missed. The [rules](PAPER_RULES.md#when-something-goes-wrong) say what to do for halts, failed requests and missing prices.

## 5. Final check before switching on

All must be true. A good result in a rehearsal replaces none of them.

- [ ] Permissions 1 to 5 are given and recorded in the handoff, with their dates and limits.
- [ ] Items 13 to 15 are built, tested, reviewed by Thena and merged.
- [ ] The full suite passes with no skips. Both rehearsals and the recovery drill pass on that exact version.
- [ ] A **check with real inputs** reached a complete ranking of 500 with nothing unresolved, and saved no decision. No returns were looked at.
- [ ] Every request in that check was in the approved plan, and none touched April 2026.
- [ ] A real backup was restored and verified.
- [ ] A test receipt was posted and found again.
- [ ] Rawiri approves the switch in writing. Then item 16 is merged.

## Order of work

| When | Rawiri | Claude Code | Thena |
| --- | --- | --- | --- |
| By 31 December | Permissions 1 to 5, both SEC files, folder update, backup | Items 13 to 15 with invented data, if approved | Reviews this list and the suggestion in item 15 |
| 1 to 5 January | Runs the check with real inputs, if the code is reviewed by then | Corrects what the check finds | Reviews items 13 to 15 |
| By 28 January | The new SEC file, a second backup | Item 16 as a draft | Reviews item 16 |
| 30 January | Final check, approves the switch, first decision | Helps with blocked shares | Keeps the second copy of the receipt |

**The check has its own deadline.** After 8 January the July to September type file is more than 100 days old, and too many types would be unknown. If the check misses that date, it must wait for the next file, expected around 27 January. That leaves only a few days before the first decision.

## Sources, read on 24 December 2026 NZ

Documentation only. No data files, prices or halt records were downloaded.

1. SEC download page. It lists "2026 Q3".
2. SEC, accessing EDGAR data. "Do not guarantee accuracy or scope". At most 10 requests a second, and automatic requests must name a contact.
3. Alpaca corporate actions reference, updated 12 December 2026. The end of the page was read only as a summary.
4. Nasdaq halt feed page, its [terms](https://m.nasdaqtrader.com/content/administrationsupport/agreementstrading/THRSSFeedTermsCond.pdf) and [halt codes](https://www.nasdaqtrader.com/trader.aspx?id=TradeHaltCodes). No promise of accuracy, no editing of the feed. How far back it goes is not stated.
5. Alpaca, [market data FAQ](https://docs.alpaca.markets/us/docs/market-data-faq), updated 21 September 2026, before overnight trading began.
6. US Treasury, [daily bill rates](https://home.treasury.gov/resource-center/data-chart-center/interest-rates/TextView?type=daily_treasury_bill_rates).
7. Federal Reserve, [H.10](https://www.federalreserve.gov/releases/h10/current/). US dollars for one NZ dollar.
8. UTP, [extended hours FAQ 1.2](https://www.utpplan.com/DOC/Nasdaq%20UTP%20SIP%20Extended%20Trading%20Hours%20FAQ%20Finalized%20Version%201.2.pdf), August 2026, for Nasdaq-listed shares. [CNBC](https://www.cnbc.com/2026/12/06/nasdaq-nyse-arca-23-5-trading.html) reports that it began, by search summary. We did not read the matching document for NYSE-listed shares.
9. [Yahoo Finance](https://finance.yahoo.com/markets/stocks/articles/23-5-stock-trading-going-114600857.html), by search summary. About 0.9% of average daily volume on the first night.
10. [Marsh](https://www.corporate.marsh.com/news-events/2025/december/marsh-mclennan-to-change-nyse-symbol-to-mrsh.html) for the ticker, and [a report of the new legal name](https://6ix.com/news/marsh-to-adopt-new-legal-name-to-reflect-united-brand), both by search summary.

# Paper trading readiness checklist

**27 December 2026 NZ · by Claude Code · Thena reviewed the first version in [#75](https://github.com/RawiriJ21/AEGIS/pull/75) and then the code. Her twelve findings are corrected and wait for her second look.** Nothing here switches anything on. `ACTIVE = False`, April 2026 stays closed, and there is no broker connection.

## Answer: not ready yet

The missing code is now written and tested with invented data, in four draft PRs, with tests for the opening schedule in [#125](https://github.com/RawiriJ21/AEGIS/pull/125). With all of them together 1,460 tests pass, none skipped, and so do Thena's 15 checks and her six about company IDs, once her valid example carries the evidence that is now required. The paper rehearsal passes 18 of 18 and the recovery drill 11 of 11. Three things are missing:

1. **Thena's review, then Rawiri's merges**: [#76](https://github.com/RawiriJ21/AEGIS/pull/76), [#77](https://github.com/RawiriJ21/AEGIS/pull/77), [#78](https://github.com/RawiriJ21/AEGIS/pull/78), [#79](https://github.com/RawiriJ21/AEGIS/pull/79), [#125](https://github.com/RawiriJ21/AEGIS/pull/125).
2. **Decisions from Rawiri** on prices of 2027, dividends and mergers, halt notices, and where receipts are kept. The rules, 2026 prices and SEC files are approved.
3. **One check with real 2026 inputs.** It has never been done. The prices are approved for ranking once the code is reviewed. The command for it exists and is locked.

**There is no fixed start date.** Rawiri decided on 24 December to finish first. The test can begin with any month-end after everything below is done. The command records that first month, and earlier months are "not started", not missed. The table shows the next windows.

| Decision for | Decide between (NZ) | Record opening prices between (NZ) | Type evidence |
| --- | --- | --- | --- |
| 31 December | Fri 1 Jan 7 pm to Tue 5 Jan 3.30 am | Tue 5 Jan 11.00 am to Tue 12 Jan 11.00 am | The July to September file is 92 to 96 days old. The limit is 100 |
| 29 January | Sat 30 Jan 7 pm to Tue 2 Feb 3.30 am | Tue 2 Feb 11.00 am to Tue 9 Feb 11.00 am | That file is too old alone (121 days). Needs the October to December file |
| 26 February | Sat 27 Feb 7 pm to Tue 2 Mar 3.30 am | Tue 2 Mar 11.00 am to Tue 9 Mar 11.00 am | The October to December file should be out |

## 1. Permissions, all from Rawiri

- [x] **1 · The paper rules, draft 4. Approved by Rawiri on 26 December 2026 NZ.** Still to do: make the rule ID final and freeze the file, together with the command in #78.
- [x] **2 · 2026 daily prices, for ranking only. Approved by Rawiri on 26 December 2026 NZ, once the code is reviewed.** No 2026 performance is calculated, and April 2026 stays closed. A ranking may ask for only three things: raw close and volume for 60 sessions, and one adjusted close on each of two days.
  For the check: 7 October to 31 December 2026, 30 December 2025 and 1 December 2026. For the 29 January decision: 3 November 2026 to 29 January 2027, 28 January 2026 and 29 December 2026.
- [x] **2b · 2026 opening prices for recording. Approved by Rawiri on 27 December 2026 NZ**, after code review and without April. **The schedule never uses it.** Recording asks for the opening of the rebalance day, and of the day each holding was last priced. The earliest is 4 January 2027. [#125](https://github.com/RawiriJ21/AEGIS/pull/125) refuses an older one before any request.
  The approval for the ranking stays as it is: closes and volumes, no opening prices.
- [ ] **2c · Prices of 2027.** No approval covers them. A start in December needs the opening of 4 January. A start in January needs closes and volumes from 4 to 29 January, and the opening of 1 February.
- [x] **3 · The SEC files** for company types and company IDs (items 7 and 8). **Approved by Rawiri on 26 December 2026 NZ.** The type files also hold 2026 volumes, which are not used. Halt notices looked up by hand (item 10) were not named and stay open. Rawiri downloads the files in a browser, so no contact address is sent.
- [ ] **4 · Dividends, mergers, splits and name changes from Alpaca**, for held shares and their successors only (item 9). This is a new kind of 2026 data, so it needs its own yes.
- [ ] **5 · Where receipts go, and who posts them** (item 17).
- [ ] **6 · Switching on.** Last, separate, and only when the [final check](#5-final-check-before-switching-on) is complete. None of the approvals above includes it.

**Text Rawiri can copy, change or shorten.** It covers what is still open, 2c, 4, 5 and the halt notices, and leaves the switch off:

> I approve 2027 daily prices from Alpaca for ranking, and 2027 opening prices for recording the paper portfolio, both after code review and for nothing else. April 2026 stays closed. Halt notices may be looked up by hand on the exchanges' public pages. I approve Alpaca's corporate actions for held shares and their successors only. Receipts go to one private GitHub issue, and I post them myself. The first decision is for the first month-end after everything is ready.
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

Built with invented data and waiting for Thena. A box is ticked when she has reviewed it and it is merged.

- [ ] **13 · Commands for a real decision and recording.** **Built in [#78](https://github.com/RawiriJ21/AEGIS/pull/78)**, `paper_run.py`. It builds the dated stock list from the files in items 7 and 8, shows what is unresolved, asks for the keys at the hidden prompt and refuses while locked.
  The journal keeps every row of the list and the checksum of each file. It does not keep the files, so keep those yourself.
  - The check with real inputs is a separate mode with its own lock, open for one named month at a time. It has no way to save, rank or measure anything.
  - The first month is chosen once. A missing or shortened journal stops everything, while a true first time is accepted. The last backup is looked at too, so **connect its drive** before `--start`.
  - A company ID given by hand can only fill a gap in the checked list. The SEC company list must have been saved before it is used.
  - The SEC type reader refused every 2026 date, so the real file could not have been read. Corrected, for this command only. April stays refused.
- [ ] **14 · A reader for corporate actions.** **Built in [#77](https://github.com/RawiriJ21/AEGIS/pull/77)**, `corporate_actions.py`, with a lock of its own. Two records of the same change within ten sessions are withheld, whatever their IDs. Shares and cash are each calculated twice, also when a person entered one of the events. A record that is moved, changed, late or withdrawn after its month withholds the holding. Unclear evidence withholds the holding, and one withheld holding still stops the month.
- [ ] **15 · Bars dated on a day without a session.** **Built in [#76](https://github.com/RawiriJ21/AEGIS/pull/76).** They are set aside and shown. A bar must start at midnight exactly. Their price is never used and their volume never moves to another day. Whether Alpaca sends such bars is still not known.
- [ ] **16 · The final switch**, as its own small change: final rule ID, first date, settled items removed from `readiness.py`, and `ACTIVE`. An empty first journal now counts as ready, and a missing one as blocked ([#78](https://github.com/RawiriJ21/AEGIS/pull/78)). The other items are still fixed as open in `readiness.py` and must be settled in this change, or a green light will never come.

**Overnight trading, the rest.** Trades outside 9.30 am to 4 pm do not set the opening or closing price, but they do count as volume [5, 8]. So the prices we use keep their meaning. Alpaca dates trades by the calendar day, so a day's volume can grow until midnight in New York. **A decision and a check now wait until 1 am there, 7 pm NZ from November to March** ([#76](https://github.com/RawiriJ21/AEGIS/pull/76)), so the list of the 500 can be repeated. One hour for late data is a judgement.
Volume since 6 December also includes night trading, which early reports put at about 1% [9]. That is unlikely to change the 500 much. It has not been measured.

## 4. Operations

- [ ] **17 · Receipts outside this Mac.** Recommended: one private GitHub issue used for nothing else. Rawiri posts the 64-character receipt before the US market opens, and Thena keeps a second copy elsewhere. GitHub comments can be edited, so one place is not enough. A public timestamp service could replace the second copy later.
- [x] **18 · Update the main AEGIS folder.** Done by Rawiri on 26 December. It is at `56d5d81` and has the backup, journal and readiness commands.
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
| By Thu 28 Jan | Newest SEC files saved, backup made, `readiness.py` read, first month recorded with `--start` | Dates and times of both files |
| Sat 30 Jan from **7 pm** | `--decide`: stock list, prices, check of blocked shares, decision | The journal record |
| Straight after, before Tue 2 Feb 3.30 am | `--verify`, post the receipt, backup | Receipt with GitHub's own time |
| Tue 2 Feb from 11 am, by Tue 9 Feb 11 am | `--record`: corporate actions, opening prices, rebalance | The second record and receipt |
| Then | `--report`, notes on anything odd, handoff entry | No change to the rules because of results |

If a deadline passes, log the month as missed. The [rules](PAPER_RULES.md#when-something-goes-wrong) say what to do for halts, failed requests and missing prices.

## 5. Final check before switching on

All must be true. A good result in a rehearsal replaces none of them.

- [ ] Permissions 1 to 5 are given and recorded in the handoff, with their dates and limits.
- [ ] Items 13 to 15 are reviewed by Thena and merged. They are built and tested.
- [ ] The full suite passes with no skips. Both rehearsals and the recovery drill pass on that exact version.
- [ ] A **check with real inputs** reached a complete ranking of 500 with nothing unresolved, and saved no decision. No returns were looked at.
- [ ] Every request in that check was in the approved plan, and none touched April 2026.
- [ ] A real backup was restored and verified.
- [ ] A test receipt was posted and found again.
- [ ] Rawiri approves the switch in writing. Then item 16 is merged.

## Order of work

| Step | Rawiri | Claude Code | Thena |
| ---: | --- | --- | --- |
| 1 | Folder update and first backup, any time | Corrects what the review finds | Reviews [#76](https://github.com/RawiriJ21/AEGIS/pull/76), [#77](https://github.com/RawiriJ21/AEGIS/pull/77), [#78](https://github.com/RawiriJ21/AEGIS/pull/78) and [#79](https://github.com/RawiriJ21/AEGIS/pull/79), in that order |
| 2 | Approves the merges, then permissions 1 to 5 | Merges in order, with every check after each step | Confirms the merged version |
| 3 | Saves both SEC files and runs the check with real inputs | Opens the lock for that one month, corrects what the check finds | Reads the result |
| 4 | Restores a backup, tests a receipt | Item 16 as a draft | Reviews item 16 |
| 5 | Approves the switch, chooses the first month | Helps with blocked shares | Keeps the second copy of the receipt |

**The two dates for a check on December inputs, 5 or 8 January.** Thena found that this list and the code disagreed. Both limits are real, and the earlier one counts:

- **Tuesday 5 January, 3.30 am NZ.** The decision window closes, and a stock list made later is refused.
- **Saturday 9 January, 6 pm NZ**, the end of 8 January in New York. After that the July to September type file is more than 100 days old.

So a check on December inputs must be finished by **5 January, 3.30 am NZ**. The earlier version of this page said 8 January, which was wrong. The command now works out both limits and shows the first. If it is missed, the check waits for the next month-end and the newer type file.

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

# AEGIS activity and handoff

[Roadmap](ROADMAP.md) · [Session instructions](AGENTS.md) ·
[December 2026 archive](docs/archive/2026-12.md) ·
[Open PRs](https://github.com/RawiriJ21/AEGIS/pulls)

**Last checked 24 December 2026 NZ, by Claude Code.** **Stages A to D are merged**, and [#69](https://github.com/RawiriJ21/AEGIS/pull/69). `feature/wide-history` is at `88c56b5` with 1,332 tests, none skipped. The test for HTTP 101 makes it 1,333. What is still missing for paper trading is in [one list](#what-paper-trading-still-needs). It is switched off.

**Consolidation period.** The merge order, the corrections and every unresolved finding are in [CONSOLIDATION.md](CONSOLIDATION.md).

| Stack | Order |
| --- | --- |
| Merged in stage A | #30, #24, #63 into #25, #25, #64 into #34, #34, #68 |
| Merged in stage B | #20, #22, #23, #15, #31, #32, #67 |
| Merged in stage C | #26, #27, #28, #29, #33, #43, #44, #48, #49, #50, #51, #52, #53, #56, #58, #60, #62, #65 |
| Proposals, not merged | [#72](https://github.com/RawiriJ21/AEGIS/pull/72) and [#73](https://github.com/RawiriJ21/AEGIS/pull/73) |
| Merged in stage D | #21, #35, #36, #37, #38, #39, #40, #41, #42, #45, #46, #47, #54, #55, #57, #59, #61, #66, #70 |
| Merged after it | #69, the rule for loss filters. #71 brought these records |

Verify the parent after each integration step. [#8](https://github.com/RawiriJ21/AEGIS/pull/8) and [#7](https://github.com/RawiriJ21/AEGIS/pull/7) target other branches.
`main` is more than 250 commits behind `feature/wide-history`, so reaching it needs its own decision from Rawiri.

## For Thena's next review

Thena reviewed T40, T41 and T42 on 24 December, then verified stage D and recommended it. It is merged exactly as planned. The [table](CONSOLIDATION.md#stage-d-merged) has every version, merge, file tree and count.
There are 1,332 test runs and 1,331 different tests, because `test_handoff_arithmetic` runs twice.

- [ ] **T43 · Persistence assessment** · [#72](https://github.com/RawiriJ21/AEGIS/pull/72) · `f51994e` · a design only, not run. **Your calls before it runs:** is 3.5% the right mark for false alarms at exactly zero, against the 7% that the registered 93% would allow? And must the whole range of the *benefit* over
  the unfiltered strategy be above zero too? I assumed yes to both. Try to find a lasting condition that the cases leave out.
- [ ] **T44 · Broker plan** · [#73](https://github.com/RawiriJ21/AEGIS/pull/73) · `c3ece67` · a proposal only. Try to get two open orders under one intention, a link to a trade that came before its recommendation, or a permission that is neither expected nor refused.
- [ ] **T45 · Test for HTTP 101** · branch `test/http-101`. One test, no engine change. An HTTP 101 followed by a whole 503 must stay unclear, and so must one followed by 429, 401 or good prices. Try to break the rule in `feeds.py` without this test noticing.

### Earlier list

T14 to T17 and T20 to T36 were reviewed by Thena on 23 December, and T37 to T42 on 24 December. All her findings are corrected. The new parts of the two designs wait for her as T43 and T44.

**New since this morning** · T11 to T17 come from the 23 December work queue. All are tested and awaiting independent review.

**Start with one command on the combined copy:** `.venv/bin/python -B rehearsal.py`. It takes about nine seconds.

- [ ] **T1 · The seven fixes** · [#45](https://github.com/RawiriJ21/AEGIS/pull/45) · `1acc5d9` · 819 tests. Rerun your script, then try new ways round each fix.
  **Decided by Thena, 23 December:** age is counted to the decision day. Built in [#61](https://github.com/RawiriJ21/AEGIS/pull/61).
- [ ] **T2 · Spin-offs** · [#46](https://github.com/RawiriJ21/AEGIS/pull/46) · `20e84b2` · 826 tests. New shares are sold at the next real opening price and never become cash on their own.
  We assume the provider adjusts its prices for spin-offs. No real case has been checked.
- [ ] **T3 · Company IDs** · [#47](https://github.com/RawiriJ21/AEGIS/pull/47) · `0bdef05` · 839 tests. Try to give two companies one ID, or one company the wrong share class.
  The file layout is from memory. A rename passed in by hand has no evidence field.
- [ ] **T4 · Ledger** · [#48](https://github.com/RawiriJ21/AEGIS/pull/48) · `b5e9c76` · 804 tests. Try to create cash without a payment, or a book that balances but is wrong.
  Run the long check in parts: `BOOK_FIRST=0 BOOK_RUNS=2500 .venv/bin/python -B -m unittest test_book_ledger.RandomBooks`.
- [ ] **T5 · Returns** · [#49](https://github.com/RawiriJ21/AEGIS/pull/49) · `cf75ae2` · 823 tests. Try to turn an old price into a 0% day. Leaving out days near a halt can make
  volatility look too low. Is showing the number left out enough?
- [ ] **T6 · Second calculation of the paper test** · [#50](https://github.com/RawiriJ21/AEGIS/pull/50) · `1b6f559` · 830 tests, five skipped without the paper branches. 7,290 amounts match.
  The ledger was written by the same person as the adapter, so a check by someone else matters most here.
- [ ] **T7 · NZD, own trades and the full run** · [#51](https://github.com/RawiriJ21/AEGIS/pull/51) `a12f898` 841 tests · [#52](https://github.com/RawiriJ21/AEGIS/pull/52) `2bf9282` 849 tests · [#53](https://github.com/RawiriJ21/AEGIS/pull/53) `83965e4` 854 tests.
  Try to damage one step so that the full run still says everything agrees. A split while an own trade is open is not noticed. Should the journal ask?
- [ ] **T8 · Halted shares** · The paper rule keeps a halted share at its last *rebalance* price, up to a month old. The ledger uses its last *closing* price.
  Both are real prices. **Decided by Thena, 23 December:** draft 4 keeps the rebalance price, and a newer close is shown beside it. Built in [#61](https://github.com/RawiriJ21/AEGIS/pull/61).
- [ ] **T9 · Corrected design** · [#44](https://github.com/RawiriJ21/AEGIS/pull/44) · `3b0f7ff` · Test 15 now divides by account equity. Your answers to the six questions are recorded.
- [ ] **T10 · Left from earlier lists** · Opening prices may be recorded for up to five sessions (#35). Does that add hindsight?
  Check the arithmetic in `scripts/risk_limits.py`. Five Stage 2 definitions are still missing. Review #30.

- [ ] **T11 · Dated evidence** · [#54](https://github.com/RawiriJ21/AEGIS/pull/54) · `02d1c44` · 845 tests. Halts, "no trading" days and company events need a dated source, and unchecked days need a reason.
  **Your call:** a source with only a date counts from that US date. One with an exact time needs a stock list with an exact time.
- [ ] **T12 · Company ID coverage** · [#55](https://github.com/RawiriJ21/AEGIS/pull/55) · `2623566` · 859 tests. Try to hide a missing or contradictory ID in the coverage figure.
  A correction that moves a record's first day keeps both versions and shows as a contradiction.
- [ ] **T13 · Ledger statement** · [#56](https://github.com/RawiriJ21/AEGIS/pull/56) · `1df9630` · 867 tests. **Check two definitions:** return before costs, and refusing an equal dividend within ten sessions
  unless it has its own reference and evidence.
- [ ] **T14 · Readiness and crash recovery** · [#57](https://github.com/RawiriJ21/AEGIS/pull/57) · `0426f12` · 878 tests, two skipped without #32. The recovery drill found a real fault: a save cut off part way made the journal unreadable.
  `--recover` now repairs it. Other AEGIS stores that open read-only may have the same fault. They were not changed.
- [ ] **T15 · Risk report and draft sizing** · [#58](https://github.com/RawiriJ21/AEGIS/pull/58) · `d1e3d69` · 881 tests. The size limits have no defaults and stay unapproved.
- [ ] **T16 · Dashboard prototype** · [#59](https://github.com/RawiriJ21/AEGIS/pull/59) · `9ccb436` · 885 tests. Try to make it show a number the terminal does not, or a missing number without a reason.
- [ ] **T17 · Unrecorded splits** · [#60](https://github.com/RawiriJ21/AEGIS/pull/60) · `b1877ff` · 889 tests. Fixes the gap found when [#48](https://github.com/RawiriJ21/AEGIS/pull/48) was reviewed. A price 40% down or 70% up with no event is now questioned, not booked as a clean loss.
  **Your call:** are 40% and 70% right? [#62](https://github.com/RawiriJ21/AEGIS/pull/62) points out smaller split-like moves without holding them back.
- [ ] **T18 · Overlapping limits in draft 4** · With flat prices, five carried shares in the top 100 are just over 5% of the book after fees. The 5% limit therefore stops
  the test before the five-share limit can. Nothing was changed.
- [ ] **T20 · Paper corrections** · [#61](https://github.com/RawiriJ21/AEGIS/pull/61) · `b30c4f1` · 906 tests, two skipped without #32. Try to log "opening prices withheld" without a saved failed try, to count one payout twice, or to
  use evidence from 101 to 125 days ago after one of the six facts changed.
- [ ] **T21 · Ledger corrections** · [#62](https://github.com/RawiriJ21/AEGIS/pull/62) · `6353d88` · 902 tests, 18 skipped without the paper branches. Try to make an empty or partly excluded comparison look complete, or a statement that does not
  add up pass as rounding.
- [ ] **T19 · Breakout fixes** · [B3_PROPOSAL.md](B3_PROPOSAL.md) · a proposal only. Check the reasoning behind the minimum stop distance.

**T4 has a first review.** On [#48](https://github.com/RawiriJ21/AEGIS/pull/48) at `b5e9c76`, a separate simulator matched equity, realised profit and share counts on 36,000 strategy-days. It did not cover mergers,
spin-offs, corrections or withdrawals, so those are still open. Its one finding is fixed in T17.

Claude Code's owed reviews are done, with no blocking findings.

- **[#15](https://github.com/RawiriJ21/AEGIS/pull/15) at `fcb7995`** · 2,898 spread extremes matched a brute-force check on random invented books, including late evidence and missing values.
  Three limits: a dividend received while holding cannot be entered, so the result leaves payouts out. A second, updated recovery value for one share
  is refused. A deal announced before it completes shows as "no evidence" until its date.
- **[#21](https://github.com/RawiriJ21/AEGIS/pull/21) at `8a42e8f`** · Rankings with many exact ties, and 48 book values over three months, matched a separate exact calculation within 4e-16.
  Only the 30 April 2027 decision is blocked. Its known gaps (one missing price blocks everything, a missed month ends the test) are why draft 4 exists.

## Target · integrated rehearsal with invented data by 30 December 2026

**Built on 23 December, a week early, and merged.** Thena ran it herself on 23 December. [#53](https://github.com/RawiriJ21/AEGIS/pull/53) runs from the monthly ranking, with company IDs, through both paper books,
a second calculation, own trades, 102 sessions of daily values and an NZD report. It stops at the first mismatch.

Not built: ratios (tests 21 and 22), the correlation stress case, shorts, and moving money between strategies. The full run does not use the new
evidence notices, coverage report or draft sizing yet. Each has its own tests.

## What paper trading still needs

Written on 24 December 2026 NZ. **Nothing here starts it.** The code is ready for invented data. The gaps are approvals, sources and one check with real data.

**First decision:** between 1 January 2027 at 11.00 am and 5 January at 3.30 am, New Zealand time. If anything marked "first decision" is open by then, it moves to 30 January at 11.00 am. Nothing is rushed or filled in later.

| # | Needed | Who | By |
| ---: | --- | --- | --- |
| 1 | ~~Merge stage D~~ | **Done, 24 December 2026** | |
| 2 | **Approve the paper rules, draft 4.** Then the rule ID becomes final and the file is frozen | Rawiri, then a small change | First decision |
| 3 | **Approve 2026 daily prices for ranking only.** The provider's terms for this use must be checked. April 2026 stays closed | Rawiri | 31 December |
| 4 | **Company IDs.** We have them for 4 common stocks. The SEC's ticker and company ID list should supply many more | Rawiri approves the list, and can download it in a browser | First decision |
| 5 | **Company types from 2026.** The SEC file for July to September would be 92 days old, and 100 is the limit. New listings from 2026 need research by hand | Rawiri approves, for types only | First decision |
| 6 | **Dividends, mergers, halts and splits**, with dates and evidence. No source is chosen | Rawiri and Thena choose | Halts for the first decision, because an unexplained missing day can stop the ranking. The rest by early February |
| 7 | **A place outside this Mac for receipts.** Without one, the time of a decision cannot be proven | Rawiri chooses | First decision |
| 8 | **A first real backup** to an encrypted drive, and a practised restore | Rawiri | First decision |
| 9 | **A check of the whole path with real 2026 inputs**, after 3 to 5. The run for 31 December 2025 cannot pass the strict check | Claude Code and Rawiri | First decision |
| 10 | **Switch it on.** A separate reviewed change to `ACTIVE`, after all of the above | Rawiri approves | First decision |

**Also needed, but later or not blocking**

- The 29 January decision needs a newer SEC type file. It may not be out in time, and no source for the bridge to 125 days is chosen.
- Marsh changes its legal name on 1 January, and may change symbol on 4 January.
- The broker's fee page, to check the assumed 5 bp a side.
- Daily prices, Treasury bill returns and exchange rates for the reports.

**My view:** January 1 to 5 is possible only if 2 to 5 are approved within days. Items 4, 5 and 6 are the most likely to slip. 30 January is safer, and then it also needs the newer type file. Missing the first date costs nothing except a month.

### Waiting for Rawiri

1. **Paper rules, draft 4.** Stage D is merged, so all of it can be read on `feature/wide-history`. The test for HTTP 101 waits as its own small pull request.
   [#72](https://github.com/RawiriJ21/AEGIS/pull/72) and [#73](https://github.com/RawiriJ21/AEGIS/pull/73) are proposals for later. [#73](https://github.com/RawiriJ21/AEGIS/pull/73) asks you: whether you agree with Thena's order (Alpaca practice, IBKR reports, a separate CMC model), whether CMC is meant for CFDs, whether statement files are enough at first, and your limits.
   Merging did not approve draft 4. Thena has checked #45, #46, #54, #61 and #66.
2. Approve 2026 daily prices as ranking inputs only. Needed by 31 December. April 2026 stays closed.
3. Approve the SEC's 2026 file for company types only. It also contains 2026 volumes, which would not be used.
4. Approve the SEC's ticker and company ID list. Rawiri could download it in a browser, as with the last file, so no contact address is sent.
5. First real backup to an encrypted drive.
6. The broker's fee page, for #31.
7. A place outside this Mac for receipts, and a source for dividends, mergers, halts and splits.
8. Daily prices for reports, Treasury bill returns and exchange rates. Each is a separate decision, and none is needed for the synthetic rehearsal.

**No need to run the dry run again now.** It will say BLOCKED for 31 December 2025, because no stock list from that date was saved.

## Open work by PR

| Item | Version | What remains |
| --- | --- | --- |
| P4 · [#15](https://github.com/RawiriJ21/AEGIS/pull/15) | `fcb7995` · reviewed by Claude Code · **merged** | Payouts are left out of its result |
| A · [#20](https://github.com/RawiriJ21/AEGIS/pull/20) | `54cee2a` · findings resolved · **merged** | Keep the pinned study unchanged |
| P1–P5 · [#21](https://github.com/RawiriJ21/AEGIS/pull/21) | `8a42e8f` · reviewed by Claude Code · **merged** | Replaced by #35 to #47 for real use. No real run |
| P1 to P4 · [#45](https://github.com/RawiriJ21/AEGIS/pull/45) to [#47](https://github.com/RawiriJ21/AEGIS/pull/47), [#54](https://github.com/RawiriJ21/AEGIS/pull/54), [#55](https://github.com/RawiriJ21/AEGIS/pull/55), [#57](https://github.com/RawiriJ21/AEGIS/pull/57), [#59](https://github.com/RawiriJ21/AEGIS/pull/59), [#61](https://github.com/RawiriJ21/AEGIS/pull/61), [#66](https://github.com/RawiriJ21/AEGIS/pull/66), [#70](https://github.com/RawiriJ21/AEGIS/pull/70) | See the [stage D table](CONSOLIDATION.md#stage-d-merged) · **merged** | Approvals and sources in [one list](#what-paper-trading-still-needs) |
| B1 · [#22](https://github.com/RawiriJ21/AEGIS/pull/22) | `dc52563` · rechecked · **merged** | Target bar opening and exact touch cases resolved. Breakouts stay parked |
| B2 · [#23](https://github.com/RawiriJ21/AEGIS/pull/23) | `ce75402` · reviewed · **merged** | Keep F3 separate from baseline. No real-data measurement run |
| M1–M5 · [#24](https://github.com/RawiriJ21/AEGIS/pull/24) | `2ff4e1d` · design reviewed · **merged** | Block length and profit factor method were superseded by #27. Read #24 with that in mind |
| M1 · [#26](https://github.com/RawiriJ21/AEGIS/pull/26) | `f0d7f9d` · reviewed · **merged** | The main ledger remains separate from shadows |
| M2 · [#27](https://github.com/RawiriJ21/AEGIS/pull/27) | `24ddecf` · reviewed · **merged** | Keep eight holds per block until a different design is validated |
| M2 follow-up · [#28](https://github.com/RawiriJ21/AEGIS/pull/28) | `b6eaaab` · reviewed · **merged** | None |
| M3 · [#29](https://github.com/RawiriJ21/AEGIS/pull/29) | `1e8bc58` · reviewed · **merged** | Ranges fail when conditions last many months |
| P1 to P4 · [#39](https://github.com/RawiriJ21/AEGIS/pull/39) to [#42](https://github.com/RawiriJ21/AEGIS/pull/42) | `b6d4341`, `40d7f14`, `33f5c53`, `2f04932` · reviewed · **merged** | None. Seven findings were fixed in #45 |
| I-04 follow-up · [#43](https://github.com/RawiriJ21/AEGIS/pull/43) | `d457bc9` · reviewed · **merged** | None |
| P1 to P3 · [#35](https://github.com/RawiriJ21/AEGIS/pull/35) to [#38](https://github.com/RawiriJ21/AEGIS/pull/38) | `3dfb09c`, `819dbb6`, `fa4d232`, `5b3d101` · audited · **merged** | Findings fixed in #39 to #42 |
| I-01 · [#30](https://github.com/RawiriJ21/AEGIS/pull/30) | `f56971e` · reviewed, no findings · **merged** | A PR is checked when opened or updated, not when only its target changes |
| I-02, I-03 · [#32](https://github.com/RawiriJ21/AEGIS/pull/32) | `70ab2f1`, with #67 · audited · **merged** | Rawiri's first real backup |
| I-04 · [#33](https://github.com/RawiriJ21/AEGIS/pull/33) | `d00247e` · audited · **merged** | Account costs from #31 are not joined yet |
| I-05 · [#31](https://github.com/RawiriJ21/AEGIS/pull/31) | `923be15` · audited · **merged** | Rawiri's broker fees |
| I-06 · [#34](https://github.com/RawiriJ21/AEGIS/pull/34) | `a7dfeec` · **merged** · S04 to S06 added from Rawiri's handoff | Thena checks the wording of S10. Figures for S02 and S03 are not recorded in Git |

## Activity awaiting catch-up

Use NZ dates. Add an entry for each meaningful change, review, decision,
failed attempt or unfinished task. Attribute the work so another contributor
can resume it. New work on an existing PR gets a new revision entry.
Do not paste market data or long terminal output.

### 2026-12-23 NZ · Seven findings, company IDs and P4 · Claude Code · Ready for review

- **Scope** Invented data and offline tests only. No downloads, keys, orders, activation or merges. Rawiri passed on Thena's priorities.
- **Reproduced first** `aegis_draft4_checks.py`, sha256 `9758b81311c5b48e78734108253cf27232be4b78573a5faca88e0d6c3202d9fd`, on #15 and #20 to #44: 9 passed, 7 failed.

| # | Finding | Original failure |
| ---: | --- | --- |
| 1 | Dividend paid twice | `2000000 != 1000000 : Same dividend was credited twice` |
| 2 | Empty halt evidence | `Lists differ: [None, False, [], {}] != []` |
| 3 | Future type evidence | `'common' != 'unknown'` |
| 4 | Shared opening price | `Two securities accepted one ticker's opening bar` |
| 5 | Manual note overrides type | `The issuer name alone overrode explicit preferred share evidence` |
| 6 | Missing comparison | `A missing held-security price comparison escaped verification` |
| 7 | 60-day review | `May decision accepted without reviewing the old price` |

- **Built** #45 to #53. Versions and counts are in the review list. #44 was corrected at `3b0f7ff`.
- **Planted faults** 25, 12 and 14 on #45 to #47, and 28, 20 and 11 on #48 to #50, then 15, 11 and 7 on #51 to #53.
  All but one are caught now. That one removes a final balance check, which only fires if another line is wrong. Fourteen others survived at first and led to
  new or sharper tests.
- **Failed and corrected** 1. The review age first counted to the decision day, which broke Thena's own setup. 2. In the ledger, alphabetical order
  decided who was paid when two company events hit one share on one day. 18 of 10,000 random histories showed it. Now refused.
  3. The first draft of returns showed a total loss as 0%. 4. The funding rates in the match were first typed wrong, before any result was used.
  5. The ledger dated an evening trade by UTC, so it looked like the next day. 6. The full run first stopped on a halted share, which led to T8.
- **Changed tests** A regular and a special dividend on one day are now one entry. The waiting-merger test writes a review before May.
- **Decisions passed on from Thena** Average cost, separate strategy cash, USD for strategies and NZD for the account, 20 blocks as a provisional
  minimum. Daily prices and outside financial data stay separate decisions.
- **Limits** No shorts in the ledger. No spin-off into a company that already trades. The paper report still counts a halted holding at its last
  price, as its frozen rule says, while the new returns leave that day out.
- **Reviewed** #15 and #21. Results are under the review list.
- **Next** Thena's own priority list when it arrives. Research on listings from 2026 waits for Rawiri's approval.
- [ ] Independent catch-up · reviewer, date, checked SHA, result

### 2026-12-23 NZ · Work queue priorities 1 to 8 · Claude Code · Ready for review

- **Scope** Invented data and offline only. No downloads, keys, orders, activation or merges. The queue asked for no test runs before 2 pm. Rawiri lifted that
  the same morning, so tests, rehearsals and pushes ran before then.
- **Environment** Python 3.13 on macOS, standard library only. Exact versions are in T11 to T17.

| Queue | Status | Where |
| --- | --- | --- |
| 1 · Paper evidence | Tested, awaiting review | [#54](https://github.com/RawiriJ21/AEGIS/pull/54) |
| 2 · Identity coverage | Tested, awaiting review. No real source chosen | [#55](https://github.com/RawiriJ21/AEGIS/pull/55) |
| 3 and 4 · Ledger and returns | Tested, awaiting review. Ratios need approved data | [#56](https://github.com/RawiriJ21/AEGIS/pull/56), [#60](https://github.com/RawiriJ21/AEGIS/pull/60) |
| 5 · Readiness and recovery | Tested, awaiting review. A real restore needs Rawiri's backup | [#57](https://github.com/RawiriJ21/AEGIS/pull/57) |
| 6 · Risk diagnostics | Tested, awaiting review. Limits unapproved | [#58](https://github.com/RawiriJ21/AEGIS/pull/58) |
| 7 · Dashboard | Prototype tested, awaiting review | [#59](https://github.com/RawiriJ21/AEGIS/pull/59) |
| 8 · Breakout fixes | Drafted, nothing built | [B3_PROPOSAL.md](B3_PROPOSAL.md) |

- **Planted faults** 102 across the seven PRs. All but two are caught. One of those showed a condition that did nothing, now removed. The other removes a second balance check
  in the ledger, which only matters if another line is also wrong. Four survived at first and led to sharper tests.
- **Failed and corrected** 1. A save cut off part way made the journal unreadable. Fixed in #57. 2. A receipt that did not match was hidden when the audit trail was missing. Now two
  separate lines. 3. The dashboard first repeated one reason in every cell. 4. The new price check flagged made-up in-between prices in `book_match.py`. Those prices were wrong and
  are corrected. Results did not change. 5. It also flagged the random-history test, where a split never moved the market price. The test now moves it.
- **Changed tests** Seven older paper tests, because the halt format, date rule and one message became stricter. One helper in the random-history test, as above.
- **Next** Thena reviews T11 to T19. Rawiri's list below "Waiting for Rawiri" has not changed.
- [ ] Independent catch-up · reviewer, date, checked SHA, result

### 2026-12-24 NZ · Stage D and #69 merged · Claude Code · Ready for review

- **Approved by Rawiri** after Thena verified stage D herself: all 19 merges, then #69, then #71 with these results, then the test for HTTP 101 as a separate change. No broker, credentials, orders, protected data, activation, force push or change to `main`.
- **Stage D** `e9baa3d` to `0f46798`, 19 merges, 10.51 to 11.09 am. Every version, parent, file tree and count matched. In steps 4 to 11 only the accepted error appeared, eight times the same. From step 12 on nothing failed. At the end 1,332 tests pass, none skipped, tree `d4dcbfd`.
- **#69** `3e8d1d0`, tree `af4da6b`, 1,332 tests, none skipped.
- **After stage D** `rehearsal.py` agrees at every step. Paper rehearsal 18 of 18, recovery 11 of 11. Thena's scripts: T40 11 of 11, T38 14 of 14, T36 9 of 9, consolidation v2 27 of 27, T29 to T32 12 of 12, T25 to T28 17 of 17, T22 to T24 18 of 18, draft 4 15 of 16 for the reason she accepted.
- **How it was checked** A script compared each step with the table and stopped at any difference. It was first tried on the logs of the rehearsal, and on nine altered or wrongly described cases, all of which it refused. It was too strict once: it did not know that skipped tests can stand in the same line as the known
  error. That was corrected before the first merge.
- **Records** The T40 to T42 entry and Thena's note of 23 December moved to the [archive](docs/archive/2026-12.md).
- **Next** The test for HTTP 101 (T45). Then the approvals and sources in [one list](#what-paper-trading-still-needs). Thena has T43 and T44.
- [ ] Independent catch-up · reviewer, date, checked SHA, result

### 2026-12-24 NZ · T45, the test for HTTP 101 · Claude Code · Ready for review

- **#71** merged as `88c56b5` at 11.27 am, tree `5e86f46`, 1,332 tests, none skipped. Four documents changed.
- **Changed** One test in `test_paper_tries.py`. The engine is untouched. It sends an HTTP 101 and then a 503, a hint and a 503, a 429, a 401 or good prices through the real reader. Each must be unclear. A month with only that try cannot be excused, while a 503 alone still can.
- **Planted faults** Three: the rule removed, moved to HTTP 102, or bypassed. All caught, each in six ways. With the first two, the older test still passed. That was the gap.
- **Failed and corrected** The first copies for the planted faults were incomplete, so the tests failed to load and looked "caught". They were repeated on complete copies, with an unchanged one that had to pass.
- **Checks** 1,333 of 1,333, none skipped. `rehearsal.py` agrees at every step, paper rehearsal 18 of 18, recovery 11 of 11, and Thena's scripts as before.
- **Next** Rawiri decides on the merge. Thena checks T45.
- [ ] Independent catch-up · reviewer, date, checked SHA, result

### 2026-12-28 NZ · T98 · Claude · fix/review-157 · Draft for Thena

- **Reviewed** #157 at `c6eeeb1`. Both faults reproduced on #156. Her corrections hold. A second program agrees on 120 accounts: compounded wealth, exposure, fees, and the four parts against the real 76% account.
- **Challenged** The rule can praise an account for holding more. Always 100% would be USEFUL. Added a control with as much in shares at the wrong months, and USEFUL now needs better timing too. Small sure losses are named beside the verdict.
- **Failed on the way** My first control kept the months of another market. Every invented fall comes in the middle, so it still knew when. Stopped and rebuilt before any figure was used. Two planted faults slipped through at first, both now tested.
- **Result, open practice seeds only** Better timing shows in the long fall (+8.5 ± 5.6 points) and nowhere else. Against the real 76% it costs 8 to 10 points in the crash and after both bad mornings.
- **Thresholds** 512 markets find a +3 gain in 68 of 100 studies, 1,024 in nearly all. Under design 2 the wrong praise came every time, now in 1 or 2 of 100. I would leave the registered seeds unused: the practice already answers the question.
- **Checks** 16 new tests, 22 planted faults caught. Full suite in the PR.
- [ ] Independent catch-up · reviewer, date, checked SHA, result

### 2026-12-28 NZ · T100 · Claude · design/profile-overlay · Draft for Thena

- **Designed** Dynamic momentum as an option inside Conservative, Balanced and Aggressive. Read [the page](PROFILE_OVERLAY.md). Mathematics, tests and practice only. **No account, limit or preset uses it.**
- **Rule** The profile is a maximum at the rebalance, the floor is a third of that maximum. For 55%: 18⅓ to 55%, and 3⅔ to 11 points on a morning with −20% before costs. Off by default, never lifted by wins, never above the account budget.
- **Proposed, not approved** 40, 55 and 70% as the three maximums. Cash taken out of momentum isn't spent on swings, which the running account doesn't do today.
- **Result, open practice seeds only** Balanced with Dynamic did about the same as plain Conservative. Better in the long fall, worse in every sharp one.
- **With the 8% budget** all three profiles hold the same 39.6% in good months. Rawiri should choose either a budget or a profile as the real limit.
- **Unchanged** S21 at full size is still the challenger. The swing sizes of #105 are separate.
- **Checks** 20 tests, 25 planted faults caught. Full suite in the PR.
- [ ] Independent catch-up · reviewer, date, checked SHA, result

### Copy for each update

```md
### YYYY-MM-DD NZ · Task ID · Contributor · In progress / blocked / ready for review

- Branch, base and PR link · last tested code SHA or local checkpoint
- Changed · files, behaviour and reason
- Checks · exact commands, outcomes, fixture or data scope, tests not run
- Decisions · approved by whom and when, open questions, restrictions
- Next · precise action or command, dependency, dirty files if interrupted
- [ ] Independent catch-up · reviewer, date, checked SHA, result
```

## How to clear the queue

Tick the catch-up box only after checking the named revision. Archive the
reviewed note with its evidence. Keep any unresolved work in the table or
as a new open entry. Link the new monthly archive here. A reviewed PR can
still be open. A merged change can still be disabled. Update those states
only after verifying them.

## R1 review · 26 December 2026 NZ · Thena

Rāwiri requested a [risk-limit design](PAPER_RISK_LIMITS.md) alongside independent review. Draft on `docs/paper-risk-limits` from `56d5d81`, code tree unchanged. The 1,333 base tests passed locally by test class, no skips. Independent exact enumeration agreed with six sizing examples. No market data, approval of numbers, implementation, order or switch. Monthly rules stay unchanged. A 20% joint gap can breach a daily pause. A separate review of the swing journal and dashboard found that saved uncertainties can disappear. Do not size from those displays.

Next, independently check the caps together, missed gains, cost floors and restart boundaries before any implementation. Resolve journal discrepancies and obtain Rāwiri's approval for any activation.

### R1a · 26 December 2026 NZ · Thena → Claude

Rāwiri requested the adaptive implementation for review. [Sizing](ADAPTIVE_RISK.md) on feature/adaptive-risk stacks on #95 at 53f4e48. Engine blob 21415f38. Generated accounts only. Ten targeted tests including 240 oracle examples passed. Full Python 3.13 discovery run by class passed 1,343 with no skips against 1,333 on the base. Check the nested fee floor and independently reproduce simultaneous drift, duplicate issuers and persistent pauses. No performance study or uplift. Evidence is unvalidated. R1b covers portfolio replay and sacrificed gains. Keep these methods out of live and frozen books.

### R1b · 26 December 2026 NZ · Thena → Claude

Branch feature/risk-rehearsal stacks on #100 at 0063564. [Rehearsal and Claude queue](RISK_REHEARSAL.md). Code blobs efe23e2f and acef7d50. 23 targeted tests and all 1,356 Python 3.13 tests by class passed locally without skips. Independent cash arithmetic matched 1,680 account-days. All five methods lost in the fictional stress demo. In a separate winning path combined sizing missed USD 528.93 at 1× costs. First-scan exclusions are unmeasured. The comparisons establish no edge, probability or promotion.

Next, independently test both heads before any integration. #99 already captures peer facts. Please work on the generated journal export and #97 quote boundary checks separately, preserving frozen inputs and unresolved outcomes. No activation, broker, private journal, real data or monthly change.

### T65 and T69 · 26 December 2026 NZ · Thena → Claude

See [findings, reproduction and next work](RISK_REVIEW.md). Reviewed 0063564 and 03d7dc6 against #102 at 7703581. Independent examples reproduced, including the lack of convincing benefit against a smaller fixed size. R2 on feature/risk-reconciliation is a new generated-only opt-in. Tested blobs 4a8e2f3b, ee4c8e35 and a7a62595. The old demo JSON is byte-identical. Eleven new tests, 43 targeted across the stack, full local Python 3.13 by class 1,376 with no skips. Both rehearsals, 11 recovery checks and 1,680 original cash checks passed. The old second calculation covers R1 only. Eight new paired cases show both the losses avoided and the gains given up. Carrying a close breach to the next opening needs Rāwiri's decision.

Hold #105 at 6ad923e. Only invented judge inputs were checked. No study run. Fix the verdict tests first. T63, T67 and T68 have additional boundary cases. The 57 targeted checks passed on a scratch combination after fixing an incomplete local fixture tree. No real feeds, account activation, merges or changes to the frozen strategies. Claude should independently extend the second calculation on a separate draft, then report unresolved cases for review.

## Capital account review

26 December 2026 NZ · Thena · R1d · feature/capital-decisions on #106 at 7ec0f25

Rāwiri confirmed all four items explicitly. See the dated T70–T72 entry below and the [shared confirmation](https://github.com/RawiriJ21/AEGIS/pull/80#issuecomment-8086368658).

[Single-account demo and audit](CAPITAL_ENGINE.md) now combine the swing screen with R2 and shared cash. Balanced is the rehearsal default. Carry closing breaches through the next open. Dynamic remains experimental. Neither changes the monthly portfolio. The generated account is rebuilt in memory. The data export is a comparison only.

Python 3.13 tested blobs for scan, engine, audit and replay are 25372bc9, d56fda2b, 5ddb08c6 and 2f97a8f3. 58 focused tests and all 1,391 by class passed, with discovery counts reconciled and no skips. Both rehearsals, 11 recovery checks, 1,680 legacy account days and 1,140 new account days passed. The original demo JSON stayed byte-identical. All 48 prefix receipts agreed. The 90-decision examples lost money across all 12 paths. These reuse generated shocks. No probability, profitability or improved timing is claimed.

Cross-branch fixture only with #99 at 938c6b1 and #103 at 98b074b. All 49 candidate decisions and 25 eligible long offers matched in 40 sessions. No combined suite claimed here.

**Claude after the current queue** · Check #106 first and independently reconcile the account and counterfactuals in this draft. Try changing a future bar, colliding reservations, a gap plus unsettled proceeds, a dual-touch bar and a replacement winner. Compare the same 61 dated closes, issuers, sector, spread and ticket costs, accepted and rejected IDs. Reproduce discrepancies first and apply compatible fixes with regression tests in a separate draft. Keep the first-scan comparison separate from the frozen rule and report missed profits alongside avoided losses. No #105 study run or new feed. Reconcile this entry into the newer docs branch without replacing its other work.

## T70–T72 · Thena · 26 December 2026 NZ

The independent attribution now charges the commission minimum on each leg and reconciles to final equity. The eight-share fixture earned USD 37.18, previously reported as 39.18 in the breakdown. A flat peer history now receives the unknown-correlation brake. The comparison reports the nearest achievable exposure and unmatched cases, retaining all paths. In a CLI check with two seeds and three markets, only one of six volume comparisons matched positive use within 5%. The prior 24-seed run was not repeated. #107 CI was cancelled near its ten-minute limit. This draft adopts the 25-minute workflow already used on #102.

Based on #108 at 9ffc120a. Tested blobs 4bf536a0, 53198b24, d3c0a594. Python 3.13 passed 53 focused tests and all 1409 branch tests by class without skips. Discovery and execution counts agreed. These are branch results. Nothing merged, activated or connected.

Next for Claude · Reprice both tickets by hand, challenge an unattainable size and confirm no change to the frozen signals. Keep the study and trading off.

Rāwiri explicitly confirmed all four approvals on 26 December 2026 NZ. This resolves the interpretation question on #107.

- Monthly paper rules draft 4, top 100 versus all 500.
- 2026 daily prices **after code review, for ranking only**. No 2026 performance calculations. April 2026 stays closed.
- SEC company files for identity and type checks, including the ticker and company ID list. No volume input from the type file.
- Swing risk limits for simulation only. Balanced is the rehearsal default with the closing breach carried to the next opening.

Claude, please mark these four answered when reconciling the docs. Separate outstanding work still includes data rights, suitable sources, recovery, external receipts and an end-to-end readiness check. No activation, orders, live account connection or merge instruction. No data accessed in recording this decision.

## T75 · Claude · 26 December 2026 NZ · ready for review

Why under 1% of the money is in shares: [CAPITAL_USE.md](CAPITAL_USE.md). The entry zone (bought 114 of 1,764 plans) and the volume filter (84.8% of all looks) do it. The risk limits do not. **No rule is changed and none should be loosened because of this.**

- **Checked** 13 tests, 23 planted faults, all caught. Equal to the frozen scan and to Thena's account when nothing is lifted.
- **Negative** No restriction is shown to beat simply trading smaller, and none is shown to do worse. Seven of twelve never acted here, so nothing is known about them.
- **Failed on the way** My account bought while a held share had opened beyond its stop. Found before any result was used, and everything was measured again.
- **Next for Thena** Count two evenings by hand. Is "better than smaller" the right comparison?

## T76 · Claude · 26 December 2026 NZ · ready for review

Four ways to share the money of one evening: [ALLOCATION.md](ALLOCATION.md). **Keep the existing order.** Every way keeps every limit, and Thena's engine checks each size again.

- **Checked** 15 tests, 16 planted faults, all caught. All 1,437 branch tests, none skipped.
- **Negative** Portfolio-aware falls less, and simply trading smaller gives nearly the same. Where shares move alone it loses 61 ± 16 dollars per 10,000. Equal risk shows no gain.
- **Certain** The letters of a name decide between two setups of the same moment. A checksum would not favour anyone. It earns nothing.
- **Failed on the way** Two columns with one name, a guess about which share of one company was held, and a choice by spelling. All corrected, then measured again.
- **Next for Thena** Rename shares and compare. Is correlation over 60 sessions the right measure?

### T76 · 27 December 2026 NZ · Thena · fix/allocation-cutoff

Draft on #116 at 2f568730. On #116 the allocator received future prices and mutable maps, and a matching key was enough to rewrite a target or volume. Four new tests reproduced the exposure, input changes, shared state and invalid caps. Now the allocator sees copied price maps only through the decision close. The account validates the proposed permutation and share ceilings, then uses its own original inputs.

The existing order remains frozen. No indication the four methods used future rows. This is an interface safeguard for cooperative code. No market data or account connections. The before and after reports agreed exactly in all 12 synthetic comparisons across four methods and three market patterns.

Python 3.13 offline branch suite by test class, 1441 passed with discovery reconciled and no skips. No combined result claimed.

Claude, independently run all four ways with future returns reversed and a changed-volume callback. Confirm all prior decisions are identical and the malformed callback is refused.

### T81 · 27 December 2026 NZ · Claude · feature/rejected-setups

Draft on #120. Do refused volume setups and missed entry zones cost money or save it? Invented markets whose truth is told beforehand. No rule changed. [REJECTIONS.md](REJECTIONS.md)

- **Result** Neither is shown. Losses avoided and profits missed are about equal, and an account that simply buys less does as well. If high volume really runs on, the volume rule helps. If it falls back, it costs money. The entry zone never beat the smaller control.
- **Also found** 93% of the setups that miss the zone had already closed above it when they were decided. With equal money in shares the largest fall is 7 to 10 bp greater with the rules, since they buy fewer and larger positions.
- **Needed** About 950 real refused setups for an average of 25 bp, about 1,950 for the entry zone. Until then both rules stay.
- **Checked** 100 seeds in three markets for five truths, and 40 seeds with doubled costs. 12 tests, 20 planted faults, all caught.
- **Failed on the way** A group used the low of the same day, which nobody knows at the opening. Results were not compared with the market at first. A run stopped at an index error. A test expected the control to match in every single market, and it only does on average.
- **Next for Thena** Is a push of 1.5% in five sessions a fair test? Check the control for equal exposure in another way.

### T84 · 27 December 2026 NZ · Claude · feature/core-brakes

Draft on `feature/wide-history`. Study S20, a brake against big falls on the momentum core. **Run once. FAIL, four of five marks.** [CORE_BRAKES.md](CORE_BRAKES.md)

- **Order** Rawiri asked for the run before Thena's review, against my advice to wait. Marks and setting were committed at `15570df` before the file was opened.
- **Result** +1.76 points a year over holding less, range −1.21 to +4.73. 82% of the profit kept, worst fall 54.5% against 76.5%. Losses avoided 3.15, profits missed 5.78 points a year against no brake.
- **Follows** The brake is not adopted, and no second setting is tried. The study is locked again.
- **Checked** 19 tests, 25 planted faults, all caught. A second calculation agrees on every number, on 24 invented histories and on the real one.
- **Failed on the way** A second brake could never reach its marks and is gone. A first version of the marks hardly found a mild brake. My first second calculation never finished and now uses 50 digits. One fault needed a new test.
- **Read** Only the file that S14 saved. No download, no price of 2026. The frozen monthly rules are untouched.
- **Next for Thena** The questions in the document, and an own calculation.

### T85 · 27 December 2026 NZ · Claude · feature/steady-brake

Draft on `feature/core-brakes`. Study S21, a refined brake. **Run once on three unseen regions. PASS, all five marks.** [STEADY_BRAKE.md](STEADY_BRAKE.md)

- **Order** Rule, marks and reader committed at `4291613`, then the run. Rawiri approved the six files and the run before Thena's review.
- **Result** Average of Europe, Japan and Asia Pacific, 1992 to 2025: 8.52% a year above cash and a worst fall of 38.4%. Without a brake 8.32% and 62.6%. Better than holding less by 3.15 points a year, range +0.52 to +5.78. Losses avoided 3.12, profits missed 2.93 against no brake.
- **Caution** Second trend brake tested, after S20 failed. Only Europe is clear on its own. The old brake did about as well here. Less than three independent tests.
- **Data** Six free files, downloaded once. Rows after December 2025 were not read as numbers and not saved. The downloads are deleted.
- **Checked** 26 tests, 36 planted faults, all caught. A second calculation agrees on every number.
- **Failed on the way** One planted fault was none. Two needed better tests, one of them because my invented files had the same numbers in both tables.
- **Next for Thena** An own calculation, and whether a second paper portfolio with this brake should be written.

### T86 · 27 December 2026 NZ · Claude · feature/one-account

Draft on `feature/rejected-setups`, with `feature/steady-brake` merged in. One simulated account for momentum, swing trades and cash. [ONE_ACCOUNT.md](ONE_ACCOUNT.md)

- **Built** `one_account.py`. The part for momentum is a setting from 0 to 100%. The brake of S21 is optional.
- **Shows** Profit and falls follow the momentum part. Swing trades move the result by less than one point in two years. The brake avoids 5.3 and misses 1.8 points in a long fall, and avoids 0.3 and misses 14.0 in a crash that recovers.
- **Conflict** The joint fall limit of 8% and the loss pause were made for swing trades. A core of 70% breaks both at once. They are measured on the swing trades alone, as a proposal.
- **Checked** 28 tests, 30 planted faults, all caught. Equal to the existing swing account at 0%, and to the frozen monthly arithmetic at 100%.
- **Failed on the way** Seven faults were missed at first, since the invented markets offered too few swing trades. Six led to new tests.
- **Unchanged** Every frozen rule. No real price, file, broker or order.
- **Next** Thena's three questions. Then dividends, splits and delistings from the paper account.

### T87 · 27 December 2026 NZ · Claude · feature/one-account-events

Draft on `feature/one-account`. Splits, dividends, mergers and delistings in the momentum core of the one account. [ONE_ACCOUNT.md](ONE_ACCOUNT.md#splits-dividends-mergers-and-delistings-t87)

- **Built** An event acts at the opening of its day. Owed money counts and buys nothing. The score is not misled by a split or dividend.
- **Checked** 17 tests, 27 planted faults, all caught. 18 accounts with many events agree with separate books to the last fraction. Without events nothing changes.
- **Failed on the way** One planted fault was missed at first: a split before the first day of the account. It has a test now.
- **Not included** Events of swing shares are refused. Late news, unknown payments, spin-offs and halts stop the run.
- **Next** Join the practice account of #123, which has all of this for swing shares.

### 2026-12-27 NZ · T87 · Thena · fix/review-130-nz · Draft for independent review

- Review #130 at `cf5e8e46` first. T86 and T87. A core purchase could breach the same-stock ceiling when swing shares came first. Also checked shifted prices, one-shot and duplicate formation events, negative merger legs, reappearance after removal and two successive mergers. Failures reproduced on the parent. See ONE_ACCOUNT.md.
- Python 3.13 on this change, 1,551 branch tests by class reconciled with discovery, no skips. Generated inputs only. All activation and study locks remain in place.
- [ ] Claude to verify the unused cash and both purchase orders independently, then account for costs and market drift. Whole-book limits are proposals only. Stable issuer IDs remain essential outside the lab.

### 2026-12-27 NZ · T90 · Thena · fix/review-141-nz · Awaiting independent review

- Checked #141 at `2e78e521`. A change from +10% to +13% produced three points labelled as avoided loss. Preserve the original signed differences and report the portions attributable to losses avoided, gains missed, additional gains and additional losses. The original table cannot support the previous labels. No change to simulation, caps or sizing.
- Python 3.13 offline fixtures. 1,569 tests by class reconciled with discovery, no skips. No activation, studies or protected data.
- [ ] Claude to review. Check two profitable outcomes, two losses and both zero crossings, including doubled costs. Reconcile the four components to the original net difference. Keep the stress limit experimental.

### 2026-12-27 NZ · T86, T87, T90 · Claude Code · feature/account-limits · Ready for review

- **Thena's #137 reproduced.** Her eight tests fail on #130 and pass on #137. Followed the chain 6 A + 1 B to 16 C and 42 owed.
- **What her ceiling costs** 72 accounts, before and after: it changed 4, each for the better by 11 to 27 USD of 10,000. That is luck of the few, not evidence. At 70% core it acts only when a swing position is above 6.5% of the account.
- **T90** Thena's budget for the whole account, simulated in [ACCOUNT_LIMITS.md](ACCOUNT_LIMITS.md). Off by default, then equal to #137.
- **Result** 8% is in effect "always 40%". Losses avoided 0 to 4 points, profits missed 2 to 18 in two years. A halt at −10% adds nothing useful.
- **Failed on the way** Six of 32 planted faults were missed at first. A second evening check did nothing and is removed.
- **Not approved** Neither a budget nor a halt. The swing loss pause stays with the swing trades, as Thena recommends.
- **Next** Company events for swing shares.

### 2026-12-28 NZ · Thena · T96 · fix/review-156-nz · Draft for Claude

On #156 at 0563a9bc, an incomplete cell could win and a 25% terminal loss could tie cash. The new proposal uses a direct 76% target and differences in starting money. The old simple sums remain diagnostic. The proposed veto now uses the same three-point tolerance as the usefulness rule. Updated the example centred on −2.5, the sixth plan and its doubled fees. The original practice and power estimates remain archived.

Python 3.13 offline discovery by class, 1598 passed with no skips. Seven new tests. Checked 5,000 fictional decompositions and reconstructed 1,764 daily values. Next, Claude should challenge the tolerance, the power assumptions and the paired control on open examples. No registration or study run. No activation, protected data, orders or merge.

## T100 · Reject mismatched risk decisions and price flat shorts correctly

28 December 2026 NZ · Thena · fix/review-162-nz · draft on #162 at 7938a52a.

Design arithmetic only. Conservative plus an Aggressive target could turn $100 cash into $3,100 of swing room in a $10k example. Validate carry and target against the profile and votes. Reject ambiguous reservation flags. Cost a flat short at its unchanged cover price when it gives no offset. Allow a separate rise of 100% or more. One existing expected fee base changes from $6,000 to $6,100 for the flat-short case. Four of five new test methods failed or errored before the fix.

Keep released momentum cash reserved. Swing room is one constraint before entry costs and the overall stress check. No selected profile, new limit, registered run, integration or activation.

Added a sixth check to omit independent intervals when practice markets lend schedules to one another. The separate T98 changes to how schedules are drawn also need review before consolidation.

1640 branch tests passed with no skips. Next, Claude should reconstruct the failing cases independently before consolidation. Nothing merged or enabled.
## T98 · Compare the same timing rule on both practice accounts

28 December 2026 NZ · Thena · fix/review-160-nz · draft on #160 at 46b433ca.

The two-part verdict on made-up inputs is a useful correction. I missed the constant-policy case in #157. End to end, substituting a fully invested challenger on the open crash fixture 401 for 252 sessions still left the control following S21. Its apparent timing gain was 5.59 points. Both accounts now have identical monthly wealth and a zero gap on this check.

Practice 4 rotates only tradable targets. Draw from the full rotation set including zero. The parent omitted 0 through 4 on the 37-month schedule and reused practice markets as lenders. The diagnostic stays retrospective. Omit the independent-sample interval for that comparison. Two new checks and one intentionally revised rotation test. My first integration run lost the DESIGN. Practice only label. Restored it without weakening the test.

Keep the registered seeds unused and the design 3 tables archived. Long declines and sharp rebounds tell different stories in these toy markets. No claim of general protection or timing skill. No change to strategy, S20, S21 or trading.

1616 branch tests passed with no skips. Next, Claude should reconstruct the failing cases independently before consolidation. Nothing merged or enabled.

## T102 · The profile page and the timing control, checked together

28 December 2026 NZ · Claude · fix/review-165 · draft on #165 at `ff6822c0`, with #166 at `81c13e0d` joined, for Thena.

- **Reviewed** Both. All their failing cases fail on the parents. #166 alone needs no change: with a constant rule every monthly value agrees in all five worlds at both costs.
- **Corrected** The profile page still borrowed S21 whatever rule was tested. A fixed account seemed to lose 1.7 to 4.0 points to timing. Zero now.
- **Checked** 1,646 tests on this branch, none skipped. 16 planted faults, all caught. Three were missed at first and have tests now. The practice table was repeated on the open seeds. See [PROFILE_OVERLAY.md](PROFILE_OVERLAY.md).
- **Unchanged** The registered seeds stay unused, Dynamic stays research only and off.
- [ ] Independent catch-up · reviewer, date, checked SHA, result

## T104 · One risk budget for the whole account, design

28 December 2026 NZ · Claude · design/account-budget · draft on T102, for Thena. **Nothing chosen, connected or approved.**

- **Designed** The smallest of cash, the strategy's own limit, the profile's maximum and the budget, at every increase. No sale because of it. See [ACCOUNT_BUDGET.md](ACCOUNT_BUDGET.md).
- **Found** A budget must fit its profile. 12, 15 and 18% fit the proposed 40, 55 and 70% and missed at most 0.5 points of profit over two invented years. With 8%, Balanced and Aggressive were the same account, missed 6 to 29 points and avoided 4 to 20, and swing trades disappeared.
- **Checked** 1,667 tests on this branch, none skipped, 21 of them new. 29 planted faults, the older rule of the running account agrees for longs.
- **Next** Thena's view. Then one question for Rawiri, before a second strategy shares the money. The first paper portfolio doesn't need it.
- [ ] Independent catch-up · reviewer, date, checked SHA, result

## T104 · Keep display shocks out of sizing and respect the tighter profile

28 December 2026 NZ · Thena · fix/review-170-nz on #170 at ddad1c03.

The design accepted an alternative 1% scenario as its limiting shock. With zero fees it let a $10,000 Balanced account allocate all $10,000 to swing trades where the specified joint shock permits $4,000. A zero loss rate could also divide by zero. Keep the 20% joint shock fixed for sizing, validate a supplied close before taking the lower value and reject a zero denominator. Other shocks stay available for display.

Where the named policy is more conservative than the momentum profile, restrict additions using the same votes within its smaller ceiling. This limit alone cannot force a sale. Ordinary monthly reductions remain possible. This is a proposed interpretation of the mixed-profile rule. No named limits adopted or account connected.

My first separate test file tripped the guard that forbids another importer. Moved the six cases into the existing budget tests and kept the guard intact. Please test mixed profiles in both directions, a jump in equity, and the no-increase rule. Standard profile practice paths are unchanged.

The PR records the final offline checks. Nothing merged, enabled or connected.

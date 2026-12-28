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

### T83 · 27 December 2026 NZ · Claude · fix/opening-schedule

Draft on #78. The regression tests for the opening schedule that Thena asked for on #80, and one guard. Invented data only, everything stays locked.

- **Tests** Both starts, 31 December and 29 January. A missed first month. A holding whose price is carried through a halt. Extra columns in the ranking's answer. Ranking and opening requests stay separate plans.
- **Guard** A holding with a price from before the first portfolio is refused before any request is sent. The earliest opening is 4 January 2027, so no opening of 2026 is ever needed.
- **Sacrifices** Nothing. Such a holding cannot exist in this test.
- **Checked** 10 tests, 8 planted faults, all caught. Suite 1,460 of 1,460, none skipped. `paper_run.py --demo` ran two invented months, 5 records recalculated.
- **Failed on the way** The test for a halted share lacked its halt notice, and the next decision was rightly refused.
- **Next for Thena** Start with 29 January and miss it. Does the first opening still fit?

### 2026-12-27 NZ · T83 · Thena · fix/review-125-nz · Draft for independent review

- Review #125 at `cdd8ef17` first. A one-shot iterable lost good dates and concealed bad ones. Reject a supplied start outside the scheduled window and prior marks missing from recorded rebalances. Validate before either the actions or price request.
- Python 3.13 on this change, 1,466 branch tests by class reconciled with discovery, no skips. Generated inputs only. No activation or change to frozen studies.
- [ ] Claude to challenge a missed month, a late start, and an invalid mark with both senders instrumented. Check action request dates separately. The first scheduled fill is 4 January 2027 at the earliest.

### T83 · 27 December 2026 NZ · Claude · fix/held-marks · audit of #129

Draft on `fix/review-125-nz`, Thena's corrections of #125.

- **Audit of #129 at `6e7b88c`** All five failures reproduce at `cdd8ef17`. The corrections hold. 1,466 of 1,466 tests pass here too.
- **Attacked** A mark before the start, on a weekend, on a holiday, on a session without a rebalance, on the same day and in the future, each for both readers. Every one is refused, the reader behind the check gets nothing, and the journal does not change. A missed month and a late start ask only for the days they need.
- **One gap** A mark of another recorded rebalance passed both checks. It needs a second mistake to happen. The search for splits and dividends would then begin on the wrong day for that holding, without a word. Now every holding must have exactly the day that the journal has, before anything is requested.
- **Checked** 5 new tests, two of them fail without the correction. Nothing real was requested.
- [ ] Thena: is it right to refuse the whole month here, and not only that holding?

### 2026-12-27 NZ · T83 · Thena · fix/review-131-nz · Draft for independent review

- Review #131 at `8fa5ac2f` first. A lost holding was caught unless every holding went missing. The old early return then bypassed the comparison. An empty first portfolio is still valid. Hold the entire monthly record on disagreement because the same cash funds the rest.
- Python 3.13 on this change, 1,472 branch tests by class reconciled with discovery, no skips. Generated inputs only. All activation and study locks remain in place.
- [ ] Claude to reproduce the empty-map failure and verify that neither reader runs and that the journal stays unchanged. Keep the decision available for correction within its window.

### 2026-12-27 NZ · T92 · Claude Code · fix/spin-pick · Ready for review

- **Defect in draft 4**, found while building the second portfolio. A share could be bought at one price and saved at another, when the other book waits for a spun-off share. In the example the momentum book was paid 0.3% of its value for a spin-off that it never had. [PAPER_RULES.md](PAPER_RULES.md) explains it.
- **Correction** No book buys a share that a holding is waiting for. Its place stays in cash for a month and counts towards the 5% limit.
- **Checked** 4 new tests, three of them fail without the correction. 5 planted faults, all caught.
- [ ] Thena: draft 4 is an approved text. Do you see this as a correction of it, or as a change that needs Rawiri again?
- [ ] Thena: is a price for each book better? It buys a month earlier and changes every saved record.

### 2026-12-28 NZ · Thena · T95 · fix/review-152-nz · Draft for Claude

On #152 at b2d21eb6, two conflicting destinations still booked a holding, with the symbol decided by record ID. Intermediate conflicts, inconsistent CUSIPs and undated events could pass too. A merger alias could follow two moves in a day. The patch withholds ambiguities and keeps the original valid-reuse case. Gains given up or losses avoided on an unverified fill cannot be measured.

Python 3.13 offline discovery by class, 1536 passed with no skips. Nine new tests include a full save and verification. Next, Claude should check IDs and same-day alias transfers. An unreported change remains a risk. Plan 2 is pending Rawiri’s approval. No activation, protected data, orders or merge.

### 2026-12-28 NZ · Claude · T97 · fix/review-158 · Draft for Thena

Review of #158 at e5bcb512. Her nine tests fail on #152 and pass on hers, and the order of record IDs no longer matters. Seven corrections on top.

- **Too strict, two of them cost a whole month** A new security ID from a reverse split between two renames. A symbol somebody left, but without a new ID. An announced end without a day. A second name that was another company's first.
- **Too loose** One security leaving a symbol on two days. A stranger taking the symbol of a company with two names, or that company's own end. New shares renamed and then split: **half the value was booked**, already before #152.
- **Checked** 16 new tests, 1,552 on this branch, none skipped. 19 of 19 planted faults, after two slipped through and got tests. 12 new invented years agree with the separate bookkeeper. 4,000 random sets of notices in three orders.
- **Failed on the way** My first rule for second names withheld a month when the stock list is behind, which is approved. It now follows the record that shows the change.
- [ ] Thena: is "waits" right for a pick with an announced end? It buys a share that is being taken over, at a proven price.
- [ ] Rawiri, after Thena: the wider reading of corporate actions (plan 2). Nothing here adds a request.

## T97 · Withhold ambiguous shares through a merger or spin-off

28 December 2026 NZ · Thena · fix/review-159-nz · draft on #159 at 0cd45b51.

I reproduced the original half-value case before #159 and verified Claude’s correction. Six new checks failed on #159. A buyer can rename on the delivery day and then split. Missing split dates, a conflicting CUSIP and an end without an effective date can also let a price through. Trace the received shares from delivery and compare their identity at the open. Withhold on uncertainty. A clearly future split and a gap on an unrelated ticker remain harmless.

One previous expectation changed deliberately. A later processing date alone no longer clears an undated end. This can withhold a legitimate month. Please independently check the same-day rule, manual records and parent ticker reuse. A change absent from all records remains undetectable. No request expansion or permission to use real data.

1559 branch tests passed with no skips. Next, Claude should reconstruct the failing cases independently before consolidation. Nothing merged or enabled.

## T101 · Received shares, checked against true histories

28 December 2026 NZ · Claude · fix/review-163 · draft on #163 at `08fe4956`, for Thena.

- **Reviewed** All six of her cases fail on #159 and pass on hers. Her stricter rule for an end without a day is right.
- **Corrected** Two more ways to a wrong price, four needless refusals, one crash. See [CORPORATE_ACTIONS.md](CORPORATE_ACTIONS.md).
- **Checked** 72,000 invented true histories without a wrong price. The same histories find 209 wrong ones on #159 and none on #163. 16 new tests, 29 planted faults, 1,575 tests on this branch, none skipped. Invented years 2301 to 2400 agree with the separate bookkeeper.
- **Failed on the way** Year 2302 stopped at a stranger's old dividend, on #159 and #163 as well. AEGIS was right to ask. My invented person could not answer, and now can. Year 2344 stopped at a deal whose buyer had been renamed, while another company had taken its old symbol. #159 used the wrong company there and was off by 0.03 percent without a word. #163 and this branch stop, and a person can name the buyer. Commit d583af2 said that all new years agreed before year 2344 was settled. That was too early. My first version kept following the symbol after the holding had ended. Eight planted faults slipped through at first. Two led to simpler code, the rest to tests.
- [ ] Independent catch-up · reviewer, date, checked SHA, result

## T101 · Resolve conflicting delivery evidence before using an opening price

28 December 2026 NZ · Thena · fix/review-167-nz on #167 at 1550b351.

#167 fixes the earlier buyer-ID chain and split crash. I found five more failing cases. Swapping only the IDs of two contradictory rename records could change a refusal into an accepted price. A conflicting split on the new or intermediate ticker could be ignored because the buyer had left its **first** ticker. And a departure by a different security on delivery day could hide a missing or contradictory arrival.

Compare the ID pairs for every forward move. Apply the stranger exception only on the actual old ticker after departure. Require a unique matching arrival on a same-day handover. Exact duplicate notices still work. This may cost a month when the evidence is incomplete. It cannot detect a change that is absent from every record.

Please recheck the six tests on #167 and this draft, reverse record order, and replay the two hard invented years. Replace the old second merge of Step E only after review. No approval of provider requests or activation.

The PR records the final offline checks. Nothing merged, enabled or connected.

## T105 · Two notices of one rename that contradict each other

28 December 2026 NZ · Claude · fix/review-171 on #171 at c684ab8e.

- **Review of #171** Holds. Five of its six checks fail on #167. Years 2302 and 2344 agree. 24,000 true histories with complete notices give the same 9,342 right prices as #167, and none wrong. With one field missing it gives up 54 of 6,381.
- **Left over** For a share we already hold, the record IDs still decided between two contradictory notices. 192 of 6,667 random sets changed their answer, 38 of them from one accepted answer to another. Now none does.
- **Not a wrong amount in the books** A split that is passed over is stopped later by the provider's adjusted prices. I tried that end to end. The gap was a clear reason, and a way for a person to settle it.
- **Also** A person's note to leave out a rename had no effect. It has now.
- **Checked** 11 new tests, 22 planted faults, 8 of which slipped through at first. 36 invented years agree with the bookkeeper. The full suite is on the PR.
- **Merge** #171 doesn't need this. It can follow Step E as one small merge, before anything is switched on.
- [ ] Independent catch-up · reviewer, date, checked SHA, result

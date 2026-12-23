# AEGIS activity and handoff

[Roadmap](ROADMAP.md) · [Session instructions](AGENTS.md) ·
[December 2026 archive](docs/archive/2026-12.md) ·
[Open PRs](https://github.com/RawiriJ21/AEGIS/pulls)

**Last checked 24 December 2026 NZ, by Claude Code.** **Stages A, B and C are merged**, and [#68](https://github.com/RawiriJ21/AEGIS/pull/68). `feature/wide-history` is at `e9baa3d`. **Stage D is ready and waits for Rawiri's approval.** Thena has checked it. What is still missing for paper trading is in [one list](#what-paper-trading-still-needs). It is switched off.

**Consolidation period.** The merge order, the corrections and every unresolved finding are in [CONSOLIDATION.md](CONSOLIDATION.md).

| Stack | Order |
| --- | --- |
| Merged in stage A | #30, #24, #63 into #25, #25, #64 into #34, #34, #68 |
| Merged in stage B | #20, #22, #23, #15, #31, #32, #67 |
| Merged in stage C | #26, #27, #28, #29, #33, #43, #44, #48, #49, #50, #51, #52, #53, #56, #58, #60, #62, #65 |
| On `feature/wide-history` | #21 starts the stack below. Documents: [#69](https://github.com/RawiriJ21/AEGIS/pull/69), [#71](https://github.com/RawiriJ21/AEGIS/pull/71), [#72](https://github.com/RawiriJ21/AEGIS/pull/72) and [#73](https://github.com/RawiriJ21/AEGIS/pull/73) |
| Paper | #21 → #35 → #36 → #37 → #38 → [#39](https://github.com/RawiriJ21/AEGIS/pull/39) → [#40](https://github.com/RawiriJ21/AEGIS/pull/40) → [#41](https://github.com/RawiriJ21/AEGIS/pull/41) → [#42](https://github.com/RawiriJ21/AEGIS/pull/42) → [#45](https://github.com/RawiriJ21/AEGIS/pull/45) → [#46](https://github.com/RawiriJ21/AEGIS/pull/46) → [#47](https://github.com/RawiriJ21/AEGIS/pull/47) → [#54](https://github.com/RawiriJ21/AEGIS/pull/54) → [#55](https://github.com/RawiriJ21/AEGIS/pull/55) → [#57](https://github.com/RawiriJ21/AEGIS/pull/57) → [#59](https://github.com/RawiriJ21/AEGIS/pull/59) → [#61](https://github.com/RawiriJ21/AEGIS/pull/61) → [#66](https://github.com/RawiriJ21/AEGIS/pull/66) → [#70](https://github.com/RawiriJ21/AEGIS/pull/70) |

Verify the parent after each integration step. [#8](https://github.com/RawiriJ21/AEGIS/pull/8) and [#7](https://github.com/RawiriJ21/AEGIS/pull/7) target other branches.
`main` is 168 commits behind `feature/wide-history`, so reaching it needs its own decision from Rawiri.

## For Thena's next review

Thena reviewed T40, T41 and T42 on 24 December. All seven T38 corrections are confirmed, and her earlier 97 checks pass. She found one more case, wrote the fix herself, and predicted the files that stage D ends with. **Mine are the same, byte for byte.**
Combined on `e9baa3d`: 1,332 test runs pass, none skipped. That is 1,331 different tests, because `test_handoff_arithmetic` runs twice.

- [ ] **T43 · Persistence assessment** · [#72](https://github.com/RawiriJ21/AEGIS/pull/72) · `f51994e` · a design only, not run. **Your calls before it runs:** is 3.5% the right mark for false alarms at exactly zero, against the 7% that the registered 93% would allow? And must the whole range of the *benefit* over
  the unfiltered strategy be above zero too? I assumed yes to both. Try to find a lasting condition that the cases leave out.
- [ ] **T44 · Broker plan** · [#73](https://github.com/RawiriJ21/AEGIS/pull/73) · `c3ece67` · a proposal only. Try to get two open orders under one intention, a link to a trade that came before its recommendation, or a permission that is neither expected nor refused.
- [ ] **T45 · One missing test, after stage D** · Your patch refuses an HTTP 101 whatever follows it. Without that rule, a 503 after it would be the provider's. No test of ours or yours notices if the rule is removed (U53). I did not add one now, because it would change the files we both checked.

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

**Built on 23 December, a week early. It is not independently reviewed.** [#53](https://github.com/RawiriJ21/AEGIS/pull/53) runs from the monthly ranking, with company IDs, through both paper books,
a second calculation, own trades, 102 sessions of daily values and an NZD report. It stops at the first mismatch.

Not built: ratios (tests 21 and 22), the correlation stress case, shorts, and moving money between strategies. The full run does not use the new
evidence notices, coverage report or draft sizing yet. Each has its own tests.

## What paper trading still needs

Written on 24 December 2026 NZ. **Nothing here starts it.** The code is ready for invented data. The gaps are approvals, sources and one check with real data.

**First decision:** between 1 January 2027 at 11.00 am and 5 January at 3.30 am, New Zealand time. If anything marked "first decision" is open by then, it moves to 30 January at 11.00 am. Nothing is rushed or filled in later.

| # | Needed | Who | By |
| ---: | --- | --- | --- |
| 1 | **Merge stage D.** Reviewed and rehearsed | Rawiri approves | First decision |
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

1. **Three merges, each needing approval.** Stage D first, as [prepared](CONSOLIDATION.md#stage-d-prepared-for-review). Then [#69](https://github.com/RawiriJ21/AEGIS/pull/69), the rule for loss filters. Then [#71](https://github.com/RawiriJ21/AEGIS/pull/71), these documents. In this order the checked stage D files stay exactly as they are.
   [#72](https://github.com/RawiriJ21/AEGIS/pull/72) and [#73](https://github.com/RawiriJ21/AEGIS/pull/73) are proposals for later. [#73](https://github.com/RawiriJ21/AEGIS/pull/73) asks you: whether you agree with Thena's order (Alpaca practice, IBKR reports, a separate CMC model), whether CMC is meant for CFDs, whether statement files are enough at first, and your limits.
   Draft 4 is a separate approval. Thena has now checked #45, #46, #54, #61 and #66.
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
| P1–P5 · [#21](https://github.com/RawiriJ21/AEGIS/pull/21) | `8a42e8f` · reviewed by Claude Code | Replaced by #35 to #47 for real use. No real run |
| B1 · [#22](https://github.com/RawiriJ21/AEGIS/pull/22) | `dc52563` · rechecked · **merged** | Target bar opening and exact touch cases resolved. Breakouts stay parked |
| B2 · [#23](https://github.com/RawiriJ21/AEGIS/pull/23) | `ce75402` · reviewed · **merged** | Keep F3 separate from baseline. No real-data measurement run |
| M1–M5 · [#24](https://github.com/RawiriJ21/AEGIS/pull/24) | `2ff4e1d` · design reviewed · **merged** | Block length and profit factor method were superseded by #27. Read #24 with that in mind |
| M1 · [#26](https://github.com/RawiriJ21/AEGIS/pull/26) | `f0d7f9d` · reviewed · **merged** | The main ledger remains separate from shadows |
| M2 · [#27](https://github.com/RawiriJ21/AEGIS/pull/27) | `24ddecf` · reviewed · **merged** | Keep eight holds per block until a different design is validated |
| M2 follow-up · [#28](https://github.com/RawiriJ21/AEGIS/pull/28) | `b6eaaab` · reviewed · **merged** | None |
| M3 · [#29](https://github.com/RawiriJ21/AEGIS/pull/29) | `1e8bc58` · reviewed · **merged** | Ranges fail when conditions last many months |
| P1 to P4 · [#39](https://github.com/RawiriJ21/AEGIS/pull/39) to [#42](https://github.com/RawiriJ21/AEGIS/pull/42) | `b6d4341`, `40d7f14`, `33f5c53`, `2f04932` · reviewed | Seven findings fixed in #45. Integrate #35 to #47 and #54 together, never alone |
| I-04 follow-up · [#43](https://github.com/RawiriJ21/AEGIS/pull/43) | `d457bc9` · reviewed · **merged** | None |
| P1 to P3 · [#35](https://github.com/RawiriJ21/AEGIS/pull/35) to [#38](https://github.com/RawiriJ21/AEGIS/pull/38) | `3dfb09c`, `819dbb6`, `fa4d232`, `5b3d101` · audited | Findings fixed in #39 to #42 |
| I-01 · [#30](https://github.com/RawiriJ21/AEGIS/pull/30) | `f56971e` · reviewed, no findings · **merged** | A PR is checked when opened or updated, not when only its target changes |
| I-02, I-03 · [#32](https://github.com/RawiriJ21/AEGIS/pull/32) | `70ab2f1`, with #67 · audited · **merged** | Rawiri's first real backup |
| I-04 · [#33](https://github.com/RawiriJ21/AEGIS/pull/33) | `d00247e` · audited · **merged** | Account costs from #31 are not joined yet |
| I-05 · [#31](https://github.com/RawiriJ21/AEGIS/pull/31) | `923be15` · audited · **merged** | Rawiri's broker fees |
| I-06 · [#34](https://github.com/RawiriJ21/AEGIS/pull/34) | `a7dfeec` · **merged** · S04 to S06 added from Rawiri's handoff | Thena checks the wording of S10. Figures for S02 and S03 are not recorded in Git |

## Next Claude Code session · 23 December 2026 NZ · Thena

Rawiri adopted a [standing rule for every proposed loss filter](AGENTS.md#review-every-proposed-loss-filter). Show the profitable opportunities sacrificed alongside the losses avoided. Apply this to the next proposal without changing an active experiment.

- Review branch `docs/loss-filter-review` from `feature/wide-history` at `d7ab037`. Documentation only. The offline suite passed 696 tests on the integration snapshot with the documentation changes. See roadmap I-20261223-01 through 04 for the desktop export, exposure, journal and newsletter ideas. All four await prioritisation.
- At this check the integration branch already included #34. Reconcile the earlier status notes with #68 and the current GitHub heads before resuming. The T22–T24 follow-up checks found nine failures in 18 new cases on the combined #65–#67 drafts. Continue the corrections already in progress.
- For the next filter proposal, attach the paired results or explicitly record missing evidence. No study, merge, activation or new data access follows from this note.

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

### 2026-12-24 NZ · T40 to T42, stage D ready · Claude Code · Ready for review

- **Scope** Thena's three reviews, passed on by Rawiri. Invented data and offline checks. No merge, broker connection, credentials, orders, protected data, model training or activation. The T36 to T39 entries are in the [archive](docs/archive/2026-12.md).
- **T40, reproduced first** `aegis_t40_checks.py`, sha256 `f3589aa21b26eabf02a4c431db31bbea1e32f9f190bcfb451a32ab582532f7c9`, on the combined copy with `b642f87` and `2400e9b`: seven of 11 failed. A separate script of mine, over a real socket pair, showed the same.

| Finding | Original failure |
| --- | --- |
| HTTP 103 before a refusal of our key | `('provider', 'opening prices withheld') != ('ours', 'discretionary')` |
| HTTP 103, 102 or 101 and then nothing | Taken as the provider's failure, not unclear |
| HTTP 103 before good prices | `FeedError: HTTP 103`, so the prices were lost |

- **Cause** Before its real answer, a server may send short interim replies. Python skips only number 100, and took every other one as the final answer.
- **Fix, written by Thena** `aegis_t40_interim.patch`, sha256 `d2ab49852f65592d70f02c20caa092568b38c9447dfa89220b2ea81e595feb59`, applied unchanged as `34f98ec` on [#66](https://github.com/RawiriJ21/AEGIS/pull/66). Interim replies are skipped, at most eight. HTTP 101, or a ninth, ends as unclear. Only the final answer decides.
- **My review of it** I agree. It overrides a private method of Python, so a future Python could rename that. The tests would then fail, not pass silently. The limit of eight now also covers number 100, where Python alone allowed 100. One rule has no test yet (U53).
- **Every download** 1,356 answers from 596 existing tests were sent again through the real reader, each in five valid forms and two broken ones: with a length, in chunks and after interim replies. This covers prices, archives, splits, minute bars, the SEC, news, the long history, paper inputs and the
  wide history. No byte changed, and no broken answer was accepted.
- **Commits** `34f98ec` on #66. `d4f726b` on [#70](https://github.com/RawiriJ21/AEGIS/pull/70), a merge only.
- **Checks** 971 and 992 tests on the branches. Combined 1,332 of 1,332, none skipped. T40 11 of 11, T38 14 of 14, T36 9 of 9, consolidation v2 27 of 27, T29 to T32 12 of 12, T25 to T28 17 of 17, T22 to T24 18 of 18, draft 4 15 of 16 for the reason she accepted.
  Paper rehearsal 18 of 18, recovery 11 of 11, and `rehearsal.py` agrees at every step.
- **Planted faults** 11 in the new code, nine caught. One that survived cannot change a result, because a line that was cut off is always the last one. The other is U53.
- **Failed and corrected** My script for the downloads first gave 57 false errors. It could not handle tests that use stand-ins for keys or run two downloads at once. The code under test was right each time.
- **Stage D** All 19 merges rehearsed again. The first 17 steps gave the same files as before. Steps 18 and 19 end in `901480e` and `d4dcbfd`, exactly as Thena predicted. In steps 4 to 11 the only error is the one she accepted.
- **T41** `aegis_t41_boundary.py`, sha256 `17fed688f011db6a9ae5a6adfb61bfd19574255e2f63adea9694febd3b79970b`, gave me the same numbers: with no improvement at all, 2.45% false alarms for short conditions and **35.50%** for year-long ones. Recorded in [#72](https://github.com/RawiriJ21/AEGIS/pull/72) as independent exploratory diagnostics. Registered cases, seeds and results are unchanged.
- **Wrong before** The design said the range "can be trusted from eight blocks". It now says that eight blocks are needed but not enough. One case was called "without any skill", but its forecasts were worse than the base rate. That made a false alarm almost impossible, so it is renamed.
- **T42** Four requirements added to [#73](https://github.com/RawiriJ21/AEGIS/pull/73): links for trades placed by hand, replacement tickets under one intention, only expected permissions, and the safety rules kept.
- **Decided by Thena** U52: an incomplete refusal of our key is unclear, a complete one is ours. Exactly one error is accepted in stage D, steps 4 to 11 only. A predictive filter needs the whole validated range of net value above zero, and a positive benefit over no filter.
- **Next** Rawiri decides on stage D, #69 and #71. Thena takes T43 to T45.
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

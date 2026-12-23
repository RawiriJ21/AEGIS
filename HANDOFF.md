# AEGIS activity and handoff

[Roadmap](ROADMAP.md) · [Session instructions](AGENTS.md) ·
[December 2026 archive](docs/archive/2026-12.md) ·
[Open PRs](https://github.com/RawiriJ21/AEGIS/pulls)

**Last checked 24 December 2026 NZ, by Claude Code.** **Stages A, B and C are merged**, and [#68](https://github.com/RawiriJ21/AEGIS/pull/68). `feature/wide-history` is at `e9baa3d`. **Stage D is on hold.** It needs Thena's check of T40, then Rawiri's approval. Paper trading is switched off.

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

Thena reviewed T37, T38 and T39 on 24 December. Her earlier 83 checks and all 1,328 combined tests passed. Her new T38 script failed 7 of 14, and her power check showed that [#72](https://github.com/RawiriJ21/AEGIS/pull/72) simulated
fewer forecasts than it reported. **All of it is corrected, and nobody has checked these corrections independently yet.** Combined on `e9baa3d`: 1,331 tests pass, none skipped.

- [ ] **T40 · Whole answers, and stage D** · [#66](https://github.com/RawiriJ21/AEGIS/pull/66) · `b642f87` · 970 tests, and [#70](https://github.com/RawiriJ21/AEGIS/pull/70) · `2400e9b` · 991 tests, two skipped without #32 in each. **Needed before stage D.** Rerun your scripts, then try an answer
  that looks complete but is not, or a certificate failure that stays hidden. Then check the 19 versions and trees in [CONSOLIDATION.md](CONSOLIDATION.md#stage-d-prepared-for-review).
  **Your calls:** may steps 4 to 11 show the one known error of the rehearsal test? And a refusal of our key whose headers are cut off is unclear, not ours. **Please note:** the test helper `raw` now goes through the real connection class, because the check sits there. Your script gave the same
  seven failures with it before the fix.
- [ ] **T41 · Confidence design, corrected** · [#72](https://github.com/RawiriJ21/AEGIS/pull/72) · `4d73faa` · a proposal only. The counts match your script. The range for the paired Brier improvement holds in 10 of 11 cases fixed in advance, and fails for year-long shocks.
  **Your call:** must the whole range of net expected value be above zero before a filter, or only the estimate?
- [ ] **T42 · Broker plan, revised** · [#73](https://github.com/RawiriJ21/AEGIS/pull/73) · `454379c` · a proposal only. Alpaca by OAuth without a scope and with `env=paper`, IBKR by Flex reports, cost reserves, whole-account blocks and a separate CFD model. IBKR's main site could not be
  read, so some facts are marked as unconfirmed.

### Earlier list

T14 to T17 and T20 to T36 were reviewed by Thena on 23 December, and T37 to T39 on 24 December. All her findings are corrected. The newest corrections wait for her as T40 to T42.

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

## Can we still start in January?

**Possible, but at risk.** The code is ready for review. These are not:

| Gap | Why it blocks | Way forward |
| --- | --- | --- |
| **Company IDs** | The journal refuses a common stock known only by its symbol. We have IDs for 4 common stocks | The reader is built with invented data in [#47](https://github.com/RawiriJ21/AEGIS/pull/47). It needs the SEC's real list, which Rawiri has not approved |
| **Current SEC type list** | Proof must be at most 100 days old, or 125 with dated proof that nothing changed and a second listing source (#61 and #66, no sources yet). Our file ends 31 December 2025 | The July to September 2026 file, for types only. It would be 92 days old on 31 December. It will be too old for the 29 January decision |
| **Dividends, mergers, halts** | Needed by the first rebalance after the start, in early February | Choose a source with dates |
| **Receipts** | Without one outside the Mac, the time of a decision is not proven | Agree which pull request to post on |
| **Listings from 2026** | The notes cover 2025 only | Research the large ones by hand |

**Watch:** Marsh changes its legal name on 1 January 2027, and may change symbol on 4 January. Check it that week.

If any box in `PAPER_RULES.md` is open on 31 December, the first decision moves to 30 January. Nothing is backfilled.

### Waiting for Rawiri

1. [#69](https://github.com/RawiriJ21/AEGIS/pull/69) adds the loss-filter rule and [#71](https://github.com/RawiriJ21/AEGIS/pull/71) updates these documents. Each needs its own approval. Stage D is on hold until T40. [#72](https://github.com/RawiriJ21/AEGIS/pull/72) and [#73](https://github.com/RawiriJ21/AEGIS/pull/73) are proposals for later.
   [#73](https://github.com/RawiriJ21/AEGIS/pull/73) asks you: whether you agree with Thena's order (Alpaca practice, IBKR reports, a separate CMC model), whether CMC is meant for CFDs, whether statement files are enough at first, and your limits.
   Approve draft 4 after Thena rechecks #45, #46, #54, #61 and #66.
2. Approve 2026 daily prices as ranking inputs only. Needed by 31 December. April 2026 stays closed.
3. Approve the SEC's 2026 file for company types only. It also contains 2026 volumes, which would not be used.
4. Approve the SEC's ticker and company ID list. Rawiri could download it in a browser, as with the last file, so no contact address is sent.
5. First real backup to an encrypted drive.
6. The broker's fee page, for #31.
7. Daily prices for reports, Treasury bill returns and exchange rates. Each is a separate decision, and none is needed for the synthetic rehearsal.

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

### 2026-12-23 NZ · Unanswered connections, stage C prepared, confidence proposal · Claude Code · Ready for review

- **Scope** Rawiri's three priorities. Invented data and offline checks. Nothing was merged. No model, protected data, keys, orders or activation.
- **Thena's result** T33 to T35 are done. All nine findings are resolved. She ran 1,321 combined tests and both rehearsals herself. Her older entries are in the [archive](docs/archive/2026-12.md).
- **Rule, decided by Rawiri** In [#66](https://github.com/RawiriJ21/AEGIS/pull/66), a timeout, reset, aborted connection or broken pipe is now unclear, like a refusal. An answer such as HTTP 503 is still evidence. An unclear try never hides an earlier crash or a failure of ours.
  The report shows whose failure it was and the technical reason apart. The reason is worked out from the saved error, so no saved record changes.
- **Added by us, please check** A TLS error counts as unclear too, because it also ends without an answer. A damaged or cut-off *answer* still counts as the provider's.
- **Effect to know about** If the provider is down for the whole window and only ever times out, the month counts as discretionary. The errors are kept (U48).
- **Commits** `5fc36ce` on #66. `a49ebbe` on [#70](https://github.com/RawiriJ21/AEGIS/pull/70), whose loss review now names the technical reason. [#65](https://github.com/RawiriJ21/AEGIS/pull/65) did not change.
- **Checks** 964 and 985 tests on the branches, two skipped without #32. Everything combined 1,325 of 1,325, none skipped. The paper rehearsal passes 18 of 18, the recovery drill 11 of 11, and `rehearsal.py` agrees at every step.
- **Thena's scripts, unchanged** `aegis_consolidation_checks_v2.py`, sha256 `be869494b9d65c02383b69369bcac9de4a4f538dd25926a5f4b4f2aa52fac114`: **27 of 27**. It replaces the older one. Only the outage check differs, plus one new check that a general
  error proves nothing. T29 to T32 12 of 12, T25 to T28 17 of 17, T22 to T24 18 of 18, draft 4 15 of 16 for the reason she accepted.
- **Planted faults** 21 in the new rule. All caught.
- **Changed tests** Timeouts and dropped connections were expected to be the provider's. They now expect "unclear". New tests send seven kinds of failure through the real download code, at four points of a request, without opening a connection.
- **Stage C** Rehearsed as 18 separate merges, with the full suite after each. The table is in [CONSOLIDATION.md](CONSOLIDATION.md#stage-c-merged).
- **Confidence** [#72](https://github.com/RawiriJ21/AEGIS/pull/72) is a design only. It has six questions, five of them for Thena.
- **Failed and corrected** A new script was first saved into an older branch's folder. It was moved before anything was committed.
- **Next** See the next entry.
- [x] Thena · 23 December 2026 NZ, reported by Rawiri · all 18 stage C versions and trees verified. T36 found four cases, fixed in the next entry · T37 stays open

### 2026-12-24 NZ · Stage C merged, T36 and the broker plan · Claude Code · Ready for review

- **Scope** Rawiri approved stage C only. Invented data and offline checks. Public web pages were read for the broker plan. No broker account, keys, protected data, orders, activation, force push or change to `main` or stage D.
- **Stage C** 18 merges from `357fe68` to `e9baa3d`, in the order in [#71](https://github.com/RawiriJ21/AEGIS/pull/71). Before each merge: version, parent, `main` and every other branch checked. After each: parents, files against the plan, and the full suite. Every step matched. The merges
  and times are in [CONSOLIDATION.md](CONSOLIDATION.md#stage-c-merged).
- **T36, reproduced first** `aegis_t36_checks.py`, sha256 `4513359a7d81b7197eaee82192d6fa76701a861dcb852d03e124599f51499954`, on the combined copy with `5fc36ce` and `a49ebbe`: five passes and four failures.

| Finding | Original failure | Fixed in |
| --- | --- | --- |
| Cut-off answer excused a missed opening | `('opening prices withheld', 'provider') != ('discretionary', 'unclear')` | #66 |
| Incomplete read hid a disk failure | The same | #66 |
| Malformed status line hid a crash | The same | #66 |
| Cut-off answer after a real HTTP 503 | `('opening prices withheld', 'provider') != ('opening prices withheld', 'unclear')` | #66 |

- **Two more found** 1. An answer cut off before its first byte was called "empty", which made it the provider's. The length is checked first now, in `feeds.py`. 2. A certificate failure in Python's general error form was blamed on us correctly, but the
  report called it only "TLS error". It is now shown in full as a certificate failure.
- **Kept** HTTP 503 and other complete answers are evidence. A failed certificate check is a security stop: nothing is accepted, it is never an excuse, and a later unclear try does not hide it.
- **Commits** `224ef42`, `7b3a63d` on #66. `c21e4da`, `a72a8b2` and merges of #66 on #70, which now says "no complete answer".
- **Checks** 967 and 988 tests on the branches. Combined 1,328 of 1,328, none skipped. Paper rehearsal 18 of 18, recovery 11 of 11, and `rehearsal.py` agrees at every step. Thena's scripts, unchanged: T36 9 of 9, consolidation v2 27 of 27, T29 to T32 12 of 12,
  T25 to T28 17 of 17, T22 to T24 18 of 18, draft 4 15 of 16 for the reason she accepted.
- **Planted faults** 37. One survived because a test was missing, and it has one now. One cannot change a result, because an unknown error is ours anyway.
- **Changed tests** Three expected a cut-off or malformed answer to be the provider's. They now expect "unclear". The new ones feed exact bytes through Python's own HTTP code, without opening a connection.
- **Failed and corrected** A script that plants faults had a typing mistake and did not run at first.
- **Broker plan** [#73](https://github.com/RawiriJ21/AEGIS/pull/73) covers Alpaca, IBKR and CMC, read-only sync, fill reconciliation, duplicates, limits, emergency stop and one approval per order. Sharesies and Tiger are kept as long-term portfolio sources. Several facts are marked as unconfirmed.
- **Next** See the next entry.
- [x] Thena · 24 December 2026 NZ, reported by Rawiri · `7b3a63d`, `a72a8b2`, #72 at `059b21e` and #73 · stage C approved at `e9baa3d` · T38 found seven cases and T37 a counting error, corrected in the next entry

### 2026-12-24 NZ · T37, T38 and T39 corrected, stage D prepared · Claude Code · Ready for review

- **Scope** Thena's three reviews, passed on by Rawiri. Invented data and offline checks. Public web pages were read for the broker plan. No merge, broker connection, credentials, orders, protected data, model training or activation.
- **T38, reproduced first** `aegis_t38_checks.py`, sha256 `7455ce9de2b26b0b76a3eba6c85dc721dca9ba64de8d504d5970a6d18a36bca8`, on the combined copy with `7b3a63d` and `a72a8b2`: seven of 14 failed.

| Finding | Original failure | Fixed in |
| --- | --- | --- |
| Status line stops after three digits | `('provider', 'opening prices withheld') != ('unclear', 'discretionary')` | #66, `feeds.py` |
| Headers cut off in a field name | The same | The same |
| Headers cut off, hiding a crash | The same | The same |
| HTTP 503 shorter than its declared length | The same | The same |
| HTTP 503 in chunks without the last one | The same | The same |
| Senseless prices without a declared end (U49) | The same | #66, `feeds.py` and `paper_inputs.py` |
| Certificate failure behind a general TLS error | `('unclear', 'opening prices withheld') != ('ours', 'discretionary')` | The same |

- **Cause** Python's own HTTP code takes a status line, headers or a last chunk that was cut off as complete, and leaves no trace of it. `feeds.py` now watches the lines as they arrive and reads chunks itself, to the very end.
- **Also covered** Headers that are not headers, unusable or conflicting lengths, unknown codings, an error too long to check, an empty answer without an end, and a certificate failure at any depth or in a group. A cut-off HTTP 429 is unclear but still means "slow down".
- **Kept** A complete HTTP 503 with no declared body is still evidence, and so are complete ones with a length or in chunks. A clear HTTP 4xx about our own request is ours, even if its body is short. An unclear try hides no crash or local failure.
- **Wider effect** `feeds.py` serves every download, so research, news and SEC requests also refuse cut-off answers now. Valid answers are unchanged.
- **Commits** `53bf242` and `b642f87` on #66. `97d7c83` and `2400e9b` on #70, merges only.
- **Checks** 970 and 991 tests on the branches. Combined 1,331 of 1,331, none skipped. T38 14 of 14, T36 9 of 9, consolidation v2 27 of 27, T29 to T32 12 of 12, T25 to T28 17 of 17, T22 to T24 18 of 18, draft 4 15 of 16 for the reason she accepted.
  Paper rehearsal 18 of 18, recovery 11 of 11, and `rehearsal.py` agrees at every step.
- **Planted faults** 86 in the first round, 49 of them new. Two were not planted because their text had changed, and 10 survived. Five pointed to missing tests, which now exist and catch them, and the two were planted again and caught. Five cannot change a result, because a second check catches the same case. One of those was a needless condition and is gone.
- **Failed and corrected** 1. The first version of the fix used a file that Python had already closed after a bad status line. The suite caught it. 2. The old test helper called Python's parser directly, so it could not see a check made at the connection.
- **T37, reproduced first** `aegis_t37_power_check.py`, sha256 `fdba41f657aca93d668f5c6f3fc4fac46452c30b0d8b83a8a265a51d80f31269`. Same seeds and cases, with M2's own blocks and a partly filled last block:

| Differ by | A day | Reported | First version really used | Corrected | Skill found, first → corrected |
| ---: | --- | ---: | ---: | --- | --- |
| 5 points | 1 | 3,140 | 3,140 | 3,140 on 3,140 dates, 157 blocks | 77.65% → 81.65% |
| 10 points | 1 | 785 | 780 | 785 on 785 dates, 40 blocks | 76.55% → 80.00% |
| 15 points | 1 | 349 | 340 | 349 on 349 dates, 18 blocks | 77.70% → 78.85% |
| 10 points | 5 | 785 | 700 | 785 on 157 dates, 8 blocks | 71.45% → 68.30% |
| 10 points | 5, leaning one way | 785 | 700 | 785 on 157 dates, 8 blocks | 49.60% → 46.45% |

- **Coverage** Cases, seed and pass mark committed in `d921429` before the only run. 10 of 11 cases hold the truth in 94.5% to 95.3% of tests. Year-long shocks fail at 31.3%, as expected. Same-day ranking, the skill ratio and long holds are not checked yet.
- **Wrong before** The design said no strategy saves a score. Paper momentum is built to save the ranking score of every ranked stock. A calibrated forecast does not exist.
- **T39** Alpaca's guide says that OAuth without a scope is read-only, and that leaving out `env` can cover a live account too. IBKR's Flex Web Service delivers reports set up beforehand. How long Alpaca tokens last, and Flex for practice accounts, are not confirmed.
- **Stage D** All 19 merges rehearsed in order on a throwaway copy. No conflicts, and the end passes. Steps 4 to 11 show one error, always the same, because the rehearsal test needs a newer journal than those steps have. Nobody had seen it, because only the end was tested before. Details in [CONSOLIDATION.md](CONSOLIDATION.md#stage-d-prepared-for-review). On hold.
- **Next** Thena checks T40, then T41 and T42. Then Rawiri can decide on stage D.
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

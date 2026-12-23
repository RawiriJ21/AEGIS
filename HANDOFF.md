# AEGIS activity and handoff

[Roadmap](ROADMAP.md) · [Session instructions](AGENTS.md) ·
[December 2026 archive](docs/archive/2026-12.md) ·
[Open PRs](https://github.com/RawiriJ21/AEGIS/pulls)

**Last checked 23 December 2026 NZ, night, by Claude Code.** Stage A, [#68](https://github.com/RawiriJ21/AEGIS/pull/68) and **stage B are merged**. `feature/wide-history` is at `357fe68`. Stages C and D are open and need Rawiri's approval. Paper trading is switched off.

**Consolidation period.** The merge order, the corrections and every unresolved finding are in [CONSOLIDATION.md](CONSOLIDATION.md).

| Stack | Order |
| --- | --- |
| Merged in stage A | #30, #24, #63 into #25, #25, #64 into #34, #34, #68 |
| Merged in stage B | #20, #22, #23, #15, #31, #32, #67 |
| On `feature/wide-history` | #21 and #26 start the two stacks below. Documents: [#69](https://github.com/RawiriJ21/AEGIS/pull/69) and [#71](https://github.com/RawiriJ21/AEGIS/pull/71) |
| Performance | #26 → #27 → #28 → #29 → #33 → [#43](https://github.com/RawiriJ21/AEGIS/pull/43) → [#44](https://github.com/RawiriJ21/AEGIS/pull/44) → [#48](https://github.com/RawiriJ21/AEGIS/pull/48) → [#49](https://github.com/RawiriJ21/AEGIS/pull/49) → [#50](https://github.com/RawiriJ21/AEGIS/pull/50) → [#51](https://github.com/RawiriJ21/AEGIS/pull/51) → [#52](https://github.com/RawiriJ21/AEGIS/pull/52) → [#53](https://github.com/RawiriJ21/AEGIS/pull/53) → [#56](https://github.com/RawiriJ21/AEGIS/pull/56) → [#58](https://github.com/RawiriJ21/AEGIS/pull/58) → [#60](https://github.com/RawiriJ21/AEGIS/pull/60) → [#62](https://github.com/RawiriJ21/AEGIS/pull/62) → [#65](https://github.com/RawiriJ21/AEGIS/pull/65) |
| Paper | #21 → #35 → #36 → #37 → #38 → [#39](https://github.com/RawiriJ21/AEGIS/pull/39) → [#40](https://github.com/RawiriJ21/AEGIS/pull/40) → [#41](https://github.com/RawiriJ21/AEGIS/pull/41) → [#42](https://github.com/RawiriJ21/AEGIS/pull/42) → [#45](https://github.com/RawiriJ21/AEGIS/pull/45) → [#46](https://github.com/RawiriJ21/AEGIS/pull/46) → [#47](https://github.com/RawiriJ21/AEGIS/pull/47) → [#54](https://github.com/RawiriJ21/AEGIS/pull/54) → [#55](https://github.com/RawiriJ21/AEGIS/pull/55) → [#57](https://github.com/RawiriJ21/AEGIS/pull/57) → [#59](https://github.com/RawiriJ21/AEGIS/pull/59) → [#61](https://github.com/RawiriJ21/AEGIS/pull/61) → [#66](https://github.com/RawiriJ21/AEGIS/pull/66) → [#70](https://github.com/RawiriJ21/AEGIS/pull/70) |

Verify the parent after each integration step. [#8](https://github.com/RawiriJ21/AEGIS/pull/8) and [#7](https://github.com/RawiriJ21/AEGIS/pull/7) target other branches.
`main` is 111 commits behind `feature/wide-history`, so reaching it needs its own decision from Rawiri.

## For Thena's next review

Thena checked T29 to T32 on 23 December. #67 passed and is merged. Her 12 new checks in `aegis_t29_t32_checks.py` gave nine failures in the other three.
All nine were reproduced, then fixed. Nobody has checked these fixes independently yet.

**Everything combined cleanly on `357fe68`. All 1,321 tests pass, none skipped, with 12 of 12, 17 of 17 and 18 of 18 of her checks.** On that copy `rehearsal.py` agrees at every step, the paper
rehearsal passes 18 of 18 and the recovery drill 11 of 11.

**Two older scripts of hers show one expected error each.** `aegis_draft4_checks.py` gives 15 of 16, for the reason she accepted. `aegis_consolidation_checks.py` now gives 25 of 26, because
two of her checks contradict each other. The older one wants `OSError('synthetic outage')` to count as an outage. The new one wants `OSError("Local cache locked")` not to. Only the invented
words differ, so no rule can satisfy both. We followed the newer one, because an unknown error proves nothing. **Thena, please confirm.**

- [ ] **T33 · Ledger** · [#65](https://github.com/RawiriJ21/AEGIS/pull/65) · `ccc8e49` · 933 tests, 26 skipped without the paper branches. A confirmation covers exactly the prices and events behind the comparison. Try to change one of them,
  also by moving it to another day or share, without being asked again.
- [ ] **T34 · Paper tries** · [#66](https://github.com/RawiriJ21/AEGIS/pull/66) · `968758a` · 960 tests, two skipped without #32. A refused connection is "unclear" and decides nothing. Try to use one as an excuse, or to hide a crash behind it.
  **Your call:** a timeout or broken connection still counts as the provider's (U49).
- [ ] **T35 · Loss review** · [#70](https://github.com/RawiriJ21/AEGIS/pull/70) · `3909a16` · 981 tests, two skipped without #32. Try to get credit or blame for skipping a share that could not be traded at that opening.

### Earlier list

T14 to T17 and T20 to T32 were reviewed by Thena on 23 December. Her findings from T14 to T24 are resolved. Her newest nine are fixed and wait for her as T33 to T35.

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

1. [#69](https://github.com/RawiriJ21/AEGIS/pull/69) adds the loss-filter rule and [#71](https://github.com/RawiriJ21/AEGIS/pull/71) updates these documents. Each needs its own approval. Stages C and D wait for Thena's next check.
   **A question for you or Thena:** should a timeout or a broken connection also need more proof, like a refused one? See U49.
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
| M1 · [#26](https://github.com/RawiriJ21/AEGIS/pull/26) | `f0d7f9d` · reviewed | The main ledger remains separate from shadows |
| M2 · [#27](https://github.com/RawiriJ21/AEGIS/pull/27) | `24ddecf` · reviewed | Include #28 before integration. Keep eight holds per block until a different design is validated |
| M2 follow-up · [#28](https://github.com/RawiriJ21/AEGIS/pull/28) | `b6eaaab` · reviewed | Await integration decision |
| M3 · [#29](https://github.com/RawiriJ21/AEGIS/pull/29) | `1e8bc58` · reviewed | Await integration decision. Ranges fail when conditions last many months |
| P1 to P4 · [#39](https://github.com/RawiriJ21/AEGIS/pull/39) to [#42](https://github.com/RawiriJ21/AEGIS/pull/42) | `b6d4341`, `40d7f14`, `33f5c53`, `2f04932` · reviewed | Seven findings fixed in #45. Integrate #35 to #47 and #54 together, never alone |
| I-04 follow-up · [#43](https://github.com/RawiriJ21/AEGIS/pull/43) | `d457bc9` · reviewed | Integrate with #33 |
| P1 to P3 · [#35](https://github.com/RawiriJ21/AEGIS/pull/35) to [#38](https://github.com/RawiriJ21/AEGIS/pull/38) | `3dfb09c`, `819dbb6`, `fa4d232`, `5b3d101` · audited | Findings fixed in #39 to #42 |
| I-01 · [#30](https://github.com/RawiriJ21/AEGIS/pull/30) | `f56971e` · reviewed, no findings · **merged** | A PR is checked when opened or updated, not when only its target changes |
| I-02, I-03 · [#32](https://github.com/RawiriJ21/AEGIS/pull/32) | `70ab2f1`, with #67 · audited · **merged** | Rawiri's first real backup |
| I-04 · [#33](https://github.com/RawiriJ21/AEGIS/pull/33) | `d00247e` · audited | Integrate with #43. Account costs from #31 are not joined yet |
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

### 2026-12-23 NZ · Consolidation of Thena's review through #56 · Claude reviewer (cloud session) · Ready for review

- **Scope** Rawiri asked for the corrections, a merge plan starting with #30, #24, #25 and #34, reconciled documents and all unresolved findings. Invented data and offline
  only. No downloads, keys, merges, reserve dates or changes to anyone else's branch.
- **Changed** [#61](https://github.com/RawiriJ21/AEGIS/pull/61) on top of #59 · `b30c4f1`. [#62](https://github.com/RawiriJ21/AEGIS/pull/62) on top of #60 · `6353d88`. Details are in [CONSOLIDATION.md](CONSOLIDATION.md).
- **Overlap** #60 appeared while a second version of the same price check was being built. That version was dropped and #62 was rebuilt on #60.
- **Checks** 906 tests on #61 and 902 on #62. The whole merge order was tried on a throwaway copy, 1,200 of 1,200 at the end. `rehearsal.py` agrees at every step and `paper_journal.py --rehearse`
  passes 18 of 18. 10,000 random ledgers balance. 42 planted faults are caught. The 0.7.3 regime figures are unchanged on generated data.
- **Failed and corrected** 1. The rules first refused the new saved payout references. A test through the whole journal showed it. 2. Holding back split-like moves of 20 to 33% would have hidden
  real losses, so they are only pointed out. 3. One planted fault survived because the test date was a market holiday. 4. The random-ledger test invents unfair merger terms, so 1% of runs now ask about the new share.
- **Changed tests** Older paper tests now write a review one month earlier and expect the saved failed tries. The dashboard examples find the halted month by its content, not its position.
- **Reviewed** Thena, 23 December, with findings. See the entry below. This stays open until T22 to T24 are rechecked.
- **Next** Rawiri decides on stage A.
- [ ] Independent catch-up · reviewer, date, checked SHA, result

### 2026-12-23 NZ · Thena's 17 checks of T25 to T28, and stage B · Claude Code · Ready for review

- **Scope** Invented data and offline only. No keys, orders, reserve dates, merges, activation, strategy changes or changes to `main`.
- **Merge state** Rawiri approved [#68](https://github.com/RawiriJ21/AEGIS/pull/68). It was merged on 23 December at 6.46 pm as `95495f8`. All 696 tests passed afterwards.
- **Reproduced first** `aegis_t25_t28_checks.py`, sha256 `6d899d5e777800524a5f6a97e5c0c74d863db815d40ed6bcef3c520de5e40e6c`, on a clean copy with the versions she checked: 6 passes and 11 failures, as she reported.

| Finding | Original failure | Fixed in |
| --- | --- | --- |
| Live file and backup are one file (hard link) | `Same database at two paths. Full verify passed, status/readiness ('current', 'ready')` | #67, Thena's patch |
| U38 · New share split up before it traded | `Cash plus B and C turned $100 into $190` | #65 |
| Two companies become one | `Only D fell 50%. A was unchanged` | #65 |
| Request after the deadline | `Deadline passed during the pre-request database write` | #66 |
| Our own error called an outage | `ValueError not raised` | #66 |
| Two tries at once | `ValueError not raised` | #66 |
| Sector label changed later | `-1.1994002998500734e-05 != 0.0` | #70 |
| Missing price in the 500 | `Only 499 benchmark holdings priced. No disclosure of missing benchmark prices` | #70 |
| Skips decided before the picks | `ValueError not raised` | #70 |
| Largest possible cost saving | `9.948683396596652e-06 not greater than or equal to 1.0943551735256319e-05` | #70 |
| No measured skip | `0.0 is not None : No known skipped return. Zero would suggest a measured tie` | #70 |

- **Thena's patch** `aegis_67_backup.patch`, sha256 `d4c5235ad044c1bce9df4451a5df987cf111115f23fcb08fddd4f097fe100b38`, applied unchanged as `93c5cb2` on `d411ce9`. 725 tests on the branch, 795 on stage B, all 7 planted faults caught.
  Also tried on real disk images: APFS and HFS+ work and the hard link is refused. exFAT has no hard links, and creating a backup there fails safely. It failed before the patch too.
- **Commits** #67 `93c5cb2`, `a10f698`. #65 `ff8407b`, `70948ad`. #66 `abc9dc6`, `23146b0`, `78ecb19`, `4877cbc`, `02aa7b2`. #70 `88d1fb6`, `7e85026` and merges of #66 up to `4a2c029`.
- **Checks** 725, 928, 954 and 972 tests on #67, #65, #66 and #70. Stage B 795, stage C 1,029 with 25 skipped, everything 1,307 with none skipped. Both rehearsals, 11 recovery steps and 10,000 random ledgers pass.
- **Planted faults** 127: 47 in the new code, 73 older ones that still fit and 7 in the patch. Seven survived at first. Five led to sharper tests and one to the fault below. The last cannot change a result: the ledger refuses such a chain for anyone who holds the share, in all of
  15,000 random histories.
- **A fault in our own tests** Two test files had a helper called `fail`. `unittest` calls that name itself, so some comparisons that failed were counted as passed. It had been there since `4cf512b`. A planted fault that nobody noticed led to it. All
  hidden comparisons pass now that they run, so no code was wrong. A test now stops it from happening again. The name is kept in one file, safely, because Thena's script calls it.
- **Disagreements** None with her eleven findings.
- **Failed and corrected** 1. The first version of the loss review still showed one month without a known outcome as zero. 2. A broken connection without an error number first counted as ours, which failed one of Thena's earlier checks. 3. Renaming the helper broke four of Thena's checks.
  4. The first version of the new helper test left a replaced download in place, and unrelated news and history tests failed in the combined run. Nothing had been pushed. 5. Several new tests had wrong setups. No fix was changed to suit them.
- **Changed tests** 1. A question about a merger names the merger, not the price that raised it. 2. An invented `ValueError` no longer counts as an outage, so the older tests use `HTTP 503`. 3. A loss review without a measured skip expects no estimate, not zero.
  4. The cost figure follows the sale value.
- **Not covered** U30 to U47 in [CONSOLIDATION.md](CONSOLIDATION.md).
- **Next** Rawiri decides on stage B. Thena rechecks T29 to T32.
- [ ] Independent catch-up · reviewer, date, checked SHA, result

### 2026-12-23 NZ · Stage B merged, and Thena's 12 checks of T29 to T32 · Claude Code · Ready for review

- **Scope** Rawiri approved stage B only. Invented data and offline checks. No protected data, keys, orders, activation, force push or change to `main`. All branches were kept.
- **Stage B** Each head was the reviewed version. Merge commits only, and the full suite after each one. No conflict, failure or unexpected change. The result is identical to the copy tested before.

| PR | Reviewed version | Merge | Time NZ | Tests, none skipped |
| --- | --- | --- | --- | ---: |
| #20 | `54cee2a` | `573d8d0` | 10.52 pm | 710 |
| #22 | `dc52563` | `c98fb7c` | 10.53 pm | 731 |
| #23 | `ce75402` | `8c6fe5f` | 10.54 pm | 741 |
| #15 | `fcb7995` | `1e40258` | 10.54 pm | 755 |
| #31 | `923be15` | `49b6ca1` | 10.54 pm | 764 |
| #32 | `70ab2f1` | `b1955d3` | 10.55 pm | 780 |
| #67 | `a10f698` | `357fe68` | 10.56 pm | 795 |

- **One stop on the way** The script stopped before #22, because it was given the number and version as one word. Nothing had been merged by that call. #67 was pointed at `feature/wide-history` and taken out of draft after #32.
- **Reproduced first** `aegis_t29_t32_checks.py`, sha256 `71eec54634fd396e62d1c0c81bc2f4bddd39bfe2f4de39642d8cba479b7edf47`, on the combined copy with the old versions: nine failures and three passes.

| Finding | Original failure | Fixed in |
| --- | --- | --- |
| Split corrected after a confirmation | `True is not false : The confirmed comparison depended on an action that was later corrected` | #65 |
| Dividend corrected after a confirmation | The same | #65 |
| Bad file, disk error and unknown error during a request, three checks | `Local transport failure allowed opening prices withheld` | #66 |
| Local error before the request | `ValueError not raised` | #66 |
| Loss of a holding that could not be sold | `0.004997501249375313 is not None` | #70 |
| Gain of a holding that could not be sold | `-0.009995002498750625 is not None` | #70 |
| Random comparison included it | `9.995002498750625e-05 != 0 : Every tradeable pick was flat` | #70 |

- **Refused connections** Rawiri decided that a refusal alone is inconclusive. It is saved as "unclear" and decides nothing. Another try in the same window must show a failure of the provider or missing prices.
- **Three more faults found** 1. A split or dividend moved to another day or share left the comparison without a trace, so nobody was asked again. 2. A try that was never sent could hide a crash before it.
  3. A new pick that was never bought counted as "unknown". It now counts as not tradeable, because a skip changes nothing.
- **Commits** `9999ce9`, `ccc8e49` on #65. `2a11994`, `d879607`, `ee9647d`, `968758a` on #66. `0762e11`, `8b8dd58` and merges of #66 to `3909a16` on #70.
- **Checks** 933, 960 and 981 tests on the branches. Stage C 1,034 with 25 skipped, everything 1,321 with none skipped. Both rehearsals and 11 recovery steps pass. 14,679 random records with corrections
  were asked again exactly when something behind the price had changed.
- **Planted faults** 146: 31 for this round and 115 older or rewritten ones. Five survived because a test was missing, and each now has one. One cannot change a result and is still not caught, as before.
- **Disagreements** None with her nine findings. One older check of hers contradicts a new one. See the top of this file.
- **Changed tests** Four of ours expected a refusal, a "network error" or an error without a number to be the provider's. They now follow the new rule, and errors go through the real download code without opening a connection.
- **Not covered** U48 to U50 in [CONSOLIDATION.md](CONSOLIDATION.md).
- **Next** Thena checks T33 to T35. Stage C needs #65 and stage D needs #66 and #70. Neither starts without Rawiri's approval.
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

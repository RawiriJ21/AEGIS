# AEGIS activity and handoff

[Roadmap](ROADMAP.md) · [Session instructions](AGENTS.md) ·
[December 2026 archive](docs/archive/2026-12.md) ·
[Open PRs](https://github.com/RawiriJ21/AEGIS/pulls)

**Last checked 23 December 2026 NZ, 3 pm, by Claude Code.** Everything is open and nothing is merged. Paper trading is switched off.

**Consolidation period.** The merge order, the corrections and every unresolved finding are in [CONSOLIDATION.md](CONSOLIDATION.md).

| Stack | Order |
| --- | --- |
| On `feature/wide-history` at `d04a103` | #15, #20 to #26, #30 to #32, #34. [#67](https://github.com/RawiriJ21/AEGIS/pull/67) sits on #32 |
| Performance | #26 → #27 → #28 → #29 → #33 → [#43](https://github.com/RawiriJ21/AEGIS/pull/43) → [#44](https://github.com/RawiriJ21/AEGIS/pull/44) → [#48](https://github.com/RawiriJ21/AEGIS/pull/48) → [#49](https://github.com/RawiriJ21/AEGIS/pull/49) → [#50](https://github.com/RawiriJ21/AEGIS/pull/50) → [#51](https://github.com/RawiriJ21/AEGIS/pull/51) → [#52](https://github.com/RawiriJ21/AEGIS/pull/52) → [#53](https://github.com/RawiriJ21/AEGIS/pull/53) → [#56](https://github.com/RawiriJ21/AEGIS/pull/56) → [#58](https://github.com/RawiriJ21/AEGIS/pull/58) → [#60](https://github.com/RawiriJ21/AEGIS/pull/60) → [#62](https://github.com/RawiriJ21/AEGIS/pull/62) → [#65](https://github.com/RawiriJ21/AEGIS/pull/65) |
| Paper | #21 → #35 → #36 → #37 → #38 → [#39](https://github.com/RawiriJ21/AEGIS/pull/39) → [#40](https://github.com/RawiriJ21/AEGIS/pull/40) → [#41](https://github.com/RawiriJ21/AEGIS/pull/41) → [#42](https://github.com/RawiriJ21/AEGIS/pull/42) → [#45](https://github.com/RawiriJ21/AEGIS/pull/45) → [#46](https://github.com/RawiriJ21/AEGIS/pull/46) → [#47](https://github.com/RawiriJ21/AEGIS/pull/47) → [#54](https://github.com/RawiriJ21/AEGIS/pull/54) → [#55](https://github.com/RawiriJ21/AEGIS/pull/55) → [#57](https://github.com/RawiriJ21/AEGIS/pull/57) → [#59](https://github.com/RawiriJ21/AEGIS/pull/59) → [#61](https://github.com/RawiriJ21/AEGIS/pull/61) → [#66](https://github.com/RawiriJ21/AEGIS/pull/66) |

Verify the parent after each integration step. [#8](https://github.com/RawiriJ21/AEGIS/pull/8) and [#7](https://github.com/RawiriJ21/AEGIS/pull/7) target other branches.
`main` is 54 commits behind `feature/wide-history`, so reaching it needs its own decision from Rawiri.

## For Thena's next review

Thena accepted the dividend correction and found seven faults in #39 to #44. All seven were reproduced, then fixed in [#45](https://github.com/RawiriJ21/AEGIS/pull/45).
She then reviewed T14 to T17, T20, T21 and #63. Her `aegis_consolidation_checks.py` gave 18 failures and 8 passes. All 18 were reproduced, then fixed in [#65](https://github.com/RawiriJ21/AEGIS/pull/65), [#66](https://github.com/RawiriJ21/AEGIS/pull/66) and [#67](https://github.com/RawiriJ21/AEGIS/pull/67).

**Everything through #67 combined cleanly. All 1,226 tests and all 26 of her checks pass.** On that copy `rehearsal.py` agrees at every step, the paper rehearsal passes
and the recovery drill passes 11 of 11. `aegis_draft4_checks.py` now gives 15 of 16. It did so before these fixes too, see the note under T23.

### Re-audit these first

- [ ] **T22 · Ledger fixes** · [#65](https://github.com/RawiriJ21/AEGIS/pull/65) · `a3d892b` · 911 tests, 22 skipped without the paper branches. Try to pay one payout twice through two mergers in a row, or to make funding depend on a daily close.
  **Your call:** merger terms use the same −40% and +70% limits as prices. Is that right for mergers?
- [ ] **T23 · Paper fixes** · [#66](https://github.com/RawiriJ21/AEGIS/pull/66) · `af55565` · 920 tests, two skipped without #32. Try to log withheld prices without a real failed try, or to pass old evidence with a wrong exchange.
  **Your calls:** 1. A missing company event counts as our fault, so that month is discretionary. 2. A failed try must be saved within five minutes of the window closing. 3. The latest try decides, not the first.
  **The older script:** `test_sixty_day_review_is_enforced` stops in its own setup. #61 counts age to the decision day, as you decided, so the fourth decision is already blocked and the script never reaches the fifth.
  The rule is stricter, not broken. `Age` in `test_paper_consolidation.py` covers it. Your script was not changed.
- [ ] **T24 · Backup receipts** · [#67](https://github.com/RawiriJ21/AEGIS/pull/67) · `01e809c` · 713 tests. Try to make `status.py` or `readiness.py` call a missing, empty or moved backup current.

### Earlier list

T14 to T17, T20 and T21 were reviewed by Thena on 23 December, with findings. They stay open until T22 to T24 are rechecked.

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

1. Approve draft 4, after Thena rechecks #45, #46, #54, #61 and #66.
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
| P4 · [#15](https://github.com/RawiriJ21/AEGIS/pull/15) | `fcb7995` · reviewed by Claude Code | Await integration decision. Payouts are left out of its result |
| A · [#20](https://github.com/RawiriJ21/AEGIS/pull/20) | `54cee2a` · findings resolved | Await integration decision. Keep the pinned study unchanged |
| P1–P5 · [#21](https://github.com/RawiriJ21/AEGIS/pull/21) | `8a42e8f` · reviewed by Claude Code | Replaced by #35 to #47 for real use. No real run |
| B1 · [#22](https://github.com/RawiriJ21/AEGIS/pull/22) | `dc52563` · rechecked | Target bar opening and exact touch cases resolved. Breakouts stay parked |
| B2 · [#23](https://github.com/RawiriJ21/AEGIS/pull/23) | `ce75402` · reviewed | Keep F3 separate from baseline. No real-data measurement run |
| M1–M5 · [#24](https://github.com/RawiriJ21/AEGIS/pull/24) | `2ff4e1d` · design reviewed | Block length and profit factor method were superseded by #27. Read #24 with that in mind |
| M1 · [#26](https://github.com/RawiriJ21/AEGIS/pull/26) | `f0d7f9d` · reviewed | The main ledger remains separate from shadows |
| M2 · [#27](https://github.com/RawiriJ21/AEGIS/pull/27) | `24ddecf` · reviewed | Include #28 before integration. Keep eight holds per block until a different design is validated |
| M2 follow-up · [#28](https://github.com/RawiriJ21/AEGIS/pull/28) | `b6eaaab` · reviewed | Await integration decision |
| M3 · [#29](https://github.com/RawiriJ21/AEGIS/pull/29) | `1e8bc58` · reviewed | Await integration decision. Ranges fail when conditions last many months |
| P1 to P4 · [#39](https://github.com/RawiriJ21/AEGIS/pull/39) to [#42](https://github.com/RawiriJ21/AEGIS/pull/42) | `b6d4341`, `40d7f14`, `33f5c53`, `2f04932` · reviewed | Seven findings fixed in #45. Integrate #35 to #47 and #54 together, never alone |
| I-04 follow-up · [#43](https://github.com/RawiriJ21/AEGIS/pull/43) | `d457bc9` · reviewed | Integrate with #33 |
| P1 to P3 · [#35](https://github.com/RawiriJ21/AEGIS/pull/35) to [#38](https://github.com/RawiriJ21/AEGIS/pull/38) | `3dfb09c`, `819dbb6`, `fa4d232`, `5b3d101` · audited | Findings fixed in #39 to #42 |
| I-01 · [#30](https://github.com/RawiriJ21/AEGIS/pull/30) | `f56971e` · reviewed, no findings | First in the merge plan. A PR is checked when opened or updated, not when only its target changes |
| I-02, I-03 · [#32](https://github.com/RawiriJ21/AEGIS/pull/32) | `70ab2f1` · audited | Rawiri's first real backup |
| I-04 · [#33](https://github.com/RawiriJ21/AEGIS/pull/33) | `d00247e` · audited | Integrate with #43. Account costs from #31 are not joined yet |
| I-05 · [#31](https://github.com/RawiriJ21/AEGIS/pull/31) | `923be15` · audited | Rawiri's broker fees |
| I-06 · [#34](https://github.com/RawiriJ21/AEGIS/pull/34) | `a7dfeec` · S04 to S06 added from Rawiri's handoff | Thena checks the wording of S10. Figures for S02 and S03 are not recorded in Git |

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

### 2026-12-23 NZ · Thena's 26 checks of T20, T21 and #57 to #63 · Claude Code · Ready for review

- **Scope** Invented data and offline only. No keys, orders, reserve dates, merges, activation or changes to a frozen strategy. No new features.
- **Reproduced first** `aegis_consolidation_checks.py`, sha256 `1322403b2bd6ac2aa59819c80b95a68e921df6da6b9f1c524836a01434b79930`, on a clean copy of every head through #64. 1,200 tests passed, and her checks gave 18 failures and 8 passes, as she reported.

| # | Finding | Original failure | Fixed in |
| ---: | --- | --- | --- |
| 1 | Payout paid twice, two holdings | `Paid twice … [('ID0030', 641514), ('ID0232', 926558)]` | #66 |
| 1 | The same, in the rules alone | `ValueError not raised` | #66 |
| 1 | Reference with an extra space | `2000000 != 1000000 : Padding the identifier doubled one holding payout` | #66 |
| 1 | Payout again after a merger | `Fraction(20, 1) != 10` | #65 |
| 2 | Funding with daily closes | `momentum.original value differs on 2027-02-01 by 3.85e-05 of the book` | #65 |
| 3 | Empty statement | `'reconciled' == 'reconciled'` | #65 |
| 3 | Amount that is not a number | `(ValueError, ArithmeticError) not raised` | #65 |
| 3 | Unexpected book | `'extra.original' not found in '[]'` | #65 |
| 3 | Partly compared total | `Regex didn't match: 'partial\|partly\|without the carried'` | #65 |
| 4 | Merger into a share that trades | `Unexplained 90% loss on X. Equity 9100` | #65 |
| 5 | Late report by hand | `No opening request was made. A late self-report qualified as a verified failure` | #66 |
| 5 | Unchecked attempt | `(ValueError, KeyError) not raised` | #66 |
| 5 | Blank source | `A local metadata error qualified as opening prices withheld` | #66 |
| 6 | Wrong share class, and unverifiable exchange (two checks) | `'common' != 'unknown'` | #66 |
| 7 | Negative volume | `-20 not found in (None, 0)` | #65 |
| 8 | Backup receipt | `'ready' == 'ready'` | #66, #67 |
| 9 | Dashboard without figures | `ValueError not raised` | #66 |

- **Commits** `a3d892b` on `6353d88`, `4cf512b` and `af55565` on `b30c4f1`, `01e809c` on `70ab2f1`.
- **Checks** 911, 920 and 713 tests on the branches. 1,226 of 1,226 combined, with 26 of 26 of her checks. Both rehearsals and all 11 recovery steps pass. 10,000 random ledgers balance.
- **Planted faults** 82. Six survived at first: two in the dashboard, two in failed tries and two in backup receipts. Each led to a sharper test or a simpler check, and all are caught now.
- **Disagreements** None with her 18 assertions. One note: her check for partly compared totals looks for a word. Ours also checks which totals were partly compared, and that the word is missing when all were.
- **Failed and corrected** 1. The random-ledger test failed in 24 of 150 histories, because it invents unfair merger terms and those are now questioned at the merger. 2. A new backup test guessed the journal's folder
  name. It is skipped on its own branch, so only the combined run showed it. Nothing had been pushed. 3. Several other new tests were wrong when first written and were corrected. No fix was changed to suit them.
- **Changed tests** 1. Random ledgers look for the old share in a merger question. 2. The stock list test supplies the second listing record. 3. The backup age test writes full receipts. 4. The status test expects a warning
  for a backup dated in the future. 5. The dashboard markup test bypasses the stricter check, so the page is still proven safe without it.
- **Not covered** U29 to U33 in [CONSOLIDATION.md](CONSOLIDATION.md).
- **Next** Thena rechecks T22 to T24. Then Rawiri decides on stage A.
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

# Consolidation, 24 December 2026 NZ

**Stages A to D are merged, and so is the rule for loss filters.** All code is now together on `feature/wide-history`, at `56d5d81`. Rawiri did stage A on 23 December, 5.30 to 5.33 pm NZ, then approved [#68](https://github.com/RawiriJ21/AEGIS/pull/68) and stage B the same evening, and stage C around midnight.
Stage D followed on 24 December, 10.51 to 11.09 am, after Thena checked it herself. **Nothing was activated.** `main` did not move.

Thena has checked the corrections five times on 23 December. Those from her review through #56 are in [#61](https://github.com/RawiriJ21/AEGIS/pull/61) (paper) and [#62](https://github.com/RawiriJ21/AEGIS/pull/62) (ledger). Later ones are in [#65](https://github.com/RawiriJ21/AEGIS/pull/65) (ledger), [#66](https://github.com/RawiriJ21/AEGIS/pull/66) (paper),
[#67](https://github.com/RawiriJ21/AEGIS/pull/67) (backups, merged) and [#70](https://github.com/RawiriJ21/AEGIS/pull/70) (loss review). Her checks gave 18, 9, 11 and 9 failures. All are fixed, and she has confirmed it. Her T36 and T38 scripts then found four and seven more cases in #66. All are fixed. She has confirmed them all. T40 then found interim replies, and she wrote that fix herself.

**Stage E, the paper code, was merged on 28 December 2026 NZ**, see [below](#stage-e-merged). `feature/wide-history` is at `f1b13b7`. Nothing was activated. The next steps are in [docs/MERGE_PLAN.md](docs/MERGE_PLAN.md), and none of them is approved.

## Decisions for Rawiri

| # | Question | Suggested | If nothing is decided |
| ---: | --- | --- | --- |
| 1 | ~~Merge the test for HTTP 101 (T45)?~~ | **Merged** as `56d5d81` in [#74](https://github.com/RawiriJ21/AEGIS/pull/74), 24 December | None |
| 2 | Evidence for a type may be up to 125 days old, with dated proof that nothing changed | Yes, once a source for that proof exists | The 100-day limit stands in practice, because no source is chosen |
| 3 | Moves of -40% and +70% need an explanation, also for the total terms of a merger, takeover or spin-off | Yes, Thena recommends it. The two are about equal as growth, 0.60 and 1.70 | They stay a draft |
| 4 | A smaller split-like move is pointed out but still counts | Yes. Real falls of 20 to 33% are far more common than those splits | It stays a draft |
| 5 | Everything already under "Waiting for Rawiri" in the [handoff](HANDOFF.md) | Unchanged | The first paper decision moves to 30 January |

## Merge plan

Stage A was tried at `d04a103`. Stage B was merged on 23 December and matches the copy tried before. Stage C was merged on 23 and 24 December and matches its plan. Stage D was merged on 24 December and matches its plan.

| Stage | Order | Tests after the stage | Before it starts |
| --- | --- | --- | --- |
| **A · Foundations** | #30 → #24 → #68 into #63, then #63 into #25, then #25 → #64 into #34, then #34 | 696 pass | **Merged.** #68 followed as `95495f8` |
| **B · Standalone** | #20 → #22 → #23 → #15 → #31 → #32 → **#67** | **795 pass, none skipped** | **Merged** as `357fe68`. #31 stays without broker fees |
| **C · Performance** | #26 → #27 → #28 → #29 → #33 → #43 → #44 → #48 → #49 → #50 → #51 → #52 → #53 → #56 → #58 → #60 → #62 → **#65** | **1,034 pass, 25 of them skipped until stage D** | **Merged** as `e9baa3d` |
| **D · Paper** | #21 → #35 → #36 → #37 → #38 → #39 → #40 → #41 → #42 → #45 → #46 → #47 → #54 → #55 → #57 → #59 → #61 → **#66** → #70 | **1,332 pass, none skipped** | **Merged** as `0f46798`. This does not start paper trading |

#7, #8 and `main` are not part of this. `main` is more than 250 commits behind and needs its own decision.

**For each pull request**

1. Fetch. Stop if its head is not the version that was reviewed.
2. Change its target to `feature/wide-history`, unless that is already the target. In stage A, #63 and #64 were the exception.
3. Use **Create a merge commit**. Squash or rebase would give the commits new IDs, and later pull requests in the stack could then conflict or show old work again.
4. Run `.venv/bin/python -B -m unittest` on the result. After stage D also run `rehearsal.py` and `paper_journal.py --rehearse`. `rehearsal.py` stops by design until both C and D are in.
5. **Stop on any failure or conflict**, except the one accepted for steps 4 to 11 of stage D. Undo with a new revert commit, never a force push. Do not delete branches until the stage is done.

**GitHub will not check everything by itself.** #30 runs when a pull request is opened or gets a new commit. It does not run when only the target
changes, or after a merge. So step 4 is still needed. Closing and reopening a pull request also starts the check. A follow-up could run it on every push to `feature/wide-history`.

**Read #24 with care.** Its block length and profit factor method were replaced by #27.

## Stage C, merged

Rawiri approved it after Thena checked all 18 versions and the files after each step herself. It ran from 11.57 pm on 23 December to 12.04 am on 24 December 2026 NZ. Every version, every tree and every test count matched
the plan. No conflict, failure or unexpected change. All branches were kept. `main` and stage D did not move.

| Step | Pull request | Reviewed version | Merge | Files after it (tree) | Tests (skipped) | Time NZ |
| ---: | --- | --- | --- | --- | ---: | ---: |
| 1 | [#26](https://github.com/RawiriJ21/AEGIS/pull/26) | `f0d7f9d` | `0ee0d7e` | `23251fb` | 818 | 11.57 pm |
| 2 | [#27](https://github.com/RawiriJ21/AEGIS/pull/27) | `24ddecf` | `b7a2900` | `7b78cf9` | 840 | 11.57 pm |
| 3 | [#28](https://github.com/RawiriJ21/AEGIS/pull/28) | `b6eaaab` | `12088be` | `f39ae2d` | 842 | 11.58 pm |
| 4 | [#29](https://github.com/RawiriJ21/AEGIS/pull/29) | `1e8bc58` | `b59a3c7` | `19ec505` | 862 | 11.58 pm |
| 5 | [#33](https://github.com/RawiriJ21/AEGIS/pull/33) | `d00247e` | `429a1e4` | `02aae02` | 877 | 11.58 pm |
| 6 | [#43](https://github.com/RawiriJ21/AEGIS/pull/43) | `d457bc9` | `e623dfe` | `bb161d2` | 878 | 11.59 pm |
| 7 | [#44](https://github.com/RawiriJ21/AEGIS/pull/44) | `3b0f7ff` | `6476cb4` | `45cc3a4` | 878 | 11.59 pm |
| 8 | [#48](https://github.com/RawiriJ21/AEGIS/pull/48) | `b5e9c76` | `09e14bf` | `9cb4e1f` | 905 | 12.00 am |
| 9 | [#49](https://github.com/RawiriJ21/AEGIS/pull/49) | `cf75ae2` | `8ea8e47` | `3dce556` | 924 | 12.00 am |
| 10 | [#50](https://github.com/RawiriJ21/AEGIS/pull/50) | `1b6f559` | `8e30c91` | `65a11c6` | 931 (5) | 12.01 am |
| 11 | [#51](https://github.com/RawiriJ21/AEGIS/pull/51) | `a12f898` | `09150bc` | `ae90a08` | 942 (5) | 12.01 am |
| 12 | [#52](https://github.com/RawiriJ21/AEGIS/pull/52) | `2bf9282` | `dacddcd` | `6f08fff` | 950 (5) | 12.02 am |
| 13 | [#53](https://github.com/RawiriJ21/AEGIS/pull/53) | `83965e4` | `ab88a75` | `e5f203d` | 955 (10) | 12.02 am |
| 14 | [#56](https://github.com/RawiriJ21/AEGIS/pull/56) | `1df9630` | `8050151` | `98ae804` | 968 (10) | 12.02 am |
| 15 | [#58](https://github.com/RawiriJ21/AEGIS/pull/58) | `d1e3d69` | `d6ccc00` | `a815f0a` | 982 (10) | 12.03 am |
| 16 | [#60](https://github.com/RawiriJ21/AEGIS/pull/60) | `b1877ff` | `981ec3b` | `7ef0d95` | 990 (10) | 12.03 am |
| 17 | [#62](https://github.com/RawiriJ21/AEGIS/pull/62) | `6353d88` | `7f6df85` | `9971abe` | 1,003 (17) | 12.04 am |
| 18 | [#65](https://github.com/RawiriJ21/AEGIS/pull/65) | `ccc8e49` | `e9baa3d` | `ece5f7d` | 1,034 (25) | 12.04 am |

Skipped tests need the paper branches. They run after stage D, and all pass on the full combined copy. The older remarks on #27 and #48 are fixed by #28 and by #60, #62 and #65.

## Stage D, merged

Rawiri approved it after Thena checked the versions, the files and the result herself. It ran from 10.51 to 11.09 am on 24 December 2026 NZ. **Every version, file tree and test count matched the plan.** No conflict and no unexpected change. All branches were kept, and `main` did not move.

Before each merge, the version, its parent, `main` and every other branch were checked. After each: both parents, the full file tree and the full suite on a fresh copy.

| Step | Pull request | Reviewed version | Merge | Files after it (tree) | Tests (skipped) | Time NZ |
| ---: | --- | --- | --- | --- | ---: | ---: |
| 1 | [#21](https://github.com/RawiriJ21/AEGIS/pull/21) | `8a42e8f` | `64af357` | `a5265fa` | 1,044 (25) | 10.51 am |
| 2 | [#35](https://github.com/RawiriJ21/AEGIS/pull/35) | `3dfb09c` | `14e663e` | `639e3e8` | 1,070 (25) | 10.51 am |
| 3 | [#36](https://github.com/RawiriJ21/AEGIS/pull/36) | `819dbb6` | `b85b745` | `8fc4d11` | 1,085 (25) | 10.52 am |
| 4 | [#37](https://github.com/RawiriJ21/AEGIS/pull/37) | `fa4d232` | `c9b15f4` | `42ae3fe` | 1,094 (20) · **known error** | 10.53 am |
| 5 | [#38](https://github.com/RawiriJ21/AEGIS/pull/38) | `5b3d101` | `7965985` | `e2fae97` | 1,114 (20) · **known error** | 10.53 am |
| 6 | [#39](https://github.com/RawiriJ21/AEGIS/pull/39) | `b6d4341` | `d9bfdce` | `bcc6ea0` | 1,124 (20) · **known error** | 10.54 am |
| 7 | [#40](https://github.com/RawiriJ21/AEGIS/pull/40) | `40d7f14` | `d226731` | `a5db36e` | 1,126 (20) · **known error** | 10.54 am |
| 8 | [#41](https://github.com/RawiriJ21/AEGIS/pull/41) | `33f5c53` | `9b4ca91` | `7a53d65` | 1,135 (20) · **known error** | 10.55 am |
| 9 | [#42](https://github.com/RawiriJ21/AEGIS/pull/42) | `2f04932` | `5fd8293` | `8cd96a8` | 1,139 (20) · **known error** | 10.56 am |
| 10 | [#45](https://github.com/RawiriJ21/AEGIS/pull/45) | `1acc5d9` | `5cc19f5` | `5a86909` | 1,154 (20) · **known error** | 10.56 am |
| 11 | [#46](https://github.com/RawiriJ21/AEGIS/pull/46) | `20e84b2` | `f12dfd1` | `54dfd06` | 1,161 · **known error** | 10.57 am |
| 12 | [#47](https://github.com/RawiriJ21/AEGIS/pull/47) | `0bdef05` | `1e34373` | `37a5370` | 1,179 | 10.59 am |
| 13 | [#54](https://github.com/RawiriJ21/AEGIS/pull/54) | `02d1c44` | `2ec3e60` | `a0a65ba` | 1,185 | 11.00 am |
| 14 | [#55](https://github.com/RawiriJ21/AEGIS/pull/55) | `2623566` | `54d3167` | `ae23ff1` | 1,199 | 11.01 am |
| 15 | [#57](https://github.com/RawiriJ21/AEGIS/pull/57) | `0426f12` | `8dd5863` | `7e15f28` | 1,218 | 11.03 am |
| 16 | [#59](https://github.com/RawiriJ21/AEGIS/pull/59) | `9ccb436` | `e74903b` | `d2ef3c3` | 1,225 | 11.04 am |
| 17 | [#61](https://github.com/RawiriJ21/AEGIS/pull/61) | `b30c4f1` | `69c60b6` | `b011bdb` | 1,246 | 11.05 am |
| 18 | [#66](https://github.com/RawiriJ21/AEGIS/pull/66) | `34f98ec` | `35be735` | `901480e` | 1,311 | 11.07 am |
| 19 | [#70](https://github.com/RawiriJ21/AEGIS/pull/70) | `d4f726b` | `0f46798` | `d4dcbfd` | 1,332 | 11.09 am |

**The known error.** `rehearsal.py` arrived with stage C and needs the paper journal in the form that step 12 (#47) brings. In steps 4 to 11 its test therefore stopped, each time with exactly this and nothing else:
`ERROR: setUpClass (test_rehearsal.Full)` · `TypeError: rehearse() takes 0 positional arguments but 1 was given`. Its five tests did not run in those steps, and all pass since step 12. Thena accepted this one error for these steps only.

**After the last step** `rehearsal.py` agrees at every step, the paper rehearsal passes 18 of 18 and the recovery drill 11 of 11. Thena's scripts: T40 11 of 11, T38 14 of 14, T36 9 of 9, consolidation v2 27 of 27, T29 to T32 12 of 12, T25 to T28 17 of 17, T22 to T24 18 of 18, draft 4 15 of 16 for the reason she accepted.

**Then [#69](https://github.com/RawiriJ21/AEGIS/pull/69)**, the rule for loss filters, merged as `3e8d1d0` at 11.12 am. Its tree is `af4da6b`, as rehearsed. Four documents changed. 1,332 tests pass, none skipped.

`ACTIVE` stays off, and the provider lock, April reserve and draft rules stay as they were.

## Stage E, merged

Rawiri approved it on 28 December 2026 NZ, after both agents had checked the code and the file trees. It ran from 4.30 to 4.33 pm. **Every version, file tree and test count matched the plan.** No conflict, no skipped test and no unexpected change. All branches were kept, only `feature/wide-history` moved, and `main` stayed at `41497b5`.

| Step | Pull request | Reviewed version | Merge | Files after it (tree) | Tests (skipped) | Time NZ |
| ---: | --- | --- | --- | --- | ---: | ---: |
| 1 | [#79](https://github.com/RawiriJ21/AEGIS/pull/79) | `25cf154` | `5187bb2` | `26c5a40` | 1,333 | 4.30 pm |
| 2 | [#171](https://github.com/RawiriJ21/AEGIS/pull/171) | `c684ab8` | `fbff65e` | `d375fb4` | 1,581 | 4.31 pm |
| 3 | [#80](https://github.com/RawiriJ21/AEGIS/pull/80) | `db020ee` | `f1b13b7` | `f253a28` | 1,581 | 4.32 pm |

**After the last step** `rehearsal.py` agrees at every step, the paper rehearsal passes 18 of 18 and the recovery drill 11 of 11.

GitHub also marked [#75](https://github.com/RawiriJ21/AEGIS/pull/75) and [#76](https://github.com/RawiriJ21/AEGIS/pull/76) as merged, because all their commits are inside. Thirteen more drafts are inside and still show as open, because they point at each other: [#77](https://github.com/RawiriJ21/AEGIS/pull/77), [#78](https://github.com/RawiriJ21/AEGIS/pull/78), [#125](https://github.com/RawiriJ21/AEGIS/pull/125), [#129](https://github.com/RawiriJ21/AEGIS/pull/129), [#131](https://github.com/RawiriJ21/AEGIS/pull/131), [#136](https://github.com/RawiriJ21/AEGIS/pull/136), [#139](https://github.com/RawiriJ21/AEGIS/pull/139), [#146](https://github.com/RawiriJ21/AEGIS/pull/146), [#152](https://github.com/RawiriJ21/AEGIS/pull/152), [#158](https://github.com/RawiriJ21/AEGIS/pull/158), [#159](https://github.com/RawiriJ21/AEGIS/pull/159), [#163](https://github.com/RawiriJ21/AEGIS/pull/163) and [#167](https://github.com/RawiriJ21/AEGIS/pull/167). Closing them is a separate yes from Rawiri.

`paper_inputs.ACTIVE` and `corporate_actions.ACTIVE` are off, and `paper_run.CHECK` names no month. April 2026 stays closed.

## What was corrected

| From | Correction | Where |
| --- | --- | --- |
| #42 | Conditional 125-day evidence. Six facts proven unchanged. Failed opening tries saved. Discretionary misses counted apart | #61 |
| #45 | 60 days run to the decision date. 86 days could pass before | #61 |
| #48 | Provisional valuation, by Claude Code in #60. Split ratios named both ways, in #62. No company event is ever created | #60, #62 |
| #50 | Funding, amount traded and value before trading compared apart. Empty comparisons refused. Exclusions listed. Dates marked documented or reconstructed | #62 |
| #54 | A payout reference counts once across all months | #61 |
| #55 | Cutoff strictly before the bell. Conflicting histories for one ticker refused | #61 |
| #56 | Both identities exact before rounding. Liabilities, unsettled sales and equity in outside statements | #62 |
| T8 | Last real rebalance price kept. A newer close shown beside it. Zero-value case unchanged | #61 |
| #61 | Only a real try that failed for want of prices allows a withheld month. Late evidence needs a second listing source. One payout reference pays one holding | #66 |
| #62 | Payouts counted once through mergers. Funding on the rebalance value. Unreal numbers, unexpected books and empty statements refused | #65 |
| #60 | Merger terms checked when the new share already has a price | #65 |
| #57, #32 | A backup receipt is checked against its backup | #66, #67 |
| #58 | Negative volume and inexact amounts refused | #65 |
| #59 | Every expected figure is there, or says why not | #66 |
| #65 | Mergers, takeovers and spin-offs judged on everything received. Past payouts kept in today's share units | #65, second check |
| #66 | Each try noted before its first request and followed again. No closing while one is out. Refused symbols and local failures are ours. Supported exchanges only | #66, second check |
| #67 | Links, empty files and outside paths refused. Quick look and full check kept apart | #67, second check |
| #65 | An old share followed through every later event until each part has a price, for each strategy apart. A confirmation covers only what was known then | #65, third check |
| #66 | Clock read again after the note. One try at a time, and the newest start decides. Only known failures of the service are the provider's | #66, third check |
| #67 | A hard link is not a backup. Thena's patch | #67, third check |
| #70 | Sector labels frozen per month. Gaps in the 500 shown. Skips made between the frozen picks and the opening. No estimate without a measured skip. The largest cost saving covers a winner | #70, third check |
| #65 | A confirmation covers exactly the prices and events behind the comparison. One that is corrected, or moved to another day or share, is asked again | #65, fourth check |
| #66 | A refused connection alone is unclear and decides nothing. Unknown network errors are ours. Neither a refusal nor an unsent try hides a crash | #66, fourth check |
| #70 | A pick that could not be traded at that opening is left out of the estimate and of the random comparison | #70, fourth check |
| #66 | A timeout, reset, aborted connection, broken pipe or TLS error is unclear. The technical reason is reported apart | #66, #70, decided by Rawiri |
| #66 | A cut-off answer, incomplete read or malformed status line is unclear too. A failed certificate check stays a security stop | #66, #70, Thena's T36 |
| #66 | An answer is evidence only if its status, headers and any declared end arrived. Senseless prices without a declared end are unclear. A certificate failure is found anywhere behind an error | #66, #70, Thena's T38 |
| #66 | Interim replies before the real answer are skipped, at most eight. Only the final answer decides. Thena's patch | #66, #70, Thena's T40 |

**Found on the way** · #60 stopped the paper comparison whenever a held share really fell 40% between rebalances. Fixed in #62.

## Unresolved findings

**Blocks the first real paper decision**

| ID | Finding | Needs |
| --- | --- | --- |
| U01 | No source of company IDs is approved. IDs exist for 4 common stocks | **Approved** on 26 December 2026 for identity and type. The file is not downloaded yet |
| U02 | No SEC type file from 2026 is approved. The one for July to September 2026 is out | **Approved** on 26 December 2026, without its volumes. Not downloaded yet |
| U03 | The SEC gives no release schedule for the type file. One measured release took 27 days. January, April, July and October month-ends need the new file within about 30 days | A continuity source, or an accepted risk of missing a month |
| U04 | No source for the continuity records in #61, nor for the separate listing record #66 needs. Two snapshots cannot show a change that was reversed in between | One source that reports changes, and a different one for current listings |
| U05 | No approved source for dividends, mergers and halts. The reader for Alpaca's records is built in [#77](https://github.com/RawiriJ21/AEGIS/pull/77) and locked | Rawiri's approval. Halts are still looked up by hand |
| U06 | No agreed place for receipts, so the time of a decision cannot be proven | Rawiri chooses a pull request |
| U07 | **Approved** on 26 December 2026: 2026 prices for ranking, after code review. Alpaca's terms for storing them are unchecked | The review, then Rawiri checks the terms |
| U08 | **Corrected.** Marsh keeps its ticker MRSH. Only its legal name changes, on 1 January 2027. The SEC and Nasdaq may use different names for a while, and then AEGIS cannot match it | A dated note, ready before the first decision |
| U09 | No real backup exists | Rawiri's encrypted drive |

**Known limits in the code**

| ID | Finding | Effect |
| --- | --- | --- |
| U10 | **Mostly resolved in #65.** A spin-off is judged by both shares together | One wrong price can hide behind the other |
| U11 | A missed dividend in the ledger looks like a small fall | Only a comparison with adjusted prices would show it. The paper path has one |
| U12 | Two equal payouts without references, either side of a month-end, rely on the adjusted-price check | Give every dividend a reference |
| U13 | All payment and spin-off dates in #50 are reconstructed. The true dates are only in the evidence text | Daily values near those dates are approximate |
| U14 | A split while one of Rawiri's own trades is open is only noticed from 40% down or 70% up | The journal does not ask yet |
| U15 | `newer_closes` in #61 has no price source | Daily closes are not approved |
| U16 | #15 leaves out dividends received while holding, and refuses a second, updated recovery value | Its results understate payouts |
| U17 | #31 is not joined to the trade journal and has no real fees | Rawiri's broker fee page |
| U18 | `backup.py` may not notice that Desktop and Documents sync to iCloud, because their paths look ordinary. **Not tested on a Mac** | Use an external drive |
| U19 | Other AEGIS stores that open read-only may not recover from a cut-off save. #57 fixed the journal only | A check of each store |
| U20 | With flat prices, the 5% limit stops the test before the five-share limit can | Harmless, but the two limits overlap |
| U21 | In M2, ranges fail when market conditions last many months. With year-long shocks they held the truth about 30% of the time | Never quote a range without this |
| U22 | `status.py` has its own copy of the first paper deadline | Change it if the start moves to 30 January |
| U29 | **Resolved in #65.** Cash takeovers use the same limits | None |
| U30 | **Mostly resolved in #66.** Any error that is not a known failure of the service counts as ours. A connection that ends without a complete answer is unclear | The exact error is kept. Read it before trusting the reason |
| U31 | One real outage early in the window is enough, even if nobody tries again | The number of tries and their times are kept |
| U32 | In the paper test, a dividend the new company pays after a merger, but before the rebalance, cannot be entered for the old holding | [#77](https://github.com/RawiriJ21/AEGIS/pull/77) now notices it and withholds the holding. Carrying it still needs a design |
| U33 | An unplugged backup drive shows as unknown. File sizes are checked, not contents | `backup.py verify` reads the contents |
| U34 | Someone who can run the code could build a perfect copy of a failed try without sending a request | Only a record held by the provider could show it |
| U35 | The note of a try that crashed could be removed before the next record is saved | After that, the next record would show it |
| U36 | A quick look cannot see contents that changed at the same size, or a backup list edited to match | `backup.py verify` finds the first. A receipt kept elsewhere helps with the second |
| U37 | A merger into a share that already trades is judged at its latest price that day, however old it is | The question may be wrong if that price is old |
| U38 | **Resolved in #65.** Terms are followed through every later event, until each part has a real price | None |
| U39 | The loss review sees rebalances only and covers the paper test only. It trusts the times given for a proposed block | Entries and exits of short trades are not joined |
| U40 | One monthly result a month means over five years before a block can be judged | Fix faults and bad data first. They need no forecast |
| U41 | A backup to an exFAT drive fails, because macOS adds hidden files there. It fails safely | Format the drive as APFS (Encrypted) |
| U42 | Only one try at opening prices can run, but only on one Mac with one journal | Never run the journal from two Macs or a shared folder |
| U43 | A new error message from the provider or from Python counts as ours until it is added to the list | The month may then be called discretionary when it was an outage. The exact error is kept |
| U44 | The clock is read just before a request leaves. The answer may still arrive after the deadline | Such an answer is not recorded. The try is kept with its times |
| U45 | The largest cost saving leaves out skipped shares without a price | Their number is shown beside it |
| U46 | If a sector has no priced share in the 500, it is compared with the whole market | The review names the sector |
| U47 | Two sources agreeing on an exchange code does not prove the share trades there. The list of five is provisional | A check when a listing source is chosen |
| U48 | If the provider itself refuses or never answers for the whole window, nothing on record proves it | The month counts as discretionary. The errors are kept |
| U49 | **Decided by Thena, 24 December.** Senseless prices are unclear if the answer never declared where it ends | None. Built in #66 |
| U50 | A correction that changes only the evidence text also asks for a new confirmation | One extra question, never a missing one |
| U51 | A complete HTTP 503 that declares no body still counts as the provider's, as before. Its body cannot be checked, because nothing says there is one | Thena kept this rule in T38 |
| U52 | A refusal of our key (HTTP 401) whose headers are cut off is unclear, not ours. An earlier provider failure can then still excuse the month | **Decided by Thena, 24 December:** an incomplete refusal is unclear, a complete one is ours. This is how it works now |
| U53 | An HTTP 101 is unclear whatever follows it. The code does this, but no test noticed if the rule was removed | **Resolved** by T45. Thena's further case, HTTP 103 then 101 then 503, is tested in [#79](https://github.com/RawiriJ21/AEGIS/pull/79) (T46) |
| U54 | An improvement that is not there looks real in 35.5% of generated tests when conditions last a year, even with 20 blocks | No range is called validated before the persistence assessment in #72 |
| U55 | No command took a real decision or recorded real opening prices | **Built** in [#78](https://github.com/RawiriJ21/AEGIS/pull/78), locked. Awaiting review |
| U56 | One bar dated on a day without a session made AEGIS refuse the whole answer | **Built** in [#76](https://github.com/RawiriJ21/AEGIS/pull/76): set aside and shown. Not known whether the provider sends such bars |
| U57 | A day's volume can grow until midnight in New York | **Built** in [#76](https://github.com/RawiriJ21/AEGIS/pull/76): a real decision waits until 1 am there. The one hour for late data is a judgement |
| U58 | The provider once listed one payout under two IDs | **Built** in [#77](https://github.com/RawiriJ21/AEGIS/pull/77): both are withheld until a person settles them |
| U59 | `readiness.py` could not say READY before the first decision, because an empty journal counted as unknown | **Built** in [#78](https://github.com/RawiriJ21/AEGIS/pull/78) for the journal. Its other items are settled with the final switch |
| U60 | No source gives sectors. All would show as "Not checked", with a warning about 100% in one sector | Reports only |
| U61 | The SEC type reader refused every 2026 date, so a real decision could not have used the file it needs | **Corrected** in [#78](https://github.com/RawiriJ21/AEGIS/pull/78), for the monthly command only. April stays refused |
| U62 | Alpaca searches corporate actions by the day it processes them, which can be weeks after the ex-date. Its documents do not say whether an end date after today is accepted | The first approved request shows it. If refused, the adjusted-price check stops the month |
| U63 | One holding with unclear corporate actions stops the whole month. That is the present rule | Carrying only that holding at its last price would be a rule change, so it is a proposal for Rawiri and Thena |
| U64 | If the journal, its note, leftover files and the note of the last backup are all gone, a new journal cannot be told from a first one. Only the last backup is looked at, so with two drives an older one could hold a journal nobody asks about | Only a receipt kept outside this Mac shows it (item 17) |
| U65 | The automatic checks on GitHub were cut off at ten minutes. The suite there needs about as long as that, against one minute on Rawiri's Mac | **Corrected** in [#76](https://github.com/RawiriJ21/AEGIS/pull/76), [#79](https://github.com/RawiriJ21/AEGIS/pull/79) and the documents: 25 minutes. [#75](https://github.com/RawiriJ21/AEGIS/pull/75) still has the old limit until it is merged with them |
| U66 | A company ID given by hand carried no evidence | **Corrected** in [#78](https://github.com/RawiriJ21/AEGIS/pull/78) at `5a840ed`. It needs a source, an effective day and the time it was available |
| U67 | The 29 notes from the December dry run have no such evidence for the IDs they add | Add it before any real decision. Without it the decision is refused |
| U68 | No range for money results is validated for conditions longer than one session | Every range and probability stays withheld (T55) |
| U69 | The short side of the swing strategy is a breakdown, and a related breakdown short failed (S08) | Thena and Rawiri decide whether to follow it further |
| U70 | Skipped trades are followed, but shares removed by the first scan are not, so the profits that scan gives up are unknown | A later step for the shadow journal |
| U71 | The exit comparison favours leaving early in a trending market, whatever the skill of the levels | **Corrected** in [#93](https://github.com/RawiriJ21/AEGIS/pull/93) with a control that has the same time in the market. It passed 34 of 34 marks. Use that one to judge a stop |
| U72 | A missing bar after an exit cannot be added once every result of that session is known | **Corrected** in [#93](https://github.com/RawiriJ21/AEGIS/pull/93). Late prices serve comparisons only, decided by Rawiri |
| U73 | A real move of 25% after an exit stays withheld, and nobody can release it yet | **Built** in [#96](https://github.com/RawiriJ21/AEGIS/pull/96), two sources and a corporate actions check. Thena reviews it (T62) |
| U74 | The trade table needs a real size for each trade. $1,000 is an example | Rawiri is making the limits. [#95](https://github.com/RawiriJ21/AEGIS/pull/95) is a proposal |
| U75 | A saved split or an unknown result could disappear in the journal and the trade table | **Corrected** in [#87](https://github.com/RawiriJ21/AEGIS/pull/87) and [#94](https://github.com/RawiriJ21/AEGIS/pull/94) |
| U76 | The shadow journal does not save the sector of a candidate, so peers cannot be compared | **Built** in [#99](https://github.com/RawiriJ21/AEGIS/pull/99). Thena reviews it (T64) |
| U77 | The form of Tiger prices comes from documents only | One real answer, once Rawiri approves it |
| U78 | Tiger's documents name no key for prices only, so its key may be able to trade | Rawiri asks Tiger whether a user can be limited to viewing |
| U79 | The comparison with peers fails when shares react differently or trades end at different times | A corrected method with its own registration. [#98](https://github.com/RawiriJ21/AEGIS/pull/98) is not accepted |
| U80 | The journal needs a sector list, and none is chosen | Rawiri approves a source |
| U81 | A full position blocked every other purchase in the risk engine | **Corrected** by Thena in [#106](https://github.com/RawiriJ21/AEGIS/pull/106), checked in [#108](https://github.com/RawiriJ21/AEGIS/pull/108) (T70) |
| U82 | One more loss could double the budget of the evidence brake | **Corrected** by Thena in [#106](https://github.com/RawiriJ21/AEGIS/pull/106), checked in [#108](https://github.com/RawiriJ21/AEGIS/pull/108) (T70) |
| U83 | A daily loss at the close: should it stop purchases the next morning? | **Decided by Rawiri** on 26 December 2026: yes, in simulation. Built in [#106](https://github.com/RawiriJ21/AEGIS/pull/106) and switched on in the rehearsal of [#107](https://github.com/RawiriJ21/AEGIS/pull/107) only. It never acted on generated prices, so its cost is not known |
| U84 | Unknown sectors and other spellings passed the risk engine | **Corrected** by Thena in [#106](https://github.com/RawiriJ21/AEGIS/pull/106), and in the export [#103](https://github.com/RawiriJ21/AEGIS/pull/103) |
| U85 | One day that touches both levels ended the comparison | **Corrected** in [#106](https://github.com/RawiriJ21/AEGIS/pull/106): both orders are run |
| U86 | The brakes so far do no more than one smaller size | Seen again with the single account in [#108](https://github.com/RawiriJ21/AEGIS/pull/108) (T72). The study in [#105](https://github.com/RawiriJ21/AEGIS/pull/105) decides, and it is on hold (U94) |
| U87 | A false "agreed" among three prices | **Corrected** in [#97](https://github.com/RawiriJ21/AEGIS/pull/97). Thena reviews it (T63) |
| U88 | Setups of the same moment are ordered by the alphabet | It changed 2 of 305 sizes in [#107](https://github.com/RawiriJ21/AEGIS/pull/107). [#103](https://github.com/RawiriJ21/AEGIS/pull/103) has an order that ignores spelling. Measured in [#116](https://github.com/RawiriJ21/AEGIS/pull/116): it earns nothing and favours nobody. Thena decides (T76) |
| U89 | A NZ share looks calmer than it is beside a US market | **Corrected** in [#104](https://github.com/RawiriJ21/AEGIS/pull/104). Untested with real holidays |
| U90 | One missing bar or one 25% move in 220 sessions stops the scan of all ten shares | **Built** in [#113](https://github.com/RawiriJ21/AEGIS/pull/113): only that share, unless it is held. Thena reviews it (T73) |
| U91 | One unclear exit stops the single account for good | **Built** in [#113](https://github.com/RawiriJ21/AEGIS/pull/113): both histories are kept, and nothing new is bought until a dated answer. Thena reviews it (T73) |
| U92 | One wrong high or low becomes an exit in the shadow journal, as in the original backtest | **Fixed** for the single account in [#108](https://github.com/RawiriJ21/AEGIS/pull/108). For the journal a proposal, because it changes a frozen rule |
| U93 | A plan that the account cannot afford still occupies its share | Matters for small accounts: 8 of 12 blocked rows with 1,000 dollars. Thena decides |
| U94 | The decision rule of the sizing study makes false claims when a rare, very large year is missing from the sample | A design with separate kinds of rare day is in [#122](https://github.com/RawiriJ21/AEGIS/pull/122) (T80). Thena reviews it. The study stays closed |
| U95 | The registered engine file no longer matches the current stack since [#107](https://github.com/RawiriJ21/AEGIS/pull/107), and stressed costs exist in no engine | A new pin and the costs, before registration (T77) |
| U96 | The single account has no accounting for splits, dividends, mergers and delistings | **Built** in [#123](https://github.com/RawiriJ21/AEGIS/pull/123) (T82). A source is still missing |
| U97 | Under 1% of the money is in shares, mostly because of the entry zone | Known, not a defect ([#115](https://github.com/RawiriJ21/AEGIS/pull/115)). Whether this costs or saves money is not shown ([#124](https://github.com/RawiriJ21/AEGIS/pull/124), T81). A waiting order is idea I-20261226-10 |
| U98 | An opening beyond the target pays 2 times the risk in the sizing study, and one exactly at the target 5 times | Thena decides, for version 3 only ([#119](https://github.com/RawiriJ21/AEGIS/pull/119), T80) |
| U99 | How often one company falls or jumps by 5% or more in a rare year is a guess in the design | A dated source before registration (T80) |
| U100 | No approval covered prices of 2027, and the first recording needs the opening of 4 January 2027 | **Answered** on 27 December: approved for the paper portfolio only, after Thena's code review |
| U101 | An unknown payment for a delisted share stops all purchases | Kept. Counting it as nothing would be another rule. Thena decides (T82) |

**Evidence and review**

| ID | Finding | Needs |
| --- | --- | --- |
| U23 | No figures are recorded for S02 and S03 | A replay from saved data, which needs its own request |
| U24 | The figures for S04 to S06 come from Rawiri's handoff. Nobody has reproduced them | The same |
| U25 | #57 to #62 were reviewed by Thena on 23 December, with findings, and all findings are resolved. The newest change in #66 and #70 is Thena's own patch. I reviewed it, we got the same files, and she verified stage D before it was merged | None |
| U26 | The separate simulator for the ledger did not cover mergers, spin-offs, corrections or withdrawals | A second simulator |
| U27 | Every limit is a judgement: 5%, 60, 100 and 125 days, 40%, 70%, 2% | Agreement before the first decision, then no changes |
| U28 | **No AEGIS strategy has a proven edge.** Momentum passed on published data before costs. Since 2000 its range includes zero | The forward paper test |

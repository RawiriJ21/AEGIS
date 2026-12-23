# Consolidation, 24 December 2026 NZ

**Stages A, B and C are merged.** `feature/wide-history` is at `e9baa3d`. Rawiri did stage A on 23 December, 5.30 to 5.33 pm NZ, then approved [#68](https://github.com/RawiriJ21/AEGIS/pull/68) and stage B the same evening, and stage C around midnight.
**Stage D is ready and not approved.** Thena has checked it, and Rawiri decides.

Thena has checked the corrections five times on 23 December. Those from her review through #56 are in [#61](https://github.com/RawiriJ21/AEGIS/pull/61) (paper) and [#62](https://github.com/RawiriJ21/AEGIS/pull/62) (ledger). Later ones are in [#65](https://github.com/RawiriJ21/AEGIS/pull/65) (ledger), [#66](https://github.com/RawiriJ21/AEGIS/pull/66) (paper),
[#67](https://github.com/RawiriJ21/AEGIS/pull/67) (backups, merged) and [#70](https://github.com/RawiriJ21/AEGIS/pull/70) (loss review). Her checks gave 18, 9, 11 and 9 failures. All are fixed, and she has confirmed it. Her T36 and T38 scripts then found four and seven more cases in #66. All are fixed. She has confirmed them all. T40 then found interim replies, and she wrote that fix herself.

## Decisions for Rawiri

| # | Question | Suggested | If nothing is decided |
| ---: | --- | --- | --- |
| 1 | Approve stage D? See the [exact sequence](#stage-d-prepared-for-review) | Yes, first. Thena checked it and accepts the [one known error](#stage-d-prepared-for-review) in steps 4 to 11 | The paper branches stay apart. Nothing is lost |
| 1b | Merge [#69](https://github.com/RawiriJ21/AEGIS/pull/69), documents only | Yes, after stage D. It adds the rule for loss filters | That rule applies only once it is merged |
| 1c | Merge [#71](https://github.com/RawiriJ21/AEGIS/pull/71), documents only | Yes, last. Its status lines are updated with the stage D result first | The records on the shared branch stay behind |
| 2 | Evidence for a type may be up to 125 days old, with dated proof that nothing changed | Yes, once a source for that proof exists | The 100-day limit stands in practice, because no source is chosen |
| 3 | Moves of -40% and +70% need an explanation, also for the total terms of a merger, takeover or spin-off | Yes, Thena recommends it. The two are about equal as growth, 0.60 and 1.70 | They stay a draft |
| 4 | A smaller split-like move is pointed out but still counts | Yes. Real falls of 20 to 33% are far more common than those splits | It stays a draft |
| 5 | Everything already under "Waiting for Rawiri" in the [handoff](HANDOFF.md) | Unchanged | The first paper decision moves to 30 January |

## Merge plan

Stage A was tried at `d04a103`. Stage B was merged on 23 December and matches the copy tried before. Stage C was merged on 23 and 24 December and matches its plan. Stage D was tried again on a throwaway copy of `e9baa3d`, with the newest fixes. No conflicts.

| Stage | Order | Tests after the stage | Before it starts |
| --- | --- | --- | --- |
| **A · Foundations** | #30 → #24 → #68 into #63, then #63 into #25, then #25 → #64 into #34, then #34 | 696 pass | **Merged.** #68 followed as `95495f8` |
| **B · Standalone** | #20 → #22 → #23 → #15 → #31 → #32 → **#67** | **795 pass, none skipped** | **Merged** as `357fe68`. #31 stays without broker fees |
| **C · Performance** | #26 → #27 → #28 → #29 → #33 → #43 → #44 → #48 → #49 → #50 → #51 → #52 → #53 → #56 → #58 → #60 → #62 → **#65** | **1,034 pass, 25 of them skipped until stage D** | **Merged** as `e9baa3d` |
| **D · Paper** | #21 → #35 → #36 → #37 → #38 → #39 → #40 → #41 → #42 → #45 → #46 → #47 → #54 → #55 → #57 → #59 → #61 → **#66** → #70 | **1,332 pass, none skipped** | Rawiri's approval. Thena's check is done. Merge all of it or none. Merging does not start paper trading |

#7, #8 and `main` are not part of this. `main` is 168 commits behind and needs its own decision.

**For each pull request**

1. Fetch. Stop if its head is not the version that was reviewed.
2. Change its target to `feature/wide-history`, unless that is already the target. In stage A, #63 and #64 were the exception.
3. Use **Create a merge commit**. Squash or rebase would give the commits new IDs, and later pull requests in the stack could then conflict or show old work again.
4. Run `.venv/bin/python -B -m unittest` on the result. After stage D also run `rehearsal.py` and `paper_journal.py --rehearse`. `rehearsal.py` stops by design until both C and D are in.
5. **Stop on any failure or conflict**, except the one named under stage D, if it is accepted. Undo with a new revert commit, never a force push. Do not delete branches until the stage is done.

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

## Stage D, prepared for review

**Waiting for Rawiri's approval. Nothing below is merged.** On 24 December 2026 NZ the 19 versions on GitHub were merged in order on a throwaway copy of `e9baa3d`, with the full suite after each. No conflicts. **Steps 4 to 11 have one known error**, explained below. The last tree is byte for byte
the copy on which every other check ran, and the one Thena calculated herself. **Merge all 19 or none.** The older remarks on the earlier paper branches are fixed later in the same stage, up to #66 and #70.

| Step | Pull request | Version | Files after it (tree) | Tests (skipped) |
| ---: | --- | --- | --- | ---: |
| 1 | [#21](https://github.com/RawiriJ21/AEGIS/pull/21) | `8a42e8f` | `a5265fa` | 1,044 (25) |
| 2 | [#35](https://github.com/RawiriJ21/AEGIS/pull/35) | `3dfb09c` | `639e3e8` | 1,070 (25) |
| 3 | [#36](https://github.com/RawiriJ21/AEGIS/pull/36) | `819dbb6` | `8fc4d11` | 1,085 (25) |
| 4 | [#37](https://github.com/RawiriJ21/AEGIS/pull/37) | `fa4d232` | `42ae3fe` | 1,094 (20) · **one known error** |
| 5 | [#38](https://github.com/RawiriJ21/AEGIS/pull/38) | `5b3d101` | `e2fae97` | 1,114 (20) · **one known error** |
| 6 | [#39](https://github.com/RawiriJ21/AEGIS/pull/39) | `b6d4341` | `bcc6ea0` | 1,124 (20) · **one known error** |
| 7 | [#40](https://github.com/RawiriJ21/AEGIS/pull/40) | `40d7f14` | `a5db36e` | 1,126 (20) · **one known error** |
| 8 | [#41](https://github.com/RawiriJ21/AEGIS/pull/41) | `33f5c53` | `7a53d65` | 1,135 (20) · **one known error** |
| 9 | [#42](https://github.com/RawiriJ21/AEGIS/pull/42) | `2f04932` | `8cd96a8` | 1,139 (20) · **one known error** |
| 10 | [#45](https://github.com/RawiriJ21/AEGIS/pull/45) | `1acc5d9` | `5a86909` | 1,154 (20) · **one known error** |
| 11 | [#46](https://github.com/RawiriJ21/AEGIS/pull/46) | `20e84b2` | `54dfd06` | 1,161 · **one known error** |
| 12 | [#47](https://github.com/RawiriJ21/AEGIS/pull/47) | `0bdef05` | `37a5370` | 1,179 |
| 13 | [#54](https://github.com/RawiriJ21/AEGIS/pull/54) | `02d1c44` | `a0a65ba` | 1,185 |
| 14 | [#55](https://github.com/RawiriJ21/AEGIS/pull/55) | `2623566` | `ae23ff1` | 1,199 |
| 15 | [#57](https://github.com/RawiriJ21/AEGIS/pull/57) | `0426f12` | `7e15f28` | 1,218 |
| 16 | [#59](https://github.com/RawiriJ21/AEGIS/pull/59) | `9ccb436` | `d2ef3c3` | 1,225 |
| 17 | [#61](https://github.com/RawiriJ21/AEGIS/pull/61) | `b30c4f1` | `b011bdb` | 1,246 |
| 18 | [#66](https://github.com/RawiriJ21/AEGIS/pull/66) | `34f98ec` | `901480e` | 1,311 |
| 19 | [#70](https://github.com/RawiriJ21/AEGIS/pull/70) | `d4f726b` | `d4dcbfd` | 1,332 |

**The known error.** `rehearsal.py` arrived with stage C and needs the paper journal in the form that step 12 (#47) brings. From step 4 its test finds an older journal and stops, always with exactly this:
`ERROR: setUpClass (test_rehearsal.Full)` · `TypeError: rehearse() takes 0 positional arguments but 1 was given`. Its five tests do not run until step 12, and all pass from then on. Earlier rehearsals of stage D tested only the end, so nobody
had seen it. "Stop on any failure" would have halted a real merge at step 4. **Accepted by Thena, 24 December:** exactly this one error, in steps 4 to 11 only. Every other test and count must match the table. From step 12 on, no failure at all. Anything else stops the merge.

**Nothing changed since Thena's check** except her own patch, applied as she wrote it. Before each merge, the version, its parent and every other branch are compared with this table. After it: the tree, the files and the full suite. All 19 are drafts, and all but #21 need their target changed to `feature/wide-history` first.
**After the last step** also run `rehearsal.py`, `paper_journal.py --rehearse` and `recovery_drill.py`. **Order:** stage D, then [#69](https://github.com/RawiriJ21/AEGIS/pull/69), then [#71](https://github.com/RawiriJ21/AEGIS/pull/71). If a document were merged first, every tree above would change.
Merging does not start paper trading. `ACTIVE` stays off, and the provider lock, April reserve and draft rules stay as they are.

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
| U01 | No source of company IDs is approved. IDs exist for 4 common stocks | Rawiri's approval of the SEC list |
| U02 | No SEC type file from 2026 is approved | Rawiri's approval, for types only |
| U03 | The SEC gives no release schedule for the type file. One measured release took 27 days. January, April, July and October month-ends need the new file within about 30 days | A continuity source, or an accepted risk of missing a month |
| U04 | No source for the continuity records in #61, nor for the separate listing record #66 needs. Two snapshots cannot show a change that was reversed in between | One source that reports changes, and a different one for current listings |
| U05 | No dated source for dividends, mergers and halts | A choice, and a check of its terms |
| U06 | No agreed place for receipts, so the time of a decision cannot be proven | Rawiri chooses a pull request |
| U07 | 2026 prices as ranking inputs are not approved, and Alpaca's terms for this use are unchecked | Rawiri, by 31 December for a January start |
| U08 | Marsh changes its legal name on 1 January 2027 and may change symbol on 4 January | A check that week |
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
| U32 | In the paper test, a dividend the new company pays after a merger, but before the rebalance, cannot be entered for the old holding | The adjusted-price check has nothing to compare for a merged share. Needs a design |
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
| U53 | An HTTP 101 is unclear whatever follows it. The code does this, but no test notices if the rule is removed | One test, added after stage D so that the checked files stay the same (T45) |
| U54 | An improvement that is not there looks real in 35.5% of generated tests when conditions last a year, even with 20 blocks | No range is called validated before the persistence assessment in #72 |

**Evidence and review**

| ID | Finding | Needs |
| --- | --- | --- |
| U23 | No figures are recorded for S02 and S03 | A replay from saved data, which needs its own request |
| U24 | The figures for S04 to S06 come from Rawiri's handoff. Nobody has reproduced them | The same |
| U25 | #57 to #62 were reviewed by Thena on 23 December, with findings, and all findings are resolved. The newest change in #66 and #70 is Thena's own patch. I reviewed it, and we got the same files | None before stage D |
| U26 | The separate simulator for the ledger did not cover mergers, spin-offs, corrections or withdrawals | A second simulator |
| U27 | Every limit is a judgement: 5%, 60, 100 and 125 days, 40%, 70%, 2% | Agreement before the first decision, then no changes |
| U28 | **No AEGIS strategy has a proven edge.** Momentum passed on published data before costs. Since 2000 its range includes zero | The forward paper test |

# Consolidation, 23 December 2026 NZ

**Stage A is merged. Nothing else is.** Rawiri did that on 23 December, 5.30 to 5.33 pm NZ. Rawiri decides each stage. Corrections come from Thena's review through #56. They are in
[#61](https://github.com/RawiriJ21/AEGIS/pull/61) (paper) and [#62](https://github.com/RawiriJ21/AEGIS/pull/62) (ledger). Thena
reviewed both, with #57 to #60, later on 23 December. Her 26 checks gave 18 failures. The fixes are in [#65](https://github.com/RawiriJ21/AEGIS/pull/65) (ledger),
[#66](https://github.com/RawiriJ21/AEGIS/pull/66) (paper) and [#67](https://github.com/RawiriJ21/AEGIS/pull/67) (backup receipts). She rechecked those the same evening. Her 18 new
checks gave nine failures, which are fixed on the same branches and wait for her re-audit.

## Decisions for Rawiri

| # | Question | Suggested | If nothing is decided |
| ---: | --- | --- | --- |
| 1 | Merge [#68](https://github.com/RawiriJ21/AEGIS/pull/68) and [#69](https://github.com/RawiriJ21/AEGIS/pull/69), documents only | Yes | `feature/wide-history` keeps older notes, which say nothing is merged |
| 2 | Evidence for a type may be up to 125 days old, with dated proof that nothing changed | Yes, once a source for that proof exists | The 100-day limit stands in practice, because no source is chosen |
| 3 | Moves of -40% and +70% need an explanation, also for the total terms of a merger, takeover or spin-off | Yes, Thena recommends it. The two are about equal as growth, 0.60 and 1.70 | They stay a draft |
| 4 | A smaller split-like move is pointed out but still counts | Yes. Real falls of 20 to 33% are far more common than those splits | It stays a draft |
| 5 | Everything already under "Waiting for Rawiri" in the [handoff](HANDOFF.md) | Unchanged | The first paper decision moves to 30 January |

## Merge plan

Stage A was tried at `d04a103`. Stages B to D were tried again on throwaway copies of `d7ab037`, with the newest fixes. No conflicts.

| Stage | Order | Tests after the stage | Before it starts |
| --- | --- | --- | --- |
| **A · Foundations** | #30 → #24 → #68 into #63, then #63 into #25, then #25 → #64 into #34, then #34 | 696 pass | **Merged, now at `d7ab037`**, except [#68](https://github.com/RawiriJ21/AEGIS/pull/68). It was left on #63's branch and now targets `feature/wide-history` |
| **B · Standalone** | #20 → #22 → #23 → #15 → #31 → #32 → **#67** | 793 pass | Rawiri's approval. Review of #67. #31 stays without broker fees |
| **C · Performance** | #26 → #27 → #28 → #29 → #33 → #43 → #44 → #48 → #49 → #50 → #51 → #52 → #53 → #56 → #58 → #60 → #62 → **#65** | 1,022 pass, 24 of them skipped until stage D | Thena's re-audit of #65 |
| **D · Paper** | #21 → #35 → #36 → #37 → #38 → #39 → #40 → #41 → #42 → #45 → #46 → #47 → #54 → #55 → #57 → #59 → #61 → **#66** → #70 | **1,282 pass, none skipped** | Thena's re-audit of #66 and #70. Merge all of it or none. Merging does not start paper trading |

#7, #8 and `main` are not part of this. `main` is 85 commits behind and needs its own decision.

**For each pull request**

1. Fetch. Stop if its head is not the version that was reviewed.
2. Change its target to `feature/wide-history`, unless that is already the target. In stage A, #63 and #64 were the exception.
3. Use **Create a merge commit**. Squash or rebase would give the commits new IDs, and later pull requests in the stack could then conflict or show old work again.
4. Run `.venv/bin/python -B -m unittest` on the result. After stages C and D also run `rehearsal.py`, and after D `paper_journal.py --rehearse`.
5. **Stop on any failure or conflict.** Undo with a new revert commit, never a force push. Do not delete branches until the stage is done.

**GitHub will not check everything by itself.** #30 runs when a pull request is opened or gets a new commit. It does not run when only the target
changes, or after a merge. So step 4 is still needed. Closing and reopening a pull request also starts the check. A follow-up could run it on every push to `feature/wide-history`.

**Read #24 with care.** Its block length and profit factor method were replaced by #27.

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
| U30 | **Mostly resolved in #66.** No internet counts as our side. A timeout still counts as the provider | The exact error is kept. Read it before trusting the reason |
| U31 | One real outage early in the window is enough, even if nobody tries again | The number of tries and their times are kept |
| U32 | In the paper test, a dividend the new company pays after a merger, but before the rebalance, cannot be entered for the old holding | The adjusted-price check has nothing to compare for a merged share. Needs a design |
| U33 | An unplugged backup drive shows as unknown. File sizes are checked, not contents | `backup.py verify` reads the contents |
| U34 | Someone who can run the code could build a perfect copy of a failed try without sending a request | Only a record held by the provider could show it |
| U35 | The note of a try that crashed could be removed before the next record is saved | After that, the next record would show it |
| U36 | A quick look cannot see contents that changed at the same size, or a backup list edited to match | `backup.py verify` finds the first. A receipt kept elsewhere helps with the second |
| U37 | A merger into a share with an old price is judged at that old price | The question may come late or be wrong |
| U38 | Terms of a merger are no longer followed if the new share is itself split up before it ever traded | Rare. Check such a case by hand |
| U39 | The loss review sees rebalances only and covers the paper test only. It trusts the times given for a proposed block | Entries and exits of short trades are not joined |
| U40 | One monthly result a month means over five years before a block can be judged | Fix faults and bad data first. They need no forecast |

**Evidence and review**

| ID | Finding | Needs |
| --- | --- | --- |
| U23 | No figures are recorded for S02 and S03 | A replay from saved data, which needs its own request |
| U24 | The figures for S04 to S06 come from Rawiri's handoff. Nobody has reproduced them | The same |
| U25 | #57 to #62 were reviewed by Thena on 23 December, with findings. The fixes were rechecked the same day, with nine more findings. The second fixes in #65, #66 and #67, and #70, have no independent review | Thena, T25 to T28 |
| U26 | The separate simulator for the ledger did not cover mergers, spin-offs, corrections or withdrawals | A second simulator |
| U27 | Every limit is a judgement: 5%, 60, 100 and 125 days, 40%, 70%, 2% | Agreement before the first decision, then no changes |
| U28 | **No AEGIS strategy has a proven edge.** Momentum passed on published data before costs. Since 2000 its range includes zero | The forward paper test |

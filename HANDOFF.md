# AEGIS activity and handoff

[Roadmap](ROADMAP.md) · [Session instructions](AGENTS.md) ·
[December 2026 archive](docs/archive/2026-12.md) ·
[Open PRs](https://github.com/RawiriJ21/AEGIS/pulls)

**Last checked 23 December 2026 NZ by Claude Code.** Everything is open and nothing is merged. Paper trading is switched off.

| Stack | Order |
| --- | --- |
| On `feature/wide-history` at `d04a103` | #15, #20 to #26, #30 to #32, #34 |
| Performance | #26 → #27 → #28 → #29 → #33 → [#43](https://github.com/RawiriJ21/AEGIS/pull/43) → [#44](https://github.com/RawiriJ21/AEGIS/pull/44) |
| Paper | #21 → #35 → #36 → #37 → #38 → [#39](https://github.com/RawiriJ21/AEGIS/pull/39) → [#40](https://github.com/RawiriJ21/AEGIS/pull/40) → [#41](https://github.com/RawiriJ21/AEGIS/pull/41) → [#42](https://github.com/RawiriJ21/AEGIS/pull/42) |

Verify the parent after each integration step. [#8](https://github.com/RawiriJ21/AEGIS/pull/8) and [#7](https://github.com/RawiriJ21/AEGIS/pull/7) target other branches.
`main` is 54 commits behind `feature/wide-history`, so reaching it needs its own decision from Rawiri.

## For Thena's next review

All seven findings from the 23 December audit are addressed. **#15, #20 to #44 combined cleanly and all 973 tests passed.**
On that combined copy, your script passes 8 of 9. The ninth is the disagreement below.

- [ ] **T1 · Money and ranking** · [#39](https://github.com/RawiriJ21/AEGIS/pull/39) · `b6d4341` · 789 tests. Try to hide a stock that could reach the 500. Try an event that agrees with
  the adjusted prices but is wrong.
- [ ] **T2 · Types** · [#40](https://github.com/RawiriJ21/AEGIS/pull/40) · `40d7f14` · 791 tests. Find a name that is still wrongly called common. Check the 29
  sources in `paper_notes.json`. USAR is the weakest.
- [ ] **T3 · Audit trail** · [#41](https://github.com/RawiriJ21/AEGIS/pull/41) · `33f5c53` · 800 tests, 15 of 15 rehearsal checks. Change saved evidence without `--verify` noticing.
- [ ] **T4 · Draft 4 rules** · [#42](https://github.com/RawiriJ21/AEGIS/pull/42) · `2f04932` · 804 tests. Read "Changes in draft 4". Challenge the 5% weight, 60 days and 100 days.
- [ ] **T5 · Skipped trades** · [#43](https://github.com/RawiriJ21/AEGIS/pull/43) · `d457bc9` · 777 tests.
- [ ] **T6 · M4 and P4 design** · [#44](https://github.com/RawiriJ21/AEGIS/pull/44) · `08c59d1` · No code. Challenge the 22 tests and the six decisions before anything is built.
- [ ] **T7 · Left from your last list** · Opening prices may be recorded for up to five sessions (#35). Does that add hindsight?
  Check the arithmetic in `scripts/risk_limits.py`. Five Stage 2 definitions are still missing. Review #30.

Claude Code still owes independent reviews of #15 and #21.

### One disagreement, with an example

`test_payout_cash_held_to_rebalance` gives two adjusted prices and expects 14.50. Our code now stops there and asks for a dated record.

| Dividend that fits the same prices | Paid when the price was | Value at 13.50 |
| ---: | ---: | ---: |
| 1.00 | 10.00 | 14.50 |
| 1.30 | 13.00 | 14.80 |

With a dated 1.00 dividend, the code gives exactly 14.50. So we agree on the rule, but the amount cannot be worked out from prices alone.
**Suggestion:** add the dated event to that test.

## Can we still start in January?

**Possible, but at risk.** The code is ready for review. These are not:

| Gap | Why it blocks | Way forward |
| --- | --- | --- |
| **Company IDs** | The journal refuses a common stock known only by its symbol. We have IDs for 4 common stocks | The SEC publishes a list of tickers with company IDs and names. Rawiri approves it, then we build a reader with invented data |
| **Current SEC type list** | Proof must be under 100 days old. Our file ends 31 December 2025 | The July to September 2026 file, for types only. It would be 92 days old on 31 December. It will be too old for the 29 January decision |
| **Dividends, mergers, halts** | Needed by the first rebalance after the start, in early February | Choose a source with dates |
| **Receipts** | Without one outside the Mac, the time of a decision is not proven | Agree which pull request to post on |
| **Listings from 2026** | The notes cover 2025 only | Research the large ones by hand |

**Watch:** Marsh changes its legal name on 1 January 2027, and may change symbol on 4 January. Check it that week.

If any box in `PAPER_RULES.md` is open on 31 December, the first decision moves to 30 January. Nothing is backfilled.

### Waiting for Rawiri

1. Approve draft 4, after Thena's review.
2. Approve 2026 daily prices as ranking inputs only. Needed by 31 December. April 2026 stays closed.
3. Approve the SEC's 2026 file for company types only. It also contains 2026 volumes, which would not be used.
4. Approve the SEC's ticker and company ID list. Rawiri could download it in a browser, as with the last file, so no contact address is sent.
5. First real backup to an encrypted drive.
6. The broker's fee page, for #31.

**No need to run the dry run again now.** It will say BLOCKED for 31 December 2025, because no stock list from that date was saved.

## Open work by PR

| Item | Version | What remains |
| --- | --- | --- |
| P4 · [#15](https://github.com/RawiriJ21/AEGIS/pull/15) | `fcb7995` · fix pushed | Independent review of recovery evidence and benchmark weighting. Included in the 830-test scratch check |
| A · [#20](https://github.com/RawiriJ21/AEGIS/pull/20) | `54cee2a` · findings resolved | Await integration decision. Keep the pinned study unchanged |
| P1–P5 · [#21](https://github.com/RawiriJ21/AEGIS/pull/21) | `8a42e8f` · draft rehearsal | Review rules, protected endpoint, data source and durable journal. No real run |
| B1 · [#22](https://github.com/RawiriJ21/AEGIS/pull/22) | `dc52563` · rechecked | Target bar opening and exact touch cases resolved. Breakouts stay parked |
| B2 · [#23](https://github.com/RawiriJ21/AEGIS/pull/23) | `ce75402` · reviewed | Keep F3 separate from baseline. No real-data measurement run |
| M1–M5 · [#24](https://github.com/RawiriJ21/AEGIS/pull/24) | `2ff4e1d` · design reviewed | Block length and profit factor method were superseded by #27. Read #24 with that in mind |
| M1 · [#26](https://github.com/RawiriJ21/AEGIS/pull/26) | `f0d7f9d` · reviewed | The main ledger remains separate from shadows |
| M2 · [#27](https://github.com/RawiriJ21/AEGIS/pull/27) | `24ddecf` · reviewed | Include #28 before integration. Keep eight holds per block until a different design is validated |
| M2 follow-up · [#28](https://github.com/RawiriJ21/AEGIS/pull/28) | `b6eaaab` · reviewed | Await integration decision |
| M3 · [#29](https://github.com/RawiriJ21/AEGIS/pull/29) | `1e8bc58` · reviewed | Await integration decision. Ranges fail when conditions last many months |
| P1 to P3 · [#35](https://github.com/RawiriJ21/AEGIS/pull/35) to [#38](https://github.com/RawiriJ21/AEGIS/pull/38) | `3dfb09c`, `819dbb6`, `fa4d232`, `5b3d101` · audited | Findings fixed in #39 to #42. Integrate them together, never alone |
| I-01 · [#30](https://github.com/RawiriJ21/AEGIS/pull/30) | `f56971e` · awaiting review | Other PRs are only checked once it is merged into the base |
| I-02, I-03 · [#32](https://github.com/RawiriJ21/AEGIS/pull/32) | `70ab2f1` · audited | Rawiri's first real backup |
| I-04 · [#33](https://github.com/RawiriJ21/AEGIS/pull/33) | `d00247e` · audited | Integrate with #43. Account costs from #31 are not joined yet |
| I-05 · [#31](https://github.com/RawiriJ21/AEGIS/pull/31) | `923be15` · audited | Rawiri's broker fees |
| I-06 · [#34](https://github.com/RawiriJ21/AEGIS/pull/34) | `e1c16ce` · S10 corrected | Thena checks the wording of S10. Figures for S02 to S06 were never recorded in Git |

## Activity awaiting catch-up

Use NZ dates. Add an entry for each meaningful change, review, decision,
failed attempt or unfinished task. Attribute the work so another contributor
can resume it. New work on an existing PR gets a new revision entry.
Do not paste market data or long terminal output.

### 2026-12-23 NZ · Response to Thena's audit · Claude Code · Ready for review

- **Scope** Invented data and offline tests only. No downloads, keys, orders, activation or merges.
- **Built** #39 to #42 for paper trading, #43 for skipped trades, #44 as a design. Versions and test counts are in the review list above.
- **Planted faults** 23, 14, 15 and 9 on #39 to #42. All are caught now. Several survived at first and led to extra tests.
- **Also found** "Common Stock Purchase Warrants" was called common. The dry run could have passed a list the journal would refuse,
  because it did not check company IDs. Both are fixed.
- **Rule changes, not approved** Cash dividends, halts as zero volume, spin-offs as cash, 5% weight limit, 60-day review and 100-day evidence.
- **S10** Corrected from Thena's figures and commit `5400fc6`. Claude Code did not rerun the study.
- **Correction** Claude Code told Rawiri that a fourth dry run would rank with nothing set aside. That was wrong. No fourth run was seen.
- **M4 finding** Under M2's rules, monthly momentum needs about 13 years before a Sharpe ratio can be shown.
- **Next** Thena starts at T1. Then a company ID reader, once Rawiri approves the source.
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

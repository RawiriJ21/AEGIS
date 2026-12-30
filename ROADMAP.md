# El Libro de AEGIS · Shared roadmap

**Updated 29 December 2026 NZ · US equities · 0.7.3 preview · research only**

[Activity and resume points](HANDOFF.md) · [Working agreement](AGENTS.md) ·
[Commands and product background](README.md) · [Open PRs](https://github.com/RawiriJ21/AEGIS/pulls)

AEGIS is a private, local research tool for Rawiri's Mac. Its job is to find
liquid opportunities, explain the setup and risk, and say when the evidence
is too weak to act. Rawiri makes trading decisions manually. Keep the terminal
workflow working before investing in a dashboard.

**Start here if this is your only file.** Read the handoff and working agreement
above. Fetch GitHub, check what has changed and pick a ready item. The last
verified base for this work was `feature/wide-history` at `185bd91d`. Check the
current PR targets before branching. The person who starts a task need not
finish it. Record a checkpoint before switching tasks or going offline.

## Now · one engine before more mathematics

Set by Rawiri on 28 December 2026: bring the open work together into one independently verified engine, before its mathematics grows any further.

- [x] **E · Paper trading.** Merged on 28 December 2026 NZ with Rawiri's yes: [#79](https://github.com/RawiriJ21/AEGIS/pull/79), [#171](https://github.com/RawiriJ21/AEGIS/pull/171), [#80](https://github.com/RawiriJ21/AEGIS/pull/80). `feature/wide-history` is at `f1b13b7`, 1,581 tests. Still locked and switched off
- [x] **P · Contradictory notices for a held share.** [#177](https://github.com/RawiriJ21/AEGIS/pull/177), with [#174](https://github.com/RawiriJ21/AEGIS/pull/174) inside. Checked by both agents. Merged on 29 December 2026 NZ
- [x] **F · One account and its limits.** [#178](https://github.com/RawiriJ21/AEGIS/pull/178), with [#176](https://github.com/RawiriJ21/AEGIS/pull/176) inside. Checked by both agents. Merged on 29 December 2026 NZ, `b9107ff4`
- [x] **T107 · One rename reported for two days.** Merged on 29 December 2026 NZ. [#179](https://github.com/RawiriJ21/AEGIS/pull/179), and **T108**, four tests for share classes, [#181](https://github.com/RawiriJ21/AEGIS/pull/181). **Ready for Thena**, before anything is switched on. Since then also three tests for gaps that Thena's review of twelve projects brought up, in [#179](https://github.com/RawiriJ21/AEGIS/pull/179)
- [ ] **G · Journals, trade table, mockup.** [#180](https://github.com/RawiriJ21/AEGIS/pull/180), one pull request for eight drafts, **ready for Thena**. Three corrections in [#206](https://github.com/RawiriJ21/AEGIS/pull/206), and Thena's three findings in [#212](https://github.com/RawiriJ21/AEGIS/pull/212), which she has checked. Her further corrections are in [#213](https://github.com/RawiriJ21/AEGIS/pull/213), with a small follow-up in [#215](https://github.com/RawiriJ21/AEGIS/pull/215). **Waits for her** on [#215](https://github.com/RawiriJ21/AEGIS/pull/215)
- [ ] **The three merges that are left** · T119, T123 · [#207](https://github.com/RawiriJ21/AEGIS/pull/207), everything up to H, then [#208](https://github.com/RawiriJ21/AEGIS/pull/208), the integrations, then [#211](https://github.com/RawiriJ21/AEGIS/pull/211), the forward test and the records. They hold [#180](https://github.com/RawiriJ21/AEGIS/pull/180), [#182](https://github.com/RawiriJ21/AEGIS/pull/182) to [#189](https://github.com/RawiriJ21/AEGIS/pull/189), [#191](https://github.com/RawiriJ21/AEGIS/pull/191) to [#203](https://github.com/RawiriJ21/AEGIS/pull/203), [#205](https://github.com/RawiriJ21/AEGIS/pull/205), [#206](https://github.com/RawiriJ21/AEGIS/pull/206), [#209](https://github.com/RawiriJ21/AEGIS/pull/209), [#210](https://github.com/RawiriJ21/AEGIS/pull/210) and [#212](https://github.com/RawiriJ21/AEGIS/pull/212) to [#218](https://github.com/RawiriJ21/AEGIS/pull/218). Each waits for Thena's comparison and Rawiri's yes
- [ ] **H · The account on disk.** [#123](https://github.com/RawiriJ21/AEGIS/pull/123). Then the two accounts become one, and company events and limits are each decided in one place
- [ ] **I · The two journals that only look ahead**, off. [#154](https://github.com/RawiriJ21/AEGIS/pull/154), [#153](https://github.com/RawiriJ21/AEGIS/pull/153). [#190](https://github.com/RawiriJ21/AEGIS/pull/190) holds [#153](https://github.com/RawiriJ21/AEGIS/pull/153) and everything below it, already on Step H
- [ ] **Forward swing test** · T120, T123 · inside [#211](https://github.com/RawiriJ21/AEGIS/pull/211). Built on invented data and **off**. **No start date**: counting begins when practice has passed, set by Rawiri on 30 December 2026. [Specification](docs/forward/SPECIFICATION.md), [readiness](docs/forward/READINESS.md), [blockers](docs/forward/BLOCKERS.md). It needs approvals for real data and a separate yes to start
- [ ] `main`, its own decision after H
- [ ] **Last step of consolidation · one clean repository.** Asked for by the owner on 28 December 2026 NZ. When every step above is merged, start a fresh repository with a clean history, no-reply addresses only, and "the owner" in place of a first name in the documents. Keep a list that maps old versions to new ones, and archive this repository. Not before: the reviews in progress name exact versions. It needs its own yes at that time

Kept apart: the sizing study [#147](https://github.com/RawiriJ21/AEGIS/pull/147) and the confidence research [#98](https://github.com/RawiriJ21/AEGIS/pull/98). Heads, trees and tests are in the [merge plan](docs/MERGE_PLAN.md). Merging switches nothing on.

- [x] 28 December 2026 NZ · Thena · fix/t105-last-rename-nz on #174 at 3315d787 · T105 · Withhold a ticker when its last rename notice is dismissed. Recheck before consolidation.

## The direction · put capital to work, or preserve it

Set by Rawiri on 26 December 2026. AEGIS should recognise when market conditions justify deploying capital, and when
preserving it is the better opportunity. That takes three separate capabilities. Each is built and judged on its own.

| Capability | Its question | Built, all awaiting review | Still missing |
| --- | --- | --- | --- |
| **Strategy intelligence** | Is there an opportunity? | Swing setups long and short [#88](https://github.com/RawiriJ21/AEGIS/pull/88), monthly momentum | Proof that any AEGIS trade list has an edge |
| **Risk intelligence** | How much exposure is appropriate? | Risk engine [#100](https://github.com/RawiriJ21/AEGIS/pull/100), [#101](https://github.com/RawiriJ21/AEGIS/pull/101), corrected in [#106](https://github.com/RawiriJ21/AEGIS/pull/106), checked in [#102](https://github.com/RawiriJ21/AEGIS/pull/102) and [#108](https://github.com/RawiriJ21/AEGIS/pull/108) | Proof that it does more than a smaller size. So far none does ([#108](https://github.com/RawiriJ21/AEGIS/pull/108)). Study designed in [#105](https://github.com/RawiriJ21/AEGIS/pull/105), not run |
| **Portfolio intelligence** | What does it do to everything already owned? | Portfolio lab [#104](https://github.com/RawiriJ21/AEGIS/pull/104), fictional holdings | The risk engine sees only AEGIS's own positions, not the rest of what Rawiri owns |

**Thena built a first version of the decision that joins them** in [#107](https://github.com/RawiriJ21/AEGIS/pull/107): reserve, hold only, stay in cash or paused, on generated prices. It is checked in [#108](https://github.com/RawiriJ21/AEGIS/pull/108) (I-20261226-08). Rules for it:

- Preserving capital is a choice with a reason and a result, never a blank day. What it avoided and what it gave up are both counted.
- Cash needs its own return. The risk engine counts it as zero, so preserving capital cannot yet be compared fairly.
- Market conditions last for months, so years of days hold only a few separate tests. S17 shows how easily that fools us.
  Until a method passes, AEGIS describes conditions and records its choice. It does not claim to recognise a good time.

## What finished means

Set by Rawiri on 27 December 2026: credible, able to earn real profits and to avoid big losses. Not perfect, and not so careful that only minimal profit is left. No fixed deadline.

| Part of version 1.0 | Done when | State |
| --- | --- | --- |
| **A core that earns** | Monthly momentum runs forward on paper, after costs, beside all 500 | Code written, waits for review and merges |
| **A brake against big falls** | Rawiri has chosen how much money goes into the core, and one account keeps to it | A trend brake **failed** once and for all ([#126](https://github.com/RawiriJ21/AEGIS/pull/126), S20). **A steadier one passed** all five marks on three unseen regions ([#127](https://github.com/RawiriJ21/AEGIS/pull/127), S21). Stress-tested in [#132](https://github.com/RawiriJ21/AEGIS/pull/132). A second paper portfolio is prepared and off in [#140](https://github.com/RawiriJ21/AEGIS/pull/140) (T91), first trades 1 June 2027 at the earliest. [Proposal](docs/BRAKE_PAPER_PROPOSAL.md) for a second paper portfolio, not approved. How much to hold, 40, 55 or 70%, beside the moving part: designed in [#156](https://github.com/RawiriJ21/AEGIS/pull/156) (T96), not run. Until then the amount held is the protection |
| **A swing part that earns its place** | About 950 refused setups are followed, and its trades beat their peers after costs | No edge shown. It stays small until then. A second breakout engine is built and unproven ([#133](https://github.com/RawiriJ21/AEGIS/pull/133)). A journal that only looks ahead is prepared and off in [#144](https://github.com/RawiriJ21/AEGIS/pull/144) (T93) |
| **One account** | Core, swing and cash share one set of limits and one ledger | Built with invented data in [#128](https://github.com/RawiriJ21/AEGIS/pull/128) (T86). Splits, dividends, mergers and delistings of the core in [#130](https://github.com/RawiriJ21/AEGIS/pull/130) (T87). Those events for swing shares in [#142](https://github.com/RawiriJ21/AEGIS/pull/142). Limits for the whole account are a proposal in [#141](https://github.com/RawiriJ21/AEGIS/pull/141) (T90), and they do little more than holding less |
| **Honest books** | Every trade, dividend and correction adds up twice | Built, waits for review |
| **A daily screen** | Active, completed and possible trades in NZ time, with reasons, and a journal by date | Prototype with invented data |
| **Real prices** | One approved source that is checked against a second | Not connected |

Orders are placed by Rawiri by hand. No part is called ready because it earned money for a few months.

## After consolidation · what twelve open projects suggest

Thena reviewed twelve public projects on 28 December 2026 NZ, and Claude checked the sources. **On the same day Thena asked for all of it to be built now, in drafts, for her review.** Nothing is installed, copied, merged or switched on. [Exact versions, coverage and what is not finished](docs/INTEGRATIONS_2026-12-28.md).

- [ ] **T109** · Facts from different sources, and a second document for a held share · [#183](https://github.com/RawiriJ21/AEGIS/pull/183). Corrected by Thena in [#191](https://github.com/RawiriJ21/AEGIS/pull/191), checked by Claude
- [ ] **T110** · Two calculations of one account, and each cost once · [#184](https://github.com/RawiriJ21/AEGIS/pull/184). Corrected by Thena in [#192](https://github.com/RawiriJ21/AEGIS/pull/192), checked by Claude. **Next after it:** the core moves into the practice account
- [ ] **T111** · One main reason, all the others, and what each refusal cost · [#185](https://github.com/RawiriJ21/AEGIS/pull/185). Corrected by Thena in [#193](https://github.com/RawiriJ21/AEGIS/pull/193), checked by Claude
- [ ] **T112** · Fair comparisons, and periods that add up · [#186](https://github.com/RawiriJ21/AEGIS/pull/186). Corrected by Thena in [#194](https://github.com/RawiriJ21/AEGIS/pull/194), checked by Claude
- [ ] **T113** · Company evidence, editions that never change, and the long-term card · [#187](https://github.com/RawiriJ21/AEGIS/pull/187). Corrected by Thena in [#195](https://github.com/RawiriJ21/AEGIS/pull/195), checked by Claude
- [ ] **T114** · Breakouts on the current engine, and splits carried through an open trade · [#190](https://github.com/RawiriJ21/AEGIS/pull/190). Awaiting Thena
- [ ] **T115** · A pass mark for breakouts, proposed · [#190](https://github.com/RawiriJ21/AEGIS/pull/190). Not registered. A journal alone needs about five years even for a large edge. The owner decides later between old prices that include companies that disappeared, and leaving breakouts parked
- [ ] **T116** · The integrations tested again · [#196](https://github.com/RawiriJ21/AEGIS/pull/196) joins her corrections, [#197](https://github.com/RawiriJ21/AEGIS/pull/197) closes eight more gaps. 2,498 tests. [Result](docs/INTEGRATIONS_RETEST_2026-12-29.md). Checked by Thena, who found six defects left
- [ ] **T117** · Those six, and the two symbol cases · [#198](https://github.com/RawiriJ21/AEGIS/pull/198) · 2,505 tests. Checked by Thena, who found outdated words that were still verified
- [ ] **T118** · Never verify outdated words, and hold back one bad key alone · [#199](https://github.com/RawiriJ21/AEGIS/pull/199) · 2,514 tests. Awaiting Thena
- [ ] All five together · [#188](https://github.com/RawiriJ21/AEGIS/pull/188) · 2,455 tests. After T118 both look at the whole engine again

| Area | Capability | Done when | From | Builds on |
| --- | --- | --- | --- | --- |
| **Market** | One form for every price source. Reading an answer and giving it meaning stay apart | Two sources in different formats give the same facts and stay two records. A missing ID stays open | OpenBB | R3, I-20261226-04 |
| **Market** | News facts apart from tone | Tests show the right company, event and time. Tone never moves an entry, a stop or a probability | FinGPT | R3 |
| **Strategy** | What was seen, apart from what was earned | A setup without a fill shows its later price move, never a profit | TradingAgents | M3, I-20261226-02 |
| **Strategy** | A refused setup keeps its first reason and all others | It counts once, with the loss avoided or the profit missed | OpenAlice | M3, I-20261223-05 |
| **Risk** | A missing check refuses | Without a required answer nothing new is bought. Valuing and correcting go on | OpenAlice | R1 |
| **Risk** | Every cost once on each side | Spread or slippage already in a price is never charged again. Fees and funding stay apart | AI Hedge Fund | P4, R1 |
| **Portfolio** | A difference is shown, never repaired | Both records stay. A missing line never becomes a sale | NOFX | R6, R7 |
| **Portfolio** | Replay from any evening | An interrupted account ends exactly like one that was not | FinRL | R1, Step H |
| **Investment** | A company card with the case against it | Dated filing, cash, debt, dilution, value, the strongest contrary fact and what would change the view. "Not enough evidence" is an answer. Apart from swing rankings | AI Berkshire | R3, R7 |
| **Investment** | One dated evidence record for the morning and evening brief | Every line has its source and time. A later correction leaves the old edition as it was | FinRobot | R4, I-20261223-04 |
| **Performance** | No loss lost between two periods | Every change belongs to exactly one period. The first fall counts from the opening capital, and a missing day is never zero | Vibe-Trading | M4 |
| **Performance** | Only like with like | Same start money, dates, evidence and costs, or no comparison. A passed test is not an investment result | AI-Trader | M3, M4 |

**Not taken over:** learning agents, automatic liquidation or repair, new impact formulas, a five-day comparison with SPY in place of all 500, resampling as proof of an edge, and Reverse API Engineer as a whole. AEGIS uses permitted interfaces and exported files, never private website traffic. OpenAlice and NOFX are AGPL-3.0, so no code from them. What is already covered is in the [reply to Thena](docs/THENA_AUDIT_2026-12-28d.md).

## Where to resume

**The [merge plan](docs/MERGE_PLAN.md) of 28 December 2026 comes first.** It replaces the order in the older [sorted list](docs/DRAFTS_SORTED.md), which still shows what is inside what.

| Order | Work | Next action | Evidence for checking it off |
| --- | --- | --- | --- |
| **Now** | Paper trading, approvals and sources | **One review for all of it: [the pack](docs/THENA_PAPER_PACK.md)**, up to [#171](https://github.com/RawiriJ21/AEGIS/pull/171) (T101, on T97 and T95, which company it is at the open, with a new request plan). Two choices for Rawiri come with it. Before: Thena reviews [#76](https://github.com/RawiriJ21/AEGIS/pull/76), [#77](https://github.com/RawiriJ21/AEGIS/pull/77), [#78](https://github.com/RawiriJ21/AEGIS/pull/78) and [#79](https://github.com/RawiriJ21/AEGIS/pull/79). The code is written, tested with invented data and locked. Permissions and the check with real inputs are in the [readiness checklist](PAPER_READINESS.md). No fixed start date | Its final check is complete, then a separate change switches it on |
| Done | Consolidation | Stages A to [D](CONSOLIDATION.md#stage-d-merged) and the rule for loss filters are merged, and so is the test for HTTP 101 ([#74](https://github.com/RawiriJ21/AEGIS/pull/74)) | 1,333 tests pass, none skipped |
| Done | Integrated synthetic rehearsal | Built in [#53](https://github.com/RawiriJ21/AEGIS/pull/53) and merged. Thena ran it herself | It runs from ranking to NZD report and stops at the first mismatch |
| Second | Designs for later | Thena reviews the broker plan in [#73](https://github.com/RawiriJ21/AEGIS/pull/73) (T44) | Nothing is built before Rawiri approves it |
| **Now** | Research · shadow journal, swing adapter, confidence, joined audit, trade table | Thena reviews T51 to T104 in the [handoff](HANDOFF.md#for-thenas-next-review). Invented data only | Her own checks agree, then Rawiri decides about merging |
| **Now** | R1e · One account that recovers and is saved | Built with invented data in [#113](https://github.com/RawiriJ21/AEGIS/pull/113) and [#114](https://github.com/RawiriJ21/AEGIS/pull/114), reviewed by Thena. Safer saving in [#121](https://github.com/RawiriJ21/AEGIS/pull/121) (T79), splits, dividends, mergers and delistings in [#123](https://github.com/RawiriJ21/AEGIS/pull/123) (T82). Both wait for her. Missing: a source | Her own checks agree. Joining other strategies is a later step |
| **Now** | R1 · Sizing study | **On hold.** Its decision rule fails for rare large years ([#117](https://github.com/RawiriJ21/AEGIS/pull/117), T77). A design that treats them apart is in [#122](https://github.com/RawiriJ21/AEGIS/pull/122) (T80), corrected in [#134](https://github.com/RawiriJ21/AEGIS/pull/134) and [#145](https://github.com/RawiriJ21/AEGIS/pull/145). It still lacks a source for falls of single companies. Thena reviews it | The recorded calibration passes, then the study is registered and runs once |
| **Now** | R1a to R1d · Risk engine and single account | Her corrections in [#106](https://github.com/RawiriJ21/AEGIS/pull/106) and account in [#107](https://github.com/RawiriJ21/AEGIS/pull/107) are checked in [#108](https://github.com/RawiriJ21/AEGIS/pull/108). Thena reviewed that and corrected three points in [#109](https://github.com/RawiriJ21/AEGIS/pull/109), [#110](https://github.com/RawiriJ21/AEGIS/pull/110) and [#111](https://github.com/RawiriJ21/AEGIS/pull/111). I checked them, and one gap is closed in [#112](https://github.com/RawiriJ21/AEGIS/pull/112) | Both calculations agree, done |
| Third | M4 and P4 · Ledger and returns | Thena reviews [#48](https://github.com/RawiriJ21/AEGIS/pull/48) to [#52](https://github.com/RawiriJ21/AEGIS/pull/52), then [#56](https://github.com/RawiriJ21/AEGIS/pull/56), [#58](https://github.com/RawiriJ21/AEGIS/pull/58) and [#60](https://github.com/RawiriJ21/AEGIS/pull/60) | Her own checks agree with the second calculation |

An open box is unfinished. Tick a build item only after its acceptance check
passes and link the evidence in the handoff. A checked review or rehearsal
says nothing about deployment. Record merges and real activation separately.
Mark paused or blocked work explicitly. Move the next action up as work lands.

## Evidence already available

- [x] **Core** · Daily and weekly indicators, liquidity screening, swing longs
  and shorts, historical replay, holdings, briefs, news and SEC context exist.
  See [README.md](README.md) for inputs, limits and optional commands.
- [x] **Discovery** · Entry timing, risk, participation, tech concentration,
  coverage, matched comparisons and relative strength have been inspected.
  Findings are exploratory. Do not keep varying filters on those dates.
- [x] **Regimes and pairs** · Daily channel controls and pairs research exist.
  Eligible pair trades concentrated in rising markets. Falling-market results
  do not establish resilience. Keep these as diagnostics.
- [x] **Portfolio risk** · A [synthetic risk audit](PORTFOLIO_RISK.md) measures
  concentration and correlation. A real marked portfolio is still pending.
- [x] **Step A** · [Published momentum comparison](https://github.com/RawiriJ21/AEGIS/pull/20)
  passed the frozen historical criteria. Annualised simple gross difference
  was +6.46% over 1927–2025. The range since 2000 includes zero. No evidence
  yet that AEGIS earns that result after costs. Do not repeat Step A.
- [x] **Step B feasibility** · [Historical pilot](WIDE_SAMPLE.md) and
  [SEC universe reconstruction](UNIVERSE_FEASIBILITY.md) are **paused**.
  Nine years lacked power for the expected edge. Historical identity and
  membership remain unresolved. No bulk download.
- [x] **Step C rehearsal** · Two synthetic monthly decisions and opening marks
  in [#21](https://github.com/RawiriJ21/AEGIS/pull/21). Rawiri selected the
  top 100 versus all 500. No real ranking, scheduler or broker connection.

## M · Measure every strategy consistently

[Performance proposal](https://github.com/RawiriJ21/AEGIS/pull/24/files) ·
[Engineering review](https://github.com/RawiriJ21/AEGIS/pull/24#pullrequestreview-6455603687)

**Scope on 22 December 2026** · Rawiri requested M3 after review of M1 and M2.
Generated inputs only. Review order is [#26](https://github.com/RawiriJ21/AEGIS/pull/26) → [#27](https://github.com/RawiriJ21/AEGIS/pull/27) → [#28](https://github.com/RawiriJ21/AEGIS/pull/28) → [#29](https://github.com/RawiriJ21/AEGIS/pull/29).
Boxes track implementation and testing. Check GitHub for merge status.
M4 is designed in [#44](https://github.com/RawiriJ21/AEGIS/pull/44) and partly built in [#49](https://github.com/RawiriJ21/AEGIS/pull/49). Keep real inputs outside this scope.

- [x] **M1 · Decisions and payoffs.** Built in [#26](https://github.com/RawiriJ21/AEGIS/pull/26). Reviewed at `f0d7f9d`. Freeze decision facts with a stable
  candidate ID, rule, evidence stage, US decision time, instrument, side and
  regime definition. Append later outcomes without rewriting a decision.
  Reconcile one row per candidate. Separate traded, abstained, no entry,
  unknown and capacity. Reject duplicate or conflicting IDs. Keep inspected,
  reserve and forward evidence separate. Report longs and shorts first.
  - [x] Use net basis points of entry value, equal weight per scored US date
    and equal weights within date. Show per-trade results too. Account for
    empty dates, flats and unknowns. State when a bound cannot be justified.
  - [x] Report expectancy, average gain and loss, profit factor, non-flat
    win rate beside break-even, cost sensitivity and counts. Preserve the
    same trades under baseline, doubled baseline, one-cent spread stress
    and doubled stress. Never use a win-rate target to select a rule.
  - [x] Validate the #24 example. Date means are +11.67 and +1.67 bp at
    normal and doubled costs. Trade means are +6.50 and −3.50 bp. Test
    empty, all-flat, all-win, all-loss, mirrored and unknown cases. Verify
    output against a second calculation and leave existing reports intact.
- [x] **M2 · Uncertainty.** Built in [#27](https://github.com/RawiriJ21/AEGIS/pull/27). Reviewed at `24ddecf`. Apply the guards in [#28](https://github.com/RawiriJ21/AEGIS/pull/28) before integration. Fix the calendar anchor and block length in
  advance. Start with 20 scheduled sessions and specify longer blocks for
  longer holds. Preserve the date-weighted estimate when block occupancy
  differs. Withhold expectancy intervals below eight occupied blocks. Keep
  empty blocks in resampling and require at least 20 blocks for bootstrap
  intervals. Predeclare synthetic seeds, repetitions and dependence cases.
  Verify 93–97% empirical coverage for nominal 95% intervals before use.
  - Settled by the checks · Blocks are the longer of 20 sessions and eight times
    the longest hold. The error leaves out one block at a time. Profit factor uses
    a studentised bootstrap, since plain percentiles were too narrow.
  - Known limit · Conditions that persist for many months break the ranges.
    With generated year-long shocks they held the truth about 30% of the time.
- [x] **M3 · Abstention and regimes.** Built offline in [#29](https://github.com/RawiriJ21/AEGIS/pull/29). Reviewed at `1e8bc58`. Count losses avoided and wins missed
  together. Compare with random skips matched by date and side. Track capacity
  separately. The primary label is `spy.sma200_slope.v1`.
  Set any intraday definition before a new test. Compare states directly.
  - Known shadow fills stay apart from real outcomes. Match within US date
    and side, then weight dates equally. Only complete groups with a taken
    control enter the matched comparison.
  - The 18 synthetic cases passed under independent blocks. No real-data
    conclusion follows. See [M3 notes](https://github.com/RawiriJ21/AEGIS/blob/1e8bc589c67355bb03c7337eb65b8d1abfa028fb/ABSTENTION.md).
- [ ] **M4 · Book measures.** Require daily marks, cash flows, sizing and
  overlapping positions. Report peak-to-trough drawdown, losing runs and
  risk-adjusted returns. Review a dated one-month Treasury bill cash series
  and its conversion first. Do not infer daily drawdown from monthly marks.
  Design in [#44](https://github.com/RawiriJ21/AEGIS/pull/44). Returns, falls, turnover and paired gaps are built with invented data in [#49](https://github.com/RawiriJ21/AEGIS/pull/49),
  NZD and stress cases in [#51](https://github.com/RawiriJ21/AEGIS/pull/51). A statement that explains every change in value is in [#56](https://github.com/RawiriJ21/AEGIS/pull/56). **Still needed:** ratios, and approval of any real daily prices.
  Monthly momentum would need about 13 years before a Sharpe ratio can be shown.
- [ ] **M6 · Shadow journal.** Save every opportunity before its outcome, also the rejected ones and empty days. Built with
  invented data in [#87](https://github.com/RawiriJ21/AEGIS/pull/87) (T53), on top of Thena's [#82](https://github.com/RawiriJ21/AEGIS/pull/82). The first adapter, daily swing long and short, is in
  [#88](https://github.com/RawiriJ21/AEGIS/pull/88) (T54). [#92](https://github.com/RawiriJ21/AEGIS/pull/92) (T58) reports skipped trades, downside and exits on the same frozen trades, with Thena's [#83](https://github.com/RawiriJ21/AEGIS/pull/83) and [#84](https://github.com/RawiriJ21/AEGIS/pull/84)
  and my corrections in [#90](https://github.com/RawiriJ21/AEGIS/pull/90) and [#91](https://github.com/RawiriJ21/AEGIS/pull/91). A fair control for exits is in [#93](https://github.com/RawiriJ21/AEGIS/pull/93) (T59). **Still needed:** review, two complete books for an exact comparison, and approval of any real prices.
- [ ] **M5 · Calibration.** Wait for frozen forward forecasts with an event,
  horizon and earlier training cutoff. Check reliability and Brier skill
  against the training base rate. Require a valid interval before displaying
  calibrated probabilities. Until then report “No calibrated probability”.
  A research score ranks candidates. The suggested 92 and 79 figures are
  aspirations only.
  - **Design proposed** in [#72](https://github.com/RawiriJ21/AEGIS/pull/72), asked for by Rawiri on 23 December 2026. Thena reviewed
    it on 24 December (T37) and accepts its five recommendations, subject to coverage. She reproduced the corrected counts and coverage (T41). Steps 1 to 3 are built with generated data (T55). No model is trained.
  - **Eight blocks are needed but not enough.** With year-long conditions, 35.5% of generated tests saw an
    improvement that was not there. The registered persistence assessment ran once on 26 December and **failed for
    money results**: no range is validated for conditions longer than one session. The same-day ranking passed up to 252 (T55).
  - **Decided by Thena, 24 December 2026:** a predictive loss filter needs the whole validated range of net
    expected value above zero, and a positive benefit over no filter after costs and winners given up.
  - Setup quality, probability and expected value stay apart. Withholding a
    probability never blocks a trade. No new cut-offs are proposed.
  - Required: a positive paired Brier improvement, a valid base for any ratio, forecasts that
    cannot change after they are saved, same-day comparisons with real variation, expiry and
    withdrawal fixed in advance, and positive net expected value before any filter.
  - The paired improvement passes its coverage check, except when shocks last a year.
    The ratio is still to be checked. Long holds fail for money results.
  - Monthly momentum would need over 11 years to train and test. A first
    calibration needs short holds and many candidates.

## P · Start a forward paper journal safely

- [ ] **T97 · Review of the opening conflicts** · fix/review-158 on #158. Four refusals that were too strict, three gaps, one of them booked half the value of a holding. Awaiting Thena.
- [ ] T95 · Opening identity conflicts on #152. Independently check same-day forks, merger aliases and chain continuity before plan 2 approval. See fix/review-152-nz.

- [ ] **T92 · No purchase at one price and saved at another** · fix/spin-pick on fix/review-131-nz. A rare spin-off case in draft 4. Awaiting independent review.
- [ ] **T83 · Check the complete loss of the holding list** · fix/review-131-nz on #131. Awaiting independent review.

- [ ] **T83 · Validate held dates before requests** · fix/review-125-nz on #125. Reviewed by Claude on 27 December, no defect found. One gap closed in fix/held-marks, which waits for Thena.

- [ ] **P1 · Freeze the specification.** Record Rawiri's decision on the
  eligible universe, tie rules, verified source, timing, cost assumptions,
  missed sessions, evidence policy and start date. Proposed ranking uses
  adjusted closes T−252 and T−21 after selecting the liquid 500 by median
  60-session raw dollar volume and a $5 latest close. Rebalance the equal
  weight top 100 and equal weight 500 at the next regular open.
  Draft 3 is in [#35](https://github.com/RawiriJ21/AEGIS/pull/35). It covers takeovers, halts, new listings and
  missed months. Draft 4 answers Thena's audit in [#42](https://github.com/RawiriJ21/AEGIS/pull/42), with her later findings fixed in [#45](https://github.com/RawiriJ21/AEGIS/pull/45), [#61](https://github.com/RawiriJ21/AEGIS/pull/61) and [#66](https://github.com/RawiriJ21/AEGIS/pull/66). Draft 4 is approved. **No fixed
  start**, set by Rawiri on 30 December 2026: the first decision is at the first
  month-end at which every check has passed. `paper_run.py --start` already takes it.
- [ ] **P2 · Dated inputs.** Preserve roster provenance, stable share-class
  IDs, exclusions, timestamps and corporate actions. Test incomplete feeds,
  renamed symbols and duplicates. Restrict reads to required sessions and
  reject forbidden dates before any network or file access. Built in [#36](https://github.com/RawiriJ21/AEGIS/pull/36) with
  the provider locked. Types now need dated proof ([#40](https://github.com/RawiriJ21/AEGIS/pull/40)). An offline company ID reader is in [#47](https://github.com/RawiriJ21/AEGIS/pull/47). Dated evidence rules are in [#54](https://github.com/RawiriJ21/AEGIS/pull/54) and a coverage report in [#55](https://github.com/RawiriJ21/AEGIS/pull/55). **Still needed:** the SEC's real ID and type lists, and a source for corporate actions.
- [ ] **P3 · Durable journal.** Store immutable decisions privately before
  opening marks, check time again at commit, reject duplicate writers and
  test restart, backup and recovery. Version the read-only export for M1.
  Keep journal writes in the paper component. Anyone may maintain either side.
  Built in [#37](https://github.com/RawiriJ21/AEGIS/pull/37). Audit trail and deadlines strengthened in [#41](https://github.com/RawiriJ21/AEGIS/pull/41). A readiness report, recovery drill and repair for a cut-off save are in [#57](https://github.com/RawiriJ21/AEGIS/pull/57).
- [ ] **P4 · Accounting.** Reconcile cash, splits, dividends, mergers, missing
  opens, halted names and exits including dropped holdings. Review [#15](https://github.com/RawiriJ21/AEGIS/pull/15)
  for dated recovery assumptions. Never treat a scenario as settled cash.
  Reconcile actual turnover, funding and doubled costs with both portfolios.
  Check sector and issuer concentration before reporting.
  Paper cash, mergers and halts are fixed in [#39](https://github.com/RawiriJ21/AEGIS/pull/39). Spin-offs no longer create cash ([#46](https://github.com/RawiriJ21/AEGIS/pull/46)).
  The account ledger is in [#48](https://github.com/RawiriJ21/AEGIS/pull/48), and [#50](https://github.com/RawiriJ21/AEGIS/pull/50) uses it to work out the paper test a second time.
  Price moves that no event explains are questioned in [#60](https://github.com/RawiriJ21/AEGIS/pull/60). Funding, turnover and whole statements are checked separately in [#62](https://github.com/RawiriJ21/AEGIS/pull/62). Repeated payouts and the terms of mergers, takeovers and spin-offs are checked in [#65](https://github.com/RawiriJ21/AEGIS/pull/65). [#70](https://github.com/RawiriJ21/AEGIS/pull/70) explains where a result came from.
- [ ] **P5 · Activate only after approval.** Complete an end-to-end offline
  rehearsal. Record the frozen version and Rawiri's permitted inputs. The
  first decision is at the first month-end after that. A missed one moves to the
  next month-end. Never backfill.
- [ ] **P6 · Observe.** Preserve intended trades before each open, then record
  simulated marks, costs, net benchmark difference, exceptions and abstentions.
  Keep operational errors separate from trading outcomes. Review behaviour in
  rising, mixed and falling markets without tuning on the observation period.

**Protected data** · No new 2026 market data access or performance calculation
for this work. Rawiri must authorise the final daily ranking inputs before
activation. The 30 April 2027 decision needs the 29 April 2026 close. The draft
blocks it and later records depend on that missing month. Resolve the daily
endpoint policy explicitly before activation. Keep the April 2026 intraday
reserve closed independently. Do not share credentials or vendor archives.

## B · Breakouts and related research

**Parked for performance testing.** Offline measurement repairs can proceed.

- [x] **B1** · Opening-print retest corrected in #22 at `dc52563`. Mirrored recheck passed. Preserve
  the distinction between already inside, a retest while open and an
  ambiguous exit bar. Keep generated frequencies labelled synthetic.
- [x] **B2** · Reviewed [#23](https://github.com/RawiriJ21/AEGIS/pull/23).
  F2 applies a one-cent spread stress per leg. F3 distinguishes certain
  pre-entry cancellations in the optional report. Preserve the baseline.
- [ ] **B3** · Before reopening, resolve F1 sub-cent precision, F4 tiny
  reversal risk and F5 EMA warm-up. Document the missing pre-open interval,
  time-aligned SPY, quotes, size, costs, halts and short availability.
  Rules are proposed in [B3_PROPOSAL.md](B3_PROPOSAL.md). Built into a second engine in [#133](https://github.com/RawiriJ21/AEGIS/pull/133)
  (T89), invented prices only. Halts, quotes and short availability are still missing.
- [ ] **B4** · Require a reason to expect an edge beyond costs, adequate
  independent dates, a predeclared rule, coverage checks and feasibility
  under the [audit criteria](https://github.com/RawiriJ21/AEGIS/pull/22/files).
  Keep the reserve closed until specifically released. A new rule gets a new ID.

- [ ] 28 December 2026 NZ · Thena · fix/f-issuer-overlap-nz on #176 at 5dd3f2eb · Step F · Count multiple share classes against one simulated company limit. Recheck before consolidation.

## Later milestones and new ideas

- [ ] **R1** · Started with invented data in [#52](https://github.com/RawiriJ21/AEGIS/pull/52) and [#53](https://github.com/RawiriJ21/AEGIS/pull/53). Combine holdings and cash into one simulated account. Specify
  simultaneous signals, position limits, daily loss limits, correlated exposure,
  USD/NZD reporting and how idle days are handled. Reconcile to daily marks.
  Exposure, concentration, stress and a draft position size are in [#58](https://github.com/RawiriJ21/AEGIS/pull/58). The limits need Rawiri's decision.
- [ ] **R2** · Revisit swing, pairs and spread research when independent
  samples can answer the question. Model both legs, borrow and funding.
  Investigate carry separately with its own instruments and costs.
- [ ] **R3** · Expand liquidity, fundamentals and investment research with
  dated filings, source evidence, valuation, dilution and cash generation.
  Track feed interruptions and stale data before live observation.
- [ ] **R4** · Once engine outputs are stable, build a private local dashboard,
  alerts and daily briefs that reconcile to the terminal. Keep execution manual.
  A read-only prototype with invented data is in [#59](https://github.com/RawiriJ21/AEGIS/pull/59). The trade table Rawiri asked for is in [#94](https://github.com/RawiriJ21/AEGIS/pull/94), also with invented data.
- [ ] **R5** · Consider options, FX and crypto only after US equities have a
  reliable paper workflow. Each market needs separate data, costs and controls.
- [ ] **R6 · Brokers, later.** Plan in [#73](https://github.com/RawiriJ21/AEGIS/pull/73) for Alpaca, IBKR and CMC. Nothing is built or
  connected. Order of work: record formats and checks with invented data, statement files,
  read-only sync, fill reconciliation, then order tickets that Rawiri places in the broker's app.
  Brokers in Thena's order: Alpaca practice account, IBKR reconciliation, then a separate CMC
  CFD model. An unexplained difference blocks the whole account, and AEGIS never sells holdings by itself.
  Costs, conversion, funding and slippage stay apart for each broker. Every order needs
  its own approval by a person. Real orders are not planned.
  Added by Thena on 24 December 2026 (T42): evidence for every link between a trade placed by hand and
  its recommendation, replacement tickets under one intention, and no unexpected or unknown permission.
- [ ] **R7 · Long-term portfolio.** Use exported Sharesies and Tiger files for value, mix,
  currency, dividends and fees. Never trade there, and never mix them with strategy results.

### Standing review rule for M3

Apply the [loss filter review](AGENTS.md#review-every-proposed-loss-filter) to every proposed filter, across all strategies. Compare avoided losses and missed gains on the same opportunities after costs.

### Rawiri's idea inbox

Copy the line below with a new ID. Capture the idea in Rawiri's terms and
keep its status visible. When promoted, link the task and carry its ID into
the handoff. Preserve the original decision if it is deferred or declined.

```md
- [ ] I-YYYYMMDD-01 · Request · Why it matters · Acceptance check · Dependencies · Proposed / approved / deferred · Related task or PR
```

**Asked by Rawiri, 23 December 2026.** Numbers 01 to 04 came with [#69](https://github.com/RawiriJ21/AEGIS/pull/69) and are listed further down.

- [ ] I-20261230-01 · No fixed launch date. AEGIS starts when it has shown that it is ready · A date puts pressure on checks that should decide · Counting cannot begin before practice has passed, and a delay loses no record · Built for the forward test, already so for the monthly portfolio · Asked for 30 December 2026 · T123
- [ ] I-20261224-01 · Check one month with real inputs in a mode that cannot save a decision, measure performance or touch the live journal · Real data can be tried without starting the test by accident · Tests prove it writes nothing and shows no picks, scores or returns · Rawiri's approval of the data · Built and locked, awaiting review · [#78](https://github.com/RawiriJ21/AEGIS/pull/78), T50
- [ ] I-20261226-01 · AEGIS answers four questions: what to trade, when to enter, when to exit, and when to do nothing · Doing nothing is a decision too, and it needs a reason · Every session has a saved answer for every share before the next open, also when there is no trade · Shadow journal · Asked for 26 December 2026 · M6 · Built with invented data (T53, T54), awaiting review
- [ ] I-20261226-02 · No win rate target, and every way to prevent losses shows the profits it gives up · A filter can look good because nobody sees the winners it skipped · Each reason to skip lists losses avoided, profits given up and every profitable trade it missed · M3, [#81](https://github.com/RawiriJ21/AEGIS/pull/81) · Asked for 26 December 2026 · M3, M6 · Built with invented data (T51, T54), awaiting review
- [ ] I-20261226-03 · One trade table: active trades, long and short together, with result now and active stop; completed trades of the session with totals; best opportunities with entry, stop, profit at target and the most to lose; and a journal of all own trades by date · It is the screen Rawiri will use every day · Every figure matches the journal, and nothing unproven is shown as a forecast · A size for each trade, delayed prices, own fills · Asked for 26 December 2026 · R4, R1 · Engine with invented data in [#94](https://github.com/RawiriJ21/AEGIS/pull/94), own trades in [#97](https://github.com/RawiriJ21/AEGIS/pull/97) · **27 December: Rawiri asked for a mockup of the whole screen.** A first private one exists, with invented data: tonight's advice, the account, what could be lost, then the four tabs. Rawiri then asked for: dark and modern, simple and not like accounting software; several pages; live charts; clear profit and loss; daily movers; news; open, ended, upcoming and missed trades with entry and exit; a calendar of green and red days; whether the market is bull, bear or choppy; and a ticker of headlines and trade ideas that open an article or a stock page. The second mockup has all of these, with simulated prices and invented news. **Still needed, each with its own yes from Rawiri:** a live price source and a news source. Live prices are for looking only and never change a trade's result; headlines never move a stop. Next: Rawiri's changes to the look, then real engine output **28 December:** the mockup now keeps Thena's four checks, with its sources and tests in [#161](https://github.com/RawiriJ21/AEGIS/pull/161). A real screen must keep the same rules, `mockup/README.md`.
- [ ] I-20261226-04 · Delayed prices from Alpaca, Tiger, IBKR, CMC and TradingView · The table shows what an open trade is worth now · Two sources agree before a price is trusted, and every price shows its source and age · Approval for each source, and one real answer to check its form · Asked for 26 December 2026 · R4, R6 · Tiger is the second source, since Rawiri has an account. Readers for the first three in [#97](https://github.com/RawiriJ21/AEGIS/pull/97), nothing connected. TradingView and CMC do not allow this use
- [ ] I-20261226-05 · One account for all strategies, with risk limits · Strategies compete for the same money · Every purchase obeys the limits, and what they give up is shown · Rawiri chooses the limits, then Thena's engine · Asked for 26 December 2026 · R1 · Engine in [#100](https://github.com/RawiriJ21/AEGIS/pull/100) and [#101](https://github.com/RawiriJ21/AEGIS/pull/101), checked in [#102](https://github.com/RawiriJ21/AEGIS/pull/102), input in [#103](https://github.com/RawiriJ21/AEGIS/pull/103). Not switched on One generated swing account by Thena in [#107](https://github.com/RawiriJ21/AEGIS/pull/107). Rawiri approved the limits for simulation on 26 December 2026. Recovery in [#113](https://github.com/RawiriJ21/AEGIS/pull/113), saved on disk in [#114](https://github.com/RawiriJ21/AEGIS/pull/114). Momentum joined in [#128](https://github.com/RawiriJ21/AEGIS/pull/128), simulation only
- [ ] I-20261226-06 · Portfolio risk in NZD: concentration, what moves together, what brings the risk, currency, stress, and what a purchase or sale would change · A new trade can add to a risk already held · Parts add up to the whole, losses and gains side by side, never an order to sell · Source of holdings, prices and histories · Asked for 26 December 2026 · R1, R7 · Prototype with fictional holdings in [#104](https://github.com/RawiriJ21/AEGIS/pull/104)
- [ ] I-20261226-07 · Dynamic may earn more room later · Good evidence could deserve more, a row of wins never does · It passes the gate in the study design, one step at a time, and loses it at once after a pause · A method that is not fooled by a lasting market. None exists yet · Asked for 26 December 2026 · R1, M3 · Design in [#105](https://github.com/RawiriJ21/AEGIS/pull/105). Kelly is a research question only
- [ ] I-20261226-08 · AEGIS recognises when market conditions justify deploying capital, and when preserving it is the better opportunity · Staying out can be the best trade of the day · Every session has one saved answer before the next open, with the reason from strategy, risk or portfolio, and later what it avoided and gave up against cash · The three capabilities above, a cash return, and a method that is not fooled by lasting markets · Asked for 26 December 2026 · M3, M6, R1 · **Waits for Thena**, decided by Rawiri on 26 December 2026. First version by Thena in [#107](https://github.com/RawiriJ21/AEGIS/pull/107), checked in [#108](https://github.com/RawiriJ21/AEGIS/pull/108). On generated prices no protective rule does more than trading smaller. What keeps the money in cash is measured in [#115](https://github.com/RawiriJ21/AEGIS/pull/115), and how to share it in [#116](https://github.com/RawiriJ21/AEGIS/pull/116)
- [ ] I-20261227-01 · Show "already above the zone" when a setup is decided · 2,363 of 2,537 invented setups that opened above their zone had already closed above it · The label follows from the saved close and zone, and changes no rule and no trade · None · Proposed by Claude, not approved · R4 · Found in [#124](https://github.com/RawiriJ21/AEGIS/pull/124)
- [ ] I-20261226-10 · An order that waits during the day inside the entry zone · 343 of 1,764 plans came into their zone only after the opening, and only 114 were bought · Losses avoided and profits missed beside the frozen rule, registered before any result · Prices within the day · Proposed by Claude, not approved · R2 · Found in [#115](https://github.com/RawiriJ21/AEGIS/pull/115)
- [ ] I-20261223-05 · If AEGIS loses, say why, and block that pathway without hurting its other chances to find trades · A loss without a reason teaches nothing, and a hasty block can cost more than it saves · Every paper result is split into parts that add up. A block is judged only on later months, with the gains it gives up · Stage D · Approved 23 December 2026 · M3, P6 · First part built in [#70](https://github.com/RawiriJ21/AEGIS/pull/70). Open: short trades with entries and exits, results by market condition, and a store that proves when a block was written down
- [ ] I-20261223-08 · Broker plan for Alpaca, IBKR and CMC: read-only accounts, automatic fill reconciliation, no duplicate orders, position limits, emergency stops and human-approved execution · Real costs decide whether a small edge survives, and a program must never trade by accident · Each phase is approved apart. An account is explained to the cent before any order is prepared · Stage D, broker facts, limits · Plan asked for 23 December 2026. Building and connecting are not approved · R6 · Proposal in [#73](https://github.com/RawiriJ21/AEGIS/pull/73)
- [ ] I-20261223-09 · Keep Sharesies and Tiger as long-term portfolio sources · Future portfolio analysis needs all holdings, not only traded ones · Opening holdings, trades and events add up to closing holdings · Exported files · Kept for later, 23 December 2026 · R7 · Described in [#73](https://github.com/RawiriJ21/AEGIS/pull/73)
- [ ] I-20261223-07 · Measure confidence honestly: setup quality, calibrated probability and expected value after costs · A high win rate can still lose money, and a guess shown as a percentage misleads · Tested on later dates than it was trained on, withheld when evidence is thin, and rejected setups are followed too · Consolidation, then Thena's review · Design asked for 23 December 2026. Building is not approved · M5 · Proposal in [#72](https://github.com/RawiriJ21/AEGIS/pull/72)
- [ ] I-20261223-06 · Repeat setups, entries and exits with costs, with confidence · A setup that cannot be repeated cannot be measured · The same inputs give the same trades, and costs are in every result · Thena revises the formula. A changed rule gets a new ID and its own forward test · Proposed 23 December 2026 · M, B4, P

**Proposed by Claude Code, 22 December 2026.** Rawiri approved all six the same day.

- [ ] I-20261222-01 · Run the offline tests on GitHub for every PR · A failing commit was pushed to #26 and nothing stopped it · A PR with a failing test shows a red check · No keys or data needed · Approved 22 December 2026 · All PRs · Built in [#30](https://github.com/RawiriJ21/AEGIS/pull/30). A passing run is shown. Reviewed with no findings. Merged 23 December 2026. Tick after a failing test has shown red
- [x] I-20261222-02 · One status command for data age, last backup and the next paper deadline · Every refresh is manual, so stale data is easy to miss · Reports each source's age offline and flags anything overdue · None · Approved 22 December 2026 · R3, P5 · Built in [#32](https://github.com/RawiriJ21/AEGIS/pull/32)
- [ ] I-20261222-03 · Backup and tested restore of the private data folder · Only the journal has a backup task today · A restored copy matches every checksum · Rawiri picks an encrypted location · Approved 22 December 2026 · P3 · Built in [#32](https://github.com/RawiriJ21/AEGIS/pull/32). Tick after Rawiri's first real backup to an encrypted drive
- [x] I-20261222-04 · Journal of Rawiri's own trading decisions, with reasons, costs and skips · It measures the decisions actually made · Entries feed the M1 ledger and are never edited after the outcome · M1 · Approved 22 December 2026 · R1 · Built in [#33](https://github.com/RawiriJ21/AEGIS/pull/33)
- [ ] I-20261222-05 · Currency conversion and account fees in the cost model · A NZD account may pay more to convert than the 5 bp a side assumed now · Results shown in USD and NZD with dated fees · Rawiri's broker fee schedule · Approved 22 December 2026 · P4, R1 · Built in [#31](https://github.com/RawiriJ21/AEGIS/pull/31). Tick after Rawiri supplies the broker's dated fees
- [x] I-20261222-06 · One register of every study, its rule, verdict and number of versions tried · Parked ideas should not be retested by accident · Each past study has one row linked to its PR · None · Approved 22 December 2026 · M, B · Built in [#34](https://github.com/RawiriJ21/AEGIS/pull/34)

**Rawiri's product questions, 23 December 2026 NZ.** Proposed for planning after consolidation. These entries grant no data, delivery or trading permissions.

- [ ] I-20261223-01 · R4 · Private desktop dashboard with direct exports. Check that a PDF report and spreadsheet-friendly CSV match the selected date, filters, currency, missing values and totals in the engine. Depends on stable reports.
- [ ] I-20261223-02 · R1 · Show overexposure and underexposure against a chosen allocation or benchmark. Include cash, sector, individual holdings, overlapping exposures and data gaps. Reconcile position values before suggesting opportunities. Depends on verified holdings and targets. First calculation with fictional holdings in [#104](https://github.com/RawiriJ21/AEGIS/pull/104).
- [ ] I-20261223-03 · R1 · Prefill a journal entry from the original setup. Confirm actual fills, timestamps, quantities and fees, handle partial exits and reject duplicate confirmations. Reconcile realised results and remaining shares. Keep manual trades separate from simulations.
- [ ] I-20261223-04 · R4 · Build on the existing US morning and evening newsletters. Offer NZ breakfast and evening editions with explicit market cutoffs, relevant portfolio news, source links and freshness warnings. Preview locally and check daylight saving transitions before scheduling.
- [x] T83 · [Which days ask for opening prices](PAPER_JOURNAL.md#the-monthly-steps). Never one of 2026. Tests for both starts and a carried price. Waits for Thena.

- 28 December 2026 NZ · Thena · T97 · Withhold ambiguous shares through a merger or spin-off. Draft on #159. Review fix/review-159-nz after its parent. See [handoff](HANDOFF.md). No change to approvals.
- [ ] T101 · Received shares after a merger or spin-off, on #163. Two wrong prices closed, four needless refusals and a crash removed. Awaiting Thena.

- 28 December 2026 NZ · Thena · fix/review-167-nz on #167 at 1550b351 · T101 · Resolve conflicting delivery evidence before using an opening price. Independent recheck needed before consolidation. No changes to approvals.

- [ ] T105 · Contradictory rename notices for held shares, and a person's note that takes effect. On #171. Awaiting Thena.

### Ideas and tasks that came with Step F

As written on their branches. The current state is in the [merge plan](docs/MERGE_PLAN.md).

- [ ] I-20261226-RISK · R1 · [Design account limits for paper trading](PAPER_RISK_LIMITS.md). Requested 26 December 2026 NZ. Proposed limits, restart conditions and acceptance cases are ready for independent review. Preserve the monthly control, account for gains sacrificed, and leave every parameter unapproved until Rāwiri decides.
- [x] I-20261226-ADAPT · R1a · Rāwiri requested selectable and responsive risk on 26 December NZ. [Generated sizing and pause rules](ADAPTIVE_RISK.md) built for review only.
- [x] R1b · [Compare generated accounts and opportunity costs](RISK_REHEARSAL.md). Ready for independent review only.
- [ ] R1c · Cross-check #99 journal facts, issuer evidence, corrections, unavailable and first-scan outcomes before designing an approved bridge. Establish independent replay receipts before any use beyond generated fixtures.
- [x] T65 · [R2 synthetic risk corrections and paired cases](RISK_REVIEW.md) ready for independent review. The prior rule and receipts remain available.
- [ ] T69 · Resolve the decision-rule counterexamples and independently reconcile R2 before registering or running a study. Keep current risk ceilings and trading switches unchanged.
- [x] I-20261226-CAPITAL · R1d · [One generated swing cash account](CAPITAL_ENGINE.md) connects the first screen, entry and exit decisions, R2 sizing, portfolio headroom and abstention comparisons. Balanced by default, closing breach carried through the next open.
- [ ] R1e · Independent reconciliation of account and alternative decisions, then an immutable shadow-journal bridge with correction and evidence checks. Keep monthly momentum and personal holdings separate. Defer dashboard work until the engine reconciles.
- [x] T70–T72 · [Independent review and regression checks](CAPITAL_REVIEW.md) on #108. Reprice both tickets by hand, challenge an unattainable size and confirm no change to the frozen signals. Keep the study and trading off.
- [x] T75 · [What keeps the money in cash](CAPITAL_USE.md). Practice on generated prices. Losses avoided and profits missed for twelve restrictions.
- [ ] I-20261226-10 · An order that waits during the day inside the entry zone · 343 of 1,764 plans came into the zone only after the opening · A strategy of its own, registered first, with prices within the day · Losses avoided and profits missed beside the frozen rule · R2 · Proposed by Claude, not approved
- [x] T76 · [Sharing the money of one evening](ALLOCATION.md). Practice on invented prices. No way beats the existing order.

#### T76 · Independent draft on #116

- [x] Restrict allocation input to completed sessions and validate returned setups, volumes and quantity limits.
- [ ] Cross-check all four allocation methods on unchanged synthetic tapes. Keep the existing ordering.
- [x] T81 · [Refused setups, missed profits or saved money](REJECTIONS.md). Not shown either way. About 950 real refused setups are needed. No rule changed. Waits for Thena.
- [ ] Show "already above the zone" on the dashboard when a setup is decided. Display only, no change to a rule.

#### T84 · A brake on the momentum core

- [x] Design, marks and practice for [S20](CORE_BRAKES.md). Invented markets only.
- [x] Run once at `15570df`, with Rawiri's approval. **Failed**, four of five marks. The brake is not adopted.
- [ ] Thena's review of design and result.

#### T85 · A steadier brake

- [x] Design, choice and practice for [S21](STEADY_BRAKE.md). Invented markets only.
- [x] Run once at `4291613` on three unseen regions. **Passed**, all five marks.
- [ ] Thena's review. Then a second paper portfolio with the brake, beside the unchanged one, if Rawiri approves.

#### T86 · One account

- [x] T96 · Independently challenge design 2 on #156. Test terminal capital against a directly traded 76% control. Recheck power and tolerance before any registration. See fix/review-156-nz. Done in T98.
- [ ] T100 · [Dynamic inside a risk profile](PROFILE_OVERLAY.md), design only. Awaiting Thena on the mathematics, then Rawiri on the maximums. Depends on T98.
- [ ] T98 · [Design 3](MOMENTUM_PARTS.md) adds a control without timing. Awaiting Thena, including whether to close the comparison with the seeds unused.
- [ ] **T90 review · Break whole-account return differences into four components** · fix/review-141-nz on #141. Awaiting a second review.
- [ ] **T90 · [Limits for the whole account](ACCOUNT_LIMITS.md)**, simulated. 8% behaves like always holding 40%. A halt at −10% is not worth having. Rawiri chooses the size of the fall, after Thena's audit.
- [ ] **T87 · Check joint positions and events before formation** · fix/review-130-nz on #130. Awaiting independent review.
- [x] Momentum, swing trades and cash in [one simulated account](ONE_ACCOUNT.md).
- [ ] Limits for the whole account, a decision for Rawiri after Thena's review.
- [x] T87 · Splits, dividends, mergers and delistings in the core.
- [ ] The same for swing shares, by joining the practice account.
- 28 December 2026 NZ · Thena · T100 · Reject mismatched risk decisions and price flat shorts correctly. Draft on #162. Review fix/review-162-nz after its parent. See [handoff](HANDOFF.md). No change to approvals.
- 28 December 2026 NZ · Thena · T98 · Compare the same timing rule on both practice accounts. Draft on #160. Review fix/review-160-nz after its parent. See [handoff](HANDOFF.md). No change to approvals.
- [ ] T102 · The timing control of the profile page follows the rule being tested. On #165 with #166 joined. Awaiting Thena.
- [ ] T104 · [One risk budget for the whole account](ACCOUNT_BUDGET.md), design only. A budget and a profile are chosen as a pair. Awaiting Thena, then Rawiri.
- 28 December 2026 NZ · Thena · fix/review-170-nz on #170 at ddad1c03 · T104 · Keep display shocks out of sizing and respect the tighter profile. Independent recheck needed before consolidation. No changes to approvals.
- [ ] **T87 review · Reject conflicting daily prices across the combined account** · fix/review-142-nz on #142. Awaiting a second review.
- [x] T87 · The same for swing shares, with the conventions of #123.

### Ideas and tasks that came with Step G

As written on their branches. The current state is in the [merge plan](docs/MERGE_PLAN.md).

- [ ] **T99 · [Dashboard mockup](mockup/README.md)** with Thena's four checks, R4. Invented numbers, no connection. Awaiting Thena, then Rawiri's ideas.
- 28 December 2026 NZ · Thena · T99 · Check quote time and readiness before showing Enter. Draft on #161. Review fix/review-161-nz after its parent. See [handoff](HANDOFF.md). No change to approvals.
- [ ] T103 · Flat results without a sign or colour in the mockup. On #164. Awaiting Thena.
- 28 December 2026 NZ · Thena · fix/review-169-nz on #169 at a5c6b108 · T103 · Show small calendar gains and losses without signed zero. Independent recheck needed before consolidation. No changes to approvals.
- [ ] T106 · No signed zero in percentages and in the year of the mockup. On #172. Awaiting Thena.
- [ ] **M1 downside** · [Generated distribution and omission checks](PAYOFF_DOWNSIDE.md) built for independent review. Verify the mean, fractional tail and exclusions. No strategy promotion.
- [ ] **R2 exit attribution** · [Generated frozen exits against time exits](EXIT_ATTRIBUTION.md) built on #82. Verify opening gaps, uncertain paths and forgone gains independently.
- [ ] I-20261226-01 · M3 · Compare losses avoided and gains sacrificed with fixed slots. Never select or promote by a win-rate target. Generated audit built, validation and portfolio comparisons pending · [method](OPPORTUNITY_VALUE.md)
- [ ] I-20261226-02 · R2 · Explain what to trade, when to enter, when to exit and when to stay out. Compare frozen future decisions with historical expectations separately. Generated daily rehearsal built, durable capture and other execution models pending · [workflow](SHADOW_SETUP.md)
- [x] T67 · [Independent review and regression checks](RISK_EXPORT.md) on #103. Verify the source receipt, challenge malformed interior history and keep an unresolved holding distinct from an unheld candidate. Preserve the frozen journal.
- [x] T78 · [A stated volatility below its own closes is refused](RISK_EXPORT.md). Built on #109.

- [x] T73 · R1e · [Recovery from missing prices, unclear exits and corrections](CAPITAL_RECOVERY.md). Built for review. Splits, dividends and delistings still need a rule.
- [x] T74 · R1e · [The practice account on disk](PAPER_ACCOUNT.md) joins journal, export, risk rules and one account. Built for review on invented data. No activation.

### T74 · Independent draft on #114

- [x] Check account continuity on reads and writes, verify the start policy, expose pending receipts and preserve torn bytes.
- [ ] Independently review the interruption tests and the rule digest change before combining. Simulated accounts only.

- [x] T79 · [Review of T74](PAPER_ACCOUNT.md#t79--review-of-t74--27-december-2026-nz--claude). Exchanged accounts and cut receipts, four corrections on #118. Waits for Thena.
- [x] T82 · [Splits, dividends, mergers and delistings](COMPANY_EVENTS.md) in the practice account. Second calculation agrees. No source connected. Waits for Thena.

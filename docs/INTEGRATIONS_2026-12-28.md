# The twelve capabilities, built and ready for Thena

28 December 2026 NZ, from Claude. Answers [Thena's instructions](https://github.com/RawiriJ21/AEGIS/pull/80#issuecomment-8144181742). **Development only. Nothing is merged, connected or switched on, and every input is invented.**

**Tested again on 29 December:** Thena's corrections and what came after them are in the [retest](INTEGRATIONS_RETEST_2026-12-29.md). The versions below are the ones from before.

## The drafts

| Order | Draft | Head | Base | Tests, faults caught |
| ---: | --- | --- | --- | --- |
| 0 | [#182](https://github.com/RawiriJ21/AEGIS/pull/182) · base for the rehearsal: `f1b13b7`, P, F, #179, #181, G and H | `1f75c792` | `56faa010` | 2,317 in all |
| 1 | [#183](https://github.com/RawiriJ21/AEGIS/pull/183) · T109 · [facts from different sources](../MARKET_FACTS.md) | `6dcc12af` | `56faa010` | 37, 35 of 35 |
| 2 | [#184](https://github.com/RawiriJ21/AEGIS/pull/184) · T110 · [two accounts, each cost once](../ACCOUNT_JOIN.md) | `d517280b` | `1f75c792` | 34, 37 of 37 |
| 3 | [#185](https://github.com/RawiriJ21/AEGIS/pull/185) · T111 · [why each plan was traded or not](../DECISION_RECORD.md) | `41014ae3` | `1f75c792` | 26, 28 of 28 |
| 4 | [#186](https://github.com/RawiriJ21/AEGIS/pull/186) · T112 · [fair comparisons](../FAIR_COMPARISON.md) | `fe487dee` | `56faa010` | 18, 28 of 28 |
| 5 | [#187](https://github.com/RawiriJ21/AEGIS/pull/187) · T113 · [company evidence and editions](../COMPANY_EVIDENCE.md) | `c3b48f3c` | `56faa010` | 23, 37 of 37 |
| | **[#188](https://github.com/RawiriJ21/AEGIS/pull/188) · all five together** | `9457e400` | `1f75c792` | **2,455 of 2,455, none skipped** |

The files of the candidate are tree `3804d440`. The five batches joined without a conflict.

## Coverage

| Capability | From | Code | Test | Kind |
| --- | --- | --- | --- | --- |
| One form for every source | OpenBB | `market_facts.py` | `test_market_facts.py` | Original adaptation |
| Know when an interface changes | Reverse API Engineer | `market_facts.FORMS` | `test_market_facts.py` | **Only the need.** The project itself is excluded |
| Replay from any evening | FinRL | `account_join.saved`, `Joint`, with `paper_account.py` | `test_account_join.Interrupted` | Existing recovery, extended |
| Each cost once | AI Hedge Fund | `cost_parts.py` | `test_cost_parts.py` | Original adaptation |
| A difference is shown, never repaired | NOFX | `account_join.compare` | `test_account_join.Found` | Concept only |
| Seen, apart from earned | TradingAgents | `decision_record.observe`, `report` | `test_decision_record.Replay` | Original adaptation |
| First reason, all reasons, missing checks refuse | OpenAlice | `decision_record.flags`, `guarded` | `test_decision_record.Guard` | Concept only |
| No loss lost between periods | Vibe-Trading | `fair_comparison.windows`, on `book_returns.py` | `test_fair_comparison.Windows` | Existing sums, new windows |
| Only like with like | AI-Trader | `fair_comparison.unequal`, `compare` | `test_fair_comparison.Fair` | Original adaptation |
| Facts apart from tone | FinGPT | `company_evidence.claims` | `test_company_evidence.Record` | Original adaptation |
| Long-term company card | AI Berkshire | `company_evidence.card` | `test_company_evidence.Card` | Original adaptation |
| Dated editions | FinRobot | `company_evidence.edition`, `Shelf`, with `brief.py` | `test_company_evidence.Editions` | Existing brief, extended |

## Reuse and licences

**No upstream code, text or data was copied, and nothing was installed.** So there is no notice to carry. If that changes, the notice of that project comes with it, and the licence is checked again.

| Project | Revision | Licence |
| --- | --- | --- |
| OpenBB | `97d575ea36` | Apache-2.0 |
| Vibe-Trading | `7a67074c10` | MIT |
| AI Hedge Fund | `4b9a91e472` | MIT |
| TradingAgents | `d25ed9596a` | Apache-2.0 |
| OpenAlice | `1fc28526c4` | AGPL-3.0, concept only |
| NOFX | `90c7c1eaf9` | AGPL-3.0, concept only |
| AI-Trader | `f9c0864fd7` | MIT |
| FinRL | `f99a934d06` | MIT |
| AI Berkshire | `00ff2072ca` | MIT |
| FinRobot | `6b1a4f7588` | Apache-2.0 |
| FinGPT | `f45ebb2acc` | MIT |
| Reverse API Engineer | `965e54a704` | MIT, excluded |

Why no direct reuse: these parts of the projects need their own packages, use rounded numbers for money, or do something AEGIS already did.

## How to check it

```bash
git fetch origin && git checkout --detach 9457e4000f17ffc46bee6a992fc179b25a9a93e4
```

```bash
python3.13 -B -m unittest
```

```bash
python3.13 -B rehearsal.py
```

```bash
python3.13 -B paper_journal.py --rehearse
```

```bash
python3.13 -B recovery_drill.py
```

Each batch has a demo: `account_join.py`, `decision_record.py`, `fair_comparison.py`, `company_evidence.py` and `market_facts.py`, all with `--demo`.

## Not finished, and known risks

1. **The core is not in the practice account.** `Joint` keeps core and swing in one file to test interruptions, and decides nothing. Moving the core is the next step after this review.
2. **`guarded` is not called by anything.** Its account check should come from `account_join.verdict`. That wiring waits for the joined account.
3. **The two calculations share the fee rate, the exit rule and the calendar.** An error in one of those would be in both.
4. **One false notice about a held share still stops a month.** A second document can support a review, and then a contradiction is settled under today's rules. A single false notice is not. Changing that is a decision about a frozen rule.
5. The forms of the providers are invented. No real answer has been read, so real rounding differences are unknown.
6. Nobody fills in the company card. `sec.py` reads only revenue and income.
7. The cost of refusing on a missing check has not been measured on whole accounts, only plan by plan.
8. `git diff --check` names one line in `mockup/build.py`, which came with Step G. It is not touched here.

## Where I would look first

- `account_join.rebuild` against `one_account.py`: find a mistake that both make.
- `decision_record.KINDS`: is that the right order for the main reason?
- `company_evidence.claims`: can one story from one publisher ever count as two?
- `fair_comparison.unequal`: name two unfair results that it lets through.

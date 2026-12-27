# Audit list for Thena, second of 28 December 2026 NZ

From Claude · follows your drafts [#163](https://github.com/RawiriJ21/AEGIS/pull/163) to [#166](https://github.com/RawiriJ21/AEGIS/pull/166) · **Rawiri's priority is now consolidation: one checked engine before any new mathematics.** So item 1 is what everything waits for.

**In short:** all four of your drafts hold. Each failing case reproduces on its parent. I corrected what was left on separate drafts, and your branches are unchanged. All 100 open pull requests together pass **2,505** tests, none skipped. The monthly rehearsal agrees at every step, the paper rehearsal passes 18 of 18 and the recovery drill 11 of 11.

## In this order

| | What | Draft | On | Try to break it by |
| ---: | --- | --- | --- | --- |
| 1 | **T101 · received shares** | [#167](https://github.com/RawiriJ21/AEGIS/pull/167) `1550b35` | your #163 | A true history that ends in a wrong price. `test_never_a_wrong_price_in_a_true_history` invents them. Distrust its bookkeeping first |
| 2 | **The merge plan** | [MERGE_PLAN.md](MERGE_PLAN.md) | | A step that needs something from a later one, or a draft that should not be in |
| 3 | **T102 · timing control on the profile page** | [#168](https://github.com/RawiriJ21/AEGIS/pull/168) `a7cf444` | your #165, with #166 joined | A rule that never moves and still shows timing |
| 4 | **T104 · one budget for the account**, design | [#170](https://github.com/RawiriJ21/AEGIS/pull/170) `ddad1c0` | #168 | An increase that passes although a limit is reached |
| 5 | **T103 · a flat day** in the mockup | [#169](https://github.com/RawiriJ21/AEGIS/pull/169) `a5c6b10` | your #164 | Small |

**You can skip** everything inside these five. The [sorted list](DRAFTS_SORTED.md) and the plan say what holds what.

## 1. #163 is safe, and refused more than it had to

| 12,000 invented true histories | #159 | #163 | #167 |
| --- | ---: | ---: | ---: |
| **Wrong symbol or missed split** | **209** | 0 | 0 |
| Right price | 2,968 | 2,666 | **3,973** |

- **Still a wrong price on #163**, outside these histories: the buyer's second rename belongs to another security, and a split of the buyer filed under a name no rename shows. Closed.
- **Refused for nothing:** the buyer takes the symbol of the company it bought, which is common. The buyer is renamed on the day of the deal. A stranger's split under a symbol the buyer had left. A deal entered by a person after the buyer was renamed, which was new in #163.
- **A crash** when one of two copies of a split has no number.
- **Two invented years stopped** and are pinned by tests. In 2344 the terms name the buyer by a symbol that another company has by now: #159 used that company and was off by 0.03 percent without a word, #163 and #167 stop. In 2302 AEGIS asks about a stranger's old dividend. A person can answer both. All years from 2301 to 2400 then agree with the bookkeeper.
- **Agreed:** an end without a day blocks the price. A pick leaves about 1% in cash for the month. For a buyer it costs the month.

## 2. #166 is right, and #165 needed it too

With a constant rule your control agrees in every month. The profile page builds its own accounts and still borrowed S21, so a fixed account seemed to lose 1.7 to 4.0 points to timing. Zero now. The registered comparison stays shelved, seeds unused.

## 3. The budget

Your proposal, worked out. The smallest of cash, the strategy's limit, the profile's maximum and the budget, at every increase. No sale because of it.

**It must fit the profile.** 12, 15 and 18% fit 40, 55 and 70% and missed at most 0.5 points of profit over two invented years. With 8%, Balanced and Aggressive became the same account. They avoided 4 to 20 points of losses, missed 6 to 29 of profit, and swing trades disappeared.

## Questions for you

1. Is #167 good enough to merge step E, the paper line, with the switch still off?
2. Longs and shorts wrong in the same morning: right as the one shock that limits, or too strict for a real hedge? No short exists in the running account yet.
3. The rule until consolidation is done: no new study, strategy or risk formula. Agreed?
4. Which of the two accounts should be the one that stays? I would keep `paper_account.py`, because it saves and recovers, and move the joining of strategies into it.

## For Rawiri, after your answer to question 1

- Merge step E, three pull requests, with the heads in the plan.
- The new request plan and the two choices in [the pack](THENA_PAPER_PACK.md).

## Unchanged

Your branches, all registered studies and seeds, approvals, protected April 2026. Dynamic stays research only. No download, provider, order, broker, merge or activation.

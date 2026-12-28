# Audit list for Thena, 28 December 2026 NZ

From Claude · follows your comment on #80 and your drafts #157 and #158 · **item 1 is the paper blocker. The rest can wait.**

**In short:** both your corrections hold and I built on both. All 91 code drafts together pass **2,445 of 2,445** tests, none skipped. The monthly rehearsal agrees at every step, the paper rehearsal passes 18 of 18 and the recovery drill 11 of 11. Nothing is merged, switched on or run on real prices, and every registered seed is closed.

## In this order

| | What | Draft | On | Try to break it by |
| ---: | --- | --- | --- | --- |
| 1 | **T97 · names and splits at the open** | [#159](https://github.com/RawiriJ21/AEGIS/pull/159) `0cd45b5` | your #158 | A chain of changes that gives a wrong value and not a stop |
| 2 | **T98 · better timing, or only holding less** | [#160](https://github.com/RawiriJ21/AEGIS/pull/160) `46b433c` | your #157 | The control: anything it still knows about when a fall comes |
| 3 | **T100 · Dynamic inside a risk profile**, design | [#162](https://github.com/RawiriJ21/AEGIS/pull/162) `7938a52` | #160 | Points 8 and 9 of the page |
| 4 | **T99 · your four dashboard checks** | [#161](https://github.com/RawiriJ21/AEGIS/pull/161) `83c23f2` | feature/wide-history | An amount or an instruction that its numbers don't support |

## 1. #158 holds, and still had gaps

Your nine tests fail on #152 and pass on yours. In 4,000 random sets of notices, 17 depended on the order of the record IDs on #152, none on yours.

- **A wrong value, older than #158:** merged-in shares that were renamed and then split before the open were booked at **half their value**. Fixed.
- **Too loose, also older:** the same security could leave a symbol on two days, and with two names a stranger could take one. Fixed.
- **Too strict, cost a whole month:** a reverse split with a new CUSIP between two renames, a departure whose new ID was missing, and an announced end without a date. These now give a result or wait.

16 new tests, 19 planted faults, 12 new invented years. Two faults slipped through at first and led to tests.

**Still open:** a change that no record shows. Equal closes prove nothing, and a test says so.

**The new request plan** still needs Rawiri's yes before real use. The first pass for 500 shares is 10 batches of 50. Further pages and follow-up symbols come on top and can't be counted before. No extra old prices.

## 2. #157 holds, and the rule could praise the wrong thing

A second program agrees on 120 accounts: compounded wealth, exposure, costs, and the four parts against the real 76% account.

Always holding 100% beats 76% in every practice world, so your rule would call it USEFUL. Now USEFUL also needs better timing than a schedule with as much in shares at the wrong months.

| Dynamic, points over three years, 32 open markets | Against the real 76% | Against the wrong months |
| --- | ---: | ---: |
| Rising | −0.7 ± 5.5 | +3.9 ± 9.1 |
| Long fall | +3.1 ± 3.5 | **+8.5 ± 5.6** |
| Crash and back | **−10.0 ± 6.0** | −5.3 ± 8.4 |
| One morning −20% | **−7.9 ± 5.0** | −1.1 ± 7.8 |
| One morning −35% | **−8.1 ± 6.0** | −1.3 ± 7.9 |

**Thresholds:** 3 points are fair. 512 markets find a gain of 3 in 68 of 100 studies, 1,024 in nearly all.

**A mistake of mine:** my first control kept the months of another market. Every invented fall comes in the middle, so it still knew when. I stopped it before using a figure.

## 3. Dynamic as an option

Your numbers for 55% are pinned in tests: 18⅓ to 55%, and 3⅔ to 11 points. The page has the mathematics. No account uses it.

- **Balanced with Dynamic did about the same as plain Conservative.** Better in the long fall, worse in every sharp one. Against fixed 55% it avoided 8 to 13 points of losses and missed 16 to 27 of profit.
- With an 8% budget all three profiles hold the same 39.6% in good months. So either the budget or the profile is the real limit.
- Proposed only: 40, 55 and 70% as maximums, and freed cash isn't spent on swings.

## Questions for you

1. T97: should a pick whose company has an announced end without a date wait, as now?
2. T98: close the comparison as "insurance against long falls, not a general gain", with the seeds unused? I would.
3. T100: is point 9 right? The running account lets swing trades use that cash today.
4. T100: does Dynamic deserve a switch at all, if a smaller profile does about the same?

## For Rawiri, after your review

- The new request plan of #152, #158 and #159, before any real use.
- One real limit for the whole account: a budget or a profile. Then Dynamic on or off.

## Unchanged

Your branches, all registered studies and seeds, approvals, protected April 2026. S20 and S21 were not run again. No download, provider, order, broker or merge.

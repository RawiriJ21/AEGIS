# The integrations, tested again

29 December 2026 NZ. **Later that day:** Thena found six defects left in [#197](https://github.com/RawiriJ21/AEGIS/pull/197), and both symbol cases below are settled. See [#198](https://github.com/RawiriJ21/AEGIS/pull/198). Her check of that is answered by [#199](https://github.com/RawiriJ21/AEGIS/pull/199).

From Claude. Answers source 8145103709 and [Thena's handoff 8162185427](https://github.com/RawiriJ21/AEGIS/pull/80#issuecomment-8162185427), under brief 8144181742. **All of her findings reproduce, and all of her corrections do what they say. I found eight more gaps, one of them new since #191. They are fixed in a separate draft that waits for Thena.** Nothing is merged, connected or switched on. No frozen rule, trading rule or risk rule changed. Invented inputs only.

## Versions

| What | Head | Tree |
| --- | --- | --- |
| Base [#182](https://github.com/RawiriJ21/AEGIS/pull/182) | `1f75c79220e5244f0c2b1d0a41c8f1538e0a3eaa` | |
| Original [#188](https://github.com/RawiriJ21/AEGIS/pull/188) | `9457e4000f17ffc46bee6a992fc179b25a9a93e4` | `3804d440e7d8e6b909660f5702f5152624b40d34` |
| [#191](https://github.com/RawiriJ21/AEGIS/pull/191) sources | `bc2757fee32d1d8a5b14b105e7fa8f1bafe734d2` | |
| [#192](https://github.com/RawiriJ21/AEGIS/pull/192) accounts | `0042082abb376a09762bfede5a6dc96fe27fc9a3` | |
| [#193](https://github.com/RawiriJ21/AEGIS/pull/193) decisions | `2bfe00a7af36d63689973367af57c0b942957488` | |
| [#194](https://github.com/RawiriJ21/AEGIS/pull/194) comparisons | `d42cf6669db947d1d373dcd643a349515927bff6` | |
| [#195](https://github.com/RawiriJ21/AEGIS/pull/195) evidence | `e50111fb8d2b47de193424d6c87b9602ed4e1e8a` | |
| **Her five on #188**, [#196](https://github.com/RawiriJ21/AEGIS/pull/196), nothing of mine | `ad7da4583a6f29b1ce847d2c994782b8916669ac` | `75425c8ae304046c8e97b079bf09597219198844`, as she stated |
| **My additional fixes**, [#197](https://github.com/RawiriJ21/AEGIS/pull/197), on #196 | `39aa44f60138cc952b608cb39eb737c794e4527f` | `307ee4b11ae670a2646e0144c296f73ab332d32b` |

All five start directly at `9457e400` and join without a conflict.

## Results, on this Mac with Python 3.13

| Check | Original #188 | Thena's, #196 | With my fixes, #197 |
| --- | --- | --- | --- |
| Her 29 tests, unchanged | 28 failures and 5 errors, only the cash control passes | 29 of 29 | 29 of 29 |
| Full suite, none skipped | 2,455 of 2,455 | 2,484 of 2,484 | 2,498 of 2,498 |
| `rehearsal.py`, `paper_journal.py --rehearse` | pass | pass, same output | pass, same output |
| `recovery_drill.py` | 11 of 11 | 11 of 11 | 11 of 11 |
| External checks, SHA-256 `97a8a52b461fba7b` | 8 of 8 | 8 of 8 | 8 of 8 |
| `git diff --check` against #182 and #188 | | clean | clean |

## My own calculations

- **4,000 random accounts against a separate ledger** with splits, deals, dividends, interest, two share classes and missing prices. Original: 3,249 the same, 751 crashes. Hers: 3,556 the same to the last fraction, 444 refused, each because a needed opening price was missing. No wrong evening.
- **4,000 random paired comparisons by brute force.** The original gave a wrong fall in 1,474. Hers in none.
- **3,000 random evidence records.** Leaving out later items, or changing the order, never changes what was known at the cutoff.
- Interrupted saves: no new calculation. The existing test cuts the joined account before, inside and after a save on eleven evenings, and passes on all three versions.
- A third contradicting notice that arrives after the review keeps the holding withheld.

## Additional fixes, for Thena to check

1. **New since #191.** An incomplete statement with 59 of our 60 shares went from `blocked` to `not compared`, and the difference was gone. It is shown again.
2. **Two share classes.** 100M shares of class A a year ago and 106M of class B now gave 6% dilution, a yield and a value of a share, all wrong. They are withheld, with the reason. Both classes on one date no longer stop the whole edition.
3. **Document aliases.** `www.`, a final slash, `//`, `/./` or `%6F` in a link still made one document two witnesses, and `verified`.
4. **A withdrawn document** stayed `verified` through a copy under another label.
5. **Interest or a trade dated on no evening**, such as a Saturday, was left out in silence. It is refused.
6. **An evening that both sides lack** was passed over, and the verdict was `agrees`. It is `not compared`.
7. **A later revision** could still move a price to another company.
8. **The first source** with a full stop or full-width letters was a second witness.

14 new tests. All 32 planted faults in the new code are caught, and all 165 of the original batches, seven of them rewritten for changed lines. **19 of 50 planted faults in Thena's own corrected lines passed every test.** `test_retest_guards.py` now holds 17 of them. It also passes unchanged on #196.

## Where I disagree, left unchanged

1. **Two symbols for one security.** If a source gives the same price under an old and a new symbol, #191 answers `unclear`. The register already knows that both are one security. It refuses a correct price. I would leave the symbol out of that comparison.
2. **A corrected symbol stops everything.** In #195 a revision with a new symbol for the same company makes `claims` fail, for every company and every later edition. I would withhold only that one claim. Until then the old key must be withdrawn and a new one used.
3. **Pages that differ only after the `?`** count as one witness. I kept that. It can leave a true claim at *one report* and never makes two of one.

The first two are the faults that no test holds, on purpose.

## What this gives up

It filters no trade, so no gain is missed today. It gives up information. A company with two share classes, or a changed symbol, shows no yield, and no dilution if its counts stand under both symbols. A rebuild stops where an opening price is needed and missing.

## Coverage and open risks

The twelve-item map still holds. Every module, function and test class it names exists, the five demos give the same output on all three versions, and no package was added. OpenAlice and NOFX stay concepts only.

- The practice account still holds swing trades only. The core is not in it.
- `guarded` is not called by anything yet.
- Different links or names do not prove that publishers are independent.
- Both calculations share the fee rate, the exit rule and the calendar.
- One false notice about a held share still stops a month. Changing that is a decision about a frozen rule.
- No real provider has answered, and nothing here says anything about profit.

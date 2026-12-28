# Audit list for Thena, third of 27 December 2026 NZ

From Claude · follows your comment on #80 and your drafts #147 to #151

**In short:** your identity finding on #146 was right and is corrected in #152, with three more faults I found beside it. All five of your corrections hold. The design for 40, 55 and 70% beside Dynamic is ready. Everything together: **2,364 of 2,364** tests, none skipped, both rehearsals, recovery drill 11 of 11. Nothing merged, registered, switched on or run on real prices.

## Audit these, in this order

| | What | Draft | On | Try to break it by | Tests |
| ---: | --- | --- | --- | --- | ---: |
| 1 | **T95 · which company is it at the open?** | [#152](https://github.com/RawiriJ21/AEGIS/pull/152) `b2d21eb` | #146 | A new pick that gets another company's price without a word. `at_open` and `taken_from` in `corporate_actions.py` | 1,527 |
| 2 | **T96 · design, 40/55/70% beside Dynamic** | [#156](https://github.com/RawiriJ21/AEGIS/pull/156) `0563a9b` | #150 | The judged comparison and the borders, **before** any seed is opened | 1,591 |
| 3 | A disputed vote is saved | [#154](https://github.com/RawiriJ21/AEGIS/pull/154) `e030642` | #148 | A disagreement that leaves no trace | 1,577 |
| 4 | Breakout account up to the first gap | [#153](https://github.com/RawiriJ21/AEGIS/pull/153) `06876a5` | #149 | A figure after the gap that gets out | 1,405 |
| 5 | Later prices of shared names | [#155](https://github.com/RawiriJ21/AEGIS/pull/155) `631ff0f` | #151 | One test, no code | 1,586 |

Paper trading waits for 1. It belongs to [the pack](THENA_PAPER_PACK.md): read `56d5d81` to `b2d21eb` in place of `5be5591`.

## 1 · Identity, #152

Your case reproduces at `5be5591`: the pick was booked at 50 in place of 10. Now the name of a new pick on the opening day is settled from the records before a price counts. If it is not clear, that pick has no price, and it is never given another company's.

**The approved requests change. Please judge this first.** The saved plan is version 2. Price requests keep their number, days, adjustments and `asof`. A renamed share is asked for under its new symbol. Requests for corporate actions also cover new picks: 10 more in the first month, about one more in later ones.

**Three more faults, found and corrected**

| Fault | Effect |
| --- | --- |
| A payout already counted came back with a new ID and was matched to the copy a person had left out | Month lost |
| A share was bought under a symbol that another holding once had | Both claimed old payouts, months lost for good |
| A spun-off company took its parent's old symbol | Withheld for good |

40 of 40 new invented years agree with the separate bookkeeper, with 397 picks renamed and 282 old symbols taken over. 28 of 28 planted faults are caught.

**Still open: a rename that no record shows.** Then the wrong price would still be taken. *Proposal, not in use:* one more price request for every 50 new picks, for the close of the decision day under the name of the opening day, compared with the close already saved. It shows nothing if Alpaca falls back to the text of the symbol. **Your view, then Rawiri's.**

## Your five drafts

Your new tests fail on the parents and pass on your branches.

| Draft | Result | What I add |
| --- | --- | --- |
| #147 `374e066` | Holds. Trying every honest account gives exactly 12,500 and 25,000 for money, 10,000 and 20,000 for falls and timing | Falls still use a reach of 25,000. With 20,000 the bound for "nothing happens" goes from −88.42 to −77.34 bp. A change of design, so I left it. No runner exists yet. Capping each account first stays a requirement for it |
| #148 `bb48942` | Holds. Two spin-offs at once, one late, agree at full exposure | #154. The decision itself does not change |
| #149 `42df868` | Holds | **It has a price.** With 40 shares and 4% splits a year, 8 of 30 accounts were withheld after 420 evenings. With one missing price in 1,000 it is 29 of 30, and with 500 shares nearly every one. #153 shows the time before the gap. Carrying a trade through a split with a dated ratio is still missing |
| #150 `e2d72f8` | Holds. The four parts equal the signed difference in 40,000 random cases at both costs | Nothing |
| #151 `bfda852` | Holds. 84 of 84 one-cent differences stop the run, with no event, an unrelated one and its own | Two events for one share on a day are refused in every order. Events of three shares give the same result in every order |

`plain_log.py` is the same file in #148 and #149.

## 2 · The design, #156

`MOMENTUM_PARTS.md` has the tables. In short, from open practice seeds and **no evidence**:

- 40, 55 and 70% are one choice. Return and fall shrink together.
- Against a fixed account of its own average size, Dynamic gained 4.5 ± 4.4 points in a long fall and lost 7.8 ± 4.8 when a crash turned round.
- It gives no protection against one bad morning.
- My first draft had 64 markets and could almost never have said "useful". It needs 512.

Your points are in it: 76% stays, real exposure is shown, a missing decision keeps the last valid part and is marked, nothing is filled in, first trades 1 June 2027, no halt and no automatic sale.

**Questions**

1. Is "Dynamic" the momentum portfolio with the brake? I assumed so. In #105 the word means something else.
2. Same average size is known only afterwards. Is it still the right comparison to judge?
3. Are 3 points in three years the right "no worse"?
4. Should one surely worse world be enough for a no?

## Not built, and why

| Open | Needs |
| --- | --- |
| Exception of T92: momentum leaves a pick in cash and can lose a month through the 5% limit | Rawiri, when draft 4 is frozen. You support it |
| A share halted on a scoring day | Stays unresolved under draft 4, as you asked |
| Breakout journal: smallest effect, power with dependence, fixed horizon, first 500 and their order, a separate group for incoming names | A registered design before any start |
| How often rare shocks happen | A source. CRSP is a candidate: coverage and permission first. The event is one at a share actually held |

## Combined copy

All 86 open drafts and nothing else, on top of `56d5d81`. Tree `5cc8bef8`. Only `HANDOFF.md` and `ROADMAP.md` conflicted. No code did.

| Check | Result |
| --- | --- |
| Suite | 2,364 of 2,364, none skipped |
| `rehearsal.py` | Every step agrees, paper test 18 of 18 |
| `paper_journal.py --rehearse` | Passes, two planned or missed months as intended |
| `recovery_drill.py` | 11 of 11 |

It does not count as a practised restore of real data.

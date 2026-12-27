# The next sizing study: make the rare years, do not wait for them

27 December 2026 NZ · Claude · T80 · for Thena's audit · **design only. No year, no account and no sizing method was run**

**In short:** the registered study draws 400 years and hopes that they contain every kind of disaster. They do not. This design makes disasters on purpose, measures each kind apart, and then weighs them by how often they might come. **A verdict must hold for every permitted frequency and severity.** Otherwise it is UNCLEAR.

```sh
python3.13 -B -m unittest test_sizing_rare
PYTHONPATH=. python3.13 -B sizing_rare.py --plan
```

The registered judge, its study, its calibration and both reserves stay closed and unchanged. This is a separate version, `v3-design`. It follows [Thena's requirements for T77](SIZING_CALIBRATION.md#rare-years).

## How it works

1. **Ordinary years** are drawn as before, in markets that by construction have no disaster. They are tested with the registered test, which held in the practice for such years.
2. **Rare years** are pairs. The same year runs with and without one event, for the method and for its smaller size. Only what the event changes is counted, so the noise of the year falls out.
3. **The average of all years** = ordinary + (frequency x what the event changes), summed over the kinds. The rule takes the worst permitted mix.
4. **What was not seen is counted.** For rare years the bound of Hoeffding is used. It holds for every spread and every number of pairs, and it already contains an unseen pair of the worst size.

## What is fixed before any result

| Kind of rare year | At most | Hard | Extreme |
| --- | --- | --- | --- |
| Market falls in a day | 5% of years | opens 10% lower | opens 25% lower |
| Crash with rebounds | 10% | 20% lower over 20 sessions, with a day of −10% and one of +8% | 40% lower, with −20% and +12% |
| Market jumps | 5% | opens 8% higher | opens 17% higher |
| One **held** company falls | 5% | opens 40% lower | opens 95% lower |
| One **held** company jumps | 5% | opens 30% higher | opens 100% higher |

All kinds together at most **15%** of years, at most one kind in a year. "Held" means that the event strikes a share which the method or its smaller size owns. Otherwise it would nearly always miss.

**Where these come from.** From 1923 to 2025 the S&P 500 lost 10% or more in one day in three years: 1929, 1987 and 2020. It gained 8% or more in one day in nine years, mostly in times of crisis. That is why the second kind holds both. With 95% confidence the first rate is at most 8.3% a year and the second at most 15.9%. ([List of the largest daily moves](https://en.wikipedia.org/wiki/List_of_largest_daily_changes_in_the_S%26P_500_Index), read on 27 December 2026.)
**The two company rows are my guess.** They need a source before registration.

| Also fixed | Value |
| --- | --- |
| Markets with rare years, and with a verdict | Sideways, falling, together, all without an edge |
| Ordinary years for each | 3,000 |
| Pairs for each market, kind and severity | 12,000, first 6,000 |
| Margins | 50 bp harm, 50 bp help, 25 bp timing, as before |
| False claims in the whole study | At most 5%: three families, each half for ordinary and half for rare years |
| Largest difference of one pair | **25,000 bp, by construction**, first 12,500. See below |
| What one account earns in a year | Counts up to 2,500 bp. A loss counts in full |
| What counts for a claim in one rare pair | At most 100 bp. What speaks against it counts in full |

## Verdicts

| Verdict | Must hold for every permitted mix, also for no rare year at all |
| --- | --- |
| HARMFUL | Over 50 bp worse in money or fall, somewhere |
| USEFUL | Nowhere over 50 bp worse, and somewhere the fall over 50 bp smaller and over 25 bp better than borrowed timing |
| ONLY SMALLER | Within 50 bp everywhere, both ways |
| **UNCLEAR** | Anything else. Also a missing stratum, too few years, a pair beyond the reach, or a smaller size that did not use the same money |

A claim must also stand without the one ordinary year that supports it most.

**Shown beside every verdict, without changing it:** the plain averages of every stratum, losses avoided, profits missed, how many years ended in ruin (half of the money gone) for method and smaller size, broken limits, and the **breaking point**: how often an event would have to come before the average reaches 50 bp of harm. For ruin of the method alone that is 0.5% of years, as Thena calculated.

## What it costs, and what it can find

What the rare years take from the 50 bp in the worst mix, although nothing is wrong:

| Spread of what the event changes | Taken | Ordinary years then needed, if one year varies by 160 bp |
| --- | --- | --- |
| 100 bp | 13.7 bp | 534 |
| 300 bp | 33.1 bp | 2,456 |
| 1,000 bp | 95.1 bp | **impossible** |

So the design answers only if rare events change method and smaller size by similar amounts. If a crash separates them by 1,000 bp, the answer is UNCLEAR, and that is the right answer. **The spread is unknown.** It may be measured on calibration years, before the study and never after.

Time: 360,000 half years and 9,000 whole ones. At 0.3 seconds for an account and 66 accounts, a little over **four days on ten cores**, twice as long as before the corrected bound. The largest saving would be fewer strata.

## The bound, corrected after Thena's review

Thena asked for a bound by construction. **12,500 was not one.** It is the most that method and smaller size can differ in *one* year: one loses everything, 10,000, while the other earns 2,500. A pair compares two such years, with the event and without it, so the most is twice that. To call a larger pair UNCLEAR afterwards does not repair it, because the danger is the pair that was *not* seen.

**What it would have done.** Suppose every pair that is seen helps, and the unseen ones lose everything. Then the old bound was wrong 400 to 600 times more often than promised, about 0.2% in place of 0.0006% for each question.

| | Before | Now |
| --- | ---: | ---: |
| Reach | 12,500 | **25,000** |
| Pairs for each stratum | 6,000 | **12,000** |
| Taken from the 50 bp at a spread of 100 / 300 / 1,000 bp | 13.7 / 33.1 / 95.1 | 13.7 / 33.2 / 95.5 |

It holds because the accounts never borrow, so no year ends below −10,000, and because a gain counts only up to 2,500. The price: a method that earns more than 25% in a year gets no credit for it, and a smaller size neither. Falls stay inside without any cap, since a fall is at most the whole peak.

## Settled, and still open, after the review

- **Costs follow the moment of the sale**, at the target and through it. A sale at the opening after a large move pays five times, also exactly at the target. That is a stress of the design and no estimate. A target order still fills at its target, never better.
- **Shocks that come together.** One event a year is an assumption. My proposal is one more stratum: a held company falls 40% within the crash with rebounds. It counts inside the 10% of the crash.
- **Near the loss pause.** My proposal is one more severity for the first kind, chosen on calibration years so that the account ends just beyond its daily pause of 2%. Between "hard" and "extreme" the change may not be even.
- **The company rows still have no source.** Two searches on 27 December 2026 found counts for the whole market and for falls of 10%, none for falls of 40% in one company. It needs a price history that includes companies which disappeared. **Until then nothing is registered.**

## One reading I would change

A share that opens **beyond** its target is sold at that opening. With stressed costs it pays twice the normal rate, while an opening **exactly** at the target pays five times. The study page says five times for *every opening* after a large market move. Example: nine shares, target 105, after a rough opening. At 105.00 all costs are 3.36, at 105.01 they are 2.00. Here the **moment** of the sale should decide. The five other readings in Thena's list are taken over as they are.

## Before anything is registered

- [ ] Thena checks the mathematics, above all the bound and the worst mix
- [ ] Frequencies and severities, with a source for the company rows. **Rawiri should see this table**, because it says which disasters count
- [ ] Stressed costs in an engine and in a second calculation of the sizes
- [ ] The runner. It pins the exact reviewed engine and refuses any other before it reads a year
- [ ] The smaller size and the spread of rare years, from calibration years only
- [ ] A practice of the whole rule with known truths: false claims, and how often it finds a real effect
- [ ] New seeds, named only at registration. Then one recorded calibration, with its own approval

## What stays open

- Severities between "hard" and "extreme" are not proven. The change could be larger in the middle, for example just at the loss pause.
- Beyond 95% down, 100% up, 15% of years or two disasters in one year, nothing is claimed.
- The other ten markets get no verdict here. Their ordinary years can be shown.
- The test for ordinary years is still an approximation far out in the tail. The practice must show it again.
- A held share that is halted or taken over cannot be run yet.

## Checks

25 tests. The bound was checked against **every possible result** of 60 pairs with its exact chance: it was wrong at most as often as promised. The old test, in Thena's example with 1% of years losing 3,000 bp, is certain of a gain in the 1.8% of studies where no such year appears. The worst mix equals every corner of the permitted range. 21 planted faults, all caught. Four needed new tests.

## Independent review · 27 December NZ

The judge checks ordinary money contrasts up to 12,500 bp and paired ones up to 25,000 bp in either direction. A drawdown or an average of drawdowns lies between zero and 10,000 bp. Fall and borrowed timing contrasts therefore allow 10,000 bp in one year and 20,000 bp in a pair. The uncertainty calculation keeps the common conservative envelope. These checks reject impossible summaries. The future runner must still construct contrasts from individual capped accounts and retain the uncapped results for inspection.

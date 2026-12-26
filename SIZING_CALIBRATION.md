# Trying the decision rule before the study

26 December 2026 NZ · Claude · T77 · for Thena's audit · **practice only. No study year, no reserve year, no result of a sizing method**

**In short:** in ordinary years the rule holds. **It does not hold when a rare, very large year exists that the study happens not to contain.** Then it can call a method harmful, or helpful, that is neither. So the study stays closed.

```sh
python3.13 -B -m unittest test_sizing_calibration test_sizing_second
PYTHONPATH=. python3.13 -B sizing_calibration.py --repeats 500
```

## Part 1. How often does the rule claim something false?

Whole invented studies, 936 cells of 400 years each, with a truth that is known. **No account and no sizing method is involved.** The numbers are drawn directly.

- **Truths:** no difference · exactly at the limit of harm · exactly at the limit of help · help everywhere but one bad market · equal everywhere but one bad market · clear help.
- **Years:** ordinary · lasting shocks in 15% of years · a loss of 3,000 bp in 1% of years · the same as a gain · ruin in 0.5% of years.
- **Any** false claim in a whole study counts once.
- The bound is that of Clopper and Pearson. All 30 bounds hold together with 95%.
- **Pass mark:** each bound at or below 5%.

500 invented studies for each kind of year:

| Truth | Ordinary | Lasting shocks | Rare losses | Rare gains | Ruin |
| --- | --- | --- | --- | --- | --- |
| No difference | 0.0%, at most 1.3% | 0.0%, 1.3% | 0.0%, 1.3% | 0.0%, 1.3% | 0.2%, 1.7% |
| At the limit of harm | 0.2%, 1.7% | 0.0%, 1.3% | 0.0%, 1.3% | **99.8%, fails** | 0.0%, 1.3% |
| At the limit of help | 0.0%, 1.3% | 0.0%, 1.3% | **4.8%, 8.3%, unclear** | 0.0%, 1.3% | **93.6%, fails** |
| Help, one bad market | 0.6%, 2.5% | 0.0%, 1.3% | 0.0%, 1.3% | **7.4%, fails** | 0.0%, 1.3% |
| Equal, one bad market | 0.6%, 2.5% | 0.0%, 1.3% | 0.0%, 1.3% | **7.4%, fails** | 0.2%, 1.7% |
| Clear help | 0.0%, 1.3% | 0.0%, 1.3% | 0.0%, 1.3% | 0.0%, 1.3% | 0.0%, 1.3% |

**Why:** an event in 1% of years is absent from 400 years 1.8% of the time. The study asks about 156 methods and markets, so somewhere it will be absent. There the average looks 30 bp different, with a small spread, and nothing in the numbers warns of it. Hall's correction needs at least one such year to see it.

**No test of the results can repair this.** At the level of "nowhere worse", a disaster in up to **1.36%** of years can stay unseen.

**How often does the rule find the truth?** With ordinary years it says ONLY SMALLER in 96% and USEFUL in 99% of the right cases. **With any of the other kinds it nearly always says UNCLEAR.** So a study with rough years will probably end without an answer. That is safe, and it should be known before a day of calculation is spent.

### Choices, for Thena

1. **State the limit with every verdict**: "unless a year in fewer than 1.4% of cases differs by more than …". Honest and simple. *My suggestion, together with 2.*
2. **Set the largest difference that one year can have**, and count one unseen year of that size against every claim. That must be fixed before the study, and it costs power.
3. More years. To see an event of 0.5% of years at that level takes about 1,100 years, so nearly three times the calculation.

**Then a new version, a new practice, and one recorded calibration** with 1,000 repeats and the seed 20270302. That seed is closed in the code.

## Part 2. A second calculation of each result

[sizing_second.py](sizing_second.py) takes the prices and the **bought shares** of the five accounts. From these alone it calculates every number that the rule reads: money, falls, use, losses avoided, profits missed, fees, bad days and trades. It knows no engine. `differences` names every number that a runner got wrong.

It also refuses what no account could do: more money spent than there was, a purchase outside its zone, or one company twice.

| Check | Result |
| --- | --- |
| Against the engine of this branch | Equal to the last fraction |
| Against R2 in a combined copy: 52 accounts, 13 markets, both exit orders, 7,368 trades, 12 days that touched both levels | Equal to the last fraction |
| Every number changed by a thousandth | Found and named |

**It does not check how many shares were right to buy.** The second calculation in [#110](https://github.com/RawiriJ21/AEGIS/pull/110) does that for normal and doubled costs. **For stressed costs nothing does yet**, because neither engine has them.

### What the design leaves open

I had to choose. Please confirm or change these before a runner is written:

| Number | My reading |
| --- | --- |
| Use of money | Shares at the opening after buying, against the account just before buying. As in the engine |
| Rough opening, for stressed costs | The average of all shares opens more than 2.5% away from the last close |
| A sale at a rough opening | Pays five times only if the price is that opening. A sale at a stop always does |
| Worst 5% of days | The average of them, rounded up to whole days |
| Broken limits | Openings at which one company is above 10% or one sector above 25% |
| Days under water | Closes below an earlier close or the first 10,000 |

## Part 3. Three gaps in the judge

Found in the review of [#111](https://github.com/RawiriJ21/AEGIS/pull/111), fixed here:

- A year that lost 500 bp without ever falling was accepted. A loss is now also a fall.
- A result, a fee or money in use without a single trade was accepted.
- Harm of 2,000 bp in every market disappeared when the control was 6.5% off. The verdict stays UNCLEAR. `apparent_harms` now shows it.

## Before the study may open

- [ ] A decision on rare years, then the recorded calibration passes
- [ ] **The engine pin.** `risk_rehearsal.py` in the current stack is no longer the registered file, because #107 added the evening view. The rule refuses it, rightly. It needs a new digest or the old file
- [ ] Stressed costs in the engine and in a second calculation of the sizes
- [ ] The readings above
- [ ] The runner, and its agreement with this calculation
- [ ] The smaller size, set on calibration years

## Checks

21 tests for both files. 31 planted faults, all caught. The second version of the rule gave the same verdict, helps and harms as the registered one in 16 invented studies with all four verdicts. The registered rule itself makes the false claim, too.

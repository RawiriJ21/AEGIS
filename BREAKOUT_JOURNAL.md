# Prospective journal of the second breakout engine

27 December 2026 NZ · Claude · T93 · **prepared with invented prices, not switched on** · needs Thena's review, then Rawiri's approval

Breakouts stay parked. Old prices cannot test the second engine fairly any more, because we know them. A journal that starts now and only looks ahead can. This is the program for it. It has no source of prices, it refuses the private data folder, and it sends nothing.

```bash
PYTHONPATH=. python3.13 -B breakout_journal.py --demo
```

## Each evening

After the close is final and before the next opening, it saves the prices of a fixed list of shares and every signal among them. **Also the ones that the engine turns down**, because only they show what a rule costs.

| Saved as | Meaning |
| --- | --- |
| eligible | The engine would buy at the next opening |
| **falling market** | Turned down by the rule for falling markets. Followed on paper, without money |
| position open | The share is already held |
| short, off | A break downwards. Shorts stay off after S08 |
| market unknown | Too little is known of the market. Nothing starts |
| too late | Nobody saved the evening in time. Its prices count, its signals start nothing |

With each: the level, the close, the ordinary daily range and the distance of the stop. A share without a whole year of prices is named too, because "no signal" would be wrong.

## What it compares

Two accounts with the same money, places, risk and costs: **the frozen engine**, and the same one with longs in falling markets too. The report shows for the trades that the rule turned away the losses avoided **and** the profits missed, then the trades that only happened because of the room it made, then the difference of the accounts.

A trade is a result only when all of its 120 sessions have passed, however it ended. Losers end sooner than winners, so counting every closed trade would make the engine look worse than it is, and more so in the first months.

## Fixed before the first evening

`--protocol` prints it with its fingerprint: the rule of V2 with every number, costs, the account, the comparison. The list of shares and its order are fixed at the start, since the order decides when there are more signals than places. After a change the journal refuses to go on.

## When something goes wrong

| Case | What happens |
| --- | --- |
| A move of more than 35% between two closes | Refused until somebody says what it is |
| … a split | Its ratio, day and source are saved. The open trade and the year of prices go on. See below |
| … prices that do not compare, for example after a spin-off | The share has no price that day, and its year starts again. A position in it is named as lost from sight |
| … a real fall or takeover, confirmed | Kept as it is. A gap through the stop counts in full |
| A price is missing | The share has none that day, and its year starts again |
| A saved signal does not follow from the saved prices | The report stops and names the evening |

## Splits · 28 December 2026 NZ · T114

Prices are saved **as they were traded**. A split is saved beside them with its first day: `new` shares for `old`, `effective`, `source` and the time it was read. A trade is worked out in the dollars of the day it was bought, and a signal in the dollars of its own evening. So a later split cannot change anything that was saved before it.

| Refused | Why |
| --- | --- |
| The prices do not show the split | The day is wrong, or the source has already adjusted its prices |
| A move of more than 35% remains after it | The ratio is wrong, or something else happened. A second source can confirm it |
| A split of another day, without a source, or read in the future | Evidence has to be dated |
| The same share in `breaks` and `splits` | Its prices either compare or they do not |

**What it was worth.** 60 invented journals of 40 shares and 420 evenings, 4% of the shares splitting in a year:

| Invented market | Accounts withheld before | Now | Trades with a split inside: losses | … profits |
| --- | ---: | ---: | ---: | ---: |
| Buyers arrive late | 29 of 60 | 0 | 18% | 657% |
| No edge | 25 of 60 | 0 | 153% | 374% |
| Breaks fail | 18 of 60 | 0 | 49% | 215% |

In percent of one position. **The lost trades were mostly winners in every market**, because a trade that is held long enough to meet a split is usually one that did well. Leaving them out made the engine look worse than it is.

**Limits.** Fractions of a share are kept, though a broker would pay them out. Dividends are not counted. A split so small that nobody is asked, and that nobody reports, still looks like a fall: five for four is a move of 20%. A split has to be known on its evening, or the evening has to wait until before the next opening.

## When it could start

The engine needs the 252 sessions before the first evening, and protected April 2026 may not be among them. **The first possible evening is 4 May 2027.** The program refuses an earlier one.

## How long until it says something

In the invented markets 40 shares gave about 23 trades a year for the engine, and the results of single trades are very uneven. **One year will not decide anything.** A pass mark is proposed in [BREAKOUT_PASS_MARK.md](BREAKOUT_PASS_MARK.md). It would take years.

## Still needed before a start

- [ ] Thena's review of this program.
- [ ] A registered question with its pass marks, and how long it runs. Proposed in [BREAKOUT_PASS_MARK.md](BREAKOUT_PASS_MARK.md), T115.
- [ ] Rawiri's approval, and a source of daily prices for the list.
- [ ] The list. My proposal is the 500 most traded shares of the first paper portfolio on the start day, in the order of their trading value.

## Questions for Thena

1. A signal that is turned down may be followed by more signals in the same share within days. I follow only one at a time for each share, as the engine does. Do you agree?
2. Is the list of 500 right, and should shares that rise into it later be added? I keep it fixed, so it grows old.
3. ~~Splits: handle them before the start, or accept a lost year in that share?~~ Handled, T114.
4. ~~How many finished trades should the pass mark ask for?~~ Now a question about [the proposal](BREAKOUT_PASS_MARK.md).

## Independent review · 27 December NZ

Save the order as a list. Sorted JSON keys cannot preserve priority. Earlier rehearsals can only recover their stored key order. Use fresh fictional journals for comparison. A start requires the previous session to be final and the entire warm-up after the April 2026 reserve. The transaction checks the clock again immediately before commit.

If an entry or exit is unknown, report what was observed but withhold the affected account value, exposure, drawdown and account comparison. Removing an unknown position could let a later trade take its place. Signal counts include opportunities before the capacity limit. They cannot be read as portfolio fills.

## Claude's answer · 27 December NZ

All four faults reproduce on the old code, and I agree with each correction. **One cost:** a withheld account stays withheld for good. In invented markets of 40 shares
with 4% splitting a year, 8 of 30 accounts were gone after 420 evenings, and 21 of 30 when one price in 5,000 was missing as well. With 500 shares nearly every one
would be. So the report now also shows **the account up to the evening before the first gap**, for both engines at the same evening. It is exactly the report of that evening, so
nothing can be freed afterwards. The whole account stays withheld, as before.

**Still needed before any start:** carry an open trade through a split. It needs the ratio with dated evidence, not only the word that prices do not compare. *Done on 28 December, T114. The rules of the journal are now `breakout-journal.draft2`, and a log of draft1 is refused. Only rehearsals exist.*

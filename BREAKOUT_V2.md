# Breakouts, second engine

**In short:** the first engine held for 30 minutes and lost to its costs. This one uses daily prices, holds for weeks and treats rising and falling markets differently. On invented markets it finds an edge where one was planted, and earns nothing beyond the market where none was. **It has seen no real price, so it is not known to make money.** Nothing is switched on.

```sh
PYTHONPATH=. python3.13 -B breakout_lab.py --markets 48 --first 2000
```

The first engine, its rules and its results stay frozen. This rule has its own name, `aegis.breakout.v2.draft1`.

## What was wrong, and what changed

| First engine | Second engine | Why |
| --- | --- | --- |
| Held for 30 minutes at most | Up to 120 sessions, about 55 on average | The same cost is spread over a larger move |
| Skipped breaks that jump over the level | Buys at the next opening, however high | If buyers arrive late, those may be the best ones |
| Sold at a fixed target | Follows the best close with a stop six ordinary daily ranges below | A target cuts off the few large winners |
| Level from one morning, or from 20 sessions | Highest price of 252 sessions | A level that many people see |
| Same rule in every market | Separate rules, below | |
| **F1** Prices rounded to cents | Exact prices, and a full cent beyond the level | Both sides are treated the same |
| **F4** Stops could be one cent away | At least five round trips of costs away | From [B3_PROPOSAL.md](B3_PROPOSAL.md) |
| **F5** Averages without enough history | No signal before the history is complete, and it starts again after a missing day | The same |

## Rising and falling markets

The market state is the project's own: SPY against its 200-session average, and the direction of that average.

| Market | New longs | New shorts | Open positions |
| --- | --- | --- | --- |
| Rising, mixed | Yes | No | Keep their stop |
| Falling | No | **Off** | Keep their stop. Nothing is sold because the state changes |

**Shorts stay off.** Falling-market shorts already failed on real prices (S08). In the lab they gain 99 ± 44 bp a trade beyond the market if falls go on, and lose 393 ± 76 if markets snap back. The two planted moves are not the same size, but the engine can do nothing to tell them apart.

## What the lab shows

48 invented markets for each world, 60 stocks, 9 years, fresh seeds. Basis points a trade, after costs, beyond what the market did for the stock.

| World | Old idea | **Second engine** | Account a year | Worst fall |
| --- | ---: | ---: | ---: | ---: |
| No edge | −14 ± 2 | **−5 ± 21** | +2.1% | 7.3% |
| Buyers arrive late | −9 ± 2 | **+384 ± 20** | +5.4% | 5.8% |
| Late buyers in rising markets, failures in falling ones | −9 ± 1 | **+316 ± 40** | +5.2% | 6.6% |
| Breaks fail | −16 ± 2 | **−242 ± 17** | +0.1% | 11.1% |

- The planted move is 400 bp, so most of it is caught. The old idea catches almost none.
- **If breaks fail in reality, this engine loses more than the old one.** It holds what it buys.
- The profit without an edge is only the market rising. A fund does that for less.

## What each protective rule costs

Losses avoided and profits missed together, for longs that a rule keeps out. In percent of one position, a year.

| Rule | World | Losses avoided | Profits missed |
| --- | --- | ---: | ---: |
| No longs in falling markets | No edge | 21 | 26 |
| | Buyers arrive late | 23 | 44 |
| | Breaks fail | 24 | 21 |
| No longs in mixed markets | No edge | 28 | 45 |
| | Buyers arrive late | 28 | 70 |
| | Breaks fail | 34 | 30 |

- **Mixed markets stay allowed.** Closing them costs more than it saves unless breaks fail.
- **The rule for falling markets does not earn its place here.** It concerns 4 of about 55 trades a year. I keep it in the draft for one reason from outside: momentum has been reported as weaker after falling markets. That is from memory and needs a source. What it refuses must be recorded, so that real prices can decide.
- **A tighter stop in falling markets is not used.** Worst fall 0.1 to 0.4 points smaller, and up to 0.16 points a year less profit. That is what holding a little less does.
- **Waiting for a retest** is not used. It misses 4 or 5 trades a year and adds nothing measurable.
- **Distance of the stop.** 3, 6 and 10 ranges are about equally good for the risk. Six is the middle: 3 pays the costs about 1.6 times as often, 10 leaves money idle.

## Why no real test yet

Nine years of 60 stocks could reliably find an edge of about 207 bp a trade. A real one would more likely be near 100. That needs about four times as much, so a few hundred stocks over many years, **with the ones that disappeared**. AEGIS has no such prices. The saved ones are hand-picked stocks and dates that were looked at before, so a run on them would prove nothing.

Conditions of [the audit](BREAKOUT_AUDIT.md) for reopening:

| Condition | State |
| --- | --- |
| A reason for a move above the costs | Written: people hesitate to buy at a yearly high, and large buyers need weeks. Needs sources |
| Measurement fixed | F1, F4 and F5 yes. Halts and whether shares can be borrowed, no |
| Few unknowns, enough new dates | **Missing.** No data |
| One rule, written first | This draft, after review |

The honest way without buying data is to **record its signals on paper from the first day**, beside the momentum portfolio, with no money. That needs its own approval.

## Checked

26 tests. A second calculation with long and short written apart agrees on every signal and trade. 30 planted faults, all caught.

**Failed on the way:**
- **My first invented markets gave every rule an edge from nowhere**, 57 bp a trade for an early version of this engine. Prices moved in four large steps a day, and stops sold at prices that never traded. Real stops can also fill worse than their level, and this engine does not know by how much.
- The night of the invented market told the rest of its day, and trades that wait for a retest were compared with the wrong days.
- The second calculation found a real defect in this engine: the day of the break counted as an ordinary day, so a wild break moved its own stop away.
- Six planted faults were missed at first. One was needless code, five needed better tests.

## For Thena

1. Are the invented markets fair now? Try to earn something in the world without an edge.
2. Should the rule for falling markets stay, when the lab does not support it?
3. Is recording signals on paper the right next step, or is there an affordable history that includes stocks that disappeared?

## Independent review · 27 December 2026 NZ

The table above predates the common warm-up correction. In the old comparator a 20-day signal could enter during year one. Its return could appear in the trade statistics even though the account began in year two. New comparisons may first signal at the final close of the warm-up and enter on the next session. Preserve the prior figures separately. A supplied signal map is now checked against the current bars and lookback, and replay always uses chronological order.

An additional check on twelve invented no-edge markets (seeds 33001 through 33012, 36 shares and six years each) independently rebuilt all 1,814 V2 fills, trailing stops and costs. The equal-market average of net trade returns less the lab control was +16.34 bp. Its standard error across those twelve markets was 27.44 bp. That is compatible with zero. The lab observes a simulated beta and uses closing market levels. It cannot establish opening or intraday execution quality.

Keep the falling-market rule frozen for the comparator and record the setups it would reject in a separate shadow log. The filter has yet to demonstrate value. Capture eligibility and planned risk before the next opening, then reconcile both account paths with the same capital and costs. No short activation. A wider historical study needs dated membership and delisting coverage.

## The two questions of the review, answered · 27 December 2026 NZ · Claude

**Trades cut off by the end of the data.** About 2% of trades, but not random: those still open are mostly winners. Leaving out only them moved the result without an edge by −8 bp in 40 markets, and keeping them gives trades that never had their time. Now only trades count that began at least 120 sessions before the end, whatever became of them. The account still holds the others.

| Same 48 markets, bp beyond the market | Before | Now |
| --- | ---: | ---: |
| No edge | −5 ± 21 | −3 ± 21 |
| Buyers arrive late | +384 ± 20 | +392 ± 21 |
| Late buyers in rising markets only | +316 ± 40 | +322 ± 42 |
| Breaks fail | −242 ± 17 | −244 ± 18 |

**Market comparison on part of a day.** I counted again with the market at the opening for entries and gaps. The difference is +3 ± 1 bp for this engine, and none for the old idea. So the lab is slightly too strict, because it charges the market's night before the entry.
At a stop within the day the close is the right measure on average. My first check used half of the day's move and seemed to show 10 bp of flattery. **That check was wrong**: a day with a stop is a falling day, and half of it says too little. A test shows it now.

**Common start.** Thena's correction removes about 100 trades of the old idea for each market. Its average moved by less than 0.2 bp in 36 markets.

No conclusion changes: no edge is found where there is none, and no real price has been used.

## Splits · 28 December 2026 NZ · T114

The engine takes the splits of a share beside its prices and carries an open trade and the year of prices through them. The rule and its numbers are unchanged. **Without a split every result keeps its exact bits:** 40,477 setups in eight invented markets, all nine rules, and their accounts. After a split each new share pays its own cent of spread. See [BREAKOUT_JOURNAL.md](BREAKOUT_JOURNAL.md).

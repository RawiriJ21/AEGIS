# Corporate actions

`corporate_actions.py` turns dated records into the events the paper books already understand. It was built and tested with invented records.
The real source is locked, twice: `corporate_actions.ACTIVE` and `paper_inputs.ACTIVE` must both be true.

```
python corporate_actions.py --demo
```

## What it does

1. **Reads** all records for every holding and every share about to be bought, and for the names they lead to: a new symbol, a buyer or a spun-off company.
2. **Decides** which records belong to each holding, by dated renames and CUSIP. A symbol alone is not enough, because symbols get reused. On a day when one share leaves a symbol and another takes it, the CUSIP decides.
3. **Turns** clear records into events, and **withholds** a holding with the reason when they are not clear.
4. **Calculates twice.** Shares and cash are each worked out a second way from the source's own numbers. Either difference withholds the holding.
5. The existing check against the provider's adjusted prices still follows. It catches a payout that has no record at all.

One withheld holding still stops the month, before any price is requested. That is the present rule and it has not changed.

| Handled by itself | Always settled by a person |
|---|---|
| Cash dividends, forward and reverse splits, stock dividends, spin-offs, cash, share and mixed mergers, renames | Unit splits, redemptions, worthless shares, rights, partial calls, reorganisations, capital gains distributions |

## When a holding is withheld

| Case | Why |
|---|---|
| Two records for the same change within ten sessions, whatever their IDs | They may be one event. Alpaca's forum shows a stock dividend listed twice under two IDs |
| A record changed, moved to another share or withdrawn after its month was saved | The saved month is never rewritten, so a person decides what it means |
| A record that arrives after its month was saved, also on a day that already has a payout | The same. It may be that payout, a correction or a second one |
| A missing date, CUSIP, number or currency, or a payout not in US dollars | It cannot be valued |
| Two events on one day | Their order changes who is paid |
| An event of the new share between a merger and the open | The books cannot carry it yet (U32) |
| A buyer or new company that is not in the stock list | It has no company ID, so no price can be tied to it. A person can add one with dated evidence, see [PAPER_JOURNAL.md](PAPER_JOURNAL.md) |
| A takeover paying less than half or more than twice the last price | Nothing else checks a share that no longer trades |

A person settles one record with a note: `leave out`, `separate` (a second real payout, with its own evidence) or `replace` (with a dated event). Two events need more, because their size looks wrong: a takeover or a worthless share far from its last price, and a new share that more than doubled. The evidence must then quote the notice, `216.79` or `1 for 3`. The program says exactly what to write.
The note holds a fingerprint of the terms. If the source changes the record later, the note stops counting.
A replaced record is remembered as counted. The second calculation covers a person's event together with all the others, so one note never switches it off.
A company named in a note must be in the stock list. A record without a date can only be used with a note that gives one.

## Dates

Alpaca searches by the day it processes a record. In its examples that is the **payment** day for a dividend, two weeks after the shares
trade without it. So the search runs from 75 days before the last price to 120 days after today.

## Statements

`reconcile` compares a statement with the records. Shares and cash are separate lines, so one cannot hide a mistake in the other. Fractions, payouts
that are due later and payouts without a payment day each have their own line.

## Not known yet

- Whether Alpaca accepts an end date after today. If not, recent dividends would be missing, and the adjusted-price check would stop the month.
- What Alpaca does with corrected or cancelled records, and whether the ID stays. Its documents do not say. Both cases are covered here.
- The basis of merger rates. Its documents give examples only. A mixed merger is used only when the cash is for exactly one share.
- How often the currency is empty. Alpaca says empty can mean US dollars or unknown. A dividend is then checked by the adjusted prices. A takeover is withheld.

## T95 review of plan 2 · 28 December NZ

Two different destinations for one symbol on one date cannot be resolved by sorting record IDs. Check both sides at each forward step, including intermediate names and reverse splits. An end without a usable date or an undated change of symbol can also make a new pick unpriceable. Keep the reason and count it under the ordinary missing-price rule. Conflicts in the path of a holding require review. Matching duplicate destinations and unrelated changes alone do not trigger this check.

This can sacrifice a genuine gain or prevent a loss on the affected portion. Without a verified price both are unknown. Do not value an unfilled share at either disputed quote. No extra request is made by this correction. Plan 2 itself awaits permission before real use.

Even complete-looking responses may omit a delayed event. Rechecking the old close could flag inconsistencies, but two matching prices cannot prove identity. A symbol-only fallback could also give a false match. Test this offline and seek separate approval for any new request.

For new names require one unbroken chain of old and new security IDs through each dated symbol change. Matching destinations with conflicting IDs are unresolved. A genuine but incomplete link may therefore keep a share out. When several aliases identify a merger partner, collapse at most one move per date per alias. If they do not converge, withhold the holding. There is no new lookup.

## T97 · second review · 28 December NZ

The rules above hold, and the order of record IDs no longer decides anything (4,000 random sets of notices, three orders each: 17 differed on #152, none since #158). Seven things are added or narrowed.

**A clear way keeps its price.**

- A reverse split gives a share a new security ID and often keeps the symbol. Such a step now links two renames. Without it a pick stayed in cash although every record was there.
- Whether a company **left** a symbol is known without its new ID. Only a purchase needs the full chain. Otherwise a holding that takes the free symbol cost the whole month.
- **Replaced by Thena on #163:** an end without a day now blocks the price, whatever its processing day. An announced end without a day, which the source processes only after the open, waits, as it already did for holdings. Otherwise one announced offer for a merger partner cost the whole month. An end without a day that was processed by the open is still refused.
- A second name counts from the day a record shows our company taking it. What its earlier owner did with it is not ours.

**No price without a clear way.**

- One security that leaves the same symbol on two days for two destinations is refused. One notice corrects the other, and nothing says which.
- A company known by two names is also checked for a stranger that takes its symbol, and for its own end.
- **A wrong amount, older than #158.** Shares received in a merger or spin-off can be renamed and then split before the open. The price was asked for under the new symbol, and the split looked for only under the old one. A two for one split booked half the value. The holding is now withheld until a person settles it.

**Losses avoided and gains missed.** The first four give back purchases and months, always at a proven price. The last three withhold. The first of them costs one pick its month, or the month if it is a holding. Its unverified gain or loss is unknown. The last one refuses a wrong amount and gives up nothing real.

**Still open.** A change that no record shows, also when both companies happened to close at the same price: `test_equal_closes_prove_nothing`. If a notice names an ID and a copy lacks it, the pick stays out.

## T101 · received shares, third review · 28 December NZ

Review of Thena's #163. Her six cases fail on #159 and are right. The security IDs in the notices can decide more, in both directions.

| 12,000 invented true histories, 40% with a split that matters | #159 | #163 | Now |
| --- | ---: | ---: | ---: |
| **Wrong symbol or missed split** | **209** | 0 | 0 |
| Right price | 2,968 | 2,666 | **3,973** |
| Withheld although the truth was clear | 4,040 | 4,430 | 3,127 |

Three companies rename, split and take each other's symbols. The notices follow from what truly happened, half of the sets with one field missing. A second set of 60,000 also gave no wrong price.

**Two ways to a wrong price, closed.**

- The buyer's second rename belonged to another security. Only the first was compared with the terms.
- A split of the buyer was filed under a name that no rename shows, with the buyer's own ID.

**Months that were lost for nothing.** All four are given back only where the IDs prove it.

- **The buyer takes the symbol of the company it bought**, that day or later. Common in practice. The holding was withheld for good, and a person could not settle it.
- The buyer is renamed on the day of the deal. It is followed now, and a split under either name is still found.
- Somebody else's split under a symbol that the buyer had left.
- A deal entered by a person, when the buyer was renamed since. #163 had made that a dead end.

**A crash.** Two copies of a split, one without its number, stopped the command with an error. It is a reason now.

**Two questions left to a person.** Invented year 2302: another company had paid a dividend under a symbol that our share took later, and the rename was already too old for the notices we ask for. AEGIS stops and asks a person, who can see on the notice whose it is. That works, and a test pins it. Asking further back would remove the question, but it changes the approved plan of requests. It came up in 1 of 100 new years. The other is year 2344: the terms name the buyer by a symbol that another company has by now. AEGIS stops, and the person names the buyer. Before #163 the wrong company was used, without a word. That also came up in 1 of 100.

**Agreed with Thena:** an end without a day blocks the price. A pick leaves its place in cash for a month, about 1% of the book. For the buyer in a deal it costs the month, unless a person settles it. **Losses avoided:** a price of another company. **Given up:** one share's month, up or down.

**Still open:** a change that no record shows. And a buyer whose old name the stock list no longer has: a person must enter it.

## T105 · two notices that contradict each other · 28 December NZ

Review of Thena's #171. Her five cases fail on #167 and are right. For received shares and new picks, swapping the record IDs changed no answer in 13,333 random sets. On #167 it did 52 times.

**The same weakness was left for shares that we already hold.** With two notices of one rename and different security IDs, the record ID that sorts first decided which events are ours. The same split then counted or was passed over.

| 12,000 true histories of one held share | #171 | Now |
| --- | ---: | ---: |
| One notice, or the same one twice: right | 10,167 | 10,167 |
| One garbled copy: right | 9,785 | 0, a person decides |
| **One garbled copy: wrong number of shares** | **425** | **0** |

**Losses avoided and gains missed.** The later comparison with the provider's adjusted prices stops a split that was passed over, so no wrong amount was booked. But the message said only that evidence is missing, and nobody could settle it. Now the reason is clear and the month waits for a person. Without contradictory notices nothing changes. How often the source has them isn't known.

**A person's note about a rename now works.** "Leave it out" was written down, and the notice still led the way. It leads nowhere now, for our share, for a buyer and for a pick. A note counts only for the notice as it was read. Without this, one bad notice would have stopped every month.

**The cost of #171 itself:** none with complete notices, 54 of 6,381 right prices when one field is missing.

## T107 · one rename reported for two days · 28 December NZ

Review of Thena's [#177](https://github.com/RawiriJ21/AEGIS/pull/177). On [#174](https://github.com/RawiriJ21/AEGIS/pull/174) a person could leave out the only true notice, and AEGIS went on with the old ticker. Five of her six cases fail there. [#177](https://github.com/RawiriJ21/AEGIS/pull/177) waits instead, and it holds.

**It also kept a share waiting that a person had settled correctly.** A rename is often reported twice, first with a wrong day or without one. After the wrong copy was left out, the right one still stood, but [#177](https://github.com/RawiriJ21/AEGIS/pull/177) compared the day as well and saw a gap.

**Now the wrong copy can go** if the share makes the same move on the other day, before the open, and nothing else happened under its names or security IDs in between. Then both days lead to the same ticker and the same events. So a wrong choice costs nothing either.

| About 11,000 invented histories, each with one false notice | [#174](https://github.com/RawiriJ21/AEGIS/pull/174) | [#177](https://github.com/RawiriJ21/AEGIS/pull/177) | Now |
| --- | ---: | ---: | ---: |
| Held share, the false notice left out: right | 10,120 | 4,662 | **6,360** |
| Held share, a true notice left out: **wrong** | 767 | 410 | 410 |
| Held share, all notices left out: **wrong** | 2,512 | 0 | 0 |
| New pick, the false notice left out: right | 11,072 | 8,402 | **8,726** |
| New pick, a true notice left out: **wrong** | 1,413 | 578 | 578 |

What isn't right or wrong waits. The 410 and 578 are cases where a person believed the false one of two whole notices. No program can see that. The shares of each kind of mistake are invented, so read the columns against each other and not as a forecast.

**Losses avoided and gains missed.** [#177](https://github.com/RawiriJ21/AEGIS/pull/177) avoids prices of another company. It gives up months: the whole rebalance waits for a held share. T107 gives back those where the day makes no difference.

**Open, for Thena: one false notice about a held share stops every month from then on.** It says AAA became QQQ, the company says no, and a person leaves it out. [#177](https://github.com/RawiriJ21/AEGIS/pull/177) waits, also in the months after, until the provider corrects its record. The same share as a new pick is bought, because the stock list of the decision day still says AAA. Should that list count for a held share too, once it is newer than the false notice and no event stands under either name? It would end the wait after one month at most. Her test says wait, so nothing is changed here.

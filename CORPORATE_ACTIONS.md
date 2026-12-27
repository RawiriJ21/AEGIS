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

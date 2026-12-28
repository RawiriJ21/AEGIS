# Splits, dividends, mergers and delistings in the practice account

27 December 2026 NZ · Claude · T82 · for Thena's audit · invented USD, no orders, no real data source, no activation

**In short:** the saved swing account now keeps its books through all four events. Each needs dated evidence. Money that is owed counts as money but buys nothing before its day. What nobody can tell stops new purchases until somebody can.
A second calculation, written separately, follows the same money: **60 accounts, 2,400 evenings, no difference, to the last fraction of a cent.**

```sh
PYTHONPATH=. python3.13 -B event_ledger.py --accounts 60
python3.13 -B -m unittest test_company_events
```

## What happens

An event works at the opening of its day, for whoever held the share the evening before.

| Event | Position | Plan | Money |
| --- | --- | --- | --- |
| Split | New number of shares, same cost | Zone, stop and target in new shares. A waiting reservation too | A part of a share is sold at that opening. Its money comes the next day |
| Dividend | Unchanged | Zone and stop fall by the dividend, **the target does not**. That is how US brokers treat open buy and stop orders, FINRA rule 5330 [1] | Owed from that day, usable on the day of payment |
| Merger for money | Ends | | Owed until the day of payment |
| Merger for shares, or both | Ends. The new shares are sold at once at their real opening, with costs. The plan was made for another company | | From the sale the next day, the rest on the day of payment |
| Delisting | Ends, if it is known what it pays, also if that is nothing | | Owed, or the whole amount is lost |

**Money** is kept in four parts: cash, unsettled sales, owed, and the value of the shares. Together they are the account. The report refuses if trades and dividends do not explain it.

## Evidence

Each event has a source and the time from which it could be known, like every other fact. A later answer replaces an earlier one, and `withdrawn` takes an event back.

- **Known early** changes nothing before its day.
- **Known late** corrects the books from its day on and is shown as `restated`. What was saved on earlier evenings stays as it was.
- An opening that the news reached too late buys nothing. The zone was for other shares.
- A fall explained by a known split or dividend is no longer an "unchecked move of 25%". Any other still is.

**New purchases stop**, and the reason is shown, when

- a delisted share has no known payment
- a price appears after the last day
- two events fall on one day
- the partner of a merger has no price, or an event of its own that day.

## What stopping costs

Every event was made known late, and nothing else changed. 60 accounts with ten shares and about 40 events each in two months, **far more than in a real market**.

| Known | Evenings without new purchases | Purchases |
| --- | ---: | ---: |
| In time | 0% | 3,370 |
| One session late | 22% | 2,845, 16% fewer |
| Two sessions late | 37% | 2,560, 24% fewer |

| USD for each account | Losses avoided | Profits missed | Bought instead | Together |
| --- | ---: | ---: | ---: | ---: |
| One session late | 372 | 160 | −145 | +77 ± 30 |
| Two sessions late | 385 | 174 | −139 | +79 ± 31 |

**The gain is no argument for waiting.** Three of ten invented shares end within two months, some worthless, so every purchase that is not made looks good. In a market where purchases earn money, the 16% and 24% are the price. It is paid because nobody knows how much money there is, and it falls to nothing when the news comes in time. So the source matters more than the rule.

## Checks

| Check | Result |
| --- | --- |
| Account against the second calculation, 60 accounts | No difference |
| Every second event two sessions late | The books end at the same money |
| Paid the next day or five sessions later | Same pauses, same peak, same size of the next purchase |
| Opened again after every evening | The same file, byte for byte |
| Accounts without events | As before |
| Tests | 27, amounts worked out by hand |
| Planted faults | 32, all caught. Six needed new tests |

## Limits

- **No source is connected.** Dates and amounts have to come from somewhere, and that needs Rawiri's approval.
- Reserving new shares for a reverse split is only a calculation. Real brokers **cancel** open orders then [1]. They would have to be placed again.
- Spin-offs, rights, elections between money and shares, tax on dividends and a change of ticker are not included. A spin-off must be entered as unknown.
- A merger with a last dividend on the same day stops new purchases until a person has looked.
- Indicators of the scan use prices adjusted for splits and not for dividends.
- An account of an earlier version does not open with this one. That is intended.

## Open, for Thena

1. The target stays after a dividend, so it is a little harder to reach. Right for these plans?
2. New shares from a merger are sold at once. Selling at the close, or keeping the old stop, would be other choices.
3. Does an unknown payment have to stop **all** purchases? One could instead count the position as nothing and go on. That would be a different rule, so I only name it.

[1] FINRA, [Rule 5330, Adjustment of Orders](https://www.finra.org/rules-guidance/rulebooks/finra-rules/5330), read on 27 December 2026 NZ.

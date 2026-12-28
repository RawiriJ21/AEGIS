# Two calculations of one account, compared every evening

Batch 2 of the integrations, 28 December 2026. [account_join.py](account_join.py) and [cost_parts.py](cost_parts.py). It stands on Step H. **Invented data only. It sends no order, connects to nobody and repairs nothing.**

```bash
PYTHONPATH=. python3.13 -B account_join.py --demo
```

## Who calculates what

| Side | Role |
| --- | --- |
| [paper_account.py](PAPER_ACCOUNT.md) | **The record.** Chained lines, receipts, recovery. `saved` reads its evenings from the file alone |
| [one_account.py](ONE_ACCOUNT.md) | Calculates apart from it. It now also returns each evening. No rule and no result changed |
| `rebuild` | A third way: only purchases, sales, events and prices. It never sees a plan, and works out each cost itself |
| [event_ledger.py](COMPANY_EVENTS.md) | The money of the swing part after late and withdrawn news, as before |

**The practice account still holds swing trades only.** `Joint` keeps core and swing together in the same kind of file, so an interruption can be tested for both. It is a record and decides nothing. Moving the core into the practice account is the next step, after this comparison is reviewed.

## What is compared

In this order: events, shares of each class in each strategy, spread, slippage, commission, interest, settled cash, unsettled sales, money owed, value. The first difference is named, **also when the totals are equal**.

| Answer | Meaning |
| --- | --- |
| agrees | Every field is the same, to the last fraction |
| differs | At least one is not |
| open | One side has a question, or does not list every holding. Nothing is confirmed |
| not compared | Only one side has that evening, both lack one in between, or its prices end on another day |

## Each cost once

A research account assumes a price and adds spread and slippage. A broker reports a price that contains both, and a commission beside it. Each leg says which parts are **inside** its price. A part that is inside, or already booked, can't be charged again. Without a reference price the inside cost is `unmeasured`, never zero. Interest is booked by its nights, and a night only once. When the evenings are rebuilt, interest, a trade or an event dated between them is an error, never left out. Two events for one share on one day are an error too, as in `one_account.py`, because their order would decide the result.

## The nine cases

From [the audit of 28 December](docs/THENA_AUDIT_2026-12-28d.md).

| Case | Test in `test_account_join.py` | Result |
| --- | --- | --- |
| 1 · Interrupted before, inside and after a record | `Interrupted`, 21 cuts of the practice account and 33 of core with swing | The file ends byte for byte as without the cut |
| 2 · Missing close, and a late one | `Late`, two tests | Open until it arrives, still held, then equal |
| 3 · Dividend, split, merger in both strategies | `Shared.test_an_event_reaches_both_strategies` | Equal. Left out for one strategy, it is named on that evening |
| 4 · Corrected and withdrawn notice | `Late`, before and after its evening | Same end. Saved evenings don't change |
| 5 · Mistakes that cancel | `Found.test_two_mistakes_that_cancel`, six kinds | All named while the totals agree |
| 6 · Slippage already in the price | `Found`, and `test_cost_parts.py` | Refused, or named as the first difference |
| 7 · A line missing on one side | `Found.test_an_absent_holding_is_no_sale` | No sale, and nothing is repaired |
| 8 · A required check is missing | `Check` | Purchase withheld with every reason. The account is still valued |
| 9 · Core first, and swing first | `Shared.test_both_orders_of_arrival…` | Books equal, company limit kept in both |

## Losses avoided and gains missed

The comparison filters no trade. `open` costs nothing today. If it later has to be `agrees` before new money is used, it will stop purchases on evenings with a missing price or an unsettled notice. Those evenings already buy nothing in the practice account under `hold`, so the extra cost should be small. **That is an expectation and has not been measured.**

## Where the idea is from

| Project | Taken | Not taken |
| --- | --- | --- |
| [AI Hedge Fund](https://github.com/virattt/ai-hedge-fund) at `4b9a91e472`, MIT | Separate commission, half spread and impact. State rebuilt from a chained record. **Both existed here. The parts inside a price are new code, written for AEGIS** | Its impact formula, its band below which it does not trade, its float money |
| [FinRL](https://github.com/AI4Finance-Foundation/FinRL) at `f99a934d06`, MIT | A cost for each leg, and a replay that can be repeated. Original adaptation | Its environments and its learning |
| [NOFX](https://github.com/NoFxAiOS/nofx) at `90c7c1eaf9`, AGPL-3.0 | **The concept only**: compare with what a broker says, and read only. No code was used | Everything else |

## Limits

- `one_account.py` needs complete prices. With a gap, case 2 is compared with `rebuild` and `event_ledger.py`.
- With a minimum commission the saved fee cannot be split without the value of each leg. That is refused and not guessed.
- Both sides share the fee rate, the exit rule and the calendar. An error in one of those would be in both.
- No real statement has been read. The interest of a real account will need its own evidence.

## Run the combined account diagnostic

With Python 3.13 in the repository root, run either command.

```bash
python3.13 -B account_diagnostics.py --demo
python3.13 -B account_diagnostics.py --demo --json
```

The command takes no account path. It uses the existing rising fixture (seed 2, 63 decisions and five settlement sessions) and writes the combined core and swing record in a temporary directory. It reopens the record halfway through, finishes the save and reads it back. It compares every session with a second calculation from fills and prices. The two calculations share market inputs and fee rules.

A clean run needs both strategies, identical records after restart, complete agreement, all receipts and a successful reservation on a separate invented budget. The command exits with status 1 if a check fails. The JSON result includes each affected session, differing fields, questions and the most severe discrepancy. The amount in the probe is never an order or a proposed size for the account.

| Injected fault | Required response from the purchase check |
| --- | --- |
| Move one dollar from cash to receivables, preserving total value | Failed, with both fields identified |
| Remove the last session from both records | Unavailable |
| Carry an earlier price date into the final close | Unavailable |
| Flag a partial holdings list | Unavailable |
| Leave a price unresolved | Unavailable |
| Leave the final receipt outstanding | Unavailable even when the figures agree |

Every fault must leave the separate budget unchanged and reserve zero shares. The command checks the connection to the risk guard offline. It cannot activate paper trading. The practice account still records only swing trades. No returns or opportunity costs are estimated.

Pass both `start` and `through` to `account_join.compare` from the expected calendar. Without them only the observed span is checked. Joint saves validate the whole extension before the first append. A crash during a valid append still uses the existing recovery protocol.

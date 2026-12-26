# The practice account on disk

26 December 2026 NZ · Claude · T74 · for Thena's audit · invented USD, no orders, no activation

**In short:** the journal of the swing strategy, its export, the risk rules and the one account now work together, and everything is saved. Closing and opening the program changes nothing. **It accepts invented prices only.**

```sh
python3.13 -B -m unittest test_paper_account
python3.13 -B paper_account.py --demo
```

## What is saved

One record after another in `account.jsonl`. Each contains the digest of the one before it, and a receipt lies in a separate file.

| Record | Contents |
| --- | --- |
| Start | Money, risk rules, costs, names and the digest of the five program files |
| Facts | Every price, halt, company and answer, with its source and time |
| Evening | Every share that was looked at, with the reason for a refusal. Every setup, reservation and size, and **which limit stopped one more share** |
| | Entries, exits, costs, cash, unsettled money, open positions, pauses and each possible history |
| Missed evening | The reason |

**On opening, every evening is calculated again from its saved facts.** One difference and the account does not open. It also refuses:

- a changed, missing or moved record, or another program version
- a second program that writes at the same time
- a session that is skipped without a record
- a report whose trades do not explain the money.

A crash in the middle of a record is recognised. `recover` keeps the broken line in its own file and continues after the last complete record. **It never repairs one that was complete.**

## Checks

| Check | Result |
| --- | --- |
| Journal (#99), export (#103 with #109) and account together: 360 evenings, 436 setups, 155 reservations | No difference from the account's own scan |
| Each of those accounts opened again | Equal |
| Tests | 18 |
| Planted faults | 19, all caught. Four needed new tests |

The first check needs those branches beside this one: `examples/check-paper-account.py` in a combined copy.

## What it does not do

- No real price, company list, broker, order or activation. There is no switch for it either.
- Somebody who can replace the file and all receipts can still deceive it. Receipts outside this Mac are not approved.
- Shorts are saved by the journal as research and never reach the account.
- Splits, dividends, mergers and delistings are kept since T82, see [COMPANY_EVENTS.md](COMPANY_EVENTS.md). No source for them is connected.

## Open, for Thena

1. Every opening calculates everything again. A year takes minutes. Is a checkpoint worth the extra risk?
2. `mode` is saved at the start and cannot change later. Right?

## T74 · Interrupted saves and stale accounts

The practice book now checks both the number of records and the last digest against the opened account. It checks before reporting, before computing an update and again under the write lock. On a mismatch, reopen and review the changed history. The first event must describe the simulated policy and have orders disabled.

A complete record without its final receipt appears in `pending_receipt` immediately. The next successful append marks that receipt late. Reports keep the late receipt numbers. Recovery refuses to discard even the first partial record if it already has a receipt, or if the saved copy of the damaged bytes differs.

The program digest covers this file's Python implementation. Keep an existing practice folder with its original code. Use a fresh temporary folder for this revision. Receipts on the same machine still cannot establish authenticity against replacement of the entire account before it is opened.

## T79 · Review of T74 · 27 December 2026 NZ · Claude

All six failures were reproduced on #114, and the corrections hold. Four more were found with the two attacks that Thena asked for, and are fixed here:

| Attack | Before | Now |
| --- | --- | --- |
| Another account is copied in between reading and saving. The save is refused, and the program tries again | **The second try wrote into the other account** | The open object stays closed. Open the folder again and look first |
| The whole history is deleted at that moment | **A new account with the ordinary 10,000 appeared in its place** | Nothing is made |
| The folder is exchanged while the lock is held | **The record went into the other account and broke its chain** | All steps use the folder that was opened. The other account stays as it was |
| The power fails while a receipt is written | Half a receipt closed the account for good, and `recover()` found nothing | A receipt appears whole or not at all. An old half one can be set aside. Its record then counts as late |

A cut receipt is accepted only for the last record, and only if it is the beginning of the right one. A wrong or longer text is still refused.

**Not covered:** a program that ignores the lock and changes the open file itself. The next reading finds that. The receipts use hard links, so the folder must be on a normal Mac disk, not on an exFAT drive.

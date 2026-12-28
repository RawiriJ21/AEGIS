# Paper trading journal

Private, on Rawiri's Mac, append only. **Not switched on.** It stores decisions and simulated prices. It cannot place orders.

```bash
.venv/bin/python -B paper_journal.py --rehearse
.venv/bin/python -B paper_journal.py --status
.venv/bin/python -B paper_journal.py --verify
```

## The monthly steps

`paper_run.py` does one step at a time. Every step that asks for real data or writes to the real journal is locked, and the real journal itself also
refuses to save while `paper_inputs.ACTIVE` is false. `--demo` runs two whole invented months.

| Step | What it does | Lock |
| --- | --- | --- |
| `--status` | What is saved and what is due. Reads only | None |
| `--check 2026-12-31` | Builds that month's stock list and asks for its planned prices. Says how many stocks are complete and what is missing | `paper_run.CHECK`, for one month at a time |
| `--start 2027-01-29` | Chooses the first month | `paper_inputs.ACTIVE` |
| `--decide` | Builds the stock list, asks for the planned prices and freezes the ranking | `paper_inputs.ACTIVE` |
| `--record` | Reads corporate actions, then opening prices, then rebalances | That one, and `corporate_actions.ACTIVE` |
| `--miss`, `--review` | Logs a missed month, or a review of a holding without a price | `paper_inputs.ACTIVE` |

**A check cannot become a decision.** It is given no journal and never compares scores. Its provider refuses anything outside that month's plan, and
the journal refuses that provider. The result holds counts and problems, never picks, scores, prices or returns. Bars set aside are counted without their prices. The clock is read again at the end, so a check that finishes
after the window is refused. The command ends with 0 if everything was complete, 3 if something was missing and 1 if it stopped.

**Company IDs come from the checked stock list.** One given by hand can only add a share the list has no ID for. It cannot replace an ID.
It needs four facts: `id`, a written `source`, the `effective` day from which the symbol meant that company, and `available`, the exact time that evidence
could be read. Evidence from after its use is refused, and so is an effective day after the event that needs it. The same goes for a note that adds an ID to a
decision's stock list, under `identity`. `paper_notes.json` was made for the 2025 dry run and does not have it yet.

One company gets a second symbol only through complete renames: a day, both CUSIPs, each step later than the one before, the CUSIP carried on from step to
step, and all of it before the symbol was used. The opening price is then asked for under the symbol valid at that open. Saving and `--verify` check all
this again from the saved evidence. The SEC company list must have been saved before it is used.

**Two limits apply to a check and to a decision, and the first one counts.** The stock list must be made inside the decision window. The type file
may be no more than 100 days old that day. For 31 December the window closes on Tuesday 5 January, 3.30 am NZ. The file for July to September only becomes too old
at the end of 8 January in New York. So the limit is **5 January**. The command works out both and shows the first.

**The day's volume must be final.** Nothing is asked before 1 am New York time on the next day, which is 7 pm NZ from November to March.

**The first month is chosen once**, before anything else is saved and before that month's window closes. Months before it are "not started". They are
never counted as missed. After that, every month that is left out is a miss, as before. Without a choice the test begins with December, as before.

**An empty journal is not the same as a missing one.** A note beside the folder, `paper-journal-v1.json`, holds the number of records and the latest
receipt. If the journal is gone, shorter or replaced, everything stops and no new one is made. Leftover files and the last backup are looked at too, also by `--start`. If the backup drive is not
connected or its receipt is damaged, a first journal is refused until it can be read. A new backup cannot replace the note of one that holds a journal, while the journal itself is gone. If the
note and every trace are deleted together, only a backup or a receipt kept elsewhere can show it.

**Which days `--record` asks opening prices for.** Only the new session, and the day on which each held share last had a real price. The earliest possible day is
**4 January 2027**, so no opening price of 2026 is ever needed:

| First month | First recording asks for | Second recording asks for |
| --- | --- | --- |
| 31 December 2026 | 4 January | 1 February, and 4 January for what is held |
| 29 January 2027 | 1 February | 1 March, and 1 February for what is held |

A share that was halted keeps its older day. A day from before the first portfolio is refused before anything is sent. The ranking uses closes and volumes only: another opening price in its answer, or extra columns, change nothing.
An opening price outside the range of its own day still makes that bar unusable, as before.

## What each record keeps

| Record | Inputs | Audit trail |
| --- | --- | --- |
| Decision | Every row the ranking used | The full stock list with its source, capture time and evidence, halts, requests made, refused symbols and rejected bars |
| First month | None | The chosen month and the months that were not started |
| Opening prices | Opening prices and corporate actions | Raw, split and fully adjusted prices, dated events with evidence, the corporate action records they came from, changed past prices, requests, refusals and rejected bars |
| Failed try at opening prices | None | The exact error, every request that was sent, when, and whether the provider, the prices or our own side failed, or that it is unclear. The month stays open |
| Missed month | None | The reason, whether a decision existed, how many tries failed and whether it was a choice |

`--verify` recalculates every record from its inputs, then checks that the audit trail leads to those same inputs. Records without a
trail are counted and shown. The provider's own files are not kept, so a wrong price that looked valid cannot be traced further back.

An incomplete trail is refused before it is saved. Every day without trading needs a halt notice or the provider's own zero-volume bar. Every holding was compared with its last price, or the trail says why not: no opening price, ended for cash, or became another share.
Every holding that kept its identity and has an opening price must have been compared with its last price.

A **review** is its own record: the holding, what was found and the evidence. It is required once the last real price is more than 60 days before the decision.

## Deadlines

If the computer stops while a record is being saved, the journal says so. Complete records are safe. The next decision or opening
undoes the half-saved one by itself, or run `paper_journal.py --recover`.

The clock is checked before the first request, before every later request and again just before saving. If time runs out, nothing is
completed and the month is logged as missed. If requests were sent for opening prices, the failed try is saved at once. One saved more
than five minutes after the window is refused, and so is one without its requests.

**Each try is noted before its first request leaves.** The note names the frozen decision and that request. It cannot be changed or
removed, and the next record lists it. So a crash leaves a trace, and a month cannot be closed while a try is still open.

**Only one try runs at a time.** A second one is refused before it asks for anything. The Mac frees the lock by itself if the program crashes. The
clock is read again after the note is saved. If the window has closed by then, the request never leaves.

**Each saved try is followed again.** Which requests are sent, in what order and in what groups follows from the frozen decision, the
dated events and each answer. `--verify` repeats those steps, works out the cause from the answers and the saved error, and finds the
same shortage of prices again. A list that was typed in or shortened does not fit. Someone who can run the code could still build a
perfect copy without sending anything. Only a record held by the provider could show that.

A try counts as withheld prices only when the provider failed or too few prices came back. Refused symbols, no internet and problems on
this Mac are our side. So is any error that is not on the list of known service failures, and "network error", which only means an error nobody recognised. A connection
that ended without a complete answer is kept as unclear, because this side can cause it too, so it takes another try to show which. That covers a refusal, timeout, reset,
abort, broken pipe, TLS error, an answer cut off part way and a malformed status line. A complete answer such as HTTP 503 is evidence. Its status and headers must be complete, and so must
its body if it declared a length or came in chunks. Prices that make no sense count against the provider only if the answer declared where it ends.
A failed certificate check, wherever it hides behind another error, is a security stop on our side. It is never an excuse and nothing is accepted. An unclear try never hides an earlier crash or a failure of ours. `--report` shows whose failure
it was and the technical reason apart. The full error is kept.

## Why a receipt must leave this Mac

The journal can show that a record was changed. On its own it cannot show **when** it was made, because it trusts the Mac's clock. It
also cannot show that newer records were removed. Someone with full access could rebuild the whole file. A receipt held elsewhere
closes both gaps.

**After every record**

1. Copy the 64-character receipt from `--verify`. It contains no holdings, prices or personal details.
2. Post it with the decision date to the agreed pull request on GitHub. GitHub adds its own time.
3. For a decision, do this **before the US market opens**. A later receipt does not prove the ranking was frozen in time.
4. Before the next record, and after any restore, run `--verify RECEIPT` with the last posted receipt.

**If the receipt is late or missing**, keep the record and say so in a journal note. Treat the month as "time not proven" and count it
as a process failure. Never delete it, back-date it or repeat the decision.

**Still to agree:** which pull request to use, and who may post. Posting needs Rawiri's approval. GitHub comments can be edited, so
Thena or Rawiri should also keep the receipt somewhere else.

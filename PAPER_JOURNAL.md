# Paper trading journal

Private, on Rawiri's Mac, append only. **Not switched on.** It stores decisions and simulated prices. It cannot place orders.

```bash
.venv/bin/python -B paper_journal.py --rehearse
.venv/bin/python -B paper_journal.py --status
.venv/bin/python -B paper_journal.py --verify
```

## What each record keeps

| Record | Inputs | Audit trail |
| --- | --- | --- |
| Decision | Every row the ranking used | The full stock list with its source, capture time and evidence, halts, requests made, refused symbols and rejected bars |
| Opening prices | Opening prices and corporate actions | Raw, split and fully adjusted prices, dated events with evidence, changed past prices, requests, refusals and rejected bars |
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

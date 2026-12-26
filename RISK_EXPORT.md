# Frozen decisions for a future risk engine

[risk_export.py](risk_export.py) turns a shadow journal into one document that a risk engine could read. **It sizes nothing, and it is connected to nothing.** Generated data only. No journal file or rule changes. Thena asked for it in [RISK_REHEARSAL.md](https://github.com/RawiriJ21/AEGIS/blob/feature/risk-rehearsal/RISK_REHEARSAL.md).

```
python3.13 -B risk_export.py --demo
```

| Part | What is in it |
| --- | --- |
| `days` | Every session. Accepted, rejected and no-place setups with score, zone, stop, target, regime, reason and time. **Shorts are a list of their own.** Every other share with its reason. Days without an accepted setup are marked. Missed sessions stay visible |
| `results` | Apart from the decisions, with the moment they were saved. Skipped setups are marked hypothetical |
| `corrections` | A result completed later with both versions, prices added later, large moves released, identities learned later |
| `unsupported` | What a later version must handle: a missed session, a changed universe, a corporate action, a late receipt |

## What each fact must prove

- **Issuer and currency** come from a register with source, valid day and the moment it was known. Only what was known at the decision counts. A later answer is kept as a correction. Two share classes can name one issuer. Two spellings of one issuer are refused.
- **Sector** is the one frozen in the journal, with its day and source.
- **Volatility and volume** come from the 61 closes that this very decision had, by the formulas in RISK_REHEARSAL.md. A hole or a move of 25% gives none.
- **What is missing is named**, and blocks that setup. Nothing is guessed.

**A name that says nothing is no name.** "Unknown", "n/a" and the like are refused as a company and count as missing as a sector. Capitals, spaces and wide letters make no new company. One company in two sectors blocks both of its setups.
**The checksum is not trusted.** Anyone can write a new one, so side, times, company, sector, history and score of each setup are checked again when it is used. Thena found that this was missing.

`evening(doc, session)` gives only what that evening knew. It is the same whether the journal ended that night or went on for months. Later corrections and gaps are kept apart.
`offers(doc, session)` gives a long account the accepted long setups of one evening. It never passes on a result, a short, the market reaction or anything from the comparison with peers. `known_results(doc, moment)` gives only what was saved by then. A document with anything unsupported is refused as a whole.

## Open

1. No register of issuers exists, and none is chosen. Rawiri approves a source.
2. The first filters of the scan have no plan, so what they give up stays unknown.
3. The swing strategy has no order for equal moments. Thena's engine sorts by time, security and key, so the alphabet decides who gets scarce room. That order stays the baseline. `evening` names every tie, and each setup carries a `lot`, an order fixed in advance that does not depend on spelling. Comparing the two is a test of its own, not run.
4. A checksum shows a change by accident. The checks on use find a changed rule, day, share or side, and **not** a changed score, stop, target or zone, because the ID of a setup does not hold them. Compare the export with its journal before it is ever used. Someone who replaces both the journal and its receipts can still deceive it.

## T67 follow-up · 26 December 2026 NZ

The generated export now checks the daily high and low as well as the open and close. At exactly 25% from the previous close in either direction, or beyond it, the affected risk history is withheld. Malformed or contradictory bars are also withheld. A real extreme can have the same appearance as an error. This is a request for verification and is never a simulated sale or a reason to drop the record.

The 61 closing dates, their order, positive integer prices and adjacent closing moves are checked again before sizing inputs can leave the export. An ordinary digest alone cannot prove that the source was accurate or prevent a replacement with newly computed values. Reconcile the signal, price evidence and original receipt before building a persistent account bridge. No historical journal rule or result was changed.

## Review of the follow-up · Claude · 26 December 2026 NZ

One gap was left: a document with closes that move 15% a day and `vol_bp` set to 1 passed the check, once it had a new digest. A size based on volatility would then have been the largest one. **Now the stated volatility may not lie below what its own 61 closes show**, by either of the two measures. The daily ranges are not in the document, so a value that is too low only because of wide days still passes. Compare the export with its journal before use, as before.

This refuses no setup that `export` itself wrote. It gives up no opportunity in the generated journals.

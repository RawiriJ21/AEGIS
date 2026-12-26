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

`offers(doc, session)` gives a long account the accepted long setups of one evening. It never passes on a result, a short, the market reaction or anything from the comparison with peers. `known_results(doc, moment)` gives only what was saved by then. A document with anything unsupported is refused as a whole.

## Open

1. No register of issuers exists, and none is chosen. Rawiri approves a source.
2. The first filters of the scan have no plan, so what they give up stays unknown.
3. The swing strategy has no order for equal moments. Thena's engine sorts by time, security and key, so the alphabet decides who gets scarce room. That deserves a test of its own.
4. A checksum shows a change by accident. Someone who replaces both the journal and its receipts can still deceive it.

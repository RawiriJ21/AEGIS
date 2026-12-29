# Forward swing: plan and what depends on what

29 December 2026 NZ · Claude · engineering only, authorised by Rawiri on 29 December 2026 · [specification](SPECIFICATION.md) · [guide](GUIDE.md) · [readiness](READINESS.md) · [providers](PROVIDERS.md) · [tests](TEST_REPORT.md) · [for Thena](THENA_HANDOFF.md)

```
frozen strategy: swing_freeze.json, swing/, indicators, feeds, history        (not touched)
        |
swing_adapter  sessions  payoffs                      snapshots  shadow_journal  confidence
        |                                                        |
forward_rules      dates, limits, the switch                     |
        |                                                        |
        +-- forward_universe     who                             |
        +-- forward_prices       saved answers, one checked view |
                |                                                |
                +-- forward_swing     verdicts                   |
                +-- forward_settle    first calculation          |
        forward_check                 second, imports none of them
                |                                                |
        forward_journal  <---------------------------------------+
                |
        forward_report  ->  forward_page  <-  forward_watch (optional, off)
                |
        forward_run          rehearsal, schedule, page
```

An arrow back does not exist: no decision imports a result, a report, a page or the monitor. Tests hold that.

## Branches

| Order | Branch | What it is | Waits for |
| ---: | --- | --- | --- |
| 1 | `fix/review-180`, `fix/step-g-findings` | Three corrections of Step G by Claude, then Thena's three | Checked by Thena |
| 1b | `fix/step-g-proof-nz`, `fix/step-g-followup` | Thena's further corrections, and a small follow-up by Claude | Thena, for the follow-up |
| 2 | `integrate/step-h-ready` | Steps T107, T108, G, H and #204 in one | 1, then Thena and Rawiri |
| 3 | `integrate/integrations-ready` | #183 to #203 and the records, on 2 | 2, then the same |
| 4 | `forward/engine` | Dates, universe, prices, adapter, both calculations | 2 |
| 5 | `forward/journal` | Journal, statistics, page, monitor, rehearsal | 4 |
| 5b | `fix/forward-range-nz`, `fix/forward-range-followup` | Thena's correction of the range, and what it leaves open | Thena, for the follow-up |
| 6 | `docs/forward-records` | Roadmap, handoff and these documents | 3 and 5b |

4 and 5 need Step H only. They do not need the integrations and do not touch `company_evidence.py`.

## Decisions on the way

- **The journal is a new one.** The shadow journal can only hold invented data and says so in every record. The new one uses its storage and receipts, with its own schema, folders and rules, and works out again everything it holds.
- **Security IDs stand where the frozen screen expects tickers.** So a new ticker cannot swap a company.
- **History is cut at a split and never converted.** Converting needs a trusted ratio, and the frozen rule did not do it.
- **Decisions wait until the volume is final**, at 1 am in New York. In 1,600 invented verdicts with 10% of the volume missing, 93 changed and 65 of 201 plans were lost.
- **No provider connection was written.** Only readers for saved answers, and one gate that checks the dates before the switch and the switch before the source.

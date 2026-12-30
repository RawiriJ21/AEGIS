# Forward swing: plan and what depends on what

30 December 2026 NZ · Claude · engineering only, authorised by Rawiri on 29 December 2026 · [specification](SPECIFICATION.md) · [guide](GUIDE.md) · [readiness](READINESS.md) · [providers](PROVIDERS.md) · [tests](TEST_REPORT.md) · [for Thena](THENA_HANDOFF.md)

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

Three merges are left. Each draft holds the ones before it.

| Order | Merge | What it brings | Drafts inside |
| ---: | --- | --- | --- |
| 1 | [#207](https://github.com/RawiriJ21/AEGIS/pull/207) `integrate/step-h-ready` | Journals, trade table, the account on disk, all corrections of Step G | [#180](https://github.com/RawiriJ21/AEGIS/pull/180), [#182](https://github.com/RawiriJ21/AEGIS/pull/182), [#206](https://github.com/RawiriJ21/AEGIS/pull/206), [#212](https://github.com/RawiriJ21/AEGIS/pull/212), [#213](https://github.com/RawiriJ21/AEGIS/pull/213), [#215](https://github.com/RawiriJ21/AEGIS/pull/215), [#217](https://github.com/RawiriJ21/AEGIS/pull/217) |
| 2 | [#208](https://github.com/RawiriJ21/AEGIS/pull/208) `integrate/integrations-ready` | The integrations | [#183](https://github.com/RawiriJ21/AEGIS/pull/183) to [#189](https://github.com/RawiriJ21/AEGIS/pull/189), [#191](https://github.com/RawiriJ21/AEGIS/pull/191) to [#203](https://github.com/RawiriJ21/AEGIS/pull/203), [#205](https://github.com/RawiriJ21/AEGIS/pull/205) |
| 3 | [#211](https://github.com/RawiriJ21/AEGIS/pull/211) `docs/forward-records` | The forward test, its start without a date, the records | [#209](https://github.com/RawiriJ21/AEGIS/pull/209), [#210](https://github.com/RawiriJ21/AEGIS/pull/210), [#214](https://github.com/RawiriJ21/AEGIS/pull/214), [#216](https://github.com/RawiriJ21/AEGIS/pull/216), [#218](https://github.com/RawiriJ21/AEGIS/pull/218) and `forward/readiness` |

The forward test needs Step H only. It doesn't need the integrations and doesn't touch `company_evidence.py`.

## Decisions on the way

- **The journal is a new one.** The shadow journal can only hold invented data and says so in every record. The new one uses its storage and receipts, with its own schema, folders and rules, and works out again everything it holds.
- **Security IDs stand where the frozen screen expects tickers.** So a new ticker cannot swap a company.
- **History is cut at a split and never converted.** Converting needs a trusted ratio, and the frozen rule did not do it.
- **Decisions wait until the volume is final**, at 1 am in New York. In 1,600 invented verdicts with 10% of the volume missing, 93 changed and 65 of 201 plans were lost.
- **No provider connection was written.** Only readers for saved answers, and one gate that checks the dates before the switch and the switch before the source.

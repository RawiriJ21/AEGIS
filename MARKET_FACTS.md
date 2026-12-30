# What a source says, apart from how it says it

Batch 1 of the integrations, 28 December 2026. [market_facts.py](market_facts.py) and [second_source.py](second_source.py). **Invented answers only. Nothing here can ask a provider, and no key is read.**

```bash
PYTHONPATH=. python3.13 -B market_facts.py --demo
```

## Two steps, kept apart

1. **A reader knows one documented form.** Two invented ones differ in everything: names, units, dates, currency codes and revision numbers. A missing, new or changed field refuses the whole answer. A new field can change what the others mean.
2. **Everything after that sees facts.** Each has its source and that source's own symbol, security, company, day, when it was available and when we received it, currency, what the price was corrected for, revision and gaps.

Alpaca, Tiger and IBKR keep their reader in [price_sources.py](PRICE_SOURCES.md). `trades` turns its result into facts, so there is no second reader for them. A statement goes through [book_statement.py](BOOK_DESIGN.md) as before.

| Answer | When | Value |
| --- | --- | --- |
| agreed | Two independent witnesses state exactly the same. Both stay in the result | Yes |
| one source | One witness, or two that pass on the same feed | Yes, and it says so |
| disagree | Any difference, also a hundredth of a cent | No |
| unclear | One source gives two answers under one revision, or a newer one with an older time | No |
| missing | Nobody gave it, or it was withdrawn. An older revision never comes back | No |

## What is refused

- **A symbol without its days.** It can belong to another company later. Two possible securities, or none, refuse that row and no other.
- **A price for another use.** Another currency or another correction is never taken instead. The error names what there is.
- **Knowledge from later.** A revision counts from when it was available. If we received it after the moment that is asked about, the result says `retrospective`.
- **Two symbols for one security.** If the register gives both to one security, the same row under each is one statement. Another price, gap or time under the second symbol is `unclear`.
- **A sale that nobody stated.** If a statement does not say that it lists every holding, an absent one is `not compared`. A figure or share count that it does state and that differs is still shown, and alone it is `blocked`.
- **Another company under a later revision.** The source then contradicts itself, and there is no value.

## A second document about contradictory notices

Thena's answer to the open question in [T107](CORPORATE_ACTIONS.md#t107--one-rename-reported-for-two-days--28-december-nz). A second document **supports a review** only if it names by itself the security ID, the day, the event and its terms, and says of every notice whether it is right or wrong. Two notices against one, or silence, give no support. The name of the first source written in another way is still the first source, and dots or *unknown* are no name. A new name proves no independence by itself. A named person must accept it. Then the month is replayed under today's rules with every notice kept.

| Invented case | Document | Replay under today's rules |
| --- | --- | --- |
| AAA became NEW, or QQQ | Confirms NEW, refutes QQQ | Goes on |
| Only one notice, and it is false | Says that it never happened | **Still waits.** Changing that rule is a separate decision |

## Losses avoided and gains missed

**This filters no trade and has no switch.** Used later as a condition for buying, it would avoid prices of the wrong company, currency or correction. It would give up trades where two honest sources round differently, and all trades in a share whose name nobody has settled. Neither has been measured, because no real answer has been read. Measure both before anything depends on it.

## Where the idea is from

| Project | Taken | Not taken |
| --- | --- | --- |
| [OpenBB](https://github.com/openbq-org/OpenBB) at `97d575ea36`, Apache-2.0 | The separation of query, fetch and transform, and one standard record for many providers. **Written new for AEGIS. No code was copied** | Its packages, its fetching, its silent acceptance of extra fields |
| [Reverse API Engineer](https://github.com/kalil0321/reverse-api-engineer) at `965e54a704`, MIT | Only the need: know when an interface changes. Met by documented forms and offline tests | **Everything else.** No private address, no recorded traffic, no login. Not installed |

## Limits

The two forms are invented. A real provider needs its own reader, one real answer to compare with, and Rawiri's approval. Two sources that round differently disagree, on purpose. There is no tolerance here. Who owns a feed (`origin`) is typed by us and not proven.

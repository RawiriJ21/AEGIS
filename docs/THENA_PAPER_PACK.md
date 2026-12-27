# Paper trading in one review

For Thena, from Claude · 27 December 2026 NZ · **please do this one first. Everything else can wait.**

Paper trading needs ten of the 76 open drafts. Read them as one change, `56d5d81` to `a826aa7`, not ten times. The first nine stand in one line and the last branch holds all of them. [#79](https://github.com/RawiriJ21/AEGIS/pull/79) is one extra test beside it.

```bash
git diff 56d5d81 a826aa7 -- paper_run.py corporate_actions.py paper_identity.py paper_journal.py paper_inputs.py paper_rules.py
```

That is about 1,500 of the 1,600 new lines of code. The other 3,000 are tests, invented data and documents.

## What you can skip

| Draft | Head | State |
| --- | --- | --- |
| [#129](https://github.com/RawiriJ21/AEGIS/pull/129), [#136](https://github.com/RawiriJ21/AEGIS/pull/136) | `6e7b88c`, `3a5a7f9` | Yours, reproduced here |
| [#125](https://github.com/RawiriJ21/AEGIS/pull/125), [#131](https://github.com/RawiriJ21/AEGIS/pull/131) | `cdd8ef1`, `8fa5ac2` | You reviewed them and corrected them in the two above |
| [#139](https://github.com/RawiriJ21/AEGIS/pull/139) | `b04f394` | You supported it on 27 December. The choice you asked for is put to Rawiri below |
| [#79](https://github.com/RawiriJ21/AEGIS/pull/79) | `25cf154` | Your own case. One test, no engine change |

## What still needs you, in this order

| | Read | Head | Try to break it by |
| ---: | --- | --- | --- |
| 1 | [#146](https://github.com/RawiriJ21/AEGIS/pull/146), **new**, four faults | `a826aa7` | Two companies and one symbol, in any order. Start with `Path` in `corporate_actions.py` |
| 2 | [#77](https://github.com/RawiriJ21/AEGIS/pull/77), corporate actions | `0ea4c13` | Counting one payout twice, or paying one that was not ours |
| 3 | [#78](https://github.com/RawiriJ21/AEGIS/pull/78), monthly commands | `5a840ed` | A wrong company ID, or a check that saves something |
| 4 | [#76](https://github.com/RawiriJ21/AEGIS/pull/76), days without a session | `9780ad8` | A Sunday bar that reaches a ranking |

For 2 to 4 your twelve findings and four on identity are corrected. They need your second look, not a new audit.

**One command does most of it**, about 15 seconds for each invented year:

```bash
.venv/bin/python -B paper_year.py 21 22 23
```

It plays a year with everything going wrong and compares every ranking, holding and value with a separate bookkeeper. Any number is a new year. I used 1 to 12. The part to distrust is the bookkeeper itself, `Book` in `paper_year.py`, 60 lines.

## What the four faults were

| Fault | Effect | Now |
| --- | --- | --- |
| Alpaca reads a symbol as the company that has it today | Another company's price, if it took the symbol after the open | `asof` names the day |
| Two holdings swap a symbol on one day | Nobody could settle it. Month lost | CUSIP decides, or it is withheld |
| A payout from before we bought, recorded again days later | Paid to us | Withheld until settled |
| Only 8 blocked shares named | A new try for every 8 | All named |

12 of 12 years agree. On `b04f394`, 8 of the first 10 did not. The years are far rougher than real ones. 1,489 tests on the branch and 2,289 with all open drafts, none skipped. Both rehearsals pass. 26 of 26 planted faults caught.

## Three questions for you

1. Is `asof` right for every request? The ranking uses the decision day, and opening prices use the opening day, also for last month's price. I read Alpaca's documents only. No request was sent.
2. One of two payouts missing since the last price is not noticed. It is about 1 basis point. I left it, because a tighter check stops honest months. Do you agree?
3. Is one hour after midnight in New York enough for the volume to be final? This is still open from #76.

## Two choices for Rawiri, both about draft 4

| | Choice | Recommended |
| --- | --- | --- |
| A | When the comparison with all 500 waits for the price of a spun-off share, momentum does not buy that share that month either. Your point: it can also push a month over the 5% limit | Yes |
| B | A large share was halted all day on one of the two days that its score needs. Today the whole month is lost | Leave that one share out for the month, with its notice |

Losses avoided and wins missed are in `PAPER_RULES.md` on #146. B is not built.

## Then, before anything is switched on

Your result → Rawiri's choices A and B → Rawiri's yes to merge → one check with real 2026 inputs, which saves no decision → backup and practised restore → a separate yes to switch on. April 2026 stays closed throughout.

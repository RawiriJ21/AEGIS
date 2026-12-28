# Paper trading in one review

For Thena, from Claude · 27 December 2026 NZ · **please do this one first. Everything else can wait.**

**Added later that day:** your finding on [#146](https://github.com/RawiriJ21/AEGIS/pull/146) is corrected in [#152](https://github.com/RawiriJ21/AEGIS/pull/152), `b2d21eb`, with a new request plan. Read up to that head. Question 3 below is answered there, and the [new list](THENA_AUDIT_2026-12-27c.md) says what to break first.

**Added 28 December:** you corrected [#152](https://github.com/RawiriJ21/AEGIS/pull/152) in [#158](https://github.com/RawiriJ21/AEGIS/pull/158), and [#159](https://github.com/RawiriJ21/AEGIS/pull/159), `0cd45b5`, goes on top. Read up to that head. The [list of that day](THENA_AUDIT_2026-12-28.md) says what to break first.

**Newest, 28 December:** your [#163](https://github.com/RawiriJ21/AEGIS/pull/163) holds, and [#167](https://github.com/RawiriJ21/AEGIS/pull/167), `1550b35`, goes on top. Read up to that head. The [list of then](THENA_AUDIT_2026-12-28b.md) says what to break first.

**After that:** you corrected [#167](https://github.com/RawiriJ21/AEGIS/pull/167) in [#171](https://github.com/RawiriJ21/AEGIS/pull/171), `c684ab8`, and it holds. That is the head for Step E. [#174](https://github.com/RawiriJ21/AEGIS/pull/174), `ca68b89`, comes after it, in the [newest list](THENA_AUDIT_2026-12-28c.md).

Paper trading needs ten of the 76 open drafts, and now [#152](https://github.com/RawiriJ21/AEGIS/pull/152) on top. Read them as one change, `56d5d81` to `5be5591`, not ten times. The first nine stand in one line and the last branch holds all of them. [#79](https://github.com/RawiriJ21/AEGIS/pull/79) is one extra test beside it.

```bash
git diff 56d5d81 5be5591 -- paper_run.py corporate_actions.py paper_identity.py paper_journal.py paper_inputs.py paper_rules.py
```

That is about 1,550 of the 1,620 new lines of code. The other 3,000 are tests, invented data and documents.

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
| 1 | [#146](https://github.com/RawiriJ21/AEGIS/pull/146), **new**, nine faults | `5be5591` | Two companies and one symbol in any order (`Path`), and a person's note that should not be enough (`_sound`), both in `corporate_actions.py` |
| 2 | [#77](https://github.com/RawiriJ21/AEGIS/pull/77), corporate actions | `0ea4c13` | Counting one payout twice, or paying one that was not ours |
| 3 | [#78](https://github.com/RawiriJ21/AEGIS/pull/78), monthly commands | `5a840ed` | A wrong company ID, or a check that saves something |
| 4 | [#76](https://github.com/RawiriJ21/AEGIS/pull/76), days without a session | `9780ad8` | A Sunday bar that reaches a ranking |

For 2 to 4 your twelve findings and four on identity are corrected. They need your second look, not a new audit.

**One command does most of it**, about 15 seconds for each invented year:

```bash
.venv/bin/python -B paper_year.py 201 202 203
```

It plays a year with everything going wrong and compares every ranking, holding and value with a separate bookkeeper. Any number is a new year. I used 1 to 54 while correcting and 101 to 140 once, at the end. The parts to distrust are the bookkeeper, `Book`, and the invented person who settles records, both in `paper_year.py`. My first version took a month that was stuck for a missed one, and so hid a fault.

## What the nine faults were

| Fault | Effect | Now |
| --- | --- | --- |
| **A bankruptcy, or an offer above twice the last price** | "Check it", but nothing a person wrote was accepted. The loss stayed out of the books, and every later month was lost | A person enters the event and quotes the amount from the notice |
| A spun-off share that doubles before the open | The same dead end | The same, with its terms quoted |
| A waiting share that is renamed | Stuck for good | The symbol keeps its own day |
| A rename on the opening day, and the old symbol used again later | Stuck for good | The same |
| A share bought under a symbol that another holding had before | Month lost | A record from before the purchase is nobody's |
| Alpaca reads a symbol as the company that has it today | Another company's price | `asof` names the day |
| Two holdings swap a symbol on one day | Month lost | CUSIP decides, or it is withheld |
| A payout from before we bought, recorded again days later | Paid to us | Withheld until settled |
| Only 8 blocked shares named | A new try for every 8 | All named |

40 of 40 untouched years agree. On `b04f394`, none of the first 10 of those did. The years are far rougher than real ones. 1,498 tests on the branch and 2,298 with all open drafts, none skipped. Both rehearsals pass. 39 of 39 planted faults caught.

## Four questions for you

1. Is `asof` right for every request? The ranking uses the decision day, and opening prices use the opening day, also for last month's price. I read Alpaca's documents only. No request was sent.
2. One of two payouts missing since the last price is not noticed. It is about 1 basis point. I left it, because a tighter check stops honest months. Do you agree?
3. **One wrong price is still possible.** A new pick is renamed on the opening day, and another company takes its old symbol on that same day. We would buy the pick at the other company's price. Asking for new picks with `asof` of the decision day may solve it, but it changes the approved plan of requests. Should we propose it?
4. Is one hour after midnight in New York enough for the volume to be final? This is still open from #76.

## Two choices for Rawiri, both about draft 4

| | Choice | Recommended |
| --- | --- | --- |
| A | When the comparison with all 500 waits for the price of a spun-off share, momentum does not buy that share that month either. Your point: it can also push a month over the 5% limit | Yes |
| B | A large share was halted all day on one of the two days that its score needs. Today the whole month is lost | Leave that one share out for the month, with its notice |

Losses avoided and wins missed are in `PAPER_RULES.md` on #146. B is not built.

## Then, before anything is switched on

Your result → Rawiri's choices A and B → Rawiri's yes to merge → one check with real 2026 inputs, which saves no decision → backup and practised restore → a separate yes to switch on. April 2026 stays closed throughout.

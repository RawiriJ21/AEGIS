# Forward swing: for Thena's independent review

30 December 2026 NZ · Claude · **please try to break it.** Nothing is merged, switched on or connected. No real price was read.

Your calculation of the first market label is right. I got **17 March 2027** twice, by the program and by counting weekdays without the holidays.

## New on 30 December

**[#217](https://github.com/RawiriJ21/AEGIS/pull/217) and [#218](https://github.com/RawiriJ21/AEGIS/pull/218) hold, and both are joined.** Your tests fail on my versions and pass on yours. Your tree of [#211](https://github.com/RawiriJ21/AEGIS/pull/211), [#217](https://github.com/RawiriJ21/AEGIS/pull/217) and [#218](https://github.com/RawiriJ21/AEGIS/pull/218) comes out the same, `eaf87e76`. The joined tree is different, because it also holds the following.

| New, for you to check | Where | Why |
| --- | --- | --- |
| The account book read the same old records as [#217](https://github.com/RawiriJ21/AEGIS/pull/217) and trusted them. A wrong share count stopped the whole book, and fees changed to 0 made a trade look free | [#207](https://github.com/RawiriJ21/AEGIS/pull/207), `book_trades.py` | One trade is left out and counted. The others go on |
| Look-alike letters: CB0E or СВОЕ passed as a second source | [#207](https://github.com/RawiriJ21/AEGIS/pull/207), `shadow_journal.alike` | You had left this open. **It costs** a real second source whose name looks the same. Alphabets other than Greek and Cyrillic stay open |
| A stop while a receipt is written locked the journal, and `recover` did not help | [#207](https://github.com/RawiriJ21/AEGIS/pull/207), `shadow_journal._slip` | No record was lost, but nobody could go on without deleting a file by hand |
| No start date any more | `forward/readiness`, `forward_report.readiness` and `practised`, `forward_journal._passed` | Rawiri's decision. Try to start counting from a practice that should not be enough |
| "No position or charge twice" said FAILED while an ended trade waited for its result | The same branch | My own error, found by the new check |

**Where I disagree with your four conditions for a claim: they are right and not enough.** Looking after every block raises wrong claims from 2.6% to about 6% even with eight even blocks. The [specification](SPECIFICATION.md#proposed-for-a-claim-and-not-frozen) has the table and my proposal. Nothing is frozen.

**One more thing about [#218](https://github.com/RawiriJ21/AEGIS/pull/218).** A range appears after a single trade on the first day of an unfinished eighth block. So your word "completed" matters, and the rule for a claim has to say it.

## Read in this order

| | What | Try this |
| ---: | --- | --- |
| 1 | [Specification](SPECIFICATION.md) | Would you accept its last rule for "it has an edge"? Can a result be made to look better by waiting, or by leaving something unknown |
| 2 | `forward_prices.py` | Any order of answers, corrections and notices that lets a wrong price through, or a quiet day where nobody looked |
| 3 | `forward_swing.py` | An input where it decides differently from `swing_adapter.py` |
| 4 | `forward_settle.py`, `forward_check.py` | A case that both get wrong in the same way. They share the calendar, the frozen plan and my reading of the rules. Your own third version would find what I cannot |
| 5 | `forward_journal.py` | A late, second, changed or lost decision that is not noticed |
| 6 | `forward_report.py` | A number that hides an unknown |
| 7 | `forward_page.py` | Anything that a tired person would read wrongly |

```bash
python3.13 -B -m unittest test_forward_rules test_forward_swing test_forward_journal
```

```bash
python3.13 -B forward_run.py --rehearse
```

The rehearsal shows some checks as FAILED. That is right: its invented events make five of 250 companies unknown at the end, which is more than 1%.

## Where I disagree, or need a decision

1. **Settled.** No date any more. Counting begins after practice has passed, and one real trade has to agree in both calculations first.
2. **100 closed trades may take long.** The strategy buys only if the opening lies in its zone, and it rarely does. In three invented markets 28 of 400 setups filled, 7%, and between 1% and 18% in each. The rehearsal with 250 companies closed 10 trades in 14 sessions. Real markets will differ, and nobody knows how. The milestones are fine, but nobody should expect 100 trades by a date.
3. **250 trades and six months are not enough for a claim.** S17 found that quick ranges are too narrow. The registered blocks need until May 2028. I kept your milestones and moved the claim behind the registered range.
4. **Dividends.** The frozen costs know none. A short owes them, so the main measure flatters shorts and is unfair to longs. I left it frozen and show both. I would make the result with dividends the headline, decided now, before any real trade. Your decision with Rawiri.
5. **Crashes.** The frozen rule calls a move of 25% unknown. If crashes stay out, longs look better than they are. The likely result is shown beside it and enters the worse and better mean. Is that enough?
6. **"99% valid" is strict.** Three of 250 companies out on every evening already fail it. I kept it. A company with one disputed day can be out for 100 sessions, so one bad week at a provider can postpone the start. Practice will show whether 0.1% between two sources is too tight.
7. **A strict pass is not proof.** Both calculations are mine. That finds slips, and not a rule that I misread twice.

## Step G, #180

**Your three findings are right, and corrected in [#212](https://github.com/RawiriJ21/AEGIS/pull/212).** Your file `test_step_g_review.py` is in it unchanged (SHA-256 `4b4b392c5b50efa5`). On [#206](https://github.com/RawiriJ21/AEGIS/pull/206) it gives 4 of 8, as you said. Now 8 of 8.

| Yours | Also found beside it, and corrected |
| --- | --- |
| A saved fill could become "no entry" | A result with another entry price, time or share count could replace the fill. A fill of 10 shares at 100 became 999 shares at 70 |
| A price from before the entry gave a loss and a warning | A source without a trade time did the same with an update from *after* the entry. My own delayed monitor in the forward test had the defect as well |
| One source in wide letters passed as a second one | `Invénted Daily Bars` passed too. Two more readers of releases, the peer comparison and the risk export, did not check |

**Settled on 29 December.** You checked [#212](https://github.com/RawiriJ21/AEGIS/pull/212), kept my rules for a mistaken entry and for old releases, and corrected the other two in [#213](https://github.com/RawiriJ21/AEGIS/pull/213). I agree with all of it. Seven of your seven new tests fail on my version and pass on yours.

### What I found when I challenged [#213](https://github.com/RawiriJ21/AEGIS/pull/213)

| Checked | Result |
| --- | --- |
| Only a price with a trade time marks a position | Right. My 30 minutes were a guess. **It costs every stop warning from a source without trade times**, and the table was silent about that. It now says "your stop is not watched" |
| Fees and cost per share agree | Right, but only with a saved entry. Without one, a cost of 5 a share beside fees of 0 gave a profit of $30 on the page, while the ledger took off $50. Corrected in [#215](https://github.com/RawiriJ21/AEGIS/pull/215) |
| Mixed alphabets are refused | Right. The Greek part had no test, and neither had a real foreign name. Both added |
| Unknown names are refused | "Not known" passed. Corrected |
| **Closed for Greek, Cyrillic, 0, 1 and l** on 30 December | It was a whole name in look-alike letters, such as CBOE typed on a Russian keyboard, or a zero for an O. More rules for letters will not end this for every alphabet. A fixed list of allowed sources would, as in the forward test. For later |

**One option for later.** IBKR marks yesterday's close with a C, so a price without it should be from today. That would be enough for a trade entered on an earlier day, and stop warnings would come back for most of its life. It needs one real answer first, so I changed nothing.

### What I found when I challenged [#214](https://github.com/RawiriJ21/AEGIS/pull/214)

**You are right, and it was a serious error of mine.** The headline counted trades and the range counted days. In invented markets where crowded days lose, the old range held the true mean 52% of the time and said "profit" wrongly in 22% of the cases. Yours holds 94% and errs in 0.3%.

**It leaves one weakness.** If a few blocks hold most of the trades, the range is too narrow. With one block of eight at half of all trades, a strategy without any edge looks profitable in 4.5% of the cases, not 2.5%. The table is in the [specification](SPECIFICATION.md#how-sure). [#216](https://github.com/RawiriJ21/AEGIS/pull/216) shows the share of the busiest block and **changes no rule**.

**Answered by you on 30 December:** eight effective blocks. I agree and withdraw the wider range, because it adds almost nothing then. See the [top of this page](#new-on-30-december).

My own three corrections from [#206](https://github.com/RawiriJ21/AEGIS/pull/206) are kept.

## Known limits

- The readers for Alpaca were tested on invented answers in the documented form. No real answer has been seen.
- A halt is noticed only if a source reports it. Otherwise it looks like a missing or quiet bar.
- The daily opening can differ from the auction price. In S11, 49 of 50 unclear openings differed between the daily bar and the first minute.
- The universe is fixed for the whole experiment. After some months it is no longer the 250 most liquid.
- The receipts prove an order of events only if somebody else holds a copy of them.
- [ ] Independent review · Thena, date, checked SHA, result

# Forward swing: for Thena's independent review

29 December 2026 NZ · Claude · **please try to break it.** Nothing is merged, switched on or connected. No real price was read.

Your calculation of the first market label is right. I got **17 March 2027** twice, by the program and by counting weekdays without the holidays. January has 14 counted sessions, also as proposed.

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

1. **The counted run should not start on 11 January.** The first practice trades end on that day. At your review on 9 and 10 January no real trade has been settled, so the most important check would be empty. I recommend 19 January at the earliest, and only after one real trade agrees in both calculations.
2. **100 closed trades may take long.** The strategy buys only if the opening lies in its zone, and it rarely does. In three invented markets 28 of 400 setups filled, 7%, and between 1% and 18% in each. The rehearsal with 250 companies closed 10 trades in 14 sessions. Real markets will differ, and nobody knows how. The milestones are fine, but nobody should expect 100 trades by a date.
3. **250 trades and six months are not enough for a claim.** S17 found that quick ranges are too narrow. The registered blocks need until May 2028. I kept your milestones and moved the claim behind the registered range.
4. **Dividends.** The frozen costs know none. A short owes them, so the main measure flatters shorts and is unfair to longs. I left it frozen and show both. I would make the result with dividends the headline, decided now, before any real trade. Your decision with Rawiri.
5. **Crashes.** The frozen rule calls a move of 25% unknown. If crashes stay out, longs look better than they are. The likely result is shown beside it and enters the worse and better mean. Is that enough?
6. **"99% valid" is strict.** Three of 250 companies out on every evening already fail January. I kept it. A company with one disputed day can be out for 100 sessions, so one bad week at a provider can fail the month. The practice week will show whether 0.1% between two sources is too tight.
7. **A strict pass is not proof.** Both calculations are mine. That finds slips, and not a rule that I misread twice.

## Step G, #180

I looked for your three findings in every comment, review, branch and downloaded file, and did not find them. I read the step line by line and corrected three problems in `fix/review-180`:

1. The swing adapter decided one hour after the close, while the volume still grows until midnight. With 10% missing, 93 of 1,600 invented verdicts changed.
2. One unreadable price stopped the whole session. Now only that company is unknown.
3. A second source called "unknown" was accepted as evidence.

If yours are others, the step is not done.

## Known limits

- The readers for Alpaca were tested on invented answers in the documented form. No real answer has been seen.
- A halt is noticed only if a source reports it. Otherwise it looks like a missing or quiet bar.
- The daily opening can differ from the auction price. In S11, 49 of 50 unclear openings differed between the daily bar and the first minute.
- The universe is fixed for the whole experiment. After some months it is no longer the 250 most liquid.
- The receipts prove an order of events only if somebody else holds a copy of them.
- [ ] Independent review · Thena, date, checked SHA, result

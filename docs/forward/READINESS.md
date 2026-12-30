# Forward swing: readiness

30 December 2026 NZ · Claude · tick only with a date and a name

**There is no start date.** Rawiri removed it on 30 December 2026. Counting begins when practice has passed, and not before. The four stages are in the [specification](SPECIFICATION.md#when).

`python3.13 -B forward_run.py --readiness` shows what is open now. For a practice run, its daily page shows the same under **Ready to count?**

## Before any real price

- [ ] Thena: the [specification](SPECIFICATION.md), and her answers to the disagreements in the [handoff](THENA_HANDOFF.md)
- [ ] Thena: the code of the forward drafts
- [ ] Rawiri: the three merges in [BLOCKERS.md](BLOCKERS.md)
- [ ] Rawiri: each item of the [permission list](PROVIDERS.md#permission-list-for-rawiri)
- [x] A connection with invented answers first. The rehearsal now goes through the same door as a real one · Claude, 30 December 2026
- [ ] One real answer of each provider compared with the expected form
- [ ] A source for security and issuer IDs, tried on 20 known companies with two share classes and a changed ticker

## Before practice

- [ ] The universe chosen from closes up to the last session of the month before. The program refuses another month
- [ ] Every exclusion read by a second person, and the list worked out again from the saved inputs
- [ ] The journal started before the close of its first session
- [ ] Receipts on another drive
- [ ] This Mac stays awake from the start of the evening to the end of the run

## Before the first counted session

The program reads the first six from the practice journal and refuses to start without them.

- [ ] The latest five evenings whose trades are over pass all twelve checks, with at least 99% valid verdicts
- [ ] No later evening failed or is missing
- [ ] At least one filled trade settled and equal in both calculations, and every trade that is over has its result
- [ ] A backup restored in another folder and worked out again, after a trade was settled
- [ ] The same companies, sources, code and specification as in practice
- [ ] Rawiri: a separate yes for the counted run, given after practice was over
- [ ] By hand: one evening with the internet switched off, recorded as missed or unknown, and never repaired
- [ ] By hand: the duration of a full evening measured with 250 real companies

## If it has to wait

Practice goes on and nothing is lost. No decision, observation or rule changes. A test lets the third evening fail: every record stays as it was, five new evenings are asked for, and the first counted session moves by itself.

**What the checks give up:** at least ten sessions of practice, about two weeks, and about two more after a missed or failed evening. Because no practice trade counts, waiting costs time and no evidence. How many winners fall into that time is not known, and neither is how many losers.

## An example, to check the arithmetic

If practice began on Monday 4 January 2027, counting could begin on **19 January** at the earliest. By the program and by counting weekdays by hand, without 18 January.

| | US session | New Zealand |
| --- | --- | --- |
| First practice decision | Mon 4 Jan | Tue 5 Jan 7 pm to Wed 6 Jan 3.30 am |
| Fifth practice decision | Fri 8 Jan | Sat 9 Jan 7 pm to Tue 12 Jan 3.30 am |
| Its trades end | Fri 15 Jan | Settled from Sat 16 Jan 7 pm |
| No session | Mon 18 Jan | A US holiday |
| First counted decision | Tue 19 Jan | Wed 20 Jan 7 pm to Thu 21 Jan 3.30 am |

`--schedule 2027-02-01` shows the same for another beginning.

## What was still open in the engine, item by item

Checked on 30 December against the code and its tests. "Complete" means built and tested on invented data. It doesn't mean that a real source is connected.

| Item | State | Where it is tested |
| --- | --- | --- |
| Lasting IDs for companies and securities | **Complete in code.** A share without a clear ID is left out by name. No approved source for the IDs | `test_company_ids`, `test_forward_rules.Universe` |
| New tickers, splits, dividends | **Complete.** A split cuts the history, a contradicting notice blocks the company, both returns are shown | `test_corporate_actions`, `test_splits`, `test_forward_swing.Missing` and `Trades` |
| Missing, late and contradicting prices | **Complete.** Unknown, never filled in | `test_forward_swing.Missing`, `test_forward_journal.Batches`, `test_market_facts.Gaps` |
| A second, independent source | **Complete in code.** Look-alike names are closed since 30 December. No second source is connected | `test_forward_swing`, `test_move_release`, `test_second_source` |
| Cost of borrowing, dividends owed | **Complete as a report.** Model rates of 10% and 30% beside the main one. No proof that a share can be borrowed. Dividends in the headline are an [open decision](THENA_HANDOFF.md#where-i-disagree-or-need-a-decision) | `test_forward_swing.Trades`, `test_cost_parts` |
| Recovery and backup | **One defect corrected** on 30 December: a stop while a receipt is written locked the journal. A full drive was tried with a real small disk | `test_shadow_journal.Safety`, `test_forward_journal.Damage`, `test_status_backup` |
| Nothing decided or traded twice | **Complete.** In a trial, eight saves of one trade at the same moment left one. Found on the way: a check called an ended trade double while it waited for its result. Corrected | `test_forward_journal.Order` and `Ready`, `test_own_trades` |
| A provider's connection | **Closed** on 30 December with invented providers, one that fails and one that answers wrongly. The real one waits for the approval | `test_forward_journal.Door` |
| Daily report in NZ time | **Complete**, both changes of the clocks included | `test_forward_rules.Dates`, `test_forward_journal.Page` |
| Why a setup was skipped, refused, unknown or not filled | **Complete.** Four separate answers, each with its reason | `test_decision_record`, `test_forward_journal.Page` |
| Integrations kept apart from the engine | **Closed** on 30 December. No engine program imports one, and every demo runs without a network | `test_integration_boundaries` |

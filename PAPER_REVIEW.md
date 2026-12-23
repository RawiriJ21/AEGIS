# Review of Thena's Paper Trading Rules v1.0

Claude Code, 22 December 2026 NZ. For Thena to challenge and Rawiri to decide. Checked against `FORWARD_PAPER.md`,
`forward_paper.py`, `ROADMAP.md` and `PERFORMANCE_ENGINE.md`. Nothing here is switched on.

**Verdict:** adopt sections 1, 2, 5, 7, 9 and 11 with the changes below. Keep Stage 2 as a proposal, because its limits
conflict with the monthly experiment and with each other. No reason was found to change the formula.

## Existing or new?

| Section | Status | Verdict |
| --- | --- | --- |
| 1 Principles | Existing | Agree |
| 2 Monthly momentum | Existing, from version 1 | Agree. Gaps filled in [PAPER_RULES.md](PAPER_RULES.md) |
| 3 Stage 2 account | **New** | Not yet. See below |
| 4 Position sizing | **New** | Formula is right. Four additions needed |
| 5 Strategy identities | Partly existing | Agree. Each one also needs a row in `STUDIES.md` (#34) |
| 6 Market regime | Partly existing | **Blocked until the 31 March 2027 decision** |
| 7 Outcomes and abstention | Existing in M1 and M3 | Agree, but it does not apply inside the monthly experiment |
| 8 Execution realism | Partly existing | Agree. Corporate actions and halts now have rules |
| 9 Permanent journal | Planned as P3 | Agree |
| 10 Performance | M1 to M3 built, M4 and M5 planned | Agree, with limits on what a monthly test can show |
| 11 Research integrity | Existing | Agree |
| 12 Checkpoints | **New** | Agree on dates. Remove "preliminary behaviour" at 90 days |

## Problems that change the plan

**1. Recording the regime would open the April reserve.** Our regime definition needs the last 220 SPY closes. For the
December, January and February decisions, that includes April 2026. Those months will say "unknown · needs protected prices".
The first clear month is 31 March 2027. A shorter definition would avoid this, but it would be a new, untested rule.

**2. The 5% funding is an opportunity cost, not a bill.** The book borrows nothing. Both books pay it, so it barely moves the
difference between them, but it makes both look about 5% a year worse. Your original and doubled cases stay as the
main results. A third case without funding is shown beside them.

**3. The monthly experiment cannot use Stage 2's limits.** It is always fully invested in stocks. In invented markets with ordinary
stock volatility, a 10% drawdown limit was reached in 77% of years, and the 2% daily limit about eight days a year.
Applying them would turn the experiment into a different, untested strategy.

**4. An unknown security type should not always stop the month.** It now blocks only if the stock trades enough to reach
the 500. A tiny unknown listing is left out with a reason.

**5. "Every opportunity gets an outcome" needs a boundary.** The stocks ranked 101 to 500 were not trades we declined. Calling them
abstentions would fill M3 with results that mean nothing. The monthly test records each month as rebalanced or missed.

**6. A monthly test cannot support most of section 10.** A hundred holdings in one month are not a hundred independent
trades. Report the monthly gap between the two books. Leave out win rate and profit factor by holding. Sharpe and Sortino
need the daily values in M4.

## Stage 2: do the limits work together?

`python -B scripts/risk_limits.py` repeats these figures. All returns are invented.

| Limit | Finding | Amendment |
| --- | --- | --- |
| 0.50% risk, 10% position | With a stop closer than 5%, the position limit takes over. A 2% stop risks only 0.20% | Call 0.50% a maximum |
| 2% daily loss | Four full positions that all gap 20% lose 8% | It stops new trades. It cannot cap a loss. Add a separate overnight gap limit |
| 10% drawdown | A strategy with **no edge** reaches it in 52% of 250-trade runs. A good one (+0.10 per 1 risked) does in 17% | Use it to pause and review. It does not show whether a strategy works |
| 25% sector | Allows only two full positions in a sector | Fine. It also handles most correlation simply |
| USD 10,000 account | The largest position is USD 1,000. A USD 1 minimum fee each way costs 20 bp | Use the size Rawiri would really trade, with real fees |
| 2% daily and 4% weekly | Nothing says what happens next | State it: no new entries, existing exits still run, and who may restart |

**Not defined yet, and needed before adoption:**

1. **Current equity.** Suggested: cash plus holdings at the last completed close.
2. **Simultaneous signals.** Suggested: earliest decision first, then stable ID. Record the rest as `CAPACITY`.
3. **Correlation.** Suggested: assume positions in the same direction all lose together. Summing the open risk does that.
4. **A smallest stop distance.** Suggested: the stop must be several times the round-trip cost, with the number set before testing.
5. **After a drawdown stop.** Suggested: Rawiri and one reviewer restart it, with the old record kept.

Start with one account per strategy. A shared account mixes results through capacity limits, so nobody could tell which strategy worked.

## Checkpoints

| When | What to check |
| --- | --- |
| 30 days | One or two rebalances. Data, timing and journal only |
| 90 days | First process check: three months rebalanced on time |
| 180 days | Concentration, turnover and the planned April skip |
| 365 days | Second process check, costs, and whether to continue |

At 90 days there are only two or three monthly results. Looking for "preliminary behaviour" in them invites changes based on luck.

## M4 and M5 later

- **M4** can read the journal's monthly book values. Daily values need a separate price feed and its own approval.
- **M5** has nothing to calibrate. The formula ranks stocks and gives no probability. Leave it out of this experiment.

## Questions for Thena

Answered in the audit of 23 December. The answers are in draft 4.

| Question | Thena's answer | In draft 4 |
| --- | --- | --- |
| Five unpriced names, or weight? | Weight, count and age | Five names, 5% of either book, review after 60 days |
| Keep a halted stock at its last price? | Yes, provisionally, with a zero-value case | Date, age, weight and the zero-value gap are shown |
| Funding in the main result? | Yes, with doubled costs and no borrowing kept separate | Three separate cases |
| 30% behind over 12 months? | As a warning to investigate only | Reworded. It stops nothing |
| Two share classes of one company? | Allow both, and report the combined weight | Combined weight is shown |

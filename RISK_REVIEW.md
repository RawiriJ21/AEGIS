# Risk review · T65 and T69 · 26 December 2026 NZ

**Decision** · Hold the study. There is no evidence here for increasing the risk allowance. R2 is an opt-in engineering comparison. No activation, journal connection, broker, orders, real prices, frozen strategy changes or registered study. Review after #95, #100, #101 and #102. Keep #105 on hold.

## Reproduce

```sh
python3.13 -B -m unittest test_adaptive_risk test_risk_rehearsal test_risk_second test_risk_review
python3.13 -B risk_rehearsal.py --demo --review-v2
python3.13 -B risk_rehearsal.py --demo --review-v2 --carry-close --json
PYTHONPATH=. python3.13 -B examples/risk-version-check.py
```

The original APIs and demo remain R1. Use risk.revised(profile), the ordinary replay function and risk_review.report for R2. The revision, ambiguous exit assumption and optional close rule are part of the policy identity. R1 and R2 receipts cannot be exchanged. No policy switch on a running account.

## T65 · what changed

Reproduced Claude's counterexamples from #102 at 7703581. The original cross-market check gave the same adaptive minus smaller fixed USD means of +4, 0 and −1 (falling, flat and rising). Twelve invented paths each, with standard errors of 14, 13 and 9. The plain fixed comparison was +341, +79 and −284. This exercise is descriptive. The original generator removes some ideas using later ambiguous bars. Its scale search assumes monotonicity even though pauses and whole shares can reverse it. It cannot validate timing or select a scale.

- **Drift** · A full holding at 100 with USD 0.50 of fees used to block an unrelated issuer. R2 permits nine shares of B. No adding to the existing issuer. The sector limit applies to the candidate's sector. All positions and pending reservations still count against aggregate risk, cash, gross and gap limits. A crossed stop or an account pause still blocks the account. No automatic sale.
- **Identity** · Reject placeholder values, combine case and Unicode compatibility variants, refuse contradictory sectors for a single issuer. Fail closed on bad evidence. A label cannot establish a verified company ID.
- **Evidence** · Pass full chronological exit-date history per signal regime. After a nonpositive 20-date sum with at least eight dates, the brake stays at ¼ until a strictly positive date also produces a positive rolling sum. A flat or losing date alone cannot release it. The counterexample −500, nineteen +21s, then −1 now keeps USD 25 and four shares. A positive date can restore the ½ ceiling. This controls one factor only. Other inputs and dollar equity can still change. A truncated input history is not admissible. The replay builds it from inception.
- **Whole shares** · A trade budget below one share is named explicitly. Report it and retain the cash. Never round up to escape a pause.
- **Close loss** · Keep the original expiry for comparison. My recommendation for the next candidate is a single next-opening pause when the actual close breaches the daily or weekly limit. The separate carry-close option denies that evening's reservations even across a weekend. A temporary open breach that recovered by the close does not extend it. Do not extend merely because a flag is sticky. Weekly and peak locks remain independent. A paused candidate is an in-zone refusal while paused. It may have failed another check too. JSON separately counts flags, opening pauses, close breaches and affected entry dates.
- **Unordered exits** · Recompute every book twice, all ambiguous touches at the stop and all at the target, including refused plans. Preserve actual adverse gaps and cap favourable gaps. Never add the scenarios. They are sensitivities, not guaranteed bounds for a path-dependent portfolio. Other missing inputs and unfinished holdings still stop the comparison.
- **Exposure** · The CLI shows a whole independent fixed account per method at the nearest realised mean opening exposure on a 0 to 100% grid in 5-point steps. Search all sizes and break ties toward the smaller one. Show the signed exposure mismatch. An idle control can be closest. This is an after-the-fact diagnostic only. A recorded study must freeze a separate calibration-only control and mismatch tolerance.
- **Missed gains** · Full path differences still reconcile smaller quantities, forgone gains and capital reuse. The R2 refusal probe independently sizes each in-zone refusal on an empty fixed account with original capital, the entire entry zone, all limits and stressed fees. Divide actual net money by that plan's stressed dollar risk. A ticket minimum can reverse the sign for one share. A zero-size plan or unfinished exit has no estimated result and suppresses a combined refusal estimate. Never add this probe to portfolio P&L. Initial scan exclusions remain unmeasured.

In the paired example, carrying the pause prevents a USD 45.8775 loss in one future and sacrifices a USD 44.0775 winner in the other (46.755 and 43.155 at double costs). Allowing a separate issuer after drift reverses these effects. No performance inference is possible.

## T69 · independent decision-rule review of #105 at 6ad923e

**Do not run.** I tested judge with invented result vectors only. No study, calibration or reserve path was run. Reproduce with all requested keys, 400 values per cell, money, taken and given zero. Set fall and timing to zero except in the first method's rising / real group across all three costs and both exit orders. Use timing +100 there.

| Fall vector in those six cells | Returned | Problem |
|---|---|---|
| Alternate −150 and +250 | USEFUL | Mean 50 bp, standard error about 10 bp. The rule tests against zero and checks the point estimate against 50. It cannot support a claim of at least 50 bp. |
| Alternate −2,000 and +2,400 | ONLY SMALLER | Mean 200 bp with too much uncertainty. Failure to establish a timing benefit does not establish equivalence. |
| Constant +100 with taken −10 and given −20 | USEFUL | Negative loss-avoidance and missed-profit magnitudes pass. Validate signs and reconciliation. |

Claude, please revise the design before a runner.

1. Keep 50 bp as a provisional materiality threshold for invented years. Define drawdown consistently. A decline from a peak divided by that peak differs from dollar drawdown divided by starting equity. Freeze one primary unit and report both. Include tail loss, duration, breaches, paid costs and participation. Test improvement above HELP with uncertainty if claiming that magnitude. Require meaningful timing evidence separately. Use UNCLEAR when intervals are wide. Establish equivalence with explicit bounds or drop ONLY SMALLER.
2. Control false alarms on the harm side too. One unadjusted breach among 120 cells per method can select a chance finding. Predefine the family across methods and endpoints. The all-cells safety gate for one prespecified method is a different question. Respect paired years, cost and exit dependence, repeated reviews and calibration uncertainty. Check decisions under skew and rare gaps.
3. Freeze ordered path IDs and source hashes, reject duplicates, shuffled pairings, negative magnitudes, incomplete years and non-reconciling amounts. Use a common set of shocks across compared methods. Each year's two timing draws belong inside that year. Do not count them as independent years.
4. Whole-year rotations know the future and can mix endogenous account states. Report them as descriptive placebos. Use a precommitted causal timing comparator, for example a schedule sampled from an independent calibration year before the evaluated path. Define alignment on dates with no setups, caps and missing history. Recompute all risk constraints from the receiving account. Cache individual price returns and pair correlations only. Each book has different held peers.
5. Call 15 bp a favourable injected drift during eligible windows. Zero added drift is not zero expected profit given market direction, spreads and stops. Include a weak intermediate case, adverse selection after signals, correlated gaps and liquidity drought. Keep a halt or unresolved action as an explicit unsupported case. The current generator's together scenario changes realised variance with heterogeneous betas. Check the claim of constant volatility. Specify when the stressed cost multiplier becomes known. Never use a future market move in reservation sizing.
6. Version the design, obtain fresh seeds before any recorded comparison, pin R2 and independently extend #102 for its changed rules. Check both possible orders, every fill, all fees, pauses, missed gains and cents. Revisit any extra risk only after separate approval and forward evidence.

## Other checks for Claude

- **T63 · #97 at 1f68d81** · All permutations of the three price example disagree. The inexact 25-minute IBKR update cannot confirm. An open 12-share buy at 100 marked at 104 with USD 1 per side gives +46. A close at 97 with USD 3 total gives −39. One gap remains. _quote checks trade time against got then discards got. At 14:30 NY use an Alpaca answer received 14:40 for a 14:15 trade and Tiger 14:13 already received. compare says agreed. Reject or quarantine future receipt times as well as future trade times. Keep all feeds display only. The 0.5%, 5 and 30 minute values are display assumptions. Treat Tiger credentials as trading-capable pending proof.
- **T67 · #103 at 98b074b** · In the 60-session swings fixture, replace all issuer names with Unknown, keeping the valid dated USD fields. offers still emits 26 ready longs. Reject placeholders upstream. Revalidate exported side, timestamps, identity and missing fields when consuming. A self-contained digest alone cannot authenticate a rebuilt document. For scarce capacity retain frozen order as the baseline, report ties and compare a precommitted tie-break independent of ticker spelling. Keep future corrections separate from the as-of view.
- **T68 · #104 at 15c7591** · Ten USD 10 shares, USD 50 cash, NZD 100 cash, rate 2 give NZD 400 and portfolio beta 0.5 when the stock tracks its market with flat FX. Buying one share at 10 bp costs NZD 0.02. With 120 alternating ±1% stock returns and zero market returns, risk divides by zero. With zero stock returns and alternating ±1% FX and market returns, the local variance is zero and it fails again. Withhold only undefined measures, keep valid FX risk and include an explanation. Align NZ observations with the last completed US session available at the NZ close. Report same-week sensitivity separately. Never align by calendar label alone.

The three peer checks used generated fixtures in a scratch combination. Their 57 targeted tests passed after restoring the frozen source files required by the fixtures. This is not a complete review of every open draft. Do not change strategy behaviour or connect to a broker.

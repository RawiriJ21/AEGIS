# Proposed risk limits for AEGIS paper trading

**R1 · Design for review · 26 December 2026 NZ · No activation**

Rāwiri asked for limits. These are unapproved test parameters for invented US equity trades. No broker, real money, protected prices, or changes to any existing strategy. A missing decision leaves the affected path closed. The numbers are engineering choices for a rehearsal. No historical optimisation or estimate of safety supports them.

## Keep the experiments separate

| Book | What changes |
| --- | --- |
| Monthly momentum and benchmark | Nothing in [draft 4](PAPER_RULES.md) changes. Keep 100 × 1% and 500 × 0.2%, fractional targets, no borrowing or shorts. Verify weights at rebalance with the existing fee, cash, halt and rounding rules. Report drift, sector, combined issuer, stale marks, stress and drawdown. No individual veto, stop, rescaling or replacement. |
| Original swing journal | Preserve every signal, rejection and no-trade day. Keep the frozen scores, entry zones, stops, targets and time exits, even while the risk experiment is paused. Never turn a risk refusal into a successful strategy skip. |
| Separate swing simulation | One USD cash account for longs. Track short signals in a separate hypothetical ledger only. No short proceeds, margin, derivatives, pairs, unapproved external positions or capital transfers. No change to long capacity from shorts. |
| Personal holdings and brokers | Excluded. A paper account does not set limits for real assets. A future shared account must reconcile the whole account, including manual positions, partial fills and open instructions, before reserving any risk. |

A missing identity, contradictory action, incomplete required price, unsupported receipt, bad clock or failed reconciliation is an operational problem. Use the original monthly withholding and miss rules. Always record the problem. A safety pause cannot excuse a missed deadline. Never substitute a zero return, initiate a sale or rewrite a decision. Show unknown portfolio risk if value is uncertain.

## Candidate limits for the separate long simulation

All percentages use the conservative equity base below. Equality passes a maximum size check. Reaching a pause threshold stops new entries. The engine cannot relax a limit. These extend [the earlier review](PAPER_REVIEW.md) and the [book calculations](BOOK_DESIGN.md).

| Check | Proposed boundary | Reason and consequence |
| --- | --- | --- |
| One trade | Planned stop loss including stressed costs ≤ 0.50% | A ceiling, never a target. No adding to an open issuer. |
| All open and reserved trades | Sum of adverse stop losses ≤ 2% | No diversification credit. Four full risk allocations exhaust the budget. |
| Issuer | Combined marked and pending value ≤ 10% | Combine classes and aliases. One open or reserved trade per issuer. |
| Sector | Combined marked and pending value ≤ 25% | Two 10% issuers leave 5%. Unknown sector blocks new risk. |
| Cash and gross | Settled available cash must cover entry and cost reserves. Gross ≤ 100% | No leverage, anticipated sale proceeds or unsettled cash. |
| Joint shock | Every long down 20% at once plus stressed costs ≤ 8% | Caps exposure near 40% before costs. This deliberately leaves substantial cash. Four 10% positions breach it after costs. Also show 5%, 10%, 40% gaps and loss of the largest issuer. |
| Liquidity | One day's aggregate proposed buys per security ≤ 0.10% of trailing 60-session median daily dollar volume | Include existing pending buys. Require 60 verified observations through the decision close. Zero or unverified volume blocks. Display exit days at one tenth of that participation. |
| Cost sensitivity | Gross stop distance in dollars ≥ 3 × stressed round-trip costs for that quantity | Avoid sizing off a near-zero price move. Treat this as a proposed filter and measure missed gains separately. |
| Loss pause | 2% below prior US close or 4% below previous US week's final close | Freeze new exposure for the rest of the session or week respectively. A new anchor cannot clear another active pause. |
| Drawdown | 10% below the high-water mark | Latch for review by Rāwiri. Preserve the peak and log any approved restart. Never auto-reset a loss. |

The 20% shock and 8% budget are an explicit trade-off to test. A larger gap, halt, fraud, default, fee or bad fill can exceed every planned loss. A daily pause cannot undo an overnight loss. Report risk to zero for longs and **unbounded loss** for hypothetical shorts. A stop and a gap scenario must never be called a maximum loss.

## Decision and execution sequence

1. At registration freeze the account, calendar, currency, opening capital, cost schedule, data requirements, policy ID, code revision and allocation order. No deposits or withdrawals in v1. All observations need event and availability times, source and a receipt. Use US sessions, including early closes. Display NZ times separately.
2. At each completed close reconcile cash, positions, receivables, payables, corporate actions, accrued costs and open reservations. Equity is cash plus marked longs and confirmed receivables, less liabilities, each item once. Start day, week and peak anchors at initial equity when no earlier close exists. Use prior final closes, including holidays, for daily and weekly anchors. Update the peak on verified closes. Reject nonpositive equity. Never treat the stale value of a halt as verified capacity.
3. At the next open mark the entire book again before admitting risk. Use the lower of prior close equity and current reconciled equity for sizing. Evaluate pauses at verified opens and closes against the fixed anchors. Daily bars cannot enforce an intraday circuit breaker. A pause triggered at the opening blocks that opening. A close breach must be logged even if the next opening recovers. Daily and weekly pauses expire only at the corresponding new period after reconciliation. Data failures and drawdown require explicit clearance with evidence. Persist active reasons across restarts.
4. Keep existing simulated exits on their frozen rules. No emergency liquidation, tighter stop, later entry or hand-picked replacement. Retain risk and cash reservations for unconfirmed exits. Do not use proceeds from same-open sales. When an exit cannot be priced, keep its status unknown and stop new risk.
5. Freeze order before seeing opening prices. Sort by decision timestamp, then stable security ID, then candidate ID. Evaluate the full zone before reserving. Use the highest long entry for cash and planned loss. Check the smallest stop distance at the lowest entry. Reject a zone that can violate the cost floor. For the synthetic opening simulation require the ordinary entry conditions, a complete account mark and fresh cost inputs. Recheck every cap. Using an observed opening print and filling at that price is an idealised simulation. A later execution design must use an attainable subsequent fill or a pre-submitted instruction. Take at most the previously reserved quantity, never increase it. A gap outside the zone is no entry. A valid setup with no budget is capacity. Missing evidence is unknown. Preserve all simultaneous reasons. Once admitted, update every reservation atomically. A duplicate request must never reserve twice. Do not recycle freed reservations within the same batch.
6. Keep an immutable record of candidate, input hashes, rule and policy versions, exact pre/post equity and exposure, cost components, quantity, all binding limits, decision, receipts, outcome and corrections. If prior receipts and the journal can both be replaced, only independent evidence can detect rollback. Refuse a real start without an external receipt check.

## Sizing in dollars

Use integer shares and exact arithmetic. For a proposed long let P be the highest entry allowed, S the fixed stop below it, q whole shares and E the sizing equity. Use the proposed entry for new holdings and current marks for existing ones. Count each open quantity, partial fill and outstanding reservation once.

- Projected entry value is q × P. Cash consumed includes the entry value and the full stressed cost reserve.
- Planned loss is q × (P − S) plus stressed entry and stop-exit costs. For open positions use current mark to stop, floored at zero, plus outstanding exit costs. A crossed but unfilled stop requires review. Never offset one loss with another position's gain.
- Joint shock loss is 20% of each marked or proposed holding plus costs to enter where still pending and exit at the shocked prices. Include costs once per scenario. Report stop loss and shock loss separately.
- Compute fees on both legs at their own prices. In the synthetic baseline use M1's 4 bp full spread split evenly and 3 bp slippage per leg. For admission double those components and any explicitly modelled commission, minimum ticket, carrying and FX charges. Apply minimum fees per ticket before doubling. Missing applicable costs block admission. The USD-only fictional examples assume no commission, FX or financing. Show actual simulated baseline and stress separately. Never debit the stress reserve as a second fee.
- Find the largest integer q satisfying **every** cap together, including remaining issuer, sector, aggregate stop, cash, liquidity and shock room. Test the final q and q+1, with no rounding up. A fixed ticket fee can make small quantities fail the distance test and larger ones pass. Do not assume every check is monotone. Use exhaustive enumeration as the independent oracle in small tests. The per-share helper in book_risk.py alone cannot check the entire account.

## Hand checks before implementation

Use a fictional USD 10,000 book, P = 100, S = 95 and zero other holdings unless specified. A stressed leg costs 10 bp. Keep fractions until display.

| Test | Expected result |
| --- | --- |
| Normal | Loss per share is 5 + 0.100 + 0.095 = 5.195. Nine shares risk 46.755. Ten risk 51.95 and fail the 50 budget. |
| Stop at 98 | Ten shares fit the issuer cap, risking 21.98. Eleven fail even with plenty of cash. |
| Stop at 99.50 | 0.50 is below 3 × 0.1995. No whole quantity passes. |
| Minimum commission USD 1 each leg, added to the normal example | Stressed tickets add 4. Nine now risk 50.755. Eight risk 45.56. |
| Existing sector value 2,200 with ample other room | Three more shares at most. A second class of an open issuer gets zero. |
| Existing gross 3,200, all other room available | Shock loss on old holdings is 640 + 2.56. Each new share adds 20.18. Seven fit and eight fail. |
| Four 1,000 positions gap down 20% together | Loss before costs is 800 even if planned stop risk was 200. A 2% pause does not cap it. |
| Two proposed buys competing for ten shares of available capacity | First reserves its allowed size. The second sees only the remainder. Reversing input order leaves results unchanged. |
| Two assets with low historical correlation both fall | No offset for estimated low correlation. Display the existing correlation stress when calculable and label missing estimates. |
| Missing open, contradictory split, conflicting duplicate bar or unknown fill | Refuse new exposure, keep positions visible, preserve original evidence and suppress a complete total. |
| End of day 9,800 from 10,000, week 9,600 from 10,000, or peak 10,000 to 9,000 | Each threshold fires on equality. Restart, a weekend and a holiday must not clear another active reason. |
| Skip a +300 winner and a −100 loser at identical sizes | Avoided 100, missed 300, change −200 before any additional filter cost. A higher win rate cannot override it. |

## Evidence and decisions

Replay the same frozen candidates through a baseline and a separate constrained book. Report the first scan's exclusions explicitly. If rejected names lack a defined entry and exit, their opportunity cost is unknown. Show no estimate for a missing comparison. Hold cash for unfilled slots. With resizing, replacements or cash reuse compare both complete equity paths, including idle days, under identical market and cost inputs. Keep a separate fixed-size, no-replacement comparison for pure skips. Do not sum overlapping reason totals.

Show losses avoided, gains sacrificed, largest missed winner, partial reductions, counts and amounts by reason, capacity, no entry, unknown, exposure, turnover, trough, drawdown, time paused and net results at both cost levels. Label equal-date and equal-fill comparisons separately. Include the combined status beside any complete subgroup. Report contribution by direction and regime. No probability, profitability interval or promotion based on these results. A policy change needs a new ID and fresh evidence.

**Rāwiri decides later** whether to approve a simulation account size, cost assumptions, proposed caps, pause and restart rules, source freshness and receipt location. A separate review is required before any implementation can govern paper decisions. Broker access, protected inputs, live trading and changes to monthly rules remain outside this design.

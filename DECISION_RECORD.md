# Why each trade was made, refused or impossible

Batch 3 of the integrations, 28 December 2026. [decision_record.py](decision_record.py). It stands on Step H. **Invented data only. It changes no decision, no limit and no size.**

```bash
PYTHONPATH=. python3.13 -B decision_record.py --demo
```

## Each plan is one of these

| State | Meaning | Counts as |
| --- | --- | --- |
| realised | Bought and sold | Money |
| open | Bought and still held | Nothing yet |
| skipped | The opening was in the zone, and AEGIS refused | A loss avoided or a gain missed, in R |
| unfilled | The opening was outside the zone, or the share was halted or gone | **An observation of the price. It is in no total** |
| waiting | Its opening is still to come | Nothing yet |

R is the planned risk of one trade. A plan that was refused **and** opened outside its zone is unfilled. No filter earns or loses anything with it.

## One main reason, and all the others

The main one is chosen by a fixed order: no purchase possible, a check could not be made, an open question in the account, paused after losses, company limit, other limits, costs. The order in which the code found them does not matter. A new reason without a place is refused by the code.

`by_reason` puts each plan under its main reason only, so its lines add up. `named` counts every reason, and how often it stood alone. **Only a plan with one reason would have been bought without that rule.**

## A required check is missing

`guarded` puts six checks before [adaptive_risk.reserve](adaptive_risk.py): price, volume, company, sector, notices and account. Without all six, nothing new is bought. The account is still valued and can still be corrected. The practice account already does this by itself, and the tests show it there. `guarded` is for the joined account, whose `account` check can come from [account_join.py](https://github.com/RawiriJ21/AEGIS/blob/feature/account-join/account_join.py). [The combined account diagnostic](ACCOUNT_JOIN.md#run-the-combined-account-diagnostic) now exercises the account check with a separate synthetic budget. The practice account is unchanged.

`companies` adds all share classes of one company. After a correction it can be above its limit. That is shown, and nothing is sold.

## Losses avoided and gains missed

| Plans of the invented demo | Losses avoided | Gains missed | Net |
| --- | --- | --- | --- |
| 75 refused, the company was already held | 52, 32.34 R | 23, 14.33 R | +18.01 R |
| 4 refused, paused after a daily loss | 0 | 4, 3.35 R | −3.35 R |

Largest gain missed: 0.97 R. All 79 results are known. **These are made-up prices that repeat in a pattern. They say nothing about either rule.** The new check costs nothing today because nothing calls it. When it is used, its refusals appear in this same table under "a required check could not be made", with their missed gains.

If one result is unknown, there is no net. Coverage and the reason for each unknown are shown.

## Where the idea is from

| Project | Taken | Not taken |
| --- | --- | --- |
| [TradingAgents](https://github.com/TauricResearch/TradingAgents) at `d25ed9596a`, Apache-2.0 | An observation over a fixed number of sessions is no trade result. It can be complete, too early or have a gap. A risk without data is named. **Original adaptation, no code used** | Its agents, debates and model calls |
| [OpenAlice](https://github.com/TraderAlice/OpenAlice) at `1fc28526c4`, AGPL-3.0 | **The concept only**: a check before each order that can say no. No code was used | Everything else |

Already here before: the limits, the pauses, the company limit across share classes and [risk_review.py](risk_review.py). The results are compared with that last one, plan by plan, and are equal.

## Limits

- Each refusal is judged alone. Its money might have gone elsewhere. [one_account.py](ONE_ACCOUNT.md) compares whole accounts.
- With a minimum commission the result depends on the size, so it is refused.
- A company event during a refused plan leaves its result unknown.
- A saved opening that was refused again keeps no detailed reason. It says "refused again at the opening".
- Core purchases have no plan with a stop, so they are not in this record.

# Forward swing: data it needs, and who must allow it

29 December 2026 NZ · Claude · **none of this is connected, bought or approved for this experiment**

The approvals of 26 and 27 December are for the monthly portfolio. They do not cover this experiment.

| Data | Needed | Candidate | Open |
| --- | --- | --- | --- |
| Daily bars, unadjusted, for 251 names | From 1 May 2026 for SPY, 100 sessions for the companies. Then every evening | Alpaca, SIP daily bars | **Rawiri's yes** for this use. Which plan gives the full day's SIP bars |
| A second source for the same bars | Every evening | Tiger | Rawiri's yes. A key that can only read. It documents at most 50 names in a request and about 10 requests a minute, so 251 names take six requests. Its times and its form are not confirmed |
| Splits, dividends, ticker changes, endings | Every evening, five sessions back and ahead | Alpaca corporate actions | Rawiri's yes. Its list can come late. A second source is not chosen |
| Halts | Every evening | None | Without it a halt shows only as a missing or strange bar |
| All US common stocks with a lasting ID, issuer, type, exchange and start of trading | Once, on the cutoff | SEC lists and the exchanges' files for issuers and types. A security ID that survives a new ticker is **not solved** | **The largest gap.** Alpaca's own asset ID could serve and needs a check. Several share classes need the issuer |
| Sector | Reports only | None | "unknown" until then. No decision uses it |
| Borrowing: available, and at what rate | Reports only | None | Every short stays a model |

## When data counts as final

| Provider | Prices | Volume | Where that comes from |
| --- | --- | --- | --- |
| Alpaca SIP daily bars | 1 hour after the close | 1 am in New York on the next day | **Our own rule**, not a promise by Alpaca. Late trades change the volume for hours |
| Tiger daily bars | 1 am | 1 am | An assumption. To be confirmed |
| Alpaca corporate actions | | 1 am, and asked again every evening | Our own rule |

One answer that holds both waits for the later time. Times are in New York time, so they follow both changes of the clocks.

## How disagreement is handled, and what it costs

| Rule | It avoids | It gives up |
| --- | --- | --- |
| Two sources more than 0.1% apart: disputed, unknown | A score or a stop on a wrong price | Every setup of that company while the day is in its history, up to 100 sessions |
| Corporate actions not checked: unknown | A split that looks like a crash | Every setup of an evening when that list is down |
| After a split the history starts again | Levels in two kinds of shares | About 34 sessions of setups, until the screen has enough bars |
| SPY missing or disputed: no scores | A score without its market part | The whole evening |

**I have not measured these in real data.** Practice counts each reason. For a company with a disputed day the later winners and losers are not known either, so the trade-off can only be shown for setups that both versions can score. Loosening one is a change of the experiment.

## What a connection has to offer

One object with its `provider` name and two calls, `prices(first, last)` and `actions(first, last)`, each with complete answers. It goes through `forward_prices.ask`, which checks the dates first and the switch second. The rehearsal uses the same door with an invented provider. So a real one replaces one object, and no other line. It is still **not written**: that waits for the approval.

## Permission list for Rawiri

1. Alpaca daily bars for these 251 names, from 1 May 2026, and every evening after that.
2. Alpaca corporate actions for the same names and days.
3. One broader request before that: all eligible US stocks for 100 sessions up to the end of the month before practice, to choose the 250.
4. The source for security and issuer IDs.
5. Tiger as second source, after its key rights are known. Or a start with one source, which is weaker and shown as "one source".
6. The licence: may the raw answers be stored on this Mac for years. They never go to GitHub.

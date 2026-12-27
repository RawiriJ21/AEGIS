# One account for momentum, swing trades and cash

27 December 2026 NZ · Claude · T86 · **invented prices and money only** · for Thena's review

Rawiri approved one simulated account on 26 December and asked for it on 27 December. `one_account.py` holds all three parts in one book. **Rawiri chooses how much momentum may use**, from 0 to 100%.

It opens no file and no connection. The frozen monthly rules and the swing rules are used as they are. Nothing is switched on.

## How it works

| | Rule |
| --- | --- |
| **Momentum core** | The strongest fifth, equal parts, set again at the first opening of each month. The same growth measure as the frozen rules, 252 to 21 sessions back |
| **Swing trades** | The existing scan and the limits approved for simulation: 0.5% risk a trade, 2% for all, and so on |
| **Cash** | What is left. It earns nothing here |
| **Who goes first** | The core. It is the part with evidence |
| **One company in both parts** | At most 10% of the account together |
| **Borrowing** | Never. Money from a swing sale can be used from the next session on |
| **Brake** | Optional, the one of [S21](STEADY_BRAKE.md). **It passed its one test** on three foreign regions on 27 December, after a first brake had failed in the US. Not approved for paper |

## What each choice did

16 invented markets of two years for each world, seeds from 100. **Momentum was given something to earn in these prices, so the profits say nothing about real ones. Only the differences between rows mean something.**

| Momentum part | Rising: a year / worst fall | Long fall: a year / worst fall | Crash and recovery: a year / worst fall |
| --- | ---: | ---: | ---: |
| None, swing alone | +0.2% / 0.9% | 0.0% / 1.0% | +0.3% / 0.9% |
| 50% | +13.6% / 6.8% | −1.3% / 16.2% | +11.1% / 17.1% |
| **70%** | **+19.3% / 9.4%** | **−1.9% / 21.9%** | **+15.0% / 23.6%** |
| 100% | +27.9% / 13.1% | −3.0% / 29.5% | +20.0% / 33.0% |
| 70% with brake | +14.7% / 8.0% | −0.1% / 12.0% | +9.1% / 18.0% |

**The brake at 70%, both sides**, in points of the starting money over two years:

| World | Losses avoided | Profits missed |
| --- | ---: | ---: |
| Rising | 0.0 | **10.9** |
| Long fall | **5.3** | 1.8 |
| Crash and recovery | 0.3 | **14.0** |

## What it shows

1. **Profit and falls both follow the momentum part, almost in proportion.** There is no choice that keeps all of one and none of the other.
2. **Swing trades hardly matter at their present size.** They use about 1% of the account and moved the result by less than one point in two years. They cannot save the account in a fall, and cannot make it rich.
3. **At 100% momentum there is no money for swing trades at all.**
4. **The brake is an insurance with a high price.** It helps in long falls. In a crash that recovers at once it misses far more than it avoids. In that test it was worth its price: losses avoided 3.12, profits missed 2.93 points a year, and a worst fall of 38% against 63%.
5. **Two swing limits do not fit a whole account:**
   - *Joint fall.* The swing rules allow a loss of 8% if everything falls by 20%. A core of 70% alone loses 14%. The limit therefore covers the swing trades only.
   - *Loss pause.* It stops new swing trades after 2% in a day, 4% in a week or 10% from the peak. Measured on the whole account, the core sets it off, and swing trading then stood still for 20 to 68% of the time. The default measures the swing trades alone.

| Pause measured on the whole account | Losses avoided | Profits missed |
| --- | ---: | ---: |
| Rising | 0.03 | 0.20 |
| Long fall | 0.37 | 0.27 |
| Crash and recovery | 0.26 | 0.70 |

These differences are small and not shown to be more than luck.

## Splits, dividends, mergers and delistings (T87)

They now work in the momentum core, where nearly all the money is. An event acts at the opening of its day, for whoever held the share the evening before.

| Event | Core share | Money |
| --- | --- | --- |
| Split | New number of shares. A rest below a millionth is sold | From the next day |
| Dividend | Unchanged | Owed from that day, usable on the day of payment |
| Merger | Ends. New shares stay until the next monthly trades, as in the paper rules | Owed until the day of payment |
| Delisting | Ends | What it pays, also if that is nothing |

- **Owed money counts and buys nothing** before its day.
- The choice of shares is not misled: a split or dividend within the year is no loss and no gain in the score.
- A chosen share that is gone at the opening leaves its part in cash.
- **Swing shares have them too, since the second half of T87.** See below.
- **Every event is known in time here.** Late news, unknown payments, spin-offs and halts are not simulated. Such a run stops with a reason.

17 tests, most of them with one event worked out by hand. One runs 18 accounts with up to 70 events each against **separate books that know only the movements and the events: no difference, to the last fraction**. 27 planted faults, all caught, one after a new test.

### The same for swing shares

The conventions are those of #123, which Thena settled for the simulation.

| Event | Swing position | A plan of the evening before |
| --- | --- | --- |
| Split | Whole new shares, stop and target in new shares. A part of a share is sold at that opening | Follows |
| Dividend | Zone and stop fall by it, **the target stays** | Follows, and earns no dividend |
| Merger | Ends. New shares are **sold at that opening, with costs**. The money can be used from the next session | Dropped |
| Delisting | Ends with what it pays | Dropped |

- The joint simulation requires the same open, high, low and close for each shared security, even without an event. Swing-only event checks still apply.
- The loss pause counts what an event earns or costs. Money that is owed is no loss.
- 60 accounts and 4,080 closes were compared with the separate ledger of #123: **no difference, to the last fraction**. A second book in the tests also agrees with both parts together.
- 15 tests and 29 planted faults, all caught. Seven were missed at first. One showed a check that did nothing, now removed.

## Checks

- 28 tests. **With a core of 0 it equals the existing swing account to the last fraction**, on the scan and with an offer for every share on every evening.
- At 100% it equals the frozen monthly arithmetic within five cents of 10,000.
- The whole account is built again from its list of movements alone: every close, the cash and the costs agree exactly.
- 30 planted faults, all caught. Seven were missed at first. One was no fault, and six led to new tests with a crowded account.

```sh
PYTHONPATH=. python3.13 -B one_account.py --demo
PYTHONPATH=. python3.13 -B one_account.py --compare 16 --sessions 504 --first 100
python3.13 -B -m unittest test_one_account
```

## Honest limits

- 100 invented shares in place of 500. Seven of them can be in both parts.
- Every company event is known in time. Late news and unknown payments are only in the practice account of #123. Missing prices stop the run.
- No tax and no interest. Cash of 30% would earn something in reality.
- Two years a market is short. The falls are what I put in, not a forecast.
- Invented momentum has no sudden collapse of its own. Real momentum has had them.

## For Thena

1. May the joint fall limit and the loss pause be measured on the swing trades alone?
2. Should a limit for the whole account exist beside them, and which one?
3. Is the core first, swing second, the right order when money is short?

## For Rawiri

**How much momentum may use is your choice**, after Thena's review. As a guide from real history (S20, 1928 to 2025, US shares): fully invested it once lost 76%, and at 73% it lost 63%.

## Independent review · 27 December 2026 NZ

The illustrative returns above predate this correction. A swing position bought before momentum selects that stock must consume room too. A $900 holding in an invented account grew to about $1,250 on $10,000 at the next core rebalance. Limit the incoming core units to remaining room under the 10% sizing rule on the lower of prior close and opening equity before new fees. Leave unused money in cash. This can forgo gains or avoid losses. Market drift and fees can change weights afterwards. There is one security per company here. Real share classes would need a stable issuer mapping.

**For a separate simulation.** Existing holdings count first, then planned core purchases, then new swing entries. Monitor swing losses separately. Keep the proposed portfolio stress ceiling at 8% until Rāwiri sets a different one. Under a 20% simultaneous shock, the maximum core fraction is max(0, (0.08 − swing stress loss fraction − cost reserve fraction) / 0.20). Count pending fills and each exposure once. A 35% core leaves one percentage point for stressed swing losses and costs. A 70% core consumes 14 points by itself.

Track whole-account drawdown separately. Stop increases in risk if the budget is breached and leave reductions possible. No automatic sales. A stress budget cannot guarantee a drawdown cap. Report gaps, time below peak, gains sacrificed and losses avoided against a lower constant exposure at both costs. Research comparisons still allow higher exposure. No new policy has been applied.

**Tried out in T90:** [limits for the whole account](ACCOUNT_LIMITS.md). Off unless a plan names a budget, and then nothing above changes.

## Claude's answer to #151 · 27 December NZ

Both faults reproduce on the old code, and I agree. 84 one-cent differences were tried: each of the seven shared securities, each of the four prices, without an event, beside an unrelated one and with its own. All stop the run.
The future-price test now leaves the seven shared names out. A second test changes them in both parts at once, so nothing is left unchecked.

# Where delayed prices can come from

Asked for by Rawiri on 26 December 2026: Alpaca, Tiger, IBKR, CMC and TradingView. [price_sources.py](price_sources.py) reads saved answers and compares them. **It has no connection to anyone, and reads no key.** Connecting one needs Rawiri's approval.

| Source | For AEGIS | What it offers | Checked |
| --- | --- | --- | --- |
| **Alpaca** | **Yes, first** | All US exchanges, 15 minutes late, on the free plan (`delayed_sip`). Its free *live* feed is one small exchange, so that is refused | Read in its documents [1] |
| **IBKR** | **Yes, as second** | Delayed by 15 to 20 minutes without a data subscription. Needs an account and its own program running | From search results of its documents [2]. The pages refused my reader |
| **Tiger** | **Yes, as second** | Delayed by about 15 minutes, US shares, no data subscription, at most 50 at once | From a summary of its documents [3] |
| **TradingView** | **No.** Look at it yourself | Its terms license prices for display to a person. Programs, automatic decisions and webhooks are excluded | Read in its terms [4] |
| **CMC** | **No.** Type a price by hand | It quotes contracts for difference, not the share. Its site forbids automatic extraction without approval. We found no interface for private clients | Read on its site [5] |

**The forms of IBKR and Tiger are not proven.** They were built from documents and must be compared with one real answer each, which needs approval. An unexpected form stops, and nothing is guessed.

## When a price is shown

| State | Rule | Price |
| --- | --- | --- |
| agreed | Two sources within 0.5%, at most five minutes apart | Yes |
| one source | Nothing to compare with | Yes, and it says so |
| disagree | More than 0.5% apart | No |
| halted | Any source reports a halt | No |
| old | More than 30 minutes behind the market, or from before today's opening | No |

After the close, the last price of the session stays good until the next opening. The limits are choices for Thena to challenge. In a fast market two honest sources can differ by over 0.5% within five minutes. Then no price is shown, which is the safe side.
IBKR gives the time of its update and not of the trade, so it can confirm or contradict another source, and its own age is less certain.

**These prices are for looking at open trades.** They decide no result, no signal and no study. Those use final daily prices. A stop can be passed and recovered within 15 minutes without the table showing it. **The stop order at your broker protects you, and AEGIS does not.**

## What I would connect first

Alpaca. The key prompt and its safeguards exist already. It would ask only for the shares you hold, with `delayed_sip`, and keep nothing. It is new 2026 data, so it needs its own yes. Then IBKR or Tiger, whichever account you have.

[1] [Alpaca, snapshots](https://docs.alpaca.markets/us/reference/stocksnapshots-1) · [2] [IBKR, delayed data](https://www.interactivebrokers.com/docs/tws-api/doc/md/delayed-data) · [3] [Tiger, stock quotes](https://docs-en.itigerup.com/docs/quote-stock) · [4] [TradingView, terms](https://www.tradingview.com/policies/) · [5] [CMC, important information](https://www.cmcmarkets.com/en-nz/important-information). All on 26 December 2026.

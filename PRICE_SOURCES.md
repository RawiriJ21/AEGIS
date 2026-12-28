# Where delayed prices can come from

Asked for by Rawiri on 26 December 2026: Alpaca, Tiger, IBKR, CMC and TradingView. [price_sources.py](price_sources.py) reads saved answers and compares them. **It has no connection to anyone, and reads no key.** Connecting one needs Rawiri's approval.

| Source | For AEGIS | What it offers | Checked |
| --- | --- | --- | --- |
| **Alpaca** | **Yes, first** | All US exchanges, 15 minutes late, on the free plan (`delayed_sip`). Its free *live* feed is one small exchange, so that is refused | Read in its documents [1] |
| **IBKR** | Possible. Not needed while Tiger is there | Delayed by 15 to 20 minutes without a data subscription. Needs an account and its own program running | From search results of its documents [2]. The pages refused my reader |
| **Tiger** | **Yes, as second.** Rawiri has an account | Delayed by about 15 minutes, US shares, free, at most 50 at once and probably 10 requests a minute | Its access pages were read [6]. The list of fields is from a summary [3] |
| **TradingView** | **No.** Look at it yourself | Its terms license prices for display to a person. Programs, automatic decisions and webhooks are excluded | Read in its terms [4] |
| **CMC** | **No.** Type a price by hand | It quotes contracts for difference, not the share. Its site forbids automatic extraction without approval. We found no interface for private clients | Read on its site [5] |

**The forms of IBKR and Tiger are not proven.** They were built from documents and must be compared with one real answer each, which needs approval. An unexpected form stops, and nothing is guessed.

## When a price is shown

| State | Rule | Price |
| --- | --- | --- |
| agreed | Two sources with known trade times, at most five minutes apart, and **every** comparable pair within 0.5% of the lower price | Yes |
| one source | Nothing to compare with | Yes, and it says so |
| disagree | Any comparable pair is more than 0.5% apart | No |
| future | Any source is more than five seconds ahead of the clock | No |
| halted | Any source reports that a share is not normal: halted, delisted, new or changed | No |
| old | More than 30 minutes behind the market, or from before today's opening | No |

After the close, the last price of the session stays good until the next opening. The limits are choices for Thena to challenge. In a fast market two honest sources can differ by over 0.5% within five minutes. Then no price is shown, which is the safe side.
IBKR gives the time of its update and not of the trade. So it can contradict another source, and never confirms one. Its age reads "updated 25 min ago, time of the trade not known".

**Corrected on 26 December 2026, my mistake.** I compared every source with the first one only. With 99.51, 100.00 and 100.49, the result was "agreed" when the first source held 100.00, and "disagree" otherwise, although two of them are always 1% apart. Now every pair counts, whatever the order. Thena asked for this check.

**Corrected again, found by Thena.** An answer that arrives at 14:40 was used at 14:30, because only the time of its trade was checked. Now the time of the answer counts too.

**Looking is not trading.** Each result says apart whether a price may be shown (`display`) and whether it may be used for an order (`trading`). The second is always no, with every reason named. Nothing in this module can change that.

**These prices are for looking at open trades.** They decide no result, no signal and no study. Those use final daily prices. A stop can be passed and recovered within 15 minutes without the table showing it. **The stop order at your broker protects you, and AEGIS does not.**

## What I would connect first

Alpaca. The key prompt and its safeguards exist already. It would ask only for the shares you hold, with `delayed_sip`, and keep nothing. It is new 2026 data, so it needs its own yes. Then Tiger.

## Tiger, before anything is connected

**Its key is not a price key.** The documents name no key for prices only. The same settings file names an account for orders, which can be the real one or the practice one. So we treat the key as one that **can trade real money**. The rules for connecting, none of them approved yet:

1. **AEGIS never receives the key as it is.** First Rawiri asks Tiger whether a user can be limited to viewing. The documents mention separate rights to view, trade and see assets for each user, and do not say whether a private client gets them.
2. If that is not possible, Tiger stays a source that is read by hand, and Alpaca works alone. The table then says "Alpaca only".
3. AEGIS needs a small program of its own that can ask for delayed prices and nothing else. Tiger's own package also contains the orders, so it is not installed.
4. Repeated requests above the limit can block an account. One request a minute is plenty.

**Not said in the documents:** the time zone of a price (their example treats it as UTC), prices before the opening and after the close, whether prices are adjusted after a split, and what may be done with delayed prices in a program. That last answer is in the agreement you accept, which I have not read.

**One real answer proves the form.** When there is one, saved as JSON with `source`, `got` and `answer`, this names missing and new fields and how far the prices lag. It never shows a price and asks nobody:

```
python3.13 price_sources.py --check FILE
```

[1] [Alpaca, snapshots](https://docs.alpaca.markets/us/reference/stocksnapshots-1) · [2] [IBKR, delayed data](https://www.interactivebrokers.com/docs/tws-api/doc/md/delayed-data) · [3] [Tiger, stock quotes](https://docs-en.itigerup.com/docs/quote-stock) · [4] [TradingView, terms](https://www.tradingview.com/policies/) · [5] [CMC, important information](https://www.cmcmarkets.com/en-nz/important-information). [6] [Tiger, access](https://docs-en.itigerup.com/docs/prepare), [limits](https://docs-en.itigerup.com/docs/ratelimit) and [questions](https://docs-en.itigerup.com/docs/faq). All on 26 December 2026.

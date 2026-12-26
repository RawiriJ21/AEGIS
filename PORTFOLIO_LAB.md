# Portfolio lab

A prototype that explains what could hurt a whole portfolio, seen from New Zealand. **Fictional holdings and generated histories only.** It reads no account, saves nothing and connects to nothing. [portfolio_lab.py](portfolio_lab.py) builds on the exposure and concentration in [book_risk.py](book_risk.py).

```
python3.13 -B portfolio_lab.py --demo
```

**It never says what to buy or sell.** It shows what a change would do to losses and gains together.

| Question | How |
| --- | --- |
| Where is the money? | Company, sector, cash and US dollars as shares of everything, cash included. Two share classes of one company count as one |
| What brings the risk? | The daily swing in NZD with today's weights, split so that the parts add up to the whole. A holding can bring twice as much risk as money |
| What would one more percent do? | The change of the daily swing if NZD cash moved into that holding |
| What moves together? | Correlation of every pair, reaction to the market, and how much of the ups and downs the market explains. Beside it: the swing if everything moved together |
| What if? | All shares, whole sectors at once, the US dollar, or both. And the worst **and best** 1, 5 and 20 days of the history |
| Over or under a chosen allocation? | Points and NZD for each sector and cash. You choose the allocation. There is no default |
| What if I add or sell? | The same table before and after, with cost and cash in the right currency |

## Limits

- **A calm history hides danger.** Correlations tend to rise in a crisis. That is why "everything moves together" and the plain what-ifs stand beside the measured figures.
- What-ifs are arithmetic. They carry no chance and no forecast. The histories use today's weights on past days, which is not what an account would have earned.
- Fewer than 120 days, or one holding without a history: no risk figure at all.
- A share without a known sector stays "Unknown". A what-if by sector then gives a range.
- A stronger NZ dollar makes US holdings worth less. US cash carries that risk too.
- **NZ and US days barely overlap.** When Auckland closes, New York has not opened yet. Matching by calendar date hides almost all of an NZ share's reaction. `on_nz_days` gives each NZ day the US sessions that had ended by its close, as Thena proposed, and `by_week` shows the same for whole weeks beside it. Real histories must go through it first.
- A figure without meaning, such as the reaction to a market that did not move, is left out with its reason. The others stay.
- Not included: tax, dividends, funds that hold the same shares, borrowed money, shorts, other currencies, and how fast something can be sold (that is in `book_risk.py`).

## Before real holdings

Rawiri approves a source of holdings, prices and histories. Holdings stay outside the repository. The holdings must add up to the statement first. Thena reviews the mathematics.

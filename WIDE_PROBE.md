# Wide sample step 1: probe findings and universe sources

**Status:** step 1 only, 22 December 2026. No download, universe or backtest exists.
Reviewed by Thena at `c920b65`. The improved probe has only been run on fake data so far.

## Where step 1 stands

Rawiri's first live run, with the old probe:

| Check | Result |
| --- | --- |
| SPY against the calendar, 2016-25 | Match, 2,514 of 2,514 sessions |
| Six delisted names | Bars from 4 January 2016 to each last bar, no missing session. One invalid ATVI bar |
| `asof` settings | All three gave the same bars for all six |
| Inactive list | Only CELG found. TWTR, ATVI, SIVB, FRC and WFM are absent |

**The inactive list cannot be used to build the universe.** Five of six known names are missing
and it has no dates. The bars exist even where the list has no entry.

### The invalid ATVI bar
Nasdaq gives 12 October 2023 as the last trading date. There are 1,958 sessions to that day.
Alpaca returned 1,959 rows with no gaps, so exactly one row is dated 13 October, when the stock was
halted all day. That row is probably the invalid one, but **the old output does not prove it** and
nothing was saved. The improved probe prints the date, values, trade count and failed check.

## Final trading dates

| Name | Last regular session | What happened | Source |
| --- | --- | --- | --- |
| TWTR | 27 Oct 2022 | Acquired. NYSE suspended it before the open on 28 Oct | [NYSE Form 25 notice](https://www.sec.gov/Archives/edgar/data/876661/000087666122000890/ruleprovisionnotice.htm) |
| ATVI | 12 Oct 2023 (was 13 Oct) | Acquired. Halted 8 pm on 12 Oct, suspended 16 Oct | [Nasdaq ECA2023-588](https://nasdaqtrader.com/TraderNews.aspx?id=ECA2023-588) |
| SIVB | 9 Mar 2023 | Halted 10 Mar at 8:35 am. Parent filed for bankruptcy 17 Mar. Suspended 28 Mar, then SIVBQ over the counter | [SEC 8-K](https://www.sec.gov/Archives/edgar/data/719739/000119312523073665/d485308d8k.htm), [Nasdaq release](https://www.tipranks.com/news/press-releases/nasdaq-halts-svb-financial-group), [OCC memo 52179](https://infomemo.theocc.com/infomemos?number=52179)* |
| FRC | 28 Apr 2023 | Bank closed by its regulator and halted 1 May. NYSE suspended it 2 May, then FRCB over the counter from 3 May | [NYSE release](https://s2.q4cdn.com/154085107/files/doc_news/NYSE-to-Suspend-Trading-Immediately-in-First-Republic-Bank-FRC-and-Commence-Delisting-Proceedings-2023.pdf), [OCC memo 52358](https://infomemo.theocc.com/infomemos?number=52358)*, [OCC memo 52352](https://infomemo.theocc.com/infomemos?number=52352)* |
| CELG | 20 Nov 2019 | Acquired. Suspended 21 Nov | [Nasdaq ECA2019-65](https://nasdaqtrader.com/TraderNews.aspx?id=ECA2019-65) |
| WFM | 25 Aug 2017 (was 28 Aug) | Acquired before the open on 28 Aug. Suspended 29 Aug | [SEC 8-K](https://www.sec.gov/Archives/edgar/data/865436/000114420417045261/v474128_8k.htm), [OCC memo 41723](https://miaxglobal.com/sites/default/files/alert-files/WFM_Merger_41723.pdf), [Nasdaq ECA2017-10](https://www.nasdaqtrader.com/TraderNews.aspx?id=ECA2017-10) |

\* Read only through a search excerpt because the page refused direct access.

- **ATVI and CELG** have a stated last trading date. The other four are inferred from the halt or suspension.
- **WFM is the weakest.** The company asked Nasdaq to suspend trading before the open on 28 August, but
  Sharadar's ticker table and Macrotrends both show a last price that day. No official source read here
  settles whether any early trade happened. Alpaca's last bar is 25 August.
- **Ticker reuse:** the first run shows no bars after the end for five names. ATVI has one, on the halted day.
- Alpaca's bars for SIVB and FRC stop at the exchange halt. Later over-the-counter losses are not included,
  so the −100% stress case in [WIDE_SAMPLE.md](WIDE_SAMPLE.md) matters.

## Can the historical universe be rebuilt without Alpaca's lists?

**Probably yes, for free, but it needs a small sample check first.** Prices, licences and coverage
below were read on 22 December 2026. "Not confirmed" means the page did not say or could not be read.

### Free and official

| Source | Gives | Depth | Limits |
| --- | --- | --- | --- |
| [SEC MIDAS, by security](https://www.sec.gov/data-research/sec-markets-data/marketstructuredata-security) | Ticker, date, security type, size rank, volume | 2012 to Sep 2026, quarterly | Ticker only. No name or CUSIP |
| [SEC fails-to-deliver](https://www.sec.gov/data-research/sec-markets-data/fails-deliver-data) | Date, CUSIP, ticker, name, price | 2004 on, twice monthly | Only securities with a fail that day. No security type |
| [SEC 13(f) list](https://www.sec.gov/divisions/investment/13flists) | CUSIP, issuer, class, added or deleted | Every quarter 2016-26 | No ticker |
| [EDGAR filing index](https://www.sec.gov/search-filings/edgar-search-assistance/accessing-edgar-data) | Company, CIK and date for each filing, including exchange delisting notices (Form 25) | 1994 on | Delisting takes effect after trading stops, so it is not a final trading date |
| [SEC financial statement data](https://www.sec.gov/data-research/sec-markets-data/financial-statement-data-sets) | CIK, industry, former name | 2009 on | No dependable ticker field |
| [FINRA short volume](https://www.finra.org/finra-data/browse-catalog/short-sale-volume-data/daily-short-sale-volume-files) | Tickers traded each day | Aug 2018 on | Misses 2016-18. No type or identifier |
| [OpenFIGI](https://www.openfigi.com/api) | Permanent identifiers, delisted included on request | Not confirmed | No as-of date, so it cannot tell who held a ticker when |
| [Nasdaq symbol files](https://www.nasdaqtrader.com/trader.aspx?id=symboldirdefs) | Today's listings | None | Current only. Unsuitable |

The SEC says government-created content is [free to reuse](https://www.sec.gov/about/webmaster-frequently-asked-questions).
Scripts must identify themselves with a contact address. Rawiri decides what to send.

**MIDAS is the best lead.** Its [method page](https://www.sec.gov/marketstructure/mar_methodology.html) says the
stock list comes from CRSP, share codes 10 and 11, updated monthly with a three to four week lag. Those codes
cover ordinary US common shares. ETFs are marked separately, and foreign companies (code 12) are not included.
Still to confirm from one file: that this download uses that list, what its type column contains, that
delisted names stay in old files, and whether real estate trusts are excluded.

### Commercial, for one person at home

| Source | Delisted coverage and identifiers | Cost | Licence |
| --- | --- | --- | --- |
| [Sharadar](https://sharadar.com/docs/tickers) | Active and delisted from Dec 1997. Permanent ID, CUSIPs, category, first and last price dates, delisting events | [Ticker table free](https://sharadar.com/docs/tickers). Prices $299 a year, full history | [Personal](https://sharadar.com/terms). A paid year lets you keep a copy. Hosted AI may see short excerpts only |
| [Norgate Platinum](https://norgatedata.com/stockmarketpackages.php) | Delisted from 1990, historical index members | $630 a year | [Personal](https://norgatedata.com/subscribe/eula.php). Windows updater. Delete at expiry. No personal AI accounts |
| [Massive](https://massive.com/docs/rest/stocks/tickers/all-tickers) (was Polygon) | Ticker list for any past date from Sep 2003. CIK, FIGI, last traded date | $199 a month for the top plan. Cheaper plans exist, price not confirmed | [Personal](https://massive.com/legal/market-data-terms-of-service). Delete within 30 days of ending |
| [EODHD](https://eodhd.com/financial-apis/delisted-stock-companies-data) | Delisted list and prices. No delisting date | $19.99 a month | [Personal](https://eodhd.com/financial-apis/terms-conditions) |
| CRSP | Research standard: permanent IDs, delisting returns | Not confirmed | Not confirmed. Individual access not established |
| Nasdaq and NYSE corporate action feeds | Each covers its own listings. Nasdaq history from 1999 | Not confirmed | Data agreement needed |

Sharadar's documented sample key was used for one small check of our six names. It matched TWTR, ATVI
and CELG exactly, listed SIVB and FRC under their later tickers, and differed on WFM by one session.

### Combining with Alpaca prices
Feasible in principle. For each year:

1. Take MIDAS common stocks that traded in the last 60 sessions of the prior year.
2. Attach identity by ticker **and date**, using SEC fails data and the 13(f) list. Compare with
   Sharadar's free table and Alpaca name changes.
3. Request Alpaca raw SIP bars with `asof` set to that date, then rank by dollar volume.
4. Accept an identity only when two independent sources agree. Mark every other name **unresolved**. Keep it
   in the report with its MIDAS volume, so a missing name that could have made the top 500 is visible.

Six matching names do not show that Alpaca covers every delisted stock. Step 3 measures that gap year by year.

### Alpaca's licence needs Rawiri's attention
The [market data agreement](https://files.alpaca.markets/disclosures/library/Alpaca+-+Market+Data+-+Master+Services+Agreement.pdf)
dated 19 October 2026 allows personal, non-commercial use by an individual. It also requires deleting stored
data within five business days of termination, and bars giving market data to AI tools that may retain it or use
it for their own purposes. Which terms apply to this account was not checked. Until it is, share summaries, not raw bars.
This is a reading of the text, not legal advice.

## Decisions needed

1. **ATVI-type bars.** A bar on a halted day currently stops the probe, even if the history before it is complete.
   That is stricter than needed for coverage, but changing it now would be a rule change after seeing a result.
2. **Inactive list.** It failed. Should an independent source replace it as the step 1 criterion?
3. **Sample check.** One MIDAS quarter and one fails-to-deliver file for early 2023 would test the plan
   against SIVB, FRC and ATVI. Nothing has been downloaded.
4. **Unresolved limit.** Set the largest acceptable number of unresolved top-500 candidates before collecting.

# AEGIS
Stock Trading Indicator · 0.7.3 preview for macOS

Screen US stocks and ETFs at the end of the day. Review relative volume, historical dollar turnover, 20-session price change and breakouts. AEGIS places no orders. Daily data cannot establish current spreads, available size or a fill price.

**Start here** · [Shared roadmap and next tasks](ROADMAP.md) · [Activity and handoff](HANDOFF.md) · [How to contribute](AGENTS.md)

## First run

Use Python 3.13 from [Python.org](https://www.python.org/downloads/macos/). Complete the [macOS certificate setup](https://docs.python.org/3.13/using/mac.html) once for that installation. Open `/Applications/Python 3.13/Install Certificates.command` and wait for `update complete`. This installer downloads Python's trust bundle.

In Terminal, enter the cloned AEGIS folder. The commands below assume you cloned under Development in your home directory. Skip the environment creation line if you already have a working .venv.

```bash
cd ~/Development/AEGIS
python3.13 -m venv .venv
source .venv/bin/activate
python -B run_tests.py
```

`run_tests.py` runs the same tests as `python -B -m unittest`, with every processor at once, and fails if any was left out.

AEGIS uses the standard library. Only the optional Alpaca network commands need personal API keys. Tests run offline. To repeat the original six fictional examples, use `python -I -B aegis.py` and compare with [example-output.txt](example-output.txt).

## Get daily data

Only **refresh**, **premarket-refresh**, **intraday-refresh**, **intraday-range-refresh**, **history-refresh**, **splits-refresh**, **news-refresh**, **sec-refresh**, **verify**, **doctor**, **breadth.py --refresh**, **pairs.py --refresh**, **long_history.py --refresh** and **wide_history.py --probe** connect to providers. Start small to check your connection. A refresh stores a new local snapshot and prints its scan. The next command prints all 21 daily bars for one name from the stored snapshot, offline.

```bash
python -B market.py refresh --symbols AAPL,SPY
python -B market.py scan --symbols AAPL --details
```

Run the full watchlist after the two-symbol check. The default list is NVDA, AAPL, AMD, SOFI, JPM, CLF, LMT, SPY, QQQ and IWM. Use `--symbols SOFI,CLF,QQQ` to choose a unique subset. A scan with no symbols uses the latest run’s selection for that source.

```bash
python -B market.py refresh
python -B market.py scan
```

The default provider is [Market History’s free daily preview](https://getmarkethistory.com/docs/bars/). It offers up to 100 recent raw daily bars per symbol. Expect roughly 20 seconds plus network time for ten sequential requests. The provider sees the requested tickers and your connection metadata. AEGIS sends no portfolio, GitHub credentials or account information. Review the provider’s [data-use rules](https://getmarkethistory.com/docs/) before extending beyond private research.

For an independent connection check, the [Alpha Vantage public IBM example](https://www.alphavantage.co/documentation/) uses its published demo parameter. IBM has its own snapshot history and is never substituted for missing watchlist data.

```bash
python -B market.py refresh --source ibm-demo
python -B market.py scan --source ibm-demo --details
```

Data sources can change, lag or rate-limit requests. Compare data from the same source and session. Different sources may count different trades. To verify the setup, compare closing price and volume from a detail row with the corresponding source record. Record mismatches before relying on results.

## Paper trading rules

[PAPER_RULES.md](PAPER_RULES.md) sets out the monthly momentum formula, the evidence behind it and what happens when
something goes wrong. It is a draft that uses invented prices. It places no orders.

```bash
.venv/bin/python -B paper_rules.py --demo
```

See the only dates a decision could ever ask for. This command requests nothing, and the real price provider is locked.

```bash
.venv/bin/python -B paper_inputs.py --plan 2026-12-31
```

Practise one decision with real past prices, as if today were 31 December 2025. It cannot ask for a 2026 price. It asks
for your Alpaca **paper** keys at hidden prompts and saves nothing.

```bash
.venv/bin/python -B paper_dryrun.py --plan
.venv/bin/python -B paper_dryrun.py --run
```

The strict result accepts only recent proof of each company's type. The diagnostic trusts names and older lists to show whether
the steps work. It exits with 0 only if the strict ranking is complete, 2 if unresolved listings block it and 1 for a
technical error. Today's stock list is a year newer than these prices, so expect 2.

To settle which companies are US common stocks, download "2025 Q4" from the SEC's
[individual security page](https://www.sec.gov/data-research/sec-markets-data/marketstructuredata-security) and add it. Files
with any 2026 data are refused.

```bash
.venv/bin/python -B paper_dryrun.py --run --midas ~/Downloads/individual_security_2025_q4.zip --notes paper_notes.json
```

Give each share a stable ID from its company number and share class, so a new or reused ticker cannot confuse two holdings.
This uses invented companies only. The layout of the SEC's file is from memory and has not been checked against a real one.

```bash
.venv/bin/python -B company_ids.py --demo
```

See which listings can be tied to one known share, and which gaps could change the 500. Every listing is counted once as resolved,
ambiguous, stale, missing or excluded. A stock with no prices is never called small. No real identity source has been chosen.

```bash
.venv/bin/python -B identity_coverage.py --demo
```

`readiness.py` lists what still blocks the paper test, with a reason and next step for each. It reads only, and a passed rehearsal
approves nothing. `recovery_drill.py` practises crashes, old backups and missing records on an invented journal.

See the report as a page. This is a prototype with invented data. It works offline and has no controls that change anything.

```bash
.venv/bin/python -B dashboard.py --demo ~/Desktop/aegis-dashboard
```

Rehearse the whole process in an invented market. [PAPER_JOURNAL.md](PAPER_JOURNAL.md) explains what is kept and why receipts are posted elsewhere. It uses a temporary folder and places no orders.

```bash
.venv/bin/python -B paper_journal.py --rehearse
.venv/bin/python -B readiness.py
.venv/bin/python -B readiness.py --demo
.venv/bin/python -B recovery_drill.py
.venv/bin/python -B paper_journal.py --status
```

After each real decision, note the receipt from `--verify` somewhere else, such as on the GitHub pull request. It
contains no market data. Later, `--verify RECEIPT` shows whether any earlier record was removed or changed.

To see where a paper result came from, line by line (see [LOSS_REVIEW.md](LOSS_REVIEW.md)):

```bash
.venv/bin/python -B loss_review.py --demo
```

## Optional Alpaca paper account check

Use [Alpaca paper trading](https://docs.alpaca.markets/us/docs/paper-trading) for a separate IEX daily snapshot.
The default source and existing runs stay unchanged. No paid data or trading access is needed.
This preview has been tested with simulated API responses. Validate the first live response before using the results.

1. In Alpaca's paper dashboard, use a paper key ID and its secret. Store them privately in a password manager. Do not replace an existing key used by another app.
2. Start the command below in a trusted local Terminal. Enter each value separately only at the hidden prompts. Never include a key in the command, Git, screenshots or chat. The PK prefix guard catches common mistakes but cannot verify account type.
3. Check the printed source, session and run number. A failed IEX import with no usable bars saves nothing. An older run may still exist. Use the new run number explicitly for replays.

```bash
python -B market.py refresh --source alpaca-iex --symbols SPY,AAPL
```

Explicit IEX refresh and verify commands request credentials. They use HTTPS GET on
`data.alpaca.markets/v2/stocks/bars` with authentication headers and request raw daily bars from IEX.
AEGIS does not save the keys. They exist in process memory for the request. It refuses input
without a hidden terminal prompt or when TLS key logging is enabled. No orders, balances,
positions, streaming or paid feeds are requested. Do not enter credentials on an untrusted computer.

The IEX feed covers one exchange. Daily opens, closes, turnover and relative volume can differ
from consolidated data. Keep results separate by source. For offline scans and backtests add
`--source alpaca-iex` and use the saved IEX run number. Both SPY and at least 34 sessions
are needed for the backtest. No authentication is needed for an offline replay.

## Wide sample, step 1 — Can Alpaca supply stocks that no longer trade?

```bash
python -B wide_history.py --probe
```

This is the probe in [WIDE_SAMPLE.md](WIDE_SAMPLE.md). It asks for paper keys at the
hidden prompts, makes about 35 read-only requests and prints a summary. It saves
nothing, so no archive changes. Prices stop at 31 December 2025.

- **Calendar** compares SPY daily SIP bars from 4 January 2016 with the session list.
- **Names** requests raw daily bars for TWTR, ATVI, SIVB, FRC, CELG and WFM and compares
  them with each final trading date. There is no tolerance. It lists missing sessions,
  missing sessions at the end, bars after trading ceased, and invalid bars before and
  after that date. Sources for the dates are in [WIDE_PROBE.md](WIDE_PROBE.md).
- **Invalid bars** are printed with their date, open, high, low, close, volume, trade count
  and the check they failed. They are never removed, corrected or filled in.
- **asof** decides which company a ticker refers to. The probe compares no mapping
  (`-`), the end of 2016 when all six traded, and the end of 2025.
- **Inactive list** asks Alpaca for US stocks marked inactive and looks for the six.
  This uses `paper-api.alpaca.markets`. The key guard allows only that exact path
  there, so account and order requests stay blocked.

| Exit code | Meaning |
| ---: | --- |
| 0 | Every criterion passed |
| 1 | The probe could not finish: a failed request, missing keys, a bad command or an interruption |
| 2 | The probe finished, but a criterion failed |

A pass covers six well-known names. It cannot prove that every delisted stock is
available.

### Check SEC files for a historical stock list

```bash
python -B universe_check.py --midas individual_security_2023_q1.zip --fails cnsfails202303a.zip
```

This offline check reads two public SEC files you have downloaded and saves nothing. It
measures which stocks were listed and traded, how many can be tied to one company, and which
unresolved names could still change a top-500 list. `--cutoff YYYY-MM-DD` ignores later facts.
Results and rules are in [UNIVERSE_FEASIBILITY.md](UNIVERSE_FEASIBILITY.md).

### Test the momentum idea on a long history

```bash
python -B long_history.py --refresh
python -B long_history.py
```

This is Step A in [WIDE_SAMPLE.md](WIDE_SAMPLE.md). The first command downloads two public
files from the [Kenneth R. French Data Library](https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/data_library.html)
once, without keys. It keeps only the needed columns up to December 2025, with checksums
of the original files, in `long-history-v1` inside the private AEGIS data folder. A second
refresh never replaces them. The library does not allow its data to be redistributed, so keep it out of Git.

The second command is offline. It compares the highest momentum group with the US market
from 1927 to 2025, and gives a 95% range that counts each calendar year as one observation.

- **Pass mark:** the full-period range is above zero and the average since 1994 is positive.
- **Percent a year** is the average monthly difference times 12, before all costs.
- **Worst year** is the calendar year with the largest compounded shortfall against the market.
- **Worst fall** runs from a month-end peak to a later month-end low.
- **Market state** uses the total-return market index at the prior month-end. Falling means below its
  10-month average while that average is lower than a month earlier. Rising is the reverse. Other months are mixed.

## 0.7.3 — What happens when SPY falls?

```bash
python -B regimes.py
```

This offline research command uses the adjusted SIP archive already pinned by
`python -B pairs.py --refresh`. The terminal summary and optional `--format json`
use the same calculations. No credentials, new requests, trading or changes to
the scanner, swing or intraday rules. The April 2026 reserve stays closed.

Use 2020 for warmup and test the six existing pairs and their 12 stocks over
2021–25. SPY provides the calendar. Each signal keeps the market label known
at that close, even if the market reverses before entry or exit.

- **Falling** means SPY closed below its 200-session simple moving average and
  that average fell over the last 20 sessions. **Rising** reverses both tests.
  All other closes are **mixed**.
- **DD20** separately flags a close at least 20% below the highest adjusted
  SPY close seen since 2 January 2020. It can miss earlier peaks and can
  include rebounds. It overlaps the trend rows. Never add those rows together.

### Does a quarterly check give pairs more chances?

Compare the original annual screen with one alternative. Both use the same
previous 252 scheduled closes, Engle–Granger threshold, entry, exit and costs.
The quarterly version fits again before the first session of April, July and
October. The new fit scores both the previous and current closes for a fresh
crossing. Pending entries and open trades keep the signal's original hedge
and exit model. A stop or missing active leg still suspends the pair through
year end. Scheduled fits include checks during suspensions. Repeated fits
overlap and the statistical screen has no multiple-testing adjustment.

Ready counts distinct dates when at least one eligible, flat pair could
consider a crossing from inside ±2. Unknown counts unresolved signals.
Return columns average closed trades in basis points on initial gross exposure.
The two runs share January fits and dates. Compare them separately.

### Do stock breakdowns beat shorting SPY?

This separate daily benchmark takes a short signal on a close strictly below
the lowest low of the preceding 20 sessions, or a long above the highest high.
Enter at the next open and exit five open-to-open intervals later (signal
index +6). No stops or targets. One event per stock at a time across years
and regimes. A new signal is possible at the exit day's close. Missing history
blocks a check. Missing holding bars or an incomplete horizon leave that event
unknown, with its scheduled interval still reserved. Unknowns have no return.

SPY takes the same side on the same entry and exit dates. Both pay 5 bp on
each actual transaction value and annual carry on initial exposure for calendar
days held divided by 365 (5% long funding, 3% short borrow). The 2× columns
double all costs on both sides of the comparison. Average within each signal
date, then weight dates equally. Δ subtracts SPY's mean net bp from the stock
mean. Inspect absolute net as well as Δ. Worst is the lowest individual net bp.
The falling short table splits by signal year. The omission ranges recompute
date weights after dropping each stock, signal date or year in turn.

The JSON includes scheduled fits, trades, underlying event prices in adjusted
cents, exact bucket dates and individual omissions. A dash means no estimate.
These hand-picked survivors and revised historical prices are exploratory.
SPY does not control for differences in beta. Overlapping dates, assumed fills,
borrow availability, margin and capital constraints preclude portfolio claims.

### Is it the market, the stock list or the pick?

The fairer controls table reuses the same events and date weights. Every
earlier figure is unchanged.

- **Basket** takes the same side in all stocks with complete holding bars on
  the same entry and exit dates, equally weighted and including the stock that
  signalled. **Pick** is the stock result less the basket. It asks whether the
  breakout chose well from this list, which SPY cannot answer because the list
  itself was chosen with hindsight. **Min N** is the smallest basket in the
  row. A gap after the signal can remove a peer, so this is a retrospective
  benchmark. A one-stock basket can reduce Pick to zero by construction.
- **Hedged** adds an equal-dollar SPY position on the opposite side and charges
  both legs. Read it before Δ. Δ compares two positions on the same side, so
  their costs nearly cancel and doubling them hardly changes it. Returns are in
  basis points of the stock leg. Halve them for the gross exposure of both legs.
- **95%** treats each 20-session calendar block as one observation, with a
  Student t range on the number of blocks holding a closed signal. Below eight
  blocks no range is shown. They are approximate. Returns can overlap a block
  boundary, and nothing adjusts for reading many rows or for having inspected
  this archive already. `python -B range_coverage.py` repeats the check on 600
  generated markets with no edge. Seed 1 holds the true gross value 93% to 96%
  of the time in every trend and side. It takes one to two minutes offline.
- **Unknown** separates signals too close to the archive end from missing bars.

The equal-dollar hedge does not match beta. The JSON holds each event's basket
and hedged result under `channel.events` and the table under `channel.controls`.

### Does prior strength help when several stocks signal together?

```bash
python -B strength.py
```

This offline comparison uses the same pinned 2020–25 adjusted SIP archive,
2021–25 signals, SPY calendar, costs and five-session exits as `regimes.py`.
It leaves every channel reservation in place even for unselected names. It
measures a choice among existing signals. It never frees a slot, reruns the
scanner, opens the April 2026 reserve or changes trading rules.

The primary question is whether prior strength helps choose **longs when
SPY is falling**. The other rows give context. The archive has already been
inspected. Treat all results as exploratory.

1. Group all signals by date and side before checking outcomes. A single
   signal gives no choice. Missing input to the original channel check still
   prevents that signal from being observed.
2. For each name use 21 consecutive adjusted closes from session t−21 to t−1.
   Subtract SPY's simple return over those 20 intervals from the stock's
   return. Multiply by 10,000 and reverse the sign for shorts. The signal
   day's move is excluded. Subtracting the same SPY return leaves the
   within-date ordering unchanged. This measures momentum, not RSI.
3. **Top** equally weights the highest scores, using exact ratios for ties.
   **All** equally weights every same-side signal including Top. Both
   allocations have the same initial total exposure. **Gap** excludes the
   entire comparison for missing history. **Tied** excludes a fully tied
   group. **Unk** excludes any remaining group with an unknown outcome,
   even for an unselected peer. Never promote a runner-up after a gap.
4. Weight scored dates equally. Δ averages Top minus All in net basis points
   on the same dates. The approximate 95% range uses the same 20-session
   blocks as the controls above, anchored to the first test session. Trades
   can overlap across boundaries. Read 2× Top alongside 2× Δ because
   differences can hide two losing positions. DD20 overlaps the trend rows.

Only consider a fresh validation sample if the primary comparison spans at
least eight occupied blocks and two signal years, the lower bound for Δ is
positive and Top stays positive at double costs. Otherwise leave the idea
parked. A pass would still require independent data. The signal-year table
shows concentration. Use `--format json` for the dates, scores, selections,
exclusion reasons and per-name results of scored comparisons.

## Keep a journal of your own trades and skips

Log the decision and your reason **before** you trade, then add the result. AEGIS measures your own choices
with the same rules as its strategies. It places no orders and stores the journal privately on this Mac.

```bash
.venv/bin/python -B trade_journal.py start --longest-hold 10
.venv/bin/python -B trade_journal.py enter AAPL --side long --reason "Why I am taking it"
.venv/bin/python -B trade_journal.py skip MSFT --side long --reason "Why I am passing"
.venv/bin/python -B trade_journal.py list
.venv/bin/python -B trade_journal.py report
```

When a trade closes, copy its ID from the list. Times are New Zealand time.

```bash
.venv/bin/python -B trade_journal.py result ID --entry 100 --exit 102 --entered "2026-12-24 03:45" --exited "2026-12-24 05:00" --shares 10 --fees-usd 2
```

- Use `result` on a skip too, with the prices you would have had. That shows what skipping saved or cost.
- Use `no-entry` if the order never filled, and `unknown` if you cannot establish the result.
- The computer's clock dates each decision. Add `--late "TIME"` if you forgot. Late entries are kept apart,
  because hindsight can creep in.
- Saved records cannot be changed. An edited or missing record is noticed the next time the journal is read.
- Pick the longest hold carefully. It is fixed, and a trade held longer withholds the 95% range.

## 0.7.2 — Do tech and other picks differ on the same dates and sides?

```bash
python -B breadth.py --tech-audit
```

This offline audit uses the original 24-stock discovery shortlist. It
leaves the ranking, signals, exits and April 2026 reserve alone. The tech
proxy is the same seven names used by `--ex-tech`. The comparison group
contains only original picks outside that basket. The reranked replacements
from `--ex-tech` never enter this comparison.

- Check unresolved candidates as a share of all candidates in each group.
  The report separates price conflicts, guarded opening replays, additional
  modelled trades and cases still unresolved. A replay can also produce a
  skip. The exploratory results include unchanged observations. Keep them
  separate from strict results.
- Check the mean and summed net R across all modelled picks before matching.
  **Ex PLTR** removes all PLTR outcomes from the tech sample. **Ex both**
  also removes AAPL. The two names came from inspected results and stay
  fixed across windows and replay modes.
- Match only modelled trades on both the US session and direction. Average
  stocks within each group and direction, then give equal weight to matched
  directions within each date and to each matched date. Repeat the matching
  after removals. The other group's dates and returns can change too.
- ΔR is the tech mean minus the other mean on the matched sample. A positive
  difference can occur when both groups lose. The 2× columns double assumed
  trading costs. No matched dates means no estimate. Different missing-data
  rates can still bias the comparison. This is an exploratory check of
  concentration, with no causal inference about AI.

Use `--format json` for matched dates, counts, results after each omission
in each window, and reasons for unresolved outcomes. In the matched JSON,
`left` denotes the indicated tech subset and `right` denotes the other group.

### Does the listing exchange explain the unknowns?

```bash
python -B listing_audit.py
```

This separate offline command reads the same three discovery windows. It has no
refresh or reserve option and changes no rule, tolerance or strict result.

- **Sessions** compares the daily open with the first regular minute's open
  for all 24 stocks on every date, in whole cents. Stock-dates without a
  09:30 bar are left out. **Candidates** counts strict unknown outcomes in the
  original shortlist.
- Listings are entered by hand and dated, since the snapshots do not record
  them. PLTR counts as NYSE before 26 November 2024 and Nasdaq from then on.
- **Variation explained** compares one rate per sector with one rate per
  exchange. **Both** gives each exchange and sector pair its own rate.
- SOFI is the only Nasdaq stock outside the tech proxy. The last check applies
  the percentage gaps seen in Nasdaq tech to SOFI's lower price, where many
  round to the same cent.

One stock cannot separate sector from its own habits, and dates within a stock
are not independent. The audit locates the mismatch. It cannot say which open
is right. That needs the individual opening trades. Use `--format json` for
each stock-date.

## What does a trade really cost in New Zealand dollars?

AEGIS research assumes 10 basis points of spread and slippage per round trip. An account held in NZD can
also pay for commission and currency conversion, and the exchange rate moves the result.

```bash
.venv/bin/python -B account_costs.py --demo
.venv/bin/python -B account_costs.py --template
.venv/bin/python -B account_costs.py --fees my-fees.json --rate YOUR-RATE
```

The demo uses invented fees. For your own account, save the template outside this repository, fill it in from
your broker's fee page and record the date you read it. You supply the exchange rate, as USD for one NZD.
Small positions suffer most from minimum commissions. The model covers long trades only and leaves out
tax, margin and dividends.

## 0.7.1 — Check market coverage and reliance on a few stocks

Run both diagnostics offline with your saved pairs and breadth discovery
snapshots. Each command prints text by default and accepts `--format json`.
Neither command downloads data, opens the April 2026 reserve, changes an
entry or exit rule, or changes the normal scanner's stock selection.

```bash
python -B pairs.py --audit
python -B breadth.py --ex-tech
```

### When could a pair actually signal?

The pairs audit counts the annual decisions first. Each pair-year has
one status. A nonpositive hedge takes priority over a failed statistical
screen when both apply. Other includes missing history, degenerate fits,
flat hedges and invalid decay. A failed fit eliminates that pair for the
year, even if the market subsequently changes direction.

Compare three measures for each SPY trend at the decision close.

- **Sessions** counts all test dates with that trend.
- **Flat pair-days** counts eligible pairs free to evaluate a new signal
  at the close, after any opening exit. It excludes suspensions, missing
  legs, open positions and the final two sessions of the year.
- **Ready pair-days** also requires the previous close inside ±2.
  **Ready dates** counts each such date once across all pairs. A ready
  pair still needs a fresh crossing into the entry range.

Signals include unresolved cases. Net means use closed trades only.
Review convergence, stops, timeouts and year-end exits separately. Exit
reasons are known after the signal and cannot be used as entry filters.
The last two rows separately remove the highest total net bp signal date
and test year, including losses on each. Empty results stay undefined.

### How much depends on tech and AI names?

The fixed research basket is AAPL, AMD, GOOGL, META, MSFT, PLTR and TSLA.
This is a proxy chosen after earlier discovery results, with some
borderline names such as SOFI and UBER left in the comparison. NVDA was
already outside the 24-stock discovery universe. This cannot isolate the
economic effect of AI or remove all technology exposure.

- **Pooled** reproduces the strict 24-stock baseline. **Removed** and
  **retained** divide the original shortlist without filling vacancies.
- **Reranked** runs the same premarket ranking on the other 17 names,
  up to three in each direction. **Added** contains only newly selected
  candidates. Every retained stock-date must replay identically.
- Review each discovery window separately and together. Unknowns and
  skipped candidates have no return. Compare trade counts, distinct
  dates, net R and doubled costs. Repeated rows overlap.
- The final sensitivity check removes the largest one and two stock
  contributors by total net R from each selection without reranking.
  This includes all their wins and losses. A dash indicates no estimate.

### Which indicators affect decisions?

The daily liquidity screen and swing scores are separate. Swing scoring
uses daily EMA20 for the long and short trend checks and alongside SMA20
for SPY context. A pullback can use EMA20 as its entry anchor. The
intraday quant study estimates regular-session VWAP through the completed
break minute by weighting each minute's (high + low + close) / 3 by volume.
It evaluates a shadow filter with same-clock relative volume. The strict
breakout replay does not apply that filter. The pairs study uses its own
spread and SPY rules. Sharing code across strategies never retrains them.

### Measure results the same way for every strategy

`trade_ledger.py` keeps one row for every candidate a rule looks at. The decision is frozen when it is
made, and the outcome is added later. Each row ends as traded, abstained, no entry, unknown or
capacity. Repeated or conflicting candidates are refused.

To check everything at once, run the full rehearsal. It takes an invented market from the monthly ranking to a report in NZD, and
stops at the first step that does not agree. It needs both the paper and the ledger branches.

```bash
.venv/bin/python -B rehearsal.py
```

`book_ledger.py` keeps cash, holdings and results for several strategies, recalculated from one list of events. Money owed cannot be
spent, old prices are marked provisional, and nothing is shown unless the books balance exactly. Invented data only.
`book_returns.py` adds returns, falls and turnover. Days without real prices are left out, never counted as 0%.
`book_account.py` shows the whole account in NZD, split into trading, currency and conversion, with simple stress cases.
`book_risk.py` shows exposure, concentration, gap and liquidity stress, and a draft position size with no approved limits.
`book_trades.py` adds your own closed trades from the trade journal, and counts anything it cannot prove.
[BOOK_DESIGN.md](BOOK_DESIGN.md) has the rules.

```bash
.venv/bin/python -B book_ledger.py --demo
.venv/bin/python -B book_returns.py --demo
.venv/bin/python -B book_statement.py --demo
.venv/bin/python -B book_risk.py --demo
.venv/bin/python -B book_match.py --rehearse
.venv/bin/python -B book_account.py --demo
```

`payoffs.py` turns a ledger into expectancy, average win and loss, win rate beside its break-even rate,
and profit factor. Each date with a scored trade counts once, and trades on that date share its weight.
The plain per-trade average is shown next to it.

```sh
.venv/bin/python payoffs.py --demo
```

The demo uses ten made-up trades. Every table repeats the same trades at normal and doubled costs, and
with at least a one-cent spread on each leg. Unknown results are never counted as zero. A best and worst
case appears only when every unknown has limits with a stated reason.

No strategy or archive is connected yet, and nothing is saved. Existing reports are unchanged.

### How sure are we about a result?

`confidence.py` adds 95% ranges to expectancy and profit factor. Results close together in time are not
independent, so a block of sessions counts as one observation. A plan fixes the start date, longest
hold, block length and random seed first. Each block is at least 20 sessions and at least eight times
the longest hold.

```sh
.venv/bin/python confidence.py --demo
.venv/bin/python confidence_check.py
```

- Expectancy needs eight blocks with trades. Profit factor needs 20. Below that the range is withheld.
- The estimate itself still gives every scored date equal weight.
- Unknown results are counted but are not inside the range.

The second command takes about a minute. It generates results with a known answer and checks that the
ranges contain it 93% to 97% of the time. **They do not work when market conditions persist for many
months.** With year-long shocks the ranges hold the truth only about 30% of the time. A narrow range from
one kind of market is not proof about another.

## 0.7.0 — Do related stocks converge after a divergence?

Run this independent daily study from the project folder. The existing
breakout model stays frozen. The intraday `--pairs` option still refers to
saved premarket and intraday snapshots.

```bash
python -B pairs.py --plan
python -B pairs.py --refresh
python -B pairs.py
python -B pairs.py --format json
```

The plan reads no data. The first refresh prompts for Alpaca paper keys
and requests [daily historical bars](https://docs.alpaca.markets/us/reference/stockbars)
from the SIP feed for 2 January 2020 through 31 December 2025. It pins a
single validated snapshot in the private `pairs-v1` folder under the AEGIS
data directory. Repeat refreshes reuse that snapshot. Plain replay and
JSON run offline. The April 2026 reserve stays unopened.

The six ordered pairs are XOM/CVX, JPM/BAC, AMD/NVDA, MRK/PFE, WMT/COST
and MA/V. SPY labels the market. The adjusted archive has its own source
and never supplies raw breakout history. Alpaca's `adjustment=all` includes
splits, dividends and spin-offs. Symbol mapping is disabled. Prices are
rounded to cents. These revised series approximate total returns and can
differ from data available on the day. Do not add dividends again.

### Fixed annual experiment

- For each year from 2021 through 2025, regress log A on a constant and
  log B using the preceding 252 session closes. Freeze the intercept, hedge
  ratio and residual standard deviation (two fitted parameters) for the year.
  Missing training bars or degenerate regressions disqualify that pair-year.
- Regress the change in the residual on its previous value without a
  constant or extra lags. Compare the slope t-statistic with the 5% critical
  value from [MacKinnon, Table 2](https://qed.econ.queensu.ca/pub/faculty/mackinnon/working-papers/qed_wp_1227.pdf#page=15)
  for two series with an intercept and 251 differences. Require a positive
  hedge ratio and an AR(1) coefficient rho strictly between zero and one.
  Report half-life in sessions as log(0.5) / log(rho).
  This Engle–Granger screen assumes both log prices are integrated of order
  one. That assumption and residual whiteness are unverified. The 30 tests
  have no multiple-testing correction. A pass is exploratory.
- At the close, divide the residual by the frozen standard deviation.
  A fresh crossing from |z| below 2 to 2 ≤ |z| < 3.5 queues both legs for
  the following open. Positive z sells A short and buys B. Negative z reverses
  both. Keep a single position per pair. Initial absolute dollar weights
  are proportional to 1 and beta, with fractional quantities held fixed.
  The hedge can retain market exposure.
- Exit at the next open after a close within 0.5 standard deviations on
  the entry side or through the mean, an adverse move to 3.5 or beyond,
  or 20 held sessions. A stop suspends the pair until the next annual fit.
  It flags potential divergence and cannot guarantee a loss limit or
  diagnose a structural break. Flatten at the final open of each test year.
  Skip new signals in its last two sessions. A missing leg suspends replay
  for that pair-year and leaves any outstanding signal or trade unresolved.
- Label each signal rising if SPY closes above its rising 200-session
  average, falling if below its falling average, otherwise mixed. Compare
  the average with 20 sessions earlier. These labels use the signal close
  and never change the rules.

### Reading the output

Returns use basis points of initial gross exposure across both legs.
Each leg incurs 5 bp of its own value at entry and exit (half of a 4 bp
spread plus 3 bp slippage). Assume 5% annual long funding and 3% annual
short borrow on starting notionals over actual calendar days divided by
365. The stress column doubles all costs. These are assumptions. The
replay lacks historical locates, changing rates, recalls, margin calls,
cash rebates, quote depth and evidence of simultaneous fills.

Compare net means, worst trades, distinct signal dates, market conditions
and results after removing the pair with the largest sum of net bp.
The SPY session counts cover the full test calendar, including days with
no eligible pair. Missing estimates display a dash. JSON includes all
fits, halt reasons, unresolved cases and trade records. Side +1 buys A,
side −1 shorts A. Groups overlap and simultaneous trades can share risk.
Hand-picked surviving tickers and previously inspected dates limit inference.
These figures describe individual simulations. A portfolio test and fresh
unseen data are still needed before drawing conclusions about resilience.

### What has already been tested?

[STUDIES.md](STUDIES.md) lists every study, how many versions were tried and how each one ended. Check it before
starting a new study, and add the new one before its result is known.

## 0.6.16 — How does the ranking compare on the same dates and sides?

```bash
python -B breadth.py --matched
```

This offline diagnostic uses the same three discovery windows, candidates
and 30-minute outcomes as the ranking audit. It rejects refresh and reserve
options. No trading rule changes. Use `--format json` for the underlying
date, direction, ticker and omission results in `audit.matched`.

1. Separate modelled trades retained by the pooled ranking from modelled
   trades dropped from the six-stock panels. Print the counts before matching.
2. Keep a US session and direction only if both groups have modelled trades
   there. Within each such group take the arithmetic mean of net R. For
   example, three retained longs and one dropped long give one comparison.
3. If both directions match on a date, average the two comparisons. Weight
   each matched date equally. The All row uses the underlying dates across
   windows. P/D shows the numbers of trades contributing to the comparison.
4. ΔR is the pooled mean less the dropped mean. Ahead, tie and behind count
   dates by the sign of that difference. The 2× columns stress the same
   trades with twice the original spread and slippage.
5. Recalculate without each matched date or traded stock in turn. Removing
   a stock from both groups can leave a direction or date without a match.
   Do not rerank or replace excluded names. Empty comparisons have no estimate.
   The individual stock called out is the best by total pooled strict net R
   before matching, held fixed for both views.

Strict is primary. Exploratory applies the existing guarded opening replay
to both groups and matches again. It can change which dates qualify. The
two views overlap. Skips, unknowns and unmatched trades have no assigned
return. A positive difference can coexist with negative pooled returns.
This check only compares trades with modelled outcomes on shared dates and
sides. Entry times, symbols and other risks can differ. Small samples and
selective coverage limit conclusions about future performance.

## 0.6.15 — What did the wider ranking leave out?

After downloading the discovery windows once, run this offline check.

```bash
python -B breadth.py --audit
```

The audit uses the same three discovery windows. It rejects `--refresh` and
`--reserve`. It needs no keys, leaves the snapshots intact and keeps the strict
Exit 30m results unchanged. Use `--audit --format json` for each unresolved
pooled candidate, the available opening evidence and per-window diagnostics.

**Ranking.** Each six-stock panel selects up to three names per direction
with the same ranking and tie-break as the 24-stock pool. A pooled pick must
therefore appear in its own panel. The audit checks the date, symbol and full
replay before splitting the panel candidates into two disjoint sets. Pooled
contains the picks retained by the wider ranking. Dropped contains the panel
picks it left out. Neither set includes stocks that failed their panel screen.
Skip means no modelled entry. Days counts distinct dates with trades. Compare
means and sample counts alongside sums, since the groups can differ in size,
trade dates and missing outcomes. The comparison is retrospective.

**Coverage.** Premarket counts cover all 24 stocks on each scheduled date.
The label watch means eligible before ranking. Unknown reasons count only
strict pooled candidates, once each. When an opening mismatch masks another
price conflict, the recheck reports the first check that still blocks the
replay. One partial date can have both modelled trades and sparse observations.

**Opening sensitivity.** Reapply the existing opening comparison only when a
strict price conflict includes different opens. Both opens must fall within
the first minute's range and agree on trigger, invalidation and target tests.
Complete minute coverage, daily range checks and level agreement still apply.
Recheck the same 30-minute exit using recorded prices, including next-open
entry, spread and slippage. A recheck can produce a trade, skip or unknown.
Ambiguous order stays unknown. There is no price tolerance or imputation.

Strict remains the reference. Rechecked isolates the subset passing the
opening checks. Exploratory shows the same pooled shortlist with those checks
applied and includes unchanged results. Never sum the three rows. Each row
removes its own best stock for Ex best. Empty estimates use a dash. Costs
are in original risk units. The 2× mean doubles spread and slippage together.
Outcomes on inspected dates cannot validate a new rule independently.

## Audit the breakout arithmetic

```bash
python -B scripts/breakout_math.py
```

This offline script runs generated prices through the real breakout engine. It checks that
no edge appears when none exists, and shows how costs, sample size and indicator noise limit
the strategy. Findings and the conditions for reopening breakouts are in
[BREAKOUT_AUDIT.md](BREAKOUT_AUDIT.md). No trading rule or past result changes.

## 0.6.14 — Does the setup travel to different stocks and dates?

Run the fixed breadth study in Terminal. The first line is an optional offline
preview. The second downloads missing data and prints the comparison. The last
line replays the same inputs offline.

```bash
python -B breadth.py --plan
python -B breadth.py --refresh
python -B breadth.py
```

**Discovery** uses 20 scheduled US sessions per window and 30 preceding
daily sessions for warm-up. Each of the 24 stocks has 60 scheduled observations.
Those 1,440 stock-sessions include missing observations, exclusions and days
with no setup. These are hand-picked panels with survivorship and selection
bias. They cannot represent the historical market or establish live returns.

| Stage | First session | Last session | Panels |
| --- | --- | --- | --- |
| Discovery | 2023-02-01 | 2023-03-01 | Original, New A, New B, New C |
| Discovery | 2024-05-01 | 2024-05-29 | Original, New A, New B, New C |
| Discovery | 2025-08-01 | 2025-08-28 | Original, New A, New B, New C |
| Reserve | 2026-04-01 | 2026-04-29 | Original, New A, New B, Reserve |

| Panel | Stocks |
| --- | --- |
| Original | AAPL, AMD, SOFI, JPM, CLF, LMT |
| New A | MSFT, TSLA, BAC, XOM, PFE, WMT |
| New B | META, UBER, GS, CVX, JNJ, DIS |
| New C | GOOGL, PLTR, C, OXY, MRK, F |
| Reserve | ORCL, SHOP, WFC, SLB, ABBV, KO |

The ordinary run leaves the fourth window alone. After fixing the rules
and recording the decision criteria, use `python -B breadth.py --reserve --refresh`
once to inspect that window separately. Replay it offline with
`python -B breadth.py --reserve`. Treat any inspected dates as exploratory
when revising a rule. The reserve panel tests six additional symbols on
the same days as three familiar groups.

**Reading the report**

- Each six-stock panel independently ranks up to three longs and three shorts.
  Pooled runs the same ranking across all 24 before the review. Never add
  panel and pooled returns. The final table breaks the pooled shortlist down
  by source group. Trade dates can overlap. SPY provides daily context only.
- The control is the strict first break, next minute open, original target and
  stop with a 30-minute time limit. Costs assume a 4 bp full spread plus 3 bp
  slippage per side. The second mean doubles both. The ATR14 cap stays a
  paired comparison in units of the original risk, with unchanged size.
  No RVOL or VWAP veto applies.
- Partial counts sessions affected by data or replay limitations. Conflicts
  and gaps count candidates. Unknown trades and no entries carry no return.
  Ex 09:30 and Ex best remove opening breaks and the highest total net R
  stock separately, without reranking. Ties use the alphabetical ticker.
  Summed R ignores overlap, capital limits and available fills.
- Append `--format json` to a replay for input IDs and capture times, each
  window's results, control reasons, per-stock contributions and modelled
  trade details. The terminal summary stays compact and opens no browser.

**Data and resumption**

Only `--refresh` contacts Alpaca for this study. Enter paper credentials
at the hidden local prompts. It requests raw historical SIP bars and split
records, with up to 2,000 bars per minute-data page. Allow several minutes.
Progress goes to stderr. After a network interruption or rate limit, wait
and repeat the same command. Completed snapshots stay pinned, including
partial observations. An unfinished request restarts from its first page.

Each window has its own owner-only folder under
`~/Library/Application Support/AEGIS/breadth-v1/`. The ordinary archive and
minute run numbers stay unchanged. The reader rejects duplicate inputs,
mismatched selections and failed integrity checks. A missing required snapshot
stops offline replay. A completed report returns success even when marked
PARTIAL. Historical symbol permissions expand only for archives. The daily
watchlist stays unchanged. AEGIS places no orders.

### Check entry status and a one-cent spread

```bash
python -B breadth.py --measure
```

This offline option reads the same discovery windows and leaves every other report
unchanged. It prints two corrections beside the baseline:

- **Corrected status.** The model enters one minute after the break. If the break minute also
  reaches the stop, no order of events allows an entry, so it counts as no entry. The baseline
  still calls it unknown. Double touches after an entry, missing minutes and conflicting prices
  stay unknown.
- **One-cent spread stress.** Each leg pays half of the larger of 4 bp and one cent, on its own
  price. Slippage stays at 3 bp a side. This is a stress case. It does not measure real spreads.

No trade is added or removed. Mean results are shown in R and in basis points of the entry price.

## 0.6.13 — How sensitive are the 30-minute results to stop distance?

```bash
bash examples/validate-stocks.sh --combined --risk
```

This offline example uses the same two inspected windows and pins as 0.6.12.
It prints compact text. Add `--details` for each simulation or `--html` for a
local browser copy. For other ranges use `market.py intraday-backtest` with
`--risk`, the saved pairs, costs and a pinned split run. Keep `--quant` and
`--compare-opens` in separate runs. No filter changes the original shortlist.

**Control.** Start with every modelled strict Exit 30m trade, including
breaks during the first five sessions. Show net R by stock and the sum left
after removing each stock separately. Repeat after excluding 09:30 ET
breaks (09:31 modelled entries). These are exploratory concentration checks.
The rule still accepts opening signals.

**One fixed change.** At the next minute's open, cap the distance to the
stop at one prior daily ATR14, rounded down to whole cents. A closer stop
stays in place. Entry, target, units, costs and the 30-minute maximum hold
stay identical. A gap can still lose more than the planned stop distance.
The shadow test uses the same minute simulator in both directions.

**Reading the columns**

- ATR is the smoothed daily true range in USD using the 21 consecutive
  scheduled sessions ending yesterday. The first range is high minus low.
  Later ranges include the previous close. Wilder smoothing starts at the
  arithmetic mean of the first 14 ranges. Fast divides the five-session
  ATR by ATR14 using the same history. Above one means the shorter average
  exceeds the longer one. These are historical measures of volatility.
- Range is the regular-session range through the break, including yesterday's
  close, divided by ATR14. Stop is the original entry-to-stop distance
  divided by ATR14. Neither is a forecast or an entry requirement.
- Up and Down show maximum favourable and adverse moves for the original
  trade as positive magnitudes in initial R, before costs. Direction flips for
  shorts. These retrospective lower bounds include the entry, completed bars
  and exit price. For a price exit, omit the exit minute's extremes because
  their order is unknown. For a timed close, include the complete final bar.
- Base R and Cap R divide net USD per share by the **original** stop distance.
  This holds risk units constant. In JSON use `risk.cap_r` for that comparison.
  The nested `risk.execution.net_r` uses the shadow stop's own risk unit.
  ΔR is capped minus original across matched trades. The stress check doubles
  assumed spread and slippage while holding the reference prices fixed.

Gaps in daily history, a split across the window through the trade date,
or an ATR below one cent leave the original result visible but unpaired.
An ambiguous cap exit also stays unpaired. Missing or conflicting baseline
outcomes remain unresolved. A dash means no estimate. Review the number of
stops actually tightened before interpreting ΔR. Use previously unseen
sessions for subsequent evaluation and keep the version and assumptions fixed.

## 0.6.12 — Does sitting out improve the result?

Run the two saved windows together in Terminal. This preset expects archive 1,
split run 1 and matching premarket and regular IDs 6 through 41. It excludes
NVDA before ranking. It never downloads bars or opens a browser by default.

```bash
bash examples/validate-stocks.sh --combined --quant
```

The first window covers 10 November to 8 December 2025. The second starts
9 December and ends 31 December. Both have already been inspected. The split
keeps the two windows visible for diagnosis. Reserve fresh dates for evaluation.
The 20-session limit still applies to each download. For other IDs, supply
`--quant` and your pinned `--pairs` and `--splits` to `market.py intraday-backtest`.
Use `--summary-only` for compact text, `--details` for the underlying replays,
or `--format json` for the individual observations and scores.

### Fixed experiment v1

The control is Exit 30m from 0.6.11. The shadow rule records what it would
have skipped. It leaves the original entries, stops, targets and estimates
intact. It never sends orders or fits parameters.

1. At the close of the first eligible break minute, sum shares since 09:30 ET.
   Divide by the median cumulative shares through that same minute on the
   five immediately preceding US sessions for that stock. This is RVOL.
2. Estimate VWAP from each minute's typical price (high + low + close) / 3,
   weighted by shares since 09:30. The signed distance in basis points is
   10,000 × direction × (close / estimated VWAP − 1), with +1 for long and
   −1 for short. Turnover in millions of USD uses the same prices. These
   proxies cannot measure the bid-ask spread, available size or actual fills.
3. Flag a skip only when RVOL is below one **and** signed distance is zero
   or negative. The comparisons use unrounded inputs. The simulated next
   open and every later price are excluded from these features.

The first five sessions warm up the history. Past sessions carry across the
date boundary even when they had no candidates. Missing minutes through the
comparison time, a missing split run or a recorded split across the window
leave the observation unrated. A shortened prior session works only through
its last minute. Current-day completeness and price checks remain retrospective
quality checks. Unknown outcomes and no-entry cases have no return.

### Reading the audit

- All includes every modelled Exit 30m trade. Rated excludes unavailable
  measurements. Kept is the rated subset that passed. Each row reports net
  R and mean net R under doubled spread and slippage at the same prices.
- ΔR is the sum of losses avoided less the sum of gains forfeited. A skipped
  flat trade affects the count. Compare totals on the same rated opportunities.
  If all trades are skipped there is no kept mean or evidence of selectivity.
- For k skips out of n rated trades, uniform random skipping has expected
  ΔR of −k times the rated mean R. Filter advantage subtracts that expectation
  from observed ΔR. It is a descriptive comparison with equal trade counts.
  It does not control for differences in holding time or portfolio exposure.
- The ranges repeat ΔR after omitting each rated date or stock as a group.
  They measure sensitivity, without estimating statistical significance.
  A dash means there is no valid comparison. Treat a change of sign as a
  reason to investigate dependence on one session or stock.

Keep the rule version, sample, exclusions and costs fixed before inspecting
new dates. Log every trial, including losing and inactive versions. If the
rule changes, assign a new version and reserve another untouched window.

## 0.6.11 — Test entries and exits against the same morning shortlist

Add `--setups` to the saved validation command to compare four fixed experiments
with First break and Close confirms. The script prints compact Terminal tables.
It keeps the original study available without that flag. Use the IDs printed by
your refresh. The following example assumes pairs 6:6 through 25:25.

```bash
pairs='6:6,7:7,8:8,9:9,10:10,11:11,12:12,13:13,14:14,15:15,16:16,17:17,18:18,19:19,20:20,21:21,22:22,23:23,24:24,25:25'
bash examples/validate-stocks.sh --pairs "$pairs" --setups
```

Use `--details` for signal bars, directions, levels, simulated executions and
skip reasons. Add `--html` for a detailed browser copy. The new comparison
uses strict opening checks and requires every scheduled regular minute for
each candidate, including its controls. A missing minute marks that candidate
unknown throughout the setup tables, even if a legacy rule exited earlier.
The original study can still show that early exit. A missing premarket
observation for another stock can make a day partial. Check the counts before
comparing periods. Price conflicts and missing bars can overlap.

### Rules fixed before the next replay

The premarket selection, trigger and original exit levels stay fixed.
Use the first regular break with the existing gap and ambiguity checks.
Skip if the original target is unavailable or reached on the break bar.
Use a single attempt and the next regular minute's open after the signal.
Reject entries on or beyond either exit. Unresolved trade order has no return.
A stop gap uses the worse open, a favourable gap uses the target, and a position
still open at the end uses the last available scheduled close.

| Experiment | Signal and exits |
|---|---|
| Retest | After the break, take the first later minute that touches or crosses the trigger and closes strictly beyond it in the original direction. This includes a reclaim after an inside close. Cancel if either original exit is touched before or during that minute. Keep the original exits. |
| Reversal | If the break minute closes strictly inside the range, reverse direction. Stop one cent past that bar's extreme and target the opposite premarket boundary. A close exactly on the trigger does not qualify. |
| Volume close | Require a close strictly beyond the trigger and at least 1.5 times the median shares of the preceding five completed regular minutes. Skip earlier breaks and zero baselines. Keep the original exits. |
| Exit 30m | Use First break's entry and levels. Exit at the close of the 30th bar including entry, or the regular close if earlier. Stop and target take priority on the final bar. |

These are research assumptions. A minute bar cannot establish the actual fill.
A tight reversal stop can amplify costs and gap losses in R. Borrow, available
size, and fees are outside the model.

### Reading the tables

- **Mean R** averages net profit per share divided by the original distance
  from entry to that trade's stop. **Ex-best** removes one highest net R trade.
  **2× cost R** holds the trades fixed and doubles spread and slippage.
- **Break-even** equals average loss magnitude divided by the sum of average
  win and average loss magnitude, all after costs in R. The displayed win rate
  excludes flat trades. The break-even estimate needs both a win and a loss.
  It describes these payoffs and does not predict the next trade.
- **Both** counts matched date and symbol pairs. **Mean ΔR** averages the
  rule's net R minus the control's net R on those pairs. Reversal changes
  direction and stop distance, so the units refer to each trade's own risk.
  **Skipped** and **Missed R** in the paired table show how many control trades
  the alternative skipped and their average net R. Unknowns are excluded.
  Volume uses Close confirms as its control. Their shared trades are identical,
  so inspect the trades the filter skipped. Other comparisons use First break.
- Custom `intraday-backtest --setups` JSON includes per-row `setups` and
  per-period summaries (at the root for an unsplit study). Adding
  `--compare-opens` separately applies only to the original five rules.

### Later dates

The November example guided these hypotheses, so treat both halves as
exploratory. For archive 1 with coverage through 31 December 2025 and split
run 1, the following optional online command collects 16 subsequent sessions.
It uses the same selection and cost assumptions. Save the printed replay command.

```bash
bash examples/validate-stocks.sh --december --setups --refresh
```

The two windows are 9–18 December and 19–31 December 2025, eight sessions
each. The script respects the shortened 24 December session. Keep the rules
unchanged across both windows. If these dates have already guided decisions,
choose unseen dates for independent testing. A small positive sample alone
cannot establish an edge.

## 0.6.10 — Stock validation in Terminal

Run the saved `bash examples/validate-stocks.sh --pairs ...` command from
your original refresh. By default it prints the development and holdout
tables in Terminal. No browser opens and no report file is created.
The report includes costs, coverage, direction, prior SPY trend, sensitivity
to the best day or stock, and separate opening checks. “Unknown” means
unresolved. “Empty” means no candidates with complete coverage in the
strict session table. The period totals count all sessions without candidates.

- Add `--details` to include daily exclusions, minute replays and simulations in Terminal.
- Add `--html` to also save a detailed private HTML copy and open it on macOS.
  Both outputs use the same saved pairs. You can combine these flags.
- To display and save the text, append `| tee "$HOME/Desktop/AEGIS-validation.txt"`
  to your replay command. Choose a fresh filename to keep previous copies.

The same options work with `--october` and `--refresh`. Only `--refresh`
downloads new data. For example, replay the first five saved pairs offline
with the following commands.

```bash
bash examples/validate-stocks.sh --october
bash examples/validate-stocks.sh --october --html
bash examples/validate-stocks.sh --october --details
```

For a custom `intraday-backtest`, add `--summary-only` to text output. It
omits the daily log and cannot be combined with `--details`, HTML or JSON.
The direct command still returns 2 for partial coverage. The example script
accepts a valid partial report and keeps its warning visible.

## 0.6.9 — Separate no-entry days from incomplete evidence

The stock validation script now runs a strict study and a separate opening
price comparison in one report. Replay the same saved pairs offline with
the `--pairs` command printed by the original refresh. No second download
or key prompt is needed. For a custom study add `--compare-opens` to
`intraday-backtest`. Use `--details` to see the prices and decisions.

**When did the rules sit out?** Each session counts once per rule. On a
complete day the shortlist may be empty or every candidate may be skipped.
A day with partial coverage and no entry has its own column. If a candidate
is unresolved, the day goes into either *Modelled + unknown* or *Unresolved*,
depending on whether another candidate has an estimate. A modelled day can
still have incomplete coverage elsewhere. These counts describe the selected
stocks. They do not measure market choppiness or assign returns to missing
evidence.

**Opening prices.** The strict results, coverage flags, exit code and
newsletter keep their existing rules. The optional comparison looks only
at candidates the strict replay withheld over different opens. It requires
all scheduled minutes in order, including on shortened days. Both opens
must lie within the first minute's range and agree on whether the trigger
was strictly broken and whether invalidation or an available target was
reached. The minute range must fit inside the daily range and both ranges
must agree on every level crossing.

For example, daily and minute opens of $207.16 and $207.12 disagree on a
long trigger at $207.15. This remains unresolved. If both opens are beyond
the trigger, the first-break rule still skips the gap. AEGIS uses the saved
minute prices throughout, retains the next-minute entry and costs, and
leaves ambiguous event order unresolved.

The exploratory table covers the **same candidates** as the strict table.
Unchanged rows carry over. A replay can result in a skip or an unresolved
case. Never add these tables together. This check uses the whole day's
range and belongs in retrospective research only. Reserve fresh dates
before evaluating any revised rule.

JSON includes `session_counts` per period or at the root for a single
period. The optional `open_comparison` contains candidate counts and a
second summary. Each affected row's `open_check` records the opens and
either a withholding reason or the separate outcomes. Primary `outcomes`
and `summary` remain strict.

## 0.6.8 — Validate stock entries on separate dates

For the existing ten-symbol archive 1 and its split run 1, run the following
from the project folder with the virtual environment active.

```bash
bash examples/validate-stocks.sh --refresh
```

This requests both minute windows using paper credentials once, leaves NVDA
out of both queries and prints the summary in Terminal. The
example uses AAPL, AMD, SOFI, JPM, CLF and LMT from that archive, 4 bps full
spread and 3 bps slippage per side. Save the printed `--pairs` command for
offline reuse. Repeating `--refresh` creates new runs. For the previously
inspected 6–10 October 2025 example with pairs 1:1 through 5:5, use
`bash examples/validate-stocks.sh --october` offline. Its split is illustrative.

The 20-session example fixes the dates before examining results.

| Period | US dates in 2025 | Scheduled sessions |
|---|---|---:|
| Development | 10–21 November | 10 |
| Holdout | 24 November–8 December | 10 |

The split is chronological. Both periods evaluate the same five rules with
the same costs. Every session starts with a new morning watchlist, and prior
daily data can warm up indicators across the boundary. AEGIS cannot tell if
someone has already looked at a date. Reserve new dates after changing a
rule, costs or selection in response to results. This short check alone cannot
establish an edge.

### Custom selections and dates

Use the same selection in both commands. For example, the following is the
manual equivalent of the 20-session check in text format.

```bash
pairs="$(python -B market.py intraday-range-refresh --archive 1 --exclude NVDA \
  --start 2025-11-10 --end 2025-12-08)" &&
python -B market.py intraday-backtest --archive 1 --exclude NVDA \
  --start 2025-11-10 --end 2025-12-08 --holdout 2025-11-24 \
  --pairs "$pairs" --splits 1 --spread-bps 4 --slippage-bps 3 --compare-opens --summary-only
```

- `--exclude` takes a comma-separated subset of the selected archived
  stocks. It removes them before downloading, screening and ranking. Removing
  a candidate can promote another. Existing pinned snapshots still undergo
  integrity checks. Exclusions appear in reports and refresh JSON. They
  leave other commands, default selections and saved files unchanged.
- `--holdout` names the first reserved US session. At least one session must
  fall on each side. The split JSON schema `aegis.intraday-holdout.v1` keeps
  daily observations in `days` and reports separate `periods.in_sample` and
  `periods.holdout` results. Omitting the flag retains the single summary.
- Check long and short counts and the SPY trend from the previous regular
  close. Each sensitivity check removes the entire highest net R date or
  stock from that period's modelled outcomes, including its losses, without
  reranking the shortlist. Ties use the earliest date or alphabetical ticker.
  A dash means no remaining sample. Missing or reviewed prices still count
  towards partial coverage.
- New daily archives can also include TM, MA, AMZN, COST and VOO through
  `history-refresh --symbols SPY,AAPL,AMD,SOFI,TM,MA,AMZN,COST,VOO` with
  appropriate start and end dates. VOO is an ETF and stays outside the stock
  entry study. SPY remains the benchmark. Use fresh archive-bound minute and
  split runs for a new archive. Daily refresh, SEC and news lists are unchanged.

## 0.6.7 — Compare intraday entries across sessions

Use a saved raw Alpaca daily archive with SPY and at least one stock. Pick a
date range inside the archive with at least 21 prior sessions. Reuse existing
minute runs offline. For example, if premarket run 1 and intraday run 1 both
cover 6 October and belong to archive 1, try this first.

```bash
python -B market.py intraday-backtest --archive 1 \
  --start 2025-10-06 --end 2025-10-06 --pairs 1:1 \
  --splits 1 --spread-bps 4 --slippage-bps 3 --details
```

To extend the comparison through Friday, download just the four remaining
sessions. This optional refresh uses the archive feed, prompts for paper
credentials once, and requests both windows for all selected stocks.
It skips ETFs. The existing morning and evening newsletter commands are unchanged.

```bash
reports="$(mktemp -d)"
pairs="$(python -B market.py intraday-range-refresh --archive 1 \
  --start 2025-10-07 --end 2025-10-10)" &&
python -B market.py intraday-backtest --archive 1 \
  --start 2025-10-06 --end 2025-10-10 --pairs "1:1,$pairs" \
  --splits 1 --spread-bps 4 --slippage-bps 3 --details \
  --format html > "$reports/entries.html"
test -s "$reports/entries.html" && open "$reports/entries.html"
```

- Refresh up to 20 US sessions per request. Progress and completed pairs go
  to stderr. Standard output contains only the comma-separated list on success,
  or a dated manifest with `--format json`. Earlier saves survive a failure.
  Resume from the first missing day and combine the printed pairs in date order.
- Replay takes exactly one `premarket:intraday` pair per US session in order.
  Weekends and holidays need no pair. Incorrect dates, feeds or archive
  bindings block replay. Each pair is shown in the report for offline reuse.
  Both cost inputs are required, including explicit zeros. Omit `--splits`
  if unavailable or pin an ID. Using `latest` is unsupported here.
- Use the same optional `--symbols` selection throughout. Narrowing the
  universe can change the top three per side. Each morning uses only the
  previous daily window and the saved 04:00–08:59 ET sample for prices.
  Retrospective splits use the newsletter's ex-date and processing date checks.
  Later daily and regular-session data check the replay after selection.
  The final half hour before the open remains outside the sample.

### Five rules on the same watchlist

1. **First break** reproduces the newsletter simulation. The reference entry
   is the next minute's open after a strict crossing.
2. **Close confirms** also requires that first break minute to close strictly
   beyond the trigger. A failed confirmation ends the watch. A confirmed
   close can still be followed by an open back inside.
3. **Wait 5, 15 or 30 minutes** starts looking for a crossing at 09:35,
   09:45 or 10:00 ET respectively. Earlier crossings are ignored. Touching
   either exit before the window cancels the watch. The premarket range stays
   fixed. Opening beyond the trigger when eligible skips entry.

Each rule allows one attempt. See the cost model below for exit assumptions.
`--details` shows each sequence and its break close when known.
JSON always includes the individual results. Exit 0 indicates complete study
coverage, 2 a usable partial report, and 1 a blocked run after option parsing.
Partial coverage includes stale, missing or reviewed morning data, incomplete
candidate minutes or unresolved sequences. A gap after a decisive event does
not erase that event. A gap before the decision prevents estimation.

Only modelled cases contribute to net R. Compare counts alongside means.
A rule may skip both winners and losers. Empty samples show a dash. Trades
can overlap and each has its own risk denominator. Summed R cannot measure
account performance. Treat comparisons on dates used to design rules as
exploratory and reserve fresh dates for evaluation.

## 0.6.6 — Stress-test spread and slippage offline

Use the same archive, watchlist and pinned runs as the original replay. If
you already imported the session, these commands require no network or keys.

```bash
reports="$(mktemp -d)"
python -B market.py brief --archive 1 --as-of 2025-10-06 --edition evening \
  --review-premarket 1 --intraday 1 --splits 1 --research examples/archive-gaps.json \
  --newsletter --speculate --spread-bps 4 --slippage-bps 3 --format html > "$reports/costs.html"
open "$reports/costs.html"
```

The two cost flags are optional as a pair. Enter whole basis points from 0 to
100 for each. One basis point is 0.01%. The example models half of a 4 bps
spread plus 3 bps of slippage on each side, or 5 bps each way. These are
illustrative assumptions. The saved bars contain no bid/ask quotes. Set both
to zero for a frictionless comparison or omit both to see only level checks.
The backtest command retains its separate `--cost-bps` setting.

### How to read the simulation

- After the first strict break, use the next regular minute's open as the
  entry reference. No second confirmation is required. A move back across
  the trigger before that open is flagged and remains in the simulation.
- Skip the estimate if the break minute reached the target, no next bar exists,
  or the next open is already at or beyond either exit. A skipped break,
  conflicting data, missing evidence before resolution or unknown order also
  gets no estimate. Never count an omitted case as a zero return.
- Use the first subsequent target or invalidation, including in the entry
  minute. A gap through invalidation uses the worse opening price. A gap
  through the target receives no extra credit. With no exit event, use the
  final regular minute's close. All timestamps identify bar starts.
- Gross USD per share is the directional price difference. Costs equal the
  sum of entry and exit references times (half spread plus slippage) / 10,000.
  Net R divides the result after costs by the initial distance from entry to
  invalidation. Losses can exceed 1R. Fees, taxes, available size, borrow and
  actual execution are outside this model. These examples cannot establish
  profitability. There is no impact on scores, selection or swing results.
- JSON adds `execution_assumptions` to `newsletter.day_review` and an
  `execution` object to each row. Minute offsets start at zero at 09:30 ET.
  The model ID is `next_minute_open.v1`.

### Conflicting opens

AEGIS reports both opens when daily and first-minute prices differ. A full,
continuous minute series inside the daily range can still confirm no break
when neither range breaks the trigger or touches invalidation. The mismatch
remains visible. The strict replay withholds potential entries with mismatched opens.
The daily summary now distinguishes a trigger break from reaching the target.

## 0.6.5 — Replay the morning levels minute by minute

For a completed session, use the archive and premarket IDs from your morning
edition. Fetch the regular session once. Only the first command contacts
Alpaca. Enter paper credentials at the hidden prompts. Replace the example
`--intraday 1` with the run number printed by that import.

```bash
python -B market.py intraday-refresh --archive 1 --as-of 2025-10-06 --symbols SOFI,CLF,NVDA
reports="$(mktemp -d)"
python -B market.py brief --archive 1 --as-of 2025-10-06 --edition evening --review-premarket 1 --intraday 1 --splits 1 --research examples/archive-gaps.json --newsletter --speculate --format html > "$reports/replay.html"
open "$reports/replay.html"
```

Use the original morning selection on the brief. Limiting the import to a few
symbols saves data without changing the watchlist. Omit `--symbols` on the
import to fetch the archive universe. Both replay IDs must be explicit. Without
`--intraday`, the review uses the daily range alone.

- The import uses raw one-minute bars from the archive feed. It starts at
  09:30 New York time and excludes the scheduled closing minute, giving 390
  possible bars on a normal day and 210 on an early close. The gap between
  the 09:00 morning cutoff and 09:30 remains outside both windows.
- Each run goes into the separate owner-only intraday.sqlite3 file. It records
  the archive binding, session, capture time, page count and per-symbol rows
  of minutes since open, OHLC in cents and share volume. A malformed page
  aborts the import. A missing symbol gets an empty series and exit code 2.
- The evening review reconstructs the morning under the current rules. It
  checks the first strict break, counting equality at target or invalidation.
  Invalidation first cancels the watch. An open through the trigger gets
  a separate label, including at the start of a later minute.
- The opening price is observable before the rest of a bar. When that price
  cannot settle competing events within a minute, their order stays unknown.
  A missing minute before resolution stops the sequence at that point. A
  later gap leaves earlier resolved events intact. Coverage counts reflect
  the entire session. Gaps alone cannot identify a halt or a feed issue.
- Daily review flags still apply. The opening check follows the rule above.
  A minute outside the daily range or conflicting level crossings with
  complete minutes withhold the sequence. Daily completeness in the header applies only to daily prices.
- Text and HTML show bar start times in ET. JSON adds `sequence` to each
  `newsletter.day_review.rows` entry, including the event offsets and observed
  bar prices in USD. This is retrospective evidence about price levels.
  It assumes no fills, estimates no profit and leaves swing backtests unchanged.

## 0.6.4 — Check the morning watchlist at the close

Reuse a saved premarket run from 0.6.3. No new provider request is needed.
Use the same price archive, US date, symbol selection and split run for both
editions. Substitute the IDs from your own imports.

```bash
reports="$(mktemp -d)"
python -B market.py brief --archive 1 --as-of 2025-10-06 --edition morning --premarket 1 --splits 1 --research examples/archive-gaps.json --newsletter --speculate --format html > "$reports/morning.html"
python -B market.py brief --archive 1 --as-of 2025-10-06 --edition evening --review-premarket 1 --splits 1 --research examples/archive-gaps.json --newsletter --speculate --format html > "$reports/review.html"
open "$reports/morning.html" "$reports/review.html"
```

The morning story now separates the last premarket observation from the prior
regular close. Large raw moves remain visible. Positions under review receive
no premarket levels or historical tendency based on the previous daily move.
The premarket window has 300 possible minutes. Fewer than 30 observed bars
prompt a coverage warning for shortlisted stocks. This is a display rule.
A missing bar alone cannot distinguish thin trading from a feed limitation.

### What the review measures

`--review-premarket ID` requires an evening archive newsletter and an explicit
run number. The archive must include the daily session being reviewed.
AEGIS rebuilds the morning list under the current rules, using prior daily data
and that run’s saved 04:00–08:59 ET observations. It then checks the levels
against the daily open, high, low and close. JSON includes `newsletter.day_review`.
Changing the selection, split inputs or model version can change the list.
This is a retrospective reconstruction. It does not read an earlier HTML file.

- A break requires trading strictly beyond the trigger. Touching a target or
  invalidation level counts as reaching that level.
- An open beyond the trigger or at or past invalidation gets a separate label.
  When both sides were reached and the open did not settle the question,
  the order remains unknown. Missing or flagged daily prices stay withheld.
- A daily range cannot establish an executable trade, its costs or profit.
  The review does not contribute to scores, backtest statistics or orders.

### Reading the evening screens

The newsletter shows setups in the entry zone first, followed by approaching
and monitoring setups. Score and ticker break ties within each group.
Distance is the move required from the close to the nearest edge of the zone.
A monitoring setup can require a large retracement before entry.
When short-term weakness and past growth coexist, the newsletter identifies
the two time horizons. The filing count covers selected stocks only.
A holding absent from an attached SEC run is labelled explicitly.

## 0.6.3 — Morning opportunities and closing review

The local newsletter adds a watchlist above the stories in text and HTML.
JSON stores it under `newsletter.watch`. Use your own saved IDs in these
examples. No model, hosting or new Python package is required.

### Morning

Without minute data the morning list shows the three largest absolute moves
among comparable selected stocks at the **previous regular close**. It never
uses that morning's regular open or close. For premarket observations, first
run this explicit online import with your hidden Alpaca paper credentials.
Use a daily Alpaca archive covering the prior US session. Omit `--symbols`
to request the archive's entire universe.

```bash
python -B market.py premarket-refresh --archive 1 --as-of 2025-10-06
reports="$(mktemp -d)"
python -B market.py brief --archive 1 --as-of 2025-10-06 --edition morning --premarket latest --splits 1 --research examples/archive-gaps.json --newsletter --speculate --format html > "$reports/morning.html"
open "$reports/morning.html"
```

- AEGIS requests [historical minute bars](https://docs.alpaca.markets/us/reference/stockbars)
  from 04:00 through 08:59 New York time on the same raw SIP or IEX feed.
  The cutoff is 09:00 ET. Refresh is available from 09:16 ET to allow for delay.
  The separate [overnight session](https://docs.alpaca.markets/us/docs/245-trading)
  and the final half-hour before the regular open are outside this sample.
- A separate private premarket.sqlite3 file saves each symbol's minute count,
  last minute and close, range and summed shares. Prices are integer cents in
  storage and USD in the report. A missing symbol gives refresh exit code 2.
  Pin the printed ID in place of latest for repeatable offline replay. Latest
  means the last query for that archive and date, which may cover fewer names.
  A later download may include corrections. Treat this as a historical exercise.
- Stocks need comparable daily data, the existing $5 and $20M turnover floors,
  at least five observed minutes, a final bar starting at 08:55 or later,
  a nonzero range and a 1% move versus the prior close. Premarket shares times
  the low must reach $100,000. A move of 25% or more at either extreme stays
  visible for review. A matching same-day split in the supplied split records
  also blocks a setup. Verify corporate actions separately.
- Up to three rises and three falls appear by move size. With `--speculate`,
  watch for a break of the observed high for a long or low for a short after
  the regular open. The opposite edge invalidates that scenario. One full
  range beyond the break gives an illustrative target. Recheck prices and
  spreads before interpreting it. These new thresholds are research defaults
  without a forward test. No overnight prices, live alerts, fills or orders.

### Evening

```bash
python -B market.py brief --run 4 --as-of 2026-11-05 --edition evening --news 2 --sec 2 --newsletter --speculate --format html > "$reports/evening.html"
open "$reports/evening.html"
```

- The top three gainers and decliners use comparable selected stocks and ETFs.
  Each shows its close-to-close and open-to-close changes. Flat, unavailable
  and review rows cannot fill either ranking. Ties use alphabetical order.
- `--speculate` adds up to three swing candidates per side using the existing
  daily models, a minimum score of 60 and at least 1.5R to the first target
  before costs. An empty list is valid. Borrow and margin remain unchecked.
- `--sec` adds up to three stock research leads by year-over-year sales growth.
  The latest visible periodic report must end within 180 days, with rising
  sales and a positive operating margin that held or improved. Missing
  comparatives, short coverage, outstanding results or late notices and
  newer non-reliance disclosures block inclusion. Review cash flow, leverage,
  valuation and multiple periods separately. This is one financial screen.

### Private holdings and optional local editing

Use `--holdings AMD,NVDA` to include relative performance and filing alerts.
For listed value, weights and unrealized price P&L, use `--positions FILE`
instead. Keep the input and exports outside the checkout and shared folders.
Example format with fictional quantities and average purchase prices in USD
per share, on the same share basis as the raw close.

```csv
as_of,symbol,shares,average_cost_usd
2026-11-05,AMD,1.5,100
2026-11-05,NVDA,2,120
```

Use the last regular close date, including the previous session for mornings.
Include each ticker once in the CSV and in the selection. Positive long
quantities only. Totals and weights require valid prices for every row.
Cash, dividends, FX, fees and taxes are excluded. AEGIS does not store the CSV.
Reports contain sensitive values. No brokerage connection is involved.

By default the editor uses local rules. To test AI selection, run an existing
local [Ollama](https://docs.ollama.com/faq) installation with cloud features
disabled (`OLLAMA_NO_CLOUD=1` on the server). Add `--local-editor MODEL` to
a newsletter using an installed local model name from `ollama list`. Only
the loopback endpoint at 127.0.0.1:11434 is contacted. AEGIS checks model
metadata before sending the generated lead headline, topic, evidence types,
historical comparison and a shortlist of follow-up questions. No article
bodies, holdings flags, position values or credentials are sent. The headline
can reveal the selected ticker. The model only picks a question by key.
Unavailable or invalid responses leave the standard edition intact. Scores,
levels, article prose and rankings stay under the existing rules.

## 0.6.2 — Follow a story through the session

Use the saved news run that includes provider summaries. The IDs below are
examples. No refresh or credentials are required to replay either newsletter.

```bash
reports="$(mktemp -d)"
python -B market.py brief --run 4 --as-of 2026-11-23 --edition morning --symbols NVDA,SPY,QQQ --news 3 --sec 2 --research examples/research.json --newsletter --speculate --format html > "$reports/morning.html"
open "$reports/morning.html"
python -B market.py brief --archive 1 --as-of 2025-10-06 --edition evening --symbols AMD,QQQ,SPY --research examples/archive-gaps.json --splits 1 --newsletter --speculate --format html > "$reports/evening.html"
open "$reports/evening.html"
```

The heading describes price coverage. The news line shows which symbols the
saved query covered for the full window. The number of summaries saved at
import includes other times and versions. Only selected, eligible updates
appear in the story. The count near the sources refers to those featured updates.

**What changed** orders selected news revisions, curated sources and SEC
acceptances in New York time. An earlier proposal and a later company statement
can both matter. A filing code alone cannot confirm the details. Dates describe
the source records. The retrospective label flags later collection. A local
keyword check highlights tentative wording and denials. It cannot settle a
dispute or independently verify a claim.

Distinct provider summaries up to 240 characters appear inline. Longer ones
expand in HTML or appear with `--details` in text. The HTML file contains
that text even when collapsed. Keep exports private. JSON includes a timeline
for each story, with the exact source times and links. Use `timeline_index`
to insert the timeline before the paragraph at that zero-based position or
after the last paragraph if the index equals the paragraph count.

**Large gaps** show raw close-to-close and open-to-close returns separately,
plus the price halfway between the previous close and the open. These figures
are descriptive. For example, a previous close of $164.67, an open of $226.45
and a close of $203.71 give +23.71% for the day and −10.04% from the open.
The midpoint is $195.56. A matching split record suppresses those raw comparisons.
Missing split records cannot rule out corporate actions. All price review flags
and exclusions stay in force. A partial price report still returns exit code 2.

## 0.6.1 — Read the market newsletter

Add `--newsletter` to either brief. The morning edition leads with the previous
close and overnight developments through 09:00 New York time. The evening
edition leads with the day's events and examines the move from open to close.
Both use the existing price and evidence cutoffs below.

```bash
python -B market.py brief --run 4 --as-of 2026-11-23 --edition morning --symbols NVDA,SPY,QQQ --news 1 --sec 2 --research examples/research.json --newsletter --speculate

report="$(mktemp -d)/AEGIS-newsletter.html"
python -B market.py brief --archive 1 --as-of 2025-10-06 --edition evening --symbols AMD,QQQ,SPY --research examples/archive-gaps.json --splits 1 --newsletter --speculate --format html > "$report"
open "$report"
```

Use your own saved IDs. The AMD replay is expected to show a gap under review
if the archive contains the raw price jump. Open the file separately even when
the command returns 2. Remove `--speculate` to omit the outlook. Use
`--details` to append the full watchlist or omit `--newsletter` for the original brief.
JSON keeps the original rows and adds a `newsletter` object with schema
`aegis.newsletter.v1`, sources and the dates behind historical comparisons.

### How the editor works

- A local rules engine selects up to three stories. Direct research, material
  gaps, thematic context, filings and relevant headlines take priority over
  prices alone. Holdings break ties before relative moves and volume. Shared
  events or topics get one lead. A quiet session gets at most one price story.
  This is a watchlist view. A handful of names cannot establish market-wide sentiment.
- The text compares SPY and QQQ when available. It checks publication timing,
  quotes selected headlines, interprets comparable SEC figures and labels
  unresolved claims. Themes such as cybersecurity come from keywords and
  curated tags. A headline, a keyword and a filing code can each be ambiguous.
  Check the linked sources. Retrospective evidence can include later revisions.
- With `--speculate`, the outlook can include a possible mechanism, a price
  scenario and a counterexample. Rows under gap review have no price scenario
  or historical estimate. A business question may still appear. No part of the
  newsletter changes scores, simulated trades or risk limits.
- History uses up to 756 prior US sessions in the same price file. Match the
  sign and size of the latest daily return. Absolute bands start at 0%, 1%, 3%
  and 5%, with flat closes separate. Both the matching move and the next
  session must finish before the reference date. Skip missing bars and opening
  gaps of at least 25% across either step. With at least ten matches, report
  the number of higher next closes and the median next-session raw return.
  The sample can overlap and reflects similar price moves only. It cannot
  estimate how often a particular news event will recur or produce a profit.

### Optional provider summaries

Existing headline archives work as saved. On a new import, opt in to retain
short provider summaries in the private news database.

```bash
python -B market.py news-refresh --symbols NVDA --start 2026-11-20 --end 2026-11-23 --summaries
```

Use the printed run number with `--news`. Plain text summaries up to 1,600
characters can inform topic selection after headline relevance checks. Missing,
oversized or markup-containing summaries leave the headline usable. Different
stored versions have separate first-receipt times. Newsletter JSON can include
the saved summary. No article pages are fetched, no model service receives
data and no edition is sent out. Check rights before sharing any export.

## 0.6.0 — Morning and evening watchlist briefs

Generate a private report from saved data. Choose an explicit US session and
one price source, either a daily `--run` or a multi-year `--archive`. Use the IDs
from your machine. The following pair replays the same Monday with two cutoffs.

```bash
python -B market.py brief --archive 1 --as-of 2025-10-06 --edition morning --symbols AMD,QQQ,SPY --research examples/archive-gaps.json
report="$(mktemp -d)/AEGIS-evening.html"
python -B market.py brief --archive 1 --as-of 2025-10-06 --edition evening --symbols AMD,QQQ,SPY --research examples/archive-gaps.json --splits 1 --speculate --format html > "$report"
open "$report"
```

- **Morning** uses the previous scheduled US close and evidence through 09:00
  New York time. On this Monday, look for Friday 3 October prices and the
  07:00 AMD announcement. Monday's opening price must be absent.
- **Evening** uses the selected session's prices and evidence through its regular
  close, including early closes. The usual one-hour publication buffer applies.
  A large opening gap stays visible for review even with matching evidence.
- Both editions show New York and Auckland cutoff times. The evidence window
  starts just after the previous close, including holidays and weekends. SEC
  financials and outstanding disclosure warnings can carry forward from earlier
  filings. A replay can contain later corrections to saved data. Retrospective
  stories and filings cannot prove what was observed in real time.

### Personalise the report

```bash
python -B market.py brief --run 4 --as-of 2026-11-23 --edition morning --symbols NVDA,SPY,QQQ --holdings NVDA --news 1 --sec 2 --details
```

- `--holdings` puts the named tickers first. Include them in the selected symbols.
  No quantities, account sync or position values are involved. Keep reports private.
  Ticker names can appear in shell history and exports. HTML opens locally with
  no external assets. Following a source link contacts that website.
- The summary counts only comparable symbols in the selection. Each row separates
  the opening gap from the open-to-close move. Compare one and five sessions
  against SPY in percentage points when available. Volume uses 20 prior sessions.
  `--details` adds the 20-session move, RSI14 when available and source URLs in text.
- `--news`, `--sec` and `--research` are optional. The report shows up to three
  relevant headlines per symbol, with counts of withheld matches. Check each
  source's coverage separately. A missing match can reflect limited coverage.
  `--splits` requires the matching archive and checks gaps against saved ex-dates
  processed by the price session. This check is retrospective.
- `--speculate` adds an untested scenario and counterpoint for comparable rows.
  Omit the flag to keep hypotheses off. No report changes scores or trades.
- Text is the default. Use `--format html` for a printable edition or
  `--format json` for `aegis.brief.v1`. Price status determines the exit code.
  A complete report returns 0. Partial or unavailable prices return 2 with a
  report, so open the file in a separate command. Check stderr for input errors.
  Delivery, subscriptions and scheduling remain future work.

## 0.5.9 — Optional portfolio simulation

Use a hypothetical starting balance in **whole USD**. Use test amounts only because
command arguments can appear in shell history. Both examples reuse a local price
archive and split run. Change their IDs to match your own. No network calls are made.

```bash
python -B market.py backtest --archive 1 --holdout 2025-01-02 --direction long --entry touch --valid-days 3 --min-score 60 --min-rr 1.5 --cost-bps 5 --portfolio-usd 10000 --splits 1 --research examples/archive-gaps.json
python -B market.py backtest --archive 1 --holdout 2025-01-02 --direction short --entry touch --valid-days 3 --min-score 60 --min-rr 1.5 --cost-bps 5 --portfolio-usd 10000 --splits 1 --research examples/archive-gaps.json
```

Omit `--splits 1` if you have no saved split run. The portfolio works with either
`--run` or `--archive`. Omitting `--portfolio-usd` leaves the original R report alone.
The optional research file contains two hand-selected announcements published
before their respective openings. They are possible catalysts. The timing cannot
establish causation. Their presence in the report never changes a trade.

| Option | Example or default | Meaning |
| --- | ---: | --- |
| `--portfolio-usd` | 10000 example | Starting USD for each independent simulation |
| `--risk-bps` | 50 | Planned loss per order, 0.50% of realised equity |
| `--max-risk-bps` | 100 | Combined planned loss at allocation, 1% of realised equity |
| `--max-positions` | 3 | Combined number of waiting orders and positions |

The peak planned loss now includes the allocation date, realised equity, combined
dollar limit and basis points used at that peak. The dollar limit changes as trades
settle. Actual losses can exceed the plan when a price gaps through a stop.

The limits are illustrative test inputs. Each period, direction and entry model starts
fresh. Adding the long and short results would double count the available capital.

### What happens each session

1. Apply exits and expiries at the close, grouping same-day gains and losses for
   drawdown. Use only realised proceeds. Reserve for new candidates in descending
   score order with alphabetical ties. The baseline still suppresses overlapping
   same-symbol setups even when the portfolio skips a candidate.
2. Size whole shares before the next session using the frozen zone. Reserve the
   zone high plus entry costs per share or the planned stop loss including both
   costs, whichever is larger. The least favourable entry for planned loss is the
   zone high for longs and zone low for shorts. Apply cash, per-order risk, total
   risk and slot limits. Existing positions retain their initial reservations.
3. Waiting orders reserve funds even if they later miss. A flagged gap before a
   fill cancels the hypothetical order. A missing bar on a reserved order or a
   flagged gap during an open trade halts portfolio accounting before that day.
   A halted report shows only earlier settlements. Subsequent cash is unknown.
4. Check every settlement against the unrounded trade R. Report each loss above
   its planned budget. A gap beyond a stop can exceed either risk limit. The USD
   results omit unrealised gains and losses, dividends, taxes, FX and interest.
   Short simulations reserve full notional without reusing proceeds. They omit
   borrow availability, borrowing fees and brokerage margin requirements.

Use `--details` to inspect individual allocations or `--format json` for the
`portfolio.decisions` ledger and exact signal dates. Display values are rounded
after sizing and settlement. A positive balance in a limited sample cannot establish
future performance. The 2025 results have already been reviewed, so reserve other
dates to evaluate changes inspired by that period.

## 0.5.8 — Reconcile archived trades and stock splits

Reuse the archive number from `history-refresh`. The first command works offline.
The optional second command requests [Alpaca corporate actions](https://docs.alpaca.markets/us/reference/corporateactions-1)
using the hidden paper credentials. The last command runs the same audit with saved split data.
Change `--direction long` to `--direction short` for the short model.

```bash
python -B market.py backtest --archive 1 --holdout 2025-01-02 --direction long --entry touch --valid-days 3 --min-score 60 --min-rr 1.5 --cost-bps 5 --audit
python -B market.py splits-refresh --archive 1
python -B market.py backtest --archive 1 --holdout 2025-01-02 --direction long --entry touch --valid-days 3 --min-score 60 --min-rr 1.5 --cost-bps 5 --splits latest
```

### What the audit checks

- Recount symbol-days, reviewed dates, setups and outcomes. Check closed entry and exit
  prices against the saved bars and frozen levels. Recalculate gross R, costs, net R,
  win/loss counts, mean, profit factor, worst trade and exit-day drawdown before
  display rounding. A disagreement blocks the report. This checks internal consistency.
  It cannot verify vendor accuracy, actual fills or the order of intraday prices.
- Read the worst close in each period alongside its stop, exit open and modelled costs.
  An ordinary stop can lose more than 1R after costs. A stop crossed at the next open
  can lose more than 1R even before costs. The audit lists blocked signals separately.
- A single opening gap can appear in 20 screening windows. The report separates
  distinct gaps from affected symbol-days. Split events can also appear without
  a 25% gap. Check warnings where a closed simulation's indicator history or
  execution window crosses a split. SPY can affect another symbol's signal.
- `--format json` adds an `audit` object to each period. `--compare-entries` gets a
  separate ledger per entry model. The original scores, trades and review flags
  stay unchanged, including any trades flagged for possible split exposure.

### How split comparisons work

The import requests forward and reverse splits for the archive's tickers. It pads the
process-date query by 30 calendar days on each side, capped at today in New York.
It retains only ex-dates inside the archive. Matching uses the exact symbol and ex-date.
Both processing and ex-date must fall on or before the replay cutoff. A delayed or
missing record, ticker change or other corporate action can leave a gap unexplained.
The evidence is retrospective and never enters the strategy.

For one matching record, multiply the previous close by old shares divided by new
shares. Compare the raw open with that reference before rounding. A residual move
of at least 25% in either direction remains labelled large. Multiple records on one
date or missing adjacent bars prevent an automatic calculation. No adjusted series
is written. Dividends, spin-offs and other actions remain outside this check.

The separate owner-only `splits.sqlite3` stores completed runs. `--splits latest`
selects the newest saved split run for the specified archive. Pin a run number
for repeatable comparisons. A failed refresh saves nothing. After a failure,
use `--audit` alone to check prices and arithmetic without any split lookup.

## 0.5.7 — Multi-year backtests and a separate holdout

Use one private archive for both directions. The example keeps the earlier run 4 dates
out of this comparison. Fix the universe, window, rules and costs before viewing 2025.
Once you use those results to choose settings, reserve another untouched period.

```bash
python -B market.py history-refresh --symbols SPY,QQQ,IWM,NVDA,AAPL,AMD,SOFI,JPM,CLF,LMT --start 2022-01-01 --end 2025-12-31
python -B market.py backtest --archive 1 --holdout 2025-01-02 --direction short --entry touch --valid-days 3 --min-score 60 --min-rr 1.5 --cost-bps 5
python -B market.py backtest --archive 1 --holdout 2025-01-02 --direction long --entry touch --valid-days 3 --min-score 60 --min-rr 1.5 --cost-bps 5
```

Replace `1` with the archive number printed by the import. The scheduled benchmark
count here is 1,003 sessions. After 33 warm-up sessions that leaves 720 in sample
and 250 in the holdout. A missing session or gap can further limit usable signals.
For a cost sensitivity check, repeat with `--cost-bps 15` and keep all other inputs fixed.

### Collect daily history

- Only `history-refresh` connects for this workflow. Use the same hidden Alpaca paper
  prompts as the IEX check above. [Historical bars](https://docs.alpaca.markets/us/reference/stockbars)
  use raw daily prices from SIP by default. See [feed access](https://docs.alpaca.markets/us/docs/market-data-faq).
  To run a separate single-exchange study, explicitly add `--feed iex`. There is no automatic switch.
- AEGIS sends the approved tickers, dates and paging settings to Alpaca. Symbol mapping
  is disabled. Check ticker reuse, listing dates and changes of name independently.
  The dates are inclusive US dates, trimmed inward to scheduled sessions. Include SPY
  and at least 34 completed sessions. The same one-hour close buffer applies.
- Results are stored in a separate owner-only `history.sqlite3` in the AEGIS data folder.
  Each import gets a new archive ID. No daily snapshots change. Interrupted requests,
  repeated page tokens, missing symbols, missing final bars or incomplete SPY coverage
  block saving. Other missing sessions remain absent and appear in the import counts
  with exit code 2. Gaps of at least 25% still trigger review during replay.

### Read the results

- `--archive ID` replaces `--run ID` for offline backtests. The archive fixes the source
  and last session. Use `--as-of` for an earlier cutoff. `--compare-gaps` stays limited
  to daily snapshots. `--holdout` also works with ordinary daily backtests.
- The split date is the **first holdout signal close**. Each period simulates trades
  separately. Unresolved orders and positions stay pending at the first cutoff. The
  second period starts flat with earlier prices for indicator and risk history.
  Omit the split for a continuous simulation. The model still uses at most 100 bars per
  indicator and never fits parameters. JSON with a split uses `aegis.holdout.v1` and
  `periods.in_sample` and `periods.holdout`. Each entry model gets its own checks.
- Gross R minus two-sided costs gives total net R for closed simulations. Review net
  expectancy, drawdown and the mean excluding the best exit date. Small counts and
  dependence on one date weaken any claim of repeatability. Undefined values display as —.
- Each breakdown groups the same results by signal date. Session counts cover all
  evaluated days, including days with zero closes. The model's bullish, mixed and bearish
  SPY regimes are separate from the trend check. A 20-session SPY change within ±2%
  counts as sideways. Volatility uses the sample standard deviation of the last 20
  daily simple SPY returns through the signal close, multiplied by √252. Low is below
  15%, medium is 15% to below 25% and high is at least 25%. These descriptive thresholds
  do not affect scores or eligibility.
- Daily overlap includes both entry and exit dates. Pending positions count through the
  cutoff and interrupted positions through the first blocked day. Daily bars cannot prove
  simultaneous exposure within a session. Each overlapping trade pair counts once.
  Pearson correlation uses 20 daily returns ending **before** the first shared session.
  A coefficient of 0.70 or higher flags similar movement. Missing windows, flagged gaps
  and constant returns leave correlation unknown.
- Results describe a selected watchlist with possible survivorship bias and vendor revisions.
  Raw prices can reflect splits. The simulation omits capital limits, dividends, borrowing
  and financing. Sums in R assume equal risk per trade and do not measure portfolio returns.

## 0.5.6 — SEC filings and financials

Run one explicit [EDGAR refresh](https://www.sec.gov/search-filings/edgar-application-programming-interfaces)
and save the printed SEC run number. At the hidden prompt, enter a contact email that may be sent
to the SEC. The [SEC requests a declared User-Agent](https://www.sec.gov/search-filings/edgar-search-assistance/accessing-edgar-data).
AEGIS sends the address in that header only to `data.sec.gov`. It does not save the address.
No Alpaca login, SEC key, package installation or account connection is needed for this step.

```bash
python -B market.py sec-refresh --symbols NVDA,AMD
```

After the refresh succeeds, try the following offline commands. Replace the example price and news
run numbers with yours. Pin `--sec` to the printed ID instead of `latest` when comparing runs.

```bash
python -B market.py filings --sec latest --as-of 2026-11-30 --symbols NVDA,AMD
python -B market.py scan --run 4 --as-of 2026-11-30 --symbols NVDA --news 1 --sec latest --speculate
python -B market.py backtest --run 4 --direction short --entry touch --valid-days 3 --min-score 60 --min-rr 1.5 --diagnostics --news 2 --sec latest
```

- **Coverage.** The company universe is NVDA, AMD, AAPL, JPM, LMT, SOFI and CLF. AEGIS checks
  issuer identifiers (CIKs) and tickers, then joins recent submissions to company facts by accession
  number. ETFs display as unsupported in combined reports. A company missing from the selected
  SEC run displays as outside the run. Older submissions archives, PDFs and exhibit text are not fetched.
- **Forms.** `filings` shows up to five recent supported filings per issuer (8-K, 10-Q, 10-K, amendments and late notices)
  through a completed US session, plus the latest financial period if needed. Use `--details` for
  the entire captured history through the cutoff, source links and metric tags. Use `--format json`
  for structured output. Form 8-K item numbers describe categories. Read the linked filing to establish
  what happened. Item 5.02 can cover compensation as well as appointments or departures.
- **Newer disclosures.** A results 8-K (item 2.02) accepted after the latest original periodic
  report gets a separate review note, even outside the current event window. Read the linked
  release for updated figures. The figures shown by AEGIS still come from the 10-Q or 10-K.
  The note indicates timing only. It does not establish a different period or a cause for a price move.
  An amendment to an old period does not clear the note.
- **Late notices.** A new SEC refresh also saves NT 10-Q and NT 10-K. A notice stays highlighted
  until a subsequent original report of the corresponding type is visible. This is a timing
  heuristic. Review the document for the actual deadline and scope. Old runs remain usable for
  results warnings but lack late notices. Refresh once to include them. For example, compare
  `filings --sec latest --symbols NVDA --as-of 2026-12-07` with the same command for 2026-12-10.
- **Financials.** Only standard US GAAP whole-USD facts from a matching periodic form and filing date
  qualify. The importer prefers revenue excluding assessed tax, then Revenues, then SalesRevenueNet.
  It also checks OperatingIncomeLoss and NetIncomeLoss. Quarterly durations are 80–100 days, annual
  durations 350–380 days. It omits missing or ambiguous values. A prior-year figure must use the
  same tag and accession, start and end 350–380 days earlier, and differ in length by at most seven days.
  These are the comparative figures presented in that filing. They can differ from earlier reports.
  Percentage growth requires a positive prior figure. Operating margin requires positive revenue and
  matching period dates. Differences are in percentage points. Banks and custom tags may have sparse data.
- **Timing.** Add `--sec ID` on scan, swing or backtest. The same gap-open, signal-close and
  post-signal windows apply as for news. Only filings accepted by the cutoff can appear. SEC acceptance
  is a proxy for availability. Delivery and extraction can lag. A later download is labelled
  retrospective. A snapshot ending before the cutoff is flagged. An amendment is separate and can
  supersede the same period only from its acceptance. Missing amended numbers stay missing.
  This is research context only. No score, fill, return or gap exclusion changes.
- **Storage.** Two fixed HTTPS GETs per company, separated by at least 250 ms. No redirects or
  automatic retries. Submissions and company facts have 4 MiB and 48 MiB response limits respectively.
  Only a fully parsed batch gets a new run in `~/Library/Application Support/AEGIS/sec.sqlite3`.
  Failed imports leave older runs intact. Inspect the printed ID before using `latest`.

## 0.5.5 — headline relevance and shared exit dates

Replay existing news snapshots directly. Replace the example IDs with local run numbers.
These commands work offline and leave the original headlines intact.

```bash
python -B market.py scan --run 4 --as-of 2026-11-30 --symbols NVDA --news 1 --speculate
python -B market.py backtest --run 4 --direction short --entry touch --valid-days 3 --min-score 60 --min-rr 1.5 --diagnostics --news 2
```

- A headline must mention the issuer, a recognised stock ticker, the fund or its underlying index
  to count as a match. `named` indicates a text match. It cannot establish which company drove the
  move. `index_context` gives background only. Ambiguous ETF codes require additional context.
  For example, [Questcorp Mining on the CSE](https://thecse.com/listings/questcorp-mining-inc/)
  shares QQQ with [Invesco QQQ](https://www.invesco.com/qqq-etf/en/home.html).
- `tag_only` and `symbol_conflict` go into a separate review list. Counts appear even when the
  list is hidden. Use `--details` to inspect every deduplicated headline and its link, including
  withheld items. These checks can miss valid stories and incidental mentions can still pass.
- Display order prefers versions already observed at the cutoff, then instrument mentions,
  recognised event language and recency. Only named stories in the first three matches can drive
  headline prompts. A job title alone cannot trigger a leadership-change prompt. Proposals need
  independent confirmation. Changing display detail leaves hypotheses and simulated trades unchanged.
- `backtest --diagnostics` groups distinct symbols that closed on the same day **within each
  entry model**. Compare each underlying's close-to-close change to SPY in the same price run.
  Changes can include moves after the simulated exit. They do not measure trade returns or prove
  a common catalyst. Missing prices or a gap at the review threshold suppress the affected change.
- A gap can make the ordinary five-session change unavailable while Gap Watch still reports D5.
  Gap Watch deliberately measures across the initial gap. The normal trend calculation skips it.

## 0.5.4 — optional Alpaca news, gap watch and scan hypotheses

### First check on your Mac

Use a trusted Terminal and the hidden **paper** prompts described above. Existing IEX access does
not establish news access. The first command makes a bounded [Alpaca News](https://docs.alpaca.markets/us/reference/news-3)
request. The scan below runs offline. Substitute a saved price run covering the date.
Use the printed news run ID in place of `latest` to reproduce a particular import.

```bash
python -B market.py news-refresh --symbols NVDA --start 2026-11-20 --end 2026-11-23
python -B market.py scan --run 4 --as-of 2026-11-23 --symbols NVDA --news latest --speculate
```

For the cluster of short exits on 5 November, check what appeared by each signal close
and what appeared afterwards. Run the second command only after a successful import.

```bash
python -B market.py news-refresh --symbols AMD,NVDA,QQQ --start 2026-10-29 --end 2026-11-05
python -B market.py backtest --run 4 --direction short --entry touch --valid-days 3 --min-score 60 --min-rr 1.5 --diagnostics --news latest
```

- `news-refresh` sends only the selected approved tickers, timing and paging parameters
  to the fixed HTTPS GET endpoint `data.alpaca.markets/v1beta1/news` with paper authentication
  headers. Enter keys only at the hidden prompts. It requests no article bodies and follows no links.
  Use inclusive New York dates, 1–31 days. The upper bound is capped 16 minutes before the request
  as a precaution for delayed access. No real-time entitlement or complete coverage is assumed.
- The Mac keeps separate, numbered news snapshots in
  `~/Library/Application Support/AEGIS/news.sqlite3`. Each stores query bounds, source, provider ID,
  headline, URL, requested ticker matches, creation and revision times, and first local receipt
  of that exact stored version. No new dependency or price database migration is needed.
  Review provider rights before retaining or redistributing data.
- Page failures, rate limits, invalid pagination, access denial and oversized runs save nothing.
  Retry a smaller range for the 40-page or 4 MiB limits. Prior runs stay available.
  A successful empty response is recorded. Mixed valid and rejected articles give a partial run
  and exit code 2. A failed import returns 1. A previous run may still be `latest`.
  The news switch selects one run and never merges or refreshes it.

### Interpreting results

Use `--news NUMBER` or `--news latest` on scan, swing or backtest. Omit it for no news.
You may also include `--research FILE` for separate curated evidence. Terminal and JSON show
up to three ranked matches per window by default plus the total after deduplication.
Add `--details` for links, times and windows outside the query. Provider tags can include
incidental mentions. Repeated IDs, identical headline text and URLs differing only by query
parameters can collapse. Reworded syndication can survive. Counts do not measure independent sources.

- Look at revisions after the previous regular close through signal close, or through 09:30 New York
  for a gap. For closed simulations a separate window runs from signal close through exit-day close.
  It can include stories later than the actual fill. Only the latest eligible version per ID in the
  selected run is shown. A revised story may have no recoverable original.
- **Observed** means the Mac had recorded that version by the cutoff. **Retrospective** means it was
  first captured later. Neither category enters signal scoring, research groups, trade simulation
  or eligibility. A queried window can still miss coverage. Partial means the request covered only
  part of the window or some records were rejected. Outside the query means no coverage was requested
  for that window or symbol. A zero count never proves the absence of a catalyst.
- **Gap watch** keeps large moves visible separately. A review flag indicates uncertainty about
  raw prices and corporate actions. It does not diagnose an error. D1 and D5 measure the raw change
  from the close before the gap to the first and fifth trading closes, counting the gap session
  as day one. Only completed dates through the replay cutoff qualify. A second large gap or missing
  session suppresses that comparison. Retention is (later close − prior close) / (gap open − prior close)
  as a percentage. Zero means a full retracement, 100% means the close equals the gap open.
  Values can fall below zero or exceed 100%. These observations are not simulated returns.
  This adapts the event-window idea in [quant-strategies](https://github.com/Carm1ne6/quant-strategies/tree/main/bots/earnings-calendar-drift)
  to opening gaps, with an independent implementation and no external code execution.
- **Speculation is off by default.** Add `--speculate` to a scan for conditional scenarios,
  competing evidence and one- and five-session changes. Relative readings subtract the same-run
  SPY change in percentage points when available. The two windows overlap. Headline keywords
  can suggest questions about earnings, leadership, splits, oil or rates. They do not validate news,
  predict direction or read company filings. Omit the flag to switch these scenarios off.
  Curated research retains its own hypotheses. No language model or automated delivery is connected to the scan.
  Use the separate `--sec` option for filing context. A manual review can still return scan status 2 even when the news import succeeded.

## 0.5.3 — research context and backtest diagnostics

All examples below run offline. Use your local Market History run ID and a date it covers.
The sample is a small retrospective illustration. It has no scheduled updates.

```bash
python -B market.py scan --run 4 --as-of 2026-12-18 --symbols NVDA,SPY,QQQ --research examples/research.json
python -B market.py backtest --run 4 --direction short --entry touch --valid-days 3 --min-score 60 --min-rr 1.5 --diagnostics --research examples/research.json
```

### What did the research file contain at decision time?

`--research FILE` adds dated source notes to scan, swing, replay and backtest output.
Use `--details` for source links or `--format json` for structured evidence. Read the
[example file](examples/research.json) for the exact schema. To start your own
collection, copy it to an ignored path such as `local/research.json`.

- Use one immutable claim per event ID. Give each source a public HTTPS URL, an
  original reporting group (`origin`), a `kind` of `primary` or `report`, and a
  `stance` of `supports` or `disputes`. Group reprints under their original source.
  Keep the claim, reason and ticker mappings limited to what was knowable when
  the first evidence appeared. Record new facts as new events. Archive file versions
  with the corresponding runs for repeatability.
- Set explicit timezone offsets on `available_at` and `expires_at`. Include evidence
  from availability up to, but excluding, expiry. For prospective research use the
  later of source publication and first receipt. Avoid retroactively backdating revisions.
  The example uses NVIDIA's 08:55 ET release and conservative next-day availability
  for two retrospective Reuters summaries. The example expiry times are illustrative.
- Use `symbols` for directly named companies. A separate `watch` list associates
  a theme with selected instruments as a hypothesis. The sample uses SPY and QQQ
  for broader context. These are subjective mappings. AEGIS does not infer the
  direction of oil, gold or equity returns or download commodity prices.
- A dispute takes precedence. Otherwise, evidence is labelled by count of distinct
  origins, primary source or single report. The tool checks the supplied structure
  and dates. It cannot authenticate sources, verify their independence or prove causality.
  It never retrieves links or assigns additional score points. Use trusted files only.
- At a signal, use the scheduled US close, including early closes. A later replay
  check leaves signal context frozen. For a gap use 09:30 New York time on the gap
  date and require at least one visible source newly available since the previous
  close. An expired story can still appear in historical gap evidence. An announcement
  on Monday morning cannot appear in Friday's signal. News never clears a gap review.
- Closed simulations are grouped once each by disputed, direct, thematic or unmatched
  signal context, in that order. An unmatched row means no matching entry in this
  file. Group means use the reported six-decimal net R. Manually selected examples
  cannot establish predictive value. Validate on unseen dates before changing weights.

### What drives the result?

`backtest --diagnostics` lists rejections for each filter alone and in order
(minimum R, score, SPY regime), before symbol overlap. Independent counts can overlap.
It groups closed R by ticker, signal-day regime and exit day. The longest losing streak
uses consecutive net-negative exit dates because the order of same-day exits is unknown.
The best positive net exit day (earliest in a tie) also shows its share of positive
trade R, plus the remaining count and mean if those exits were removed. This diagnostic
does not resimulate freed positions. A dash indicates insufficient observations.
JSON includes `diagnostics`, `filter_counts` and `gap_events` without a display flag.

The gap summary identifies each symbol and close/open date pair once, plus every
affected screening session. For an optional second quote, use a saved snapshot from
the other feed. Prefer an explicit reference run ID for repeatable comparisons.

```bash
python -B market.py backtest --run 4 --direction short --symbols NVDA --compare-gaps latest --research examples/research.json
```

`--compare-gaps` implies diagnostics. It looks up the same symbol and both exact dates
in the opposite provider's snapshot, respecting the backtest cutoff. It reports
missing coverage, direction differences, a smaller move, or a large same-direction gap.
The latter means both moves reached 25% in the same direction. It does not validate
the exact prices or distinguish a split from a market move. Feed coverage and closing
conventions differ. No fallback prices, adjustments, automatic unblocking or writes
occur. If no snapshot exists for the other source, omit the comparison flag.

## Try the 0.5 offline swing backtest

The examples use one saved market-history run containing SPY and at least 34 completed sessions.
The examples compare two minimum first-target reward/risk thresholds on the same data.
No additional packages, account, network connection or refresh are needed.

```bash
python -B market.py backtest --run 4 --min-rr 1.5 --details
python -B market.py backtest --run 4 --min-rr 2 --hold 5 --cost-bps 5
python -B market.py backtest --run 4 --symbols SOFI --as-of 2026-12-18 --format json
```

The simulator walks scheduled US sessions in order after the initial 33 SPY bars.
Each close uses only history through that day for the existing swing model, including
the daily liquidity screen, gap checks and SPY regime. Scores are descriptive unless a minimum score is requested.
Both in-zone and watchlist setups meeting the exact minimum qualify. The floor defaults
to zero. A ticker selection never removes the SPY benchmark. The optional US
`--as-of` date cuts off signals **and** subsequent prices.

### Compare entry assumptions in 0.5.1

```bash
python -B market.py backtest --run 4 --compare-entries
python -B market.py backtest --run 4 --entry touch --valid-days 3 --details
python -B market.py backtest --run 4 --compare-entries --min-score 60 --regime bullish --min-rr 1.5
```

The comparison reuses one set of frozen signals across the next open, a one-session touch and
a longer touch window (default 3 sessions, 1–10 with `--valid-days`). Each simulation manages
its own pending and occupied symbols, so setup counts can differ. The score filter accepts
0–100 inclusive. The SPY filter uses the original signal day and accepts any, bullish, mixed
or bearish. JSON comparisons use `aegis.entry_comparison.v1`. The quality report lists the
affected symbols and reasons. JSON includes individual dates.

With `--entry touch`, an open inside the zone uses the open. An open below the floor cancels
the setup. From above, a low reaching the ceiling assumes entry at the ceiling. If still above,
wait up to the selected number of scheduled sessions. The hold clock begins at entry.
On a downward touch, a high at target may have happened before entry. Only a close at or above
the target confirms a subsequent reach in this model. Otherwise keep the trade open or use
the normal timeout. A stop still takes priority. Daily ranges cannot establish the actual path
or a fill. Waiting setups reserve the symbol until expiry. Pending positions now also block
a duplicate signal on the final snapshot date.

Net expectancy is mean realised R after assumed costs. Profit factor divides positive net R
by absolute negative net R and is undefined without losses. Maximum closed drawdown is the
largest drop from the running peak of cumulative net R starting at zero, grouping all exits
on the same day. It assumes equal planned risk. It excludes floating losses, cash limits and
position sizing. A dash means undefined. Simulations on the same data are correlated.

### Daily simulation assumptions

- Freeze the zone, stop and first target at signal close. With the default `--entry open`, simulate a purchase at the next session's opening price only if it falls inside the inclusive zone. Otherwise expire that setup. An intraday touch alone cannot qualify. This conditional opening price is a modelling assumption. It does not establish an obtainable fill.
- Use at most one open simulation per symbol. A new signal can form on the exit date at the close. The baseline R simulation treats different symbols independently. The optional portfolio applies shared limits to those candidates.
- Count the entry day as day one. Exit at the first target, at the stop or at the final session close after `--hold` sessions (1–20, default 5). Respect the opening price first. Cap favourable gaps at target 1 and use the worse open on a gap through the stop. When daily extremes touch both levels and the open cannot resolve the sequence, assume the stop first and count the ambiguity.
- A missing scheduled bar or a gap of at least 25% blocks the result and reserves that symbol for the remaining holding window. A snapshot ending before entry or exit leaves a pending result. Neither outcome contributes to closed-trade statistics.
- One R is the original zone high minus invalidation per share. Net R subtracts `--cost-bps` (0–100, default 5) on each side using that side's price. Five basis points means 0.05% per side. This is an illustrative allowance for fees and slippage. It does not model actual spreads, FX, taxes, dividends or available size.

### Reading the report

`--details` lists each simulation. `--format json` returns `aegis.backtest.v1` with frozen levels, outcomes, counts and costs. Only closed simulations count towards observed win rate, mean and worst net R. Break-even trades stay in the denominator. Empty metrics are null. Screening counts include each symbol on each evaluation day, so a single ticker may be counted repeatedly.

`PARTIAL` flags incomplete sessions or blocked outcomes. `NO_MATCH` means a complete screen found no qualifying setups. Both return exit code 2. Use separate commands when comparing thresholds. Exit code 1 indicates a blocked run.

This is a short-sample diagnostic on up to 100 raw daily bars from a chosen watchlist.
Revised data, splits, universe selection and missing trades can bias it. The report does
not estimate future win probability or portfolio performance. Avoid choosing a threshold
from this sample and treating its result as independent evidence.

## 0.5.2 — experimental bearish breakdown research

The default remains long-only (`swing.long.v1`). Explicitly select the independent
`swing.short.breakdown.v1` hypothesis for short candidates and simulated trades.
Compare the two directions with separate runs; their scores are not calibrated
probabilities. No snapshot migration, keys, network or orders are required.

```bash
python -B market.py swing --run 4 --as-of 2026-12-18 --direction short --details
python -B market.py swing --run 4 --direction short --find-replay --min-rr 1.5
python -B market.py backtest --run 4 --direction short --compare-entries
python -B market.py backtest --run 4 --direction short --compare-entries --min-score 60 --min-rr 1.5
python -B market.py backtest --run 4 --direction short --compare-entries --min-score 60 --regime bearish --min-rr 1.5
```

- The same daily liquidity, prior 20 sessions, indicator history, benchmark and gap checks apply.
  A short setup must close strictly below the prior 20-session low; a red candle, wick below support
  or close equal to support alone does not qualify.
- Freeze a retest zone just below broken support (its upper edge), up to a quarter ATR wide,
  bounded by the signal close. Place invalidation one ATR above support. Target 1 is half
  the prior 20-session range below support; target 2 is the full range below support.
  Reject invalid or nonpositive prices. Integer cents and unrounded R comparisons are unchanged.
- Bearish trend and momentum checks use price below SMA20/EMA20, negative 20-session move,
  RSI 30–50, negative MACD and histogram; the structure checks use lower highs, lower half
  of the range and distance to the entry ceiling. Mixed and bearish SPY regimes receive
  the directional market points. Liquidity and R weights remain unchanged.
- Review a later close against the original levels. A high at or above the stop invalidates.
  A close below the zone within one ATR is approaching; do not chase price.
- Offline short fills use an opening price in the frozen zone, or a hypothetical upward
  touch from below at the zone floor. An open above the zone expires that entry.
  On the touch day, a low at target might precede the fill; the close must confirm the
  target, otherwise the normal hold/timeout applies. Stop first on ambiguous bars.
  Adverse gaps use the worse opening price, favourable gaps are capped at target 1.
  Fixed 1R is stop minus the zone floor. Gross R is (entry minus exit)/1R; costs
  reduce R in both directions. Only closed simulations enter performance metrics.
- The swing scanner disables short sizing. The offline portfolio can simulate hypothetical short quantities. Borrow availability, borrow cost, margin, dividends,
  short-sale restrictions and actual fills are not modelled. This is a testable research
  hypothesis, not evidence of shortability or a deployable trading system.

### Swing validation backlog

1. Validate both directions independently on the same saved Market History and IEX
   snapshots; compare unrestricted, score/R-filtered and regime-filtered runs, including
   missed fills, pending outcomes and data-quality blocks. Preserve the v0.5.1 long baseline.
2. Expand corporate-action coverage beyond the split checks
   and extend the offline gap comparison to full-session
   cross-provider verification. Do not mix provider prices or volumes.
3. Expand the universe and reserve unseen dates for validation before tuning scores.
   Add short pullbacks, explicit borrow/shortability and financing models only as separate
   hypotheses, after the breakdown-only baseline has been measured.

## Try the 0.4 swing scanner

`swing` replays one saved daily snapshot offline. Use a run containing SPY and the instruments of interest. The first command ranks the watchlist. The second explains one ticker. The third returns the same research in a machine-readable form. Replace the example run and session with yours.

```bash
python -B market.py swing --run 4 --as-of 2026-12-18
python -B market.py swing --run 4 --as-of 2026-12-18 --symbols CLF --details
python -B market.py swing --run 4 --as-of 2026-12-18 --format json
```

Without a run or date, AEGIS checks the latest snapshot against the latest expected session. Use `scan` to inspect the underlying data. No additional packages, accounts or database conversion are needed.

**Research only.** The default long-only model `swing.long.v1` uses provisional weights. A score measures how many rules a scenario meets. It has no calibrated relationship to a return or probability of success. Even a high score can have a first target below 1R. Backtesting, execution costs, corporate-action adjustments and live quotes remain outside this model.

### Entry review and minimum reward relative to risk

The research score describes the setup. The entry review separately checks where the daily close sits relative to its zone. A high score alone never puts a symbol on the in-zone list. This is an end-of-day research check. There is no live quote or execution signal.

```bash
python -B market.py swing --run 4 --as-of 2026-12-18 --min-rr 1.5
python -B market.py swing --run 4 --as-of 2026-12-18 --min-rr 2 --format json
python -B market.py swing --run 4 --as-of 2026-12-17 --check-on 2026-12-18 --min-rr 1.5
```

### Find a replay when a date has no setups

A fixed-date replay always keeps your dates. If the first session produced zero ranked setups, there are no levels to check on the second date. Lowering the minimum R cannot change the initial ranking.

```bash
python -B market.py swing --run 4 --find-replay --min-rr 1.5
```

This optional offline search works backwards in one saved run, starting with the most recent signal date that has a scheduled follow-up by snapshot time. It checks dates with enough SPY history for the screen. It selects the first date with a ranked setup meeting the requested R floor, either in zone or on the watchlist. Only after selecting that date does it check the next US session. A missing follow-up bar stays unavailable and an invalidation stays visible. The search never skips those outcomes to find a more favourable result.

Use `--symbols` to narrow the search. Omit `--as-of`, `--check-on` and `--size`. A match adds `replay_search` to the normal swing result. If there is no matching setup, the command reports `NO MATCH` with exit code 2 and a separate `aegis.replay_search.v1` object in JSON mode. This is a diagnostic example. It cannot measure strategy performance.

### Entry filter and distance

Omit `--min-rr` or set it to zero to disable the filter. It accepts a nonnegative decimal with up to six places. Thresholds above are examples. The comparison uses the exact target 1 reward divided by risk at the top of the zone. Equality passes. A displayed 1.29R can be below 1.29R before rounding. Below-minimum rows keep their original scores for comparison and stay off both shortlists.

**To zone** is the absolute percentage move from the observed close to the nearest boundary, or zero inside. For a close of 105 and a zone of 98–100, the distance is 5 / 105 × 100 = 4.76%. The side column distinguishes above, inside and below.

| Setup status | Rule |
| --- | --- |
| Within entry zone | Close is inside the zone, including either boundary. Only these setups can enter the in-zone review list after the R filter. |
| Approaching entry | Close is above the zone by at most one ATR14. This label measures proximity only. |
| Monitoring | Close is farther above the zone, or below its floor but above invalidation. |
| Invalidated | The next session's low touched or crossed invalidation, even if the close recovered. This takes precedence over the other states. |

On the signal date the new zone is capped at the close. The scanner never uses that day's earlier low to invalidate a plan created after the close. To check an existing setup, use `--as-of` for the signal session and `--check-on` for the immediately following scheduled US session. Choose one snapshot covering both. The score, SPY regime, ATR and all levels stay frozen on the signal date. Only the second date's opening gap, low and close are checked. The research table still shows the original close. A missing follow-up bar or an opening gap of at least 25% blocks entry review for that symbol. These checks cannot establish whether an order filled or which price was reached first.

The JSON report retains the score-sorted research rows. `entry_review.groups` supplies separate ticker lists for `in_zone`, `watchlist`, `below_min_rr`, `invalidated` and `unavailable`. Use `entry.ready_for_review` for the in-zone list. Each ranked row also includes `entry.status`, `distance_pct`, `side`, `close`, `session_low` and `passes_min_rr` inside its entry object. Unranked rows have a null entry. The original `counts.ranked` counts research scores regardless of filter. An empty shortlist alone is a valid result.

### Which symbols get ranked

Only symbols passing the existing daily screen can earn points. Each needs at least 34 continuous daily bars through the requested session for the MACD signal. Up to 100 daily bars are used. The model fixes these settings for repeatable comparisons. An earlier gap can shorten the usable history.

The SPY trend is a proxy for US market conditions. It uses SPY from the same snapshot and date, even when the user selects a single other ticker. SPY can provide context below the volume threshold. Missing, stale or flagged SPY data blocks scores. A separate refresh or a later date never supplies the missing benchmark.

SPY is bullish when its close is above both 20-session averages with a positive 20-session move. It is bearish below both with a negative move. Other valid combinations are mixed. If SPY itself qualifies, the same benchmark condition contributes to its score.

| Category | Points | Rule |
| --- | ---: | --- |
| Liquidity | 20 | 10 for passing the screen, 5 for RVOL ≥ 2, 5 for typical turnover ≥ USD 100M |
| Trend | 20 | 8 each above SMA20 and EMA20, 4 for a positive 20-session move |
| Momentum | 15 | 5 each for RSI14 from 50 to 70 inclusive, positive MACD and positive histogram |
| Structure | 15 | 5 each for a higher 5-session low than the 20-session low, a close at or above the prior range midpoint, and a close within one ATR above the entry floor |
| Reward relative to risk | 20 | 5 for each threshold reached by the first target at 1R, 1.5R, 2R and 3R |
| Market | 10 | 10 for bullish SPY, 5 for mixed and 0 for bearish |

### How to read the hypothetical levels

The model uses the preceding 20 sessions for support and resistance, leaving out the analysis day. After the analysis session closes, it describes a scenario for the next session. AEGIS assumes no execution. Prices are in USD. ATR14 rounds up to the next cent when necessary, and fractional cents in zone widths or range projections round down.

- **Pullback** uses the prior 5-session low as the entry floor. If EMA20 rounded to cents lies above that low and at or below the close, use the EMA instead. Target 1 is the previous 20-session high. Target 2 is one ATR above it.
- **Breakout retest** applies when the close exceeds the prior 20-session high. That high becomes the entry floor. Targets add half and all of the prior 20-session range to it.
- The zone extends up to a quarter ATR above its floor, capped at the close. Invalidation is one ATR below the floor. One unit of hypothetical risk (1R) is the zone high minus invalidation. T1/R divides the distance from the zone high to the first target by 1R.
- Zero range or ATR, a close below the prior 5-session low, nonpositive invalidation or unusable target order yields `no_setup`. A gap of at least 25% in the daily screen still sends a symbol to manual review. Neither case can score.

`swing --format json` emits one `aegis.swing.v1` document. A ranked row includes rule checks, component totals, levels and cautions. Other rows explain why the score is null. Equal scores sort by ticker. The separate `aegis.scan.v1` result keeps its original liquidity ranking. A filtered ticker or a valid absence of a setup counts as a completed evaluation. Missing inputs or manual review can produce `PARTIAL` or `UNAVAILABLE` with exit code 2. The report remains readable.

### Optional whole-share illustration

```bash
python -B market.py swing --run 4 --as-of 2026-12-18 --symbols CLF --size
```

For a single ranked ticker in an interactive Terminal, enter hypothetical cash in NZD, risk budget in NZD, and the applicable USD per NZD rate. Type plain numbers without commas. The prompts hide input and the program does not save these amounts or fetch FX. Only the resulting share count appears in the report. Keep reports private. Sizing is available for both the in-zone and watchlist groups as an illustration at the entry ceiling. Invalidated, unavailable and below-minimum setups skip the prompt.

The estimate uses the smaller of cash divided by the zone high and risk budget divided by 1R, after conversion to USD and rounding down to whole shares. Zero is possible. It assumes a single position and ignores fees, spreads, slippage and FX changes. Losses can exceed the budget if the price gaps through invalidation. See [CME on sizing](https://www.cmegroup.com/education/courses/trade-and-risk-management/proper-position-size) and [FINRA on stop execution](https://www.finra.org/sites/default/files/notice_other_file_ref/Regulatory-Notice-16-19.pdf).

### Changing the model later

Use [scoring.py](swing/scoring.py) for points, [levels.py](swing/levels.py) for scenarios, [sizing.py](swing/sizing.py) for sizing, [report.py](swing/report.py) for eligibility and [terminal.py](swing/terminal.py) for display. Version changed scoring rules and keep the old snapshot format readable. Backtest each model version separately.

## Daily and weekly indicators with existing snapshots

Your 0.2 snapshots work without conversion. Substitute your run number, US session and symbols. These examples run offline.

```bash
python -B market.py scan --run 4 --as-of 2026-12-18
python -B market.py scan --run 3 --as-of 2026-12-18 --symbols AAPL --history 21
python -B market.py scan --run 3 --as-of 2026-12-18 --symbols AAPL --interval 1w
python -B market.py scan --run 3 --as-of 2026-12-18 --symbols AAPL --format json
```

The daily liquidity screen still uses 21 sessions. Indicators leave the daily liquidity ranking unchanged. The separate swing rubric uses them for scoring. **Manual review** shows large gaps separately from missing data. Both stay outside rankings.

The indicator input defaults to the last 100 daily sessions available through the requested date. Use `--history` to cap it at 21–100 sessions. A missing session or large opening gap before the screening window restarts the indicator history. A gap inside the screen still blocks the symbol. With `--interval 1w`, AEGIS uses only complete US trading weeks, including holiday-shortened weeks. Check the indicator date when viewing a week in progress.

| Reading | Calculation | Minimum completed periods |
| --- | --- | --- |
| RSI14 | Wilder smoothing of gains and losses, with 50 for a flat series | 15 |
| ATR14 | Wilder smoothing of true range, starting with high minus low | 14 |
| SMA20 and EMA20 | Simple and exponential means of closing prices | 20 |
| Lower and Upper | SMA20 minus or plus twice the population standard deviation | 20 |
| MACD | EMA12 minus EMA26 | 26 |
| Signal and Hist | EMA9 of MACD and MACD minus that signal | 34 |

Each smoothed series starts with a simple mean. Different starting dates can change the readings. A dash in Terminal and `null` in JSON mean the history is too short. The current feed cannot provide enough weekly history for MACD. RSI is unitless. The other readings use USD.

## Investigate a price or volume mismatch

Use `verify` to fetch one approved symbol from the original provider and compare the exact session at the stored precision. This can reveal revisions. A match only confirms consistency with the provider's current data. The original session may have expired from the preview.

```bash
python -B market.py verify --run 3 --as-of 2026-12-18 --symbols AAPL
```

Use `compare` offline with an independently obtained close and whole-share count for the same instrument, date and session. The numbers below are illustrative. The percentage difference uses the reference volume as its denominator.

```bash
python -B market.py compare --run 3 --as-of 2026-12-18 --symbols AAPL --close 100.25 --volume 1000000
```

Both commands leave the database unchanged. A match returns 0. A difference or unavailable provider result returns 2. Invalid or missing saved data blocks the comparison. Investigate different session definitions, revisions and closing auctions before interpreting any mismatch.

## Local results for a future dashboard

Both `scan` and `refresh` accept `--format json`. The command writes one `aegis.scan.v1` object to standard output for a completed scan, including a partial or unavailable result. A blocked command reports errors on standard error. No server, dashboard or export file starts automatically.

- [screening.py](screening.py) builds the result. [presentation.py](presentation.py) handles Terminal layout. A future dashboard can arrange the same fields independently. Clients should check the schema, treat text as plain data and ignore unfamiliar optional fields.
- The report identifies the run, source, session, collection time, replay mode, currency, units, price basis, filters and indicator settings. A client can display the scan's date separately from each indicator's `through` timestamp.
- Each row has a symbol, kind, state, reasons, issue code, gap evidence, metrics, indicators and optional daily bars. Use `state` for grouping and retain the order of qualified rows. The four states are `qualified`, `filtered`, `manual_review` and `excluded`. The last two have null metrics and indicators. Counts of valid symbols include qualified and filtered rows only.
- `move_pct` and `change_pct` use percentage points. `rvol` is a multiplier. `turnover_usd` is in dollars. `--details` includes the 21 daily screening bars for valid symbols. Calculations precede display rounding.
- [indicators.py](indicators.py) accepts decimal prices and timestamps with UTC offsets. [history.py](history.py) adapts the current US calendar and stored cents. New asset classes need their own feeds, precision, calendars and liquidity rules.

## Check a connection failure

Run `python -B market.py doctor` for one HTTPS request to Market History for AAPL and one to Alpha Vantage for its IBM demo. Both providers see the connection and their respective example symbol. This command neither reads nor writes snapshots. It reports each download and parse result independently. Exit code 0 means both parsed, 2 means one or both failed, and 1 means TLS setup failed before connecting. A successful parse can still contain stale or incomplete history.

- If both fail certificate verification, check the Mac clock and the Python.org certificate step above. A zero count of preloaded CA certificates is a clue. Some systems load certificates on demand. Keep certificate and hostname checks enabled.
- A DNS error means the host name could not be resolved. If both sources time out or fail DNS, check connectivity and whether the network permits direct HTTPS. AEGIS does not use a proxy.
- If IBM succeeds and AAPL fails, investigate the Market History error first. HTTP 429 means the provider has asked you to wait. A refresh skips remaining requests to the same host after a rate limit, failed certificate verification, DNS failure or other host-wide connection failure.
- Retry `python -B market.py refresh --symbols AAPL,SPY` after resolving the error. Look for `2/2 valid`. A saved failed run retains its original message even after an update.

## Read a result

- **COMPLETE** means every requested symbol supplied a usable 21-session window. Zero qualifying symbols is a valid outcome.
- **PARTIAL** lists exclusions and ranks only symbols with usable data. **UNAVAILABLE** means there is no usable window. Both return exit code 2. A blocked run returns 1, or 2 for invalid command syntax. Check the message.
- The screen requires a close of at least US$5, median daily dollar turnover of at least US$20 million and relative volume of at least 1.50×. Typical turnover is the median of daily close times volume over the prior 20 sessions. Relative volume compares the latest volume with the prior 20-session mean. The price change compares the latest close with the first close of the 21 sessions.
- Passing symbols rank by relative volume, then turnover, then ticker. A close strictly above the prior 20-session high flags a breakout. It is optional. Prices round to cents before screening. The thresholds are illustrative.
- Market History uses the last regular-session minute for its daily close. The [official closing auction](https://getmarkethistory.com/docs/auction-close/) can produce a different price. Volume coverage also varies by source. Compare RVOL using a single provider throughout the window.
- Raw bars are unadjusted. A gap of at least 25% in either direction from one session's close to the next open anywhere in the 21-session window excludes the symbol for review. AEGIS prints the dates, prices and signed percentage for each such pair. A genuine price move can trigger this rule. Verify splits, dividends and price data separately. These figures are unsuitable for total-return backtests.
- To inspect an exclusion later, use the original run number and US session, for example `python -B market.py scan --run 4 --as-of 2026-12-18 --symbols NVDA`. The scan reads the saved snapshot offline. A single excluded symbol gives `UNAVAILABLE` and exit code 2 even when the gap details are available.

## Session dates and offline replay

The [NYSE schedule](https://www.nyse.com/trade/hours-calendars) covers scheduled US holidays and short sessions in 2016–2028. The historical calendar includes the 5 December 2018 and 9 January 2025 closures. The calendar needs 21 supported sessions and cannot anticipate emergency closures. The expected date advances one hour after the scheduled New York close. This is a conservative buffer and providers may still be late. Auckland time is shown alongside the US session. Refresh again after the buffer if you ran too early.

`scan` evaluates the latest stored run for the selected source against the expected session. A stale run will not pass as current. To replay a prior date explicitly, substitute a saved run number and a trading date with at least 20 preceding bars in that snapshot.

```bash
python -B market.py scan --run 1 --as-of 2026-12-17
```

A replay uses only bars through the selected date. It reflects the vendor history as collected, including any earlier revisions. An unavailable refresh is recorded separately. No older run is silently reused. If a rate limit appears, wait before retrying. On a TLS error check the clock and Python certificate setup. Do not disable certificate verification.

## Development roadmap

Use the [shared checklist](ROADMAP.md) for current priorities and the
[handoff log](HANDOFF.md) for active branches, evidence and outstanding reviews.
The themes below describe the longer-term product. Their numbering does
not set the build order or reopen a parked study.

The first beta focuses on US stocks. Forex and crypto are on hold until
AEGIS can ingest live stock data reliably, detect interruptions, and evaluate
long and short signals with documented entries, exits and costs in forward
paper tests. Keep execution manual.

A successful test run verifies software behaviour.
Strategy research also needs evidence from dates kept separate from development.

1. **Intraday strategy validation.** Compare the five entry rules on the same
   morning candidates across more sessions and market conditions. Reserve unseen
   dates, report missing data and check how much one session changes the result.
2. **Day trading strategy validation.** Replay each day as one account. Define
   which simultaneous signals get capital, position limits, maximum daily loss,
   re-entry rules and when to flatten. Track daily net results, drawdown and
   days with no trades. Keep unresolved exits visible.
3. **Liquidity intelligence.** Measure volume against the same time of day.
   Use quote data to check spreads and depth where available. Retest the first
   two stages with updated costs and short availability.
4. **Entry mechanics.** Test opening ranges, VWAP and retests separately against
   the existing baseline. Freeze each rule before testing it on fresh dates.
5. **Company fundamentals.** Build multi-year financial histories from filings
   available at the time. Compare cash generation, leverage, dilution and valuation.
6. **Portfolio intelligence.** Combine holdings, cash, currency exposure,
   concentration, correlations and risk across strategies.
7. **AI-assisted analysis.** Summarise the evidence, cite sources and challenge
   assumptions. Keep calculations reproducible and decisions with the user.

### Beyond the seven priorities

- **Discovery and data quality.** Expand beyond the approved stock and ETF lists. Preserve historical membership, delistings and corporate actions.
  Reconcile conflicting sources and track scheduled catalysts. Investigate
  replay discrepancies as they arise during validation.
- **Investment research and swing trading.** Test long-term selection, allocation,
  rebalancing and exit rules against benchmarks. Continue the
  [swing validation backlog](#swing-validation-backlog).
- **Live observation and paper testing.** Capture time-stamped signals as they
  occur, flag stale feeds, issue alerts and compare simulated fills with replay.
  Keep a journal of manual decisions and costs in USD and NZD.
- **Daily use.** Build a private local dashboard, scheduled briefs, data health
  checks and tested backup and restore. Keep online delivery optional.
- **Additional markets.** Options remain a separate research project.
  Reassess FX and crypto after the stock beta, each with its own data,
  trading hours, costs, risk controls and validation.

## Check status and back up

```bash
.venv/bin/python -B status.py
.venv/bin/python -B backup.py create --to /Volumes/YOUR-DRIVE/AEGIS-backups
```

`status.py` shows how old each saved source is, the last backup and the next paper trading deadline in
New Zealand time. It works offline and changes nothing. News is dated by the end of the period it covers.
Fixed study inputs are marked pinned, because refreshing them would change a past study.

`backup.py create` copies every private database into a new dated folder and checks each stored record.
Create the destination folder first. It refuses Git folders and the common cloud folders. AEGIS does not
encrypt the copy, so use an encrypted drive. A copy on the same disk will not help if the Mac fails.

In Disk Utility, format the drive as **APFS (Encrypted)**. An exFAT drive does not work: macOS adds hidden `._` files there, so the backup
stops with an error and keeps nothing. `verify` also refuses a file that is the same file as another one under a second name (a hard link),
because that is not a separate copy.

`status.py` takes a quick look at the last backup: the right files are there, none is a link or empty, and their sizes agree with the
list made at the time. It does not read their contents. `backup.py verify` does, down to every record. Run it after each backup and
before relying on one. Both refuse a backup with anything added, and opening the folder in Finder can add a hidden `.DS_Store` file.

To check a backup, or to restore one into a new folder:

```bash
.venv/bin/python -B backup.py verify /Volumes/YOUR-DRIVE/AEGIS-backups/AEGIS-backup-DATE
.venv/bin/python -B backup.py restore /Volumes/YOUR-DRIVE/AEGIS-backups/AEGIS-backup-DATE --into ~/AEGIS-restored
```

Restore never replaces live data. Compare the restored folder first, then move it into place yourself.

## Privacy and maintenance

Local snapshots are stored outside Git in `~/Library/Application Support/AEGIS/daily.sqlite3`. Each run records its source, UTC start time, symbols, normalised daily history and any failures. Keep that folder private. Snapshots accumulate until you remove them. With the program stopped, back up the database before removing it if you want to keep the history. Keep the disk and backups encrypted. The database uses owner-only permissions and a checksum to catch accidental corruption. A process running as you can still access or alter the records.

The HTTPS collector uses fixed hosts, limits response size, sets socket timeouts and rejects redirects. The local scan never triggers a network refresh. AEGIS does not provide an operating-system sandbox. Keep secrets, personal records and raw provider data out of commits. The ignore rules are a precaution. Inspect staged changes before merging.

To add another provider, implement the interface in [feeds.py](feeds.py) with a distinct source name and validated oldest-first daily bars. Add offline tests for its response format, calendar alignment, failures and adjustment policy. Check provider rights and real samples separately before trusting any new integration.

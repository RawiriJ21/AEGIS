# AEGIS
Stock Trading Indicator · 0.2 preview for macOS

Screen US stocks and ETFs at the end of the day. Review relative volume, historical dollar turnover, 20-session price change and breakouts. AEGIS places no orders. Daily data cannot establish current spreads, available size or a fill price.

## First run

Use Python 3.13 from [Python.org](https://www.python.org/downloads/macos/). Complete the [macOS certificate setup](https://docs.python.org/3.13/using/mac.html) once for that installation. Open `/Applications/Python 3.13/Install Certificates.command` and wait for `update complete`. This installer downloads Python's trust bundle.

In Terminal, enter the cloned AEGIS folder. The commands below assume you cloned under Development in your home directory. Skip the environment creation line if you already have a working .venv.

```bash
cd ~/Development/AEGIS
python3.13 -m venv .venv
source .venv/bin/activate
python -B -m unittest
```

AEGIS itself uses the standard library and needs no personal API keys, Node.js or extensions. Tests run offline. To repeat the original six fictional examples, use `python -I -B aegis.py` and compare with [example-output.txt](example-output.txt).

## Get daily data

Only **refresh** and **doctor** connect to providers. Start small to check your connection. A refresh stores a new local snapshot and prints its scan. The next command prints all 21 daily bars for one name from the stored snapshot, offline.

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

Both sources can change, lag or rate-limit requests. Compare data from the same source and session. Different sources may count different trades. To verify the setup, compare closing price and volume from a detail row with the corresponding source record. Record mismatches before relying on results.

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

The [NYSE schedule](https://www.nyse.com/trade/hours-calendars) covers scheduled US holidays and short sessions in 2026–2028. The calendar needs 21 supported sessions and cannot anticipate emergency closures. The expected date advances one hour after the scheduled New York close. This is a conservative buffer and providers may still be late. Auckland time is shown alongside the US session. Refresh again after the buffer if you ran too early.

`scan` evaluates the latest stored run for the selected source against the expected session. A stale run will not pass as current. To replay a prior date explicitly, substitute a saved run number and a trading date with at least 20 preceding bars in that snapshot.

```bash
python -B market.py scan --run 1 --as-of 2026-12-17
```

A replay uses only bars through the selected date. It reflects the vendor history as collected, including any earlier revisions. An unavailable refresh is recorded separately. No older run is silently reused. If a rate limit appears, wait before retrying. On a TLS error check the clock and Python certificate setup. Do not disable certificate verification.

## Privacy and maintenance

Local snapshots are stored outside Git in `~/Library/Application Support/AEGIS/daily.sqlite3`. Each run records its source, UTC start time, symbols, normalised daily history and any failures. Keep that folder private. Snapshots accumulate until you remove them. With the program stopped, back up the database before removing it if you want to keep the history. Keep the disk and backups encrypted. The database uses owner-only permissions and a checksum to catch accidental corruption. A process running as you can still access or alter the records.

The HTTPS collector uses fixed hosts, limits response size, sets socket timeouts and rejects redirects. The local scan never triggers a network refresh. AEGIS does not provide an operating-system sandbox. Keep secrets, personal records and raw provider data out of commits. The ignore rules are a precaution. Inspect staged changes before merging.

To add another provider, implement the interface in [feeds.py](feeds.py) with a distinct source name and validated oldest-first daily bars. Add offline tests for its response format, calendar alignment, failures and adjustment policy. Check provider rights and real samples separately before trusting any new integration.

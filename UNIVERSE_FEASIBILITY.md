# Can SEC files rebuild a historical US stock list?

**Assessment: viable as a route, not yet good enough for a definitive study.** Tested on 22 December 2026
with one MIDAS quarter and one fails-to-deliver file. No bulk download, price request or backtest was made.

| Question | Answer from this sample |
| --- | --- |
| Are delisted stocks kept? | Yes. 124 stock tickers stop partway through the quarter, through delisting or renaming, and stay in the file |
| Are SIVB, FRC and ATVI right? | Yes. Type, last trade and company identifier (CUSIP) all agree |
| Can every stock be identified? | No. 428 of 4,256 are unresolved, 6 of them among the 500 busiest by shares |
| Is there look-ahead risk? | Yes, unless the rules below are followed |

## Files
| | MIDAS by security | Fails-to-deliver |
| --- | --- | --- |
| Period | 3 Jan to 31 Mar 2023, all 62 sessions | Settlement dates 1 to 14 Mar 2023 |
| File written | 27 April 2023 | 31 March 2023 |
| SHA-256 | `6c5adf0aadb39159c7b5125931cdca97b2c98ebc2ba46cb5f05a74e68344695a` | `2fb09ffc4c4d90923eddcf14e62ac0c991e0053e986f954ee18657769650daba` |

Both are public [SEC](https://www.sec.gov/data-research/sec-markets-data/marketstructuredata-security)
[files](https://www.sec.gov/data-research/sec-markets-data/fails-deliver-data). They are not in Git.

```bash
python -B universe_check.py --midas individual_security_2023_q1.zip --fails cnsfails202303a.zip
```

Add `--cutoff 2023-03-09` to ignore everything dated later. The check is offline and saves nothing. It exits
with 0 when every requirement is met, 1 when a file cannot be used and 2 when requirements remain open.

## Membership
- **4,350 stocks and 3,055 ETFs**, with 4,226 to 4,296 stocks listed each day. No ticker changes type.
- **Entry dates look exact.** GEHC, SKWD and NXT appear on the days they began trading, from memory rather than
  a checked source. Renames show as one ticker ending and another starting, such as LPI and VTLE. MIDAS does not link them.
- **Listed is not traded.** 4,927 stock rows have no trades. SIVB is listed on 10 and 13 March with zero volume,
  after its last trade on 9 March. Only rows with trades count as trading.
- **The scope is narrow.** Real estate trusts such as PLD and AMT, foreign-incorporated companies such as LIN,
  ACN and MDT, and depositary receipts such as TSM are absent. That matches the SEC's stated share codes 10 and 11.
- Not tested: whether any eligible stock is missing altogether. That needs a second full list.

## Identity
| Status | Stocks | Meaning |
| --- | ---: | --- |
| Matched | 3,828 (89.9%) | One valid CUSIP, used by no other ticker |
| Unknown | 410 | No failed trades recorded. Includes CVS, BAX and CL |
| Spelling | 13 | Class shares, such as BRK.B against BRKB |
| Several CUSIPs | 4 | SFT, KLR, CPHI, DRMA |
| Shared CUSIP | 1 | LHDX, also listed as LHDXQ |

Matched means the file is consistent. It is not confirmation from a second source.
One day of records covers 40% of stocks, five days 79% and ten days 90%. A 60-session window should cover more,
but large, calm stocks can still have no record. **A missing record is unknown, never absent.**

MIDAS has no price, so an unknown stock has no proven size. All 428 therefore count as able to change the top
500. Alpaca bars for every listed ticker could prove most are too small, leaving far fewer to identify.
Exchange volume cannot do this, because it leaves out off-exchange trades.

## Look-ahead
**Publication:** this MIDAS file was written 27 days after the quarter ended. The SEC says the second half of a
month's fails data appears around the 15th of the next month. Neither would exist on the first trading day of January. One
quarter does not establish the usual delay, and the file could have been reissued.

- **Trading facts are safe when dated by the cutoff.** Which tickers traded, and how much, was public at the time.
- **Later identity records are not safe.** With records only to 9 March, 219 stocks were unknown that later records
  identified or flagged. One (KLR) looked matched until a second CUSIP appeared. Dropping unknown stocks would favour names that survived long enough to get a record.
- **Labels carry some hindsight.** The common-stock label comes from a list assembled later. Whether labels were
  revised cannot be told from one file.
- **Using only the last published quarter goes stale.** Of 4,232 stocks trading on the first day, 176 had stopped
  by the last, including 13 of the 500 busiest.

## Rules for a definitive study
1. Use only facts dated on or before the last session of the prior year.
2. Never drop an unknown stock. Report it with its reason.
3. Accept an identity only when two independent sources agree on the ticker **and date**.
4. **Allow zero unresolved identities that could change the top 500.** A name is cleared only by a proven dollar
   volume below the cutoff. With no proven limit it still counts.
5. Build the list twice: from dated facts, and from only the files published by the cutoff. Report every top-500 difference.
6. Keep late, invalid and zero-volume bars aside and visible. They are never repaired, dropped or used as an exit price.

`universe_check.py` applies rules 2 and 4 and tests rules 1 and 6. Rules 3 and 5 are not built.

## What would settle it
A pilot for one year, before any bulk download:

1. MIDAS for the fourth quarter of 2022 and the six matching fails-to-deliver files.
2. Alpaca raw bars for every listed ticker over the same 60 sessions, to set proven sizes.
3. A second identity source. Sharadar's free ticker table is the leading candidate.
4. Go on only if rule 4 gives zero for that year. Otherwise a paid source is needed, or the study cannot be definitive.

## Decisions needed
- Should the study leave out real estate trusts and foreign-incorporated companies, as MIDAS does?
- Is the one-year pilot approved, including the Alpaca requests? They need Rawiri's keys.

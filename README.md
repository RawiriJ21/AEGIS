# AEGIS
Stock Trading Indicator

## AEGIS 0.1 · Offline replay

This command-line demo screens six fictional US stocks and ETFs over a fixed 21-session window. It uses only Python's standard library. It does not connect to the internet, request keys, write trading records or submit orders.

## First run on macOS

Install the [Python 3.13 macOS installer](https://www.python.org/downloads/macos/) from Python.org, then open a new Terminal window. Keep Apple's system Python in place. Use the `develop` branch while this version is in review.

1. In Finder, open the project folder containing `aegis.py`. If you downloaded a ZIP, unzip it first.
2. Type `cd ` with a trailing space in Terminal, drag the folder onto that window and press Return.
3. Run these commands from the project folder.

```bash
python3.13 --version
python3.13 -B test_aegis.py && python3.13 -I -B aegis.py
```

The tests should report **13 tests** and **OK**. The scanner should then print **2 of 6 pass all filters**. Compare the full result with [example-output.txt](example-output.txt). The New York session closes on Friday 18 December 2026, which is Saturday morning in Auckland.

If the command is missing after installation, check `/Library/Frameworks/Python.framework/Versions/3.13/bin/python3.13 --version`. The offline demo requires no package installs, virtual environment, Homebrew or Node.js.

## How to read the output

The demonstration requires a close of at least US$5, median daily dollar turnover of at least US$20 million and relative volume of at least 1.5×. The prior 20 sessions supply the baseline. The latest session is excluded from that baseline.

- SIM.A closes above the previous 20-session high.
- SIM.B qualifies on turnover, volume and price without a breakout.
- SIM.C and SIM.D fail different volume checks.
- SIM.E and SIM.F have stale or incomplete history.

The fixture calendar includes one early close and a US holiday. It only describes this replay. The scanner does not measure current quotes, spreads, depth or execution costs. The thresholds are illustrative and have no established predictive value.

## Development and privacy

Keep private data, logs, account details and secrets outside this repository. The ignore rules are a precaution. Inspect staged files before each commit. Use synthetic fixtures for tests. Review changes before merging into `main`.

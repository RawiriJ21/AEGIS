#!/bin/bash
# Fixed example for archive 1 and split run 1. Keep pinned IDs for offline replay.
set -eu
umask 077
cd "$(dirname "$0")/.."
selection=(--archive 1 --exclude NVDA)
dates=(--start 2025-11-10 --end 2025-12-08)
validation=(--holdout 2025-11-24)
case "$*" in
    --refresh)
        pairs="$(python -B market.py intraday-range-refresh "${selection[@]}" "${dates[@]}")"
        printf 'Replay offline with bash examples/validate-stocks.sh --pairs %s\n' "$pairs"
        ;;
    --october)
        dates=(--start 2025-10-06 --end 2025-10-10)
        validation=(--holdout 2025-10-09)
        pairs=1:1,2:2,3:3,4:4,5:5
        echo 'Already inspected dates. This split tests the workflow only.'
        ;;
    *)
        if [[ $# != 2 || $1 != --pairs ]]; then
            echo 'Use --refresh for 20 sessions online, --pairs LIST to replay them, or --october for the five saved sessions.' >&2
            exit 1
        fi
        pairs="$2"
        ;;
esac
folder="$(mktemp -d)"
report="$folder/AEGIS-entries.html"
status=0
python -B market.py intraday-backtest "${selection[@]}" "${dates[@]}" "${validation[@]}" \
    --compare-opens --pairs "$pairs" --splits 1 --spread-bps 4 --slippage-bps 3 \
    --details --format html > "$report" || status=$?
if [[ ! -s "$report" || ( $status != 0 && $status != 2 ) ]]; then
    echo 'No study report produced.' >&2
    exit 1
fi
if [[ $status == 2 ]]; then
    echo 'Partial coverage. Check the exclusions and unresolved cases in the report.'
fi
printf 'Local report · %s\n' "$report"
if [[ "$(uname -s)" == Darwin ]]; then
    open "$report"
fi

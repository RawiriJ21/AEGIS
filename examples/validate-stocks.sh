#!/bin/bash
# Fixed example for archive 1 and split run 1. Keep pinned IDs for offline replay.
set -eu
umask 077
cd "$(dirname "$0")/.."

usage() {
    echo 'Usage: bash examples/validate-stocks.sh (--pairs LIST | --october | --refresh) [--details] [--html]'
    echo 'Replay saved pairs offline or use --refresh to download 20 sessions.'
    echo 'Print a Terminal summary by default. Add --details for trades or --html for a browser copy.'
}

mode=
output=--summary-only
html=0
while (( $# )); do
    case "$1" in
        --refresh|--october|--pairs)
            if [[ -n $mode ]]; then usage >&2; exit 1; fi
            mode="$1"
            if [[ $mode == --pairs ]]; then
                shift
                if [[ ! ${1:-} =~ ^[0-9]+:[0-9]+(,[0-9]+:[0-9]+)*$ ]]; then
                    usage >&2
                    exit 1
                fi
                pairs="$1"
            fi
            ;;
        --details) output=--details ;;
        --html) html=1 ;;
        -h|--help) usage; exit 0 ;;
        *) usage >&2; exit 1 ;;
    esac
    shift
done

selection=(--archive 1 --exclude NVDA)
dates=(--start 2025-11-10 --end 2025-12-08)
validation=(--holdout 2025-11-24)
case "$mode" in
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
    --pairs) ;;
    *) usage >&2; exit 1 ;;
esac

study=(python -B market.py intraday-backtest "${selection[@]}" "${dates[@]}" "${validation[@]}"
       --compare-opens --pairs "$pairs" --splits 1 --spread-bps 4 --slippage-bps 3)
# A partial study returns 2 with a report. Argument errors return 2 without one.
status=0
terminal="$("${study[@]}" --format text "$output")" || status=$?
if [[ -z $terminal || ( $status != 0 && $status != 2 ) ]]; then
    echo 'No study report produced.' >&2
    exit 1
fi
printf '%s\n' "$terminal"
if [[ $html == 0 ]]; then exit 0; fi

folder="$(mktemp -d)"
report="$folder/AEGIS-entries.html"
status=0
"${study[@]}" --details --format html > "$report" || status=$?
if [[ ! -s "$report" || ( $status != 0 && $status != 2 ) ]]; then
    echo 'No HTML report produced.' >&2
    exit 1
fi
printf 'Local report · %s\n' "$report"
if [[ "$(uname -s)" == Darwin ]]; then
    open "$report"
fi

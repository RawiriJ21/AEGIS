#!/bin/bash
# Fixed example for archive 1 and split run 1. Keep pinned IDs for offline replay.
set -eu
umask 077
cd "$(dirname "$0")/.."

usage() {
    echo 'Usage: bash examples/validate-stocks.sh (--pairs LIST | --october | --refresh | --combined) [--december] [--setups] [--quant | --risk] [--details] [--html]'
    echo 'Replay saved pairs offline or use --refresh to download 20 sessions (16 with --december).'
    echo 'Use --combined for saved pairs 6 through 41. Add --quant to audit skipped trades.'
    echo 'Use --risk to compare a one-ATR stop cap with the 30-minute baseline.'
    echo 'Use --setups for strict entry and exit tests. --december selects 9–31 December 2025.'
    echo 'Print a Terminal summary by default. Add --details for trades or --html for a browser copy.'
}

mode=
output=--summary-only
html=0
december=0
setups=0
audit=
while (( $# )); do
    case "$1" in
        --refresh|--october|--combined|--pairs)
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
        --december) december=1 ;;
        --setups) setups=1 ;;
        --quant|--risk)
            if [[ -n $audit ]]; then usage >&2; exit 1; fi
            audit="$1"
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
replay='bash examples/validate-stocks.sh'
if [[ $december == 1 ]]; then
    if [[ $mode == --october || $mode == --combined ]]; then usage >&2; exit 1; fi
    dates=(--start 2025-12-09 --end 2025-12-31)
    validation=(--holdout 2025-12-19)
    replay="$replay --december"
fi
if [[ -n $audit ]]; then
    replay="$replay $audit"
elif [[ $setups == 1 ]]; then
    replay="$replay --setups"
fi
case "$mode" in
    --refresh)
        pairs="$(python -B market.py intraday-range-refresh "${selection[@]}" "${dates[@]}")"
        printf 'Replay offline with %s --pairs %s\n' "$replay" "$pairs"
        ;;
    --october)
        dates=(--start 2025-10-06 --end 2025-10-10)
        validation=(--holdout 2025-10-09)
        pairs=1:1,2:2,3:3,4:4,5:5
        echo 'Already inspected dates. This split tests the workflow only.'
        ;;
    --combined)
        dates=(--start 2025-11-10 --end 2025-12-31)
        validation=(--holdout 2025-12-09)
        pairs=6:6
        for ((i=7; i<=41; i++)); do pairs="$pairs,$i:$i"; done
        echo 'Both windows have been inspected. Treat the holdout as exploratory.'
        ;;
    --pairs) ;;
    *) usage >&2; exit 1 ;;
esac

study=(python -B market.py intraday-backtest "${selection[@]}" "${dates[@]}" "${validation[@]}"
       --pairs "$pairs" --splits 1 --spread-bps 4 --slippage-bps 3)
if [[ -n $audit ]]; then
    study+=("$audit")
elif [[ $setups == 1 ]]; then
    study+=(--setups)
else
    study+=(--compare-opens)
fi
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

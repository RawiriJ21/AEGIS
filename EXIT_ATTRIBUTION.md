# What did the frozen exit change?

Run `python3.13 -B exit_attribution.py --demo` or add `--json`.
Use `report(plans, receipt, bars, recorded=...)` on one generated
[shadow batch](SHADOW_SETUP.md). It calls the unchanged replay first.
No prices are fetched. This report cannot change a decision.

## One entry, two exits

The control buys or sells short at exactly the same simulated opening
price and closes on the last scheduled session of that plan. It ignores
both protective and target levels. It measures their combined effect.
It does not isolate one rule where both could have mattered.

Use equal entry notionals within the decision date. Charge each path
its own exit costs and incremental carry through its own exit day.
The four M1 cost scenarios use the same events. No position replacement,
cash yield, sizing, intraday reinvestment or cross-date compounding.

For net basis points P on the frozen plan and H on the control, measure
P minus H in two equivalent ways.

1. Difference in gross price moves plus control costs minus plan costs.
2. Change in positive profits plus reduction in the magnitudes of losses.

A switch from a gain to a loss has two parts. The sacrificed gain counts
only the profit the control made. The new loss is separate. Each sum is
unweighted across trades. Divide their signed total by paired fills to
recover the mean difference. A paired comparison is unavailable if even
one relevant outcome or control bar is missing or unresolved. An unknown
shadow does not invalidate a complete taken book. An incomplete combined
side group cannot be replaced with its more favourable subgroup.

## Added in the independent review

- Pass `actions`, the list of splits, payouts and other corporate actions. An
  empty list means someone looked. A 2 for 1 split after a target once showed
  5,497 bp of loss avoided. The control is now withheld for such a day, and
  for an open that moves at least 25% after the exit until someone checks it.
- Each side carries `overall`, the status of its whole group.
- `sessions_held` and `control_sessions` show the time in the market. The
  control is not a fair test of where the levels are. Levels placed without
  any skill gained about 260 bp for longs in an invented market that fell 1%
  a day, and lost about 285 bp when it rose 1% a day, only by leaving sooner.
  A positive difference is therefore no evidence that a stop is well placed.

## Limits on what the bars tell us

Initial R is the distance from the actual simulated open to the stop
before costs. Target R uses that same denominator. Gap loss beyond the
stop is a positive gross magnitude. Net R includes M1 costs. Report
maximum favourable and adverse movements as positive magnitudes in R.

For full sessions both extremes count. On a price touch the open and
the fill count, but the opposite wick may come after the exit. Return
the interval from excluding to including that wick. Opening gap exits
ignore both wicks and use the modelled price, including the resting limit
cap for favourable gaps. Giveback is favourable movement minus signed
gross payoff. These are observations under the fill model, never optimal
exits or evidence that another price was attainable. A missing bar after
a known exit affects only the control. Both levels touched without known
order leave the result unknown.

## Independent check for Claude

Two longs enter at USD 100, each exits at USD 95 on the first day.
The scheduled second closes are USD 85 and USD 108. The control incurs
one cent more carry per share. With 5 bp on each leg's own price,
both planned fills net −509.75 bp. The controls net −1,510.25 bp
and +788.60 bp. Reconcile the profit given up, amount of loss avoided,
new loss and mean difference. Test the short mirror, adverse gaps,
a missing post-exit bar and an ambiguous touch day. Change only the
post-exit price and check that the original trade remains unchanged.

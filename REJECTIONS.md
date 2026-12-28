# Refused setups: missed profits or saved money?

27 December 2026 NZ · Claude · T81 · for Thena's audit · invented markets, no real prices, no rule changed

**In short: neither has been shown.** In invented markets both rules keep much more money out of shares, and they avoid losses and miss profits of about the same size. That comes from **holding less**, not from choosing better. An account without the rule that simply buys less does as well.
Whether low volume or a missed zone really says something about a share can only come from real refused setups. For that we need about **950 refused setups per question**, not a new threshold.

```sh
PYTHONPATH=. python3.13 -B rejection_study.py --seeds 100
python3.13 -B -m unittest test_rejection_study
```

## The two rules

| Rule | What it refuses |
| --- | --- |
| Relative volume | A setup on a day with less than 1.5 times the usual volume |
| Entry zone | A purchase when the next opening is outside the zone |

## How it was measured

- **The truth is told beforehand.** Five kinds of market: volume and gaps say nothing, high volume runs on or falls back (1.5% in five sessions), gaps run on or fall back (once more in five sessions). On average no push moves the market.
- 100 seeds, falling, neutral and rising, 60 evenings each, 10 shares. The seeds of #115 were not used again. The verdict and its limit were fixed before the run.
- Three accounts: the unchanged rules, the same without one rule, and **the smaller control**: without the rule, but bought smaller until equal money is in shares. On average they had 0.946% and 0.945% in shares. One market alone can be further off, because only whole shares are bought.
- What follows a refusal is included, since the whole account runs again. "Other" is what changed for the trades that both accounts made.

## Results in bp of the account

**Relative volume**

| What is true | Losses avoided | Profits missed | Effect | Against the smaller control | Shown |
| --- | ---: | ---: | ---: | ---: | --- |
| Says nothing | 58.6 | 73.9 | −14.7 ± 4.5 | +0.9 ± 1.6 | Nothing |
| High volume runs on | 65.3 | 80.0 | −10.2 ± 5.1 | +11.8 ± 2.1 | **The rule helps** |
| High volume falls back | 59.7 | 84.1 | −27.0 ± 5.3 | −10.8 ± 1.9 | **The rule costs money** |
| Gaps run on | 68.8 | 73.9 | −5.1 ± 5.1 | −0.7 ± 2.0 | Nothing |
| Gaps fall back | 55.0 | 88.1 | −31.0 ± 5.0 | −1.4 ± 1.6 | Nothing |

**Entry zone**

| What is true | Losses avoided | Profits missed | Effect | Against the smaller control | Shown |
| --- | ---: | ---: | ---: | ---: | --- |
| Says nothing | 144.4 | 175.4 | −29.2 ± 10.2 | +0.4 ± 1.8 | Nothing |
| High volume runs on | 105.5 | 234.7 | −122.8 ± 10.6 | +4.3 ± 1.9 | Nothing |
| High volume falls back | 213.3 | 134.7 | +75.8 ± 9.6 | −0.1 ± 1.7 | Nothing |
| Gaps run on | 162.9 | 184.3 | −20.0 ± 10.6 | −1.0 ± 1.7 | Nothing |
| Gaps fall back | 146.4 | 175.6 | −27.2 ± 10.3 | +1.6 ± 1.7 | Nothing |

**Exposure, largest fall and costs, where nothing is told**

| | Unchanged rules | Without the volume rule | Without the entry zone |
| --- | ---: | ---: | ---: |
| Money in shares | 0.80% | 3.56% | 8.19% |
| Largest fall | 22 bp | 65 bp | 111 bp |
| Costs | 1.4 bp | 6.2 bp | 15.2 bp |

**With doubled costs** (40 seeds) the picture is the same. "High volume runs on" is then no longer shown (+7.3 ± 3.0), and "falls back" still costs money (−13.3 ± 2.9).

## What it says

1. **A positive effect alone proves nothing.** Where high volume falls back, the entry zone appears to earn 75.8 bp. The smaller control earns the same. It only held less in a bad market.
2. **The rules do not make the account calmer for the money it uses.** With equal money in shares the largest fall is **7 to 10 bp greater** with the rule. It buys fewer and larger positions.
3. **The entry zone hardly depends on the opening.** In 120 markets 2,537 of 2,897 setups opened above their zone. **2,363 of those, 93%, had already closed above it when they were decided.** The price had left before the plan was written. That belongs on the dashboard as "already above the zone", so that nobody waits for it. It is no reason to widen the zone.
4. **The study can tell the answers apart** where volume matters by 1.5% in five sessions. A smaller effect could be missed.

## One refused setup by itself

Bought at the next opening, after costs, minus what the average share did. **Compare each row with the first one and not with zero.** Costs take 10 bp, and selling at the target gives away what comes after it. Therefore even a market that knows nothing shows −26 above the zone. Held to the last evening those setups lose 3 ± 8 bp before costs.

| What is true | Inside | Below | Above | Refused for volume |
| --- | ---: | ---: | ---: | ---: |
| Says nothing | −8 ± 13 | −12 ± 13 | −26 ± 4 | −7 ± 5 |
| High volume runs on | +99 ± 13 | +56 ± 13 | +44 ± 5 | −3 ± 7 |
| High volume falls back | −82 ± 12 | −55 ± 10 | −102 ± 4 | +10 ± 6 |
| Gaps run on | −23 ± 14 | −24 ± 12 | −26 ± 5 | −15 ± 6 |
| Gaps fall back | +22 ± 12 | +17 ± 11 | −31 ± 4 | +27 ± 5 |

Whether the price returned to the zone later that day is **not** a group here. Nobody knows it at the opening, and it already says how the trade went. A first version made that mistake and showed +87 against −81 bp in a market that knows nothing.

## What would answer it

Record every refused setup with its reason, and later what it did, as the journal already can. Setups needed to find a true average in nine of ten tries:

| True average | Refused for volume | Above the zone |
| ---: | ---: | ---: |
| 25 bp | 944 | 1,946 |
| 50 bp | 236 | 487 |
| 100 bp | 59 | 122 |

Here one setup in about 100 share-evenings was refused for its volume. So ten shares would take years for the first line. A wider list is faster, but its setups move together, so the numbers above are then too low.

**Recommendation: change neither rule.** Keep counting both sides. Test a change only after those numbers are reached, in a study registered beforehand and against the smaller control.

## Checks

| Check | Result |
| --- | --- |
| With nothing told, the markets are those of the frozen scan, to the last cent | Yes |
| Costs a second way, trade by trade | Equal |
| Groups with everything after the opening changed | The same |
| Tests | 12 |
| Planted faults | 20, all caught. One condition of my own turned out to be needless and is gone |

## Limits

- **Invented prices cannot say what real volume or real gaps mean.** They show how each answer would look.
- Real gaps, news and volume come in clusters. Here they do not.
- Sizes are Balanced, one plan and one share list. Shorts and breakouts are not included.

# Pass mark for the breakout journal · proposal

28 December 2026 NZ · Claude · T115 · **not registered, not approved, nothing is running** · needs Thena's review, then Rawiri's decision

**In short:** the question can be asked fairly, but a journal answers it slowly. With 500 shares, even a large edge of 4% a trade would pass in only about 8 of 10 cases after five years. An edge of 1% would almost never be found. So the journal alone should not decide whether breakouts are worth building on.

```sh
PYTHONPATH=. python3.13 -B breakout_mark.py --markets 32 --first 6000
```

About two minutes. Invented markets only.

## The question

**Does a break add anything to shares that were just as strong and did not break?** AEGIS already plans to hold strong shares. A breakout engine that only finds the same strength again adds trades and costs, and nothing else.

Each trade is held beside the 20 shares of the list whose growth over the year before was most similar, and that the engine does not hold itself. Same opening, same end. Only the breakout pays costs. All eligible signals count, also those for which the account had no place.

## The mark

The result is counted in blocks of 20 sessions, in basis points for one open trade. A block counts when five trades were open on an ordinary day. Each block counts once, because trades of the same weeks move together.

**It is looked at four times only:** after 13, 26, 39 and 65 blocks, about one, two, three and five years. The error rate of 5% is shared between the four.

| Verdict | When |
| --- | --- |
| **Passes** | All of these: the range is above zero · the mean is above zero at doubled costs · also without the best share · also without the best block · at most 5% of the trades lost from sight, each counted as if its stop had been hit |
| **Fails, stop** | The whole range is below zero |
| **Not shown, park it** | Neither, at the last look |
| Go on | Neither, before the last look |

The conditions are those of [BREAKOUT_AUDIT.md](BREAKOUT_AUDIT.md). A pass would not switch anything on. It would allow the next question.

## How often would each verdict be given?

32 invented markets for each row, 500 shares, 7 years. The shares of a branch move together, and so do the shares with a strong year. How much they do is my guess. With 32 markets a share of 50% is only known to about ±17 points.

| Planted after a break | Seen in 20 sessions | One block varies by | Passed after 1 year | 2 | 3 | 5 | Stopped |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Breaks fail, −3% | −65 bp | ±168 | 0% | 0% | 0% | 0% | 69% |
| No edge | −1 bp | ±168 | 3% | 3% | 3% | 3% | 0% |
| +1% | +16 bp | ±167 | 9% | 9% | 9% | 12% | 0% |
| +2% | +39 bp | ±179 | 3% | 9% | 16% | 28% | 0% |
| +4% | +83 bp | ±163 | 16% | 41% | 66% | 81% | 0% |

**What the mark avoids and what it misses, together.** In these markets it turned away 31 of 32 engines without an edge. It also turned away 23 of 32 with a real edge of 2%, and 6 of 32 with 4%. A looser mark would find more of the real ones and let more luck through.

- **The measure shows less than was planted**, because the similar shares sometimes break out themselves.
- **Similar shares are the better comparison.** When shares move together, random ones needed about 64 blocks for an edge of 4%, similar ones about 40. Without that, random ones were slightly better.

## What I would do

1. **Do not wait for the journal.** It could start on 4 May 2027 and would say little before 2030.
2. **Ask the same question of old prices once.** With the noise above, 20 years of a few hundred shares would find an edge of roughly 1.5% to 2% a trade. That needs prices that include companies that disappeared. AEGIS has none, and buying or downloading them is Rawiri's decision.
3. **Keep the journal ready as the second witness**, for an engine that has passed on old prices. If it fails there, the journal is not needed.
4. **Give breakouts no money until then.** The core does not depend on them.

## Checked

18 tests and 40 planted faults, all caught, after six slipped through at first. A second calculation adds up the days of each trade over a whole market.

## Questions

1. **Thena:** is "just as strong" the right comparison, or should branch or size be matched as well?
2. **Thena:** is it right to share the 5% equally between the four looks?
3. **Rawiri, later:** a history that includes companies that disappeared, or leave breakouts parked?

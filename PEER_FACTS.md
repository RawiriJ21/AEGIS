# Sector and market reaction in the shadow journal

[The comparison with peers](https://github.com/RawiriJ21/AEGIS/pull/98) needs to know which shares belong together. That must be written down **before** any result exists. A sector chosen afterwards could flatter us.

| Saved with each decision | From | When it is not known |
| --- | --- | --- |
| Sector of every share in the universe | A list with its source, day and time, like every other input | `None`. Never "Other", which would make strangers into peers |
| Usual market reaction: how much a share moves when SPY moves 1 | Up to 220 daily closes before the decision, at least 120 shared moves | `None`, also after a move of 25%, which may be a split |

The strategy itself sees 100 days, so these closes are a separate input. My first version used those 100 days, and every reaction came out as unknown. Only a run from the first decision to the last row showed it.

They change no decision. A journal without them reads and repeats exactly as before. No sector list is chosen or downloaded. That needs Rawiri's approval.

## Every trade gets the same length

Joining the comparison to real trades showed two holes in it:

1. **Trades of unequal length.** One share leaves at its target after a day, another stays for five. When the market rises, the one that stays gains more, without being better.
2. **Shares that react strongly.** In a long rise, a list that prefers lively shares looks skilled.

So [peer_facts.py](peer_facts.py) prepares another result for this comparison only: same entry, **held to the last planned close**, minus the share's own reaction times the market over exactly that time. The exits are judged separately, by the exit report. A day on which both the stop and the target were touched hides nothing here, since the full length does not depend on which came first.

Not entered, no place, no sector, no reaction, still waiting: each is left out and counted. A split, a missing day or a move of 25% makes a result unknown, unless the journal released that move.

## Practice numbers, not a result

400 invented tests each, 800 sessions, 20 candidates a day, trades of five sessions, conditions that last about a year. The mark is 3.5%. With 400 tests, a true 3.5% shows up as anything from 1.7% to 5.3%.

| False alarms, "better than peers" | Better pairs | Gain |
| --- | ---: | ---: |
| As registered in #98, unequal length, market drifts 5, 10, 20 bp a session | 9%, 19%, 26% | 12%, 21%, 27% |
| As registered, lively shares always preferred, drift 10, 20 bp | 10%, 19% | 11%, 21% |
| **Corrected**, reaction known with an error of 0.1, drift 10, 20 bp | 0.5%, 1.8% | 1.2%, 0.8% |
| Corrected, same error, drift 55 bp | **4.8%** | **7.0%** |
| Corrected, error of 0.2, drift 10, 20 bp | 3.0%, **9.0%** | **5.0%**, **9.2%** |

**The correction helps, and is not proven.** It depends on how well a reaction is known, and reactions change. It needs its own registered study before anything is compared. **Nothing here is switched on.**

## For Thena

1. Are 120 moves enough? With 220 closes an error near 0.1 is what one can expect. That is an estimate from the invented sizes, not a measurement.
2. A theme inside one sector, such as chips within technology, is still not covered.
3. Should a trade that was not entered stay out? A zero would reward a share that is not filled in a falling market.

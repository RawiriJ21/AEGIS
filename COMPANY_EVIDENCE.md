# Dated company evidence, two editions a day, and a long-term card

Batch 5 of the integrations, 28 December 2026. [company_evidence.py](company_evidence.py). It stands on Steps P, F and G. **Invented data only. No news source is connected and nothing is fetched. No signal, score, stop or size reads it.**

```bash
PYTHONPATH=. python3.13 -B company_evidence.py --demo
```

## What is a fact

Each item has a source link, the time when anyone could read it and the time when AEGIS had it. **An edition uses an item only if both times are at or before its cutoff.**

| Kind | Rule |
| --- | --- |
| verified | A primary document, or two different first publishers that agree. The same story repeated is one, and so is one link written in another way. A document belongs to whoever published it first, so an old copy never confirms its publisher's new version. **A report from before a publisher changed its words, or one that repeats the old words, confirms nothing** |
| one report | One publisher, not a primary document |
| disputed | Someone disputes it, two sources give different numbers, its symbol was changed, a report gave up the very words of a filing, or each source changed its words after the other. **Only that claim waits**, and the brief leaves it out if it cannot show the dispute |
| tone | How someone sounds. **Never a fact, however many repeat it** |
| assumed | A guess for a valuation, or what would prove the case wrong |

Two pages at one address that differ only after the `?` count as one witness too. That is the careful side: it can leave a true claim at *one report*, and never makes two of one. If its publisher withdraws a document, its copies under other names go with it, and a later copy cannot bring it back. The withdrawal of a copy takes only that copy. The page shows what was not counted and why. What was withdrawn stays withdrawn when its publisher writes something new. If two sources had one link at the same minute, nobody knows who was first, and they count as one publisher for that claim.

A claim whose symbol was changed is settled by withdrawing it and using a new key. Another company, kind or number under one key is still an error in `claims`. Reports use `usable`: that key is held back whole, the other claims and companies go on, and `warnings` in the edition names the key and the reason. Nothing says whose claim it was. **A withheld key stays so.** Withdraw what was said under it and use new keys. If the verified numbers of one company contradict each other, only its card is left out.

## Editions that don't change

Cutoffs are those of the existing brief: 09:00 New York for the morning, the closing bell for the evening. Both start at the previous close, so either one can be read alone.

- The same inputs give the same edition a year later, whatever was learned since. A digest proves it.
- `Shelf` writes each edition once. A correction appears in the next one, with the old words beside the new.
- `since` shows what became of the statements of an old edition. The edition itself is only read.
- If someone adds evidence with a false earlier time, the edition would come out different, and that is refused.

`to_research` gives facts and events to the existing [offline brief](brief.py), in the form that `research.py` already checks. Tone and guesses stay out of it. In the test, prices, states, reasons and scenario levels of the brief are the same with and without it.

## The long-term card

| Line | Needs |
| --- | --- |
| Free cash flow | Operating cash and capital spending, for the same full year |
| Net debt | Debt and cash, on the same date |
| Dilution | The number of shares, and that of a year earlier. A change of more than half is not called dilution, because a split is likelier. Counts under two symbols are not compared, because they can be two share classes |
| Free cash flow yield, value of a share | The above, and an assumed price or multiple. **Shown as an assumption.** Not for a company with two symbols, since the shares of one class are not the whole company |
| Against holding it | At least one recorded fact or event. None means that nobody looked |
| What would prove it wrong | A result and a limit, written down before |

If one is missing, the card says **not enough evidence** and why. Numbers older than about 18 months count as missing. If the case is proved wrong, the card asks a person to look again. It sells nothing.

## Losses avoided and gains missed

It blocks no trade, so there are none to report today. What it gives up is information. A true claim stays at *one report* until someone confirms it after the change, even if the change was only a better wording. A report that repeats a filing and is then reworded makes the filing *disputed*. A company with two share classes, or one that changed its symbol, shows no yield, and no dilution if its share counts stand under both symbols. A future rule that blocks purchases after bad news or an incomplete card would need its own test, with the gains it gives up.

## Where the idea is from

| Project | Taken | Not taken |
| --- | --- | --- |
| [FinGPT](https://github.com/AI4Finance-Foundation/FinGPT) at `f45ebb2acc`, MIT | Tone is its own thing. **Here it is kept apart from facts and never becomes a number** | Its models, training and price forecasts |
| [AI Berkshire](https://github.com/xbtlin/ai-berkshire) at `00ff2072ca`, MIT | Two independent sources, the other side of the case, and written conditions that end it. Original adaptation | Its prompts, scores and named investors |
| [FinRobot](https://github.com/AI4Finance-Foundation/FinRobot) at `6b1a4f7588`, Apache-2.0 | A company report from filings, with assumptions beside the numbers. Original adaptation | Its agents, its PDF library and its data keys |

No upstream code or text was copied. Already here before: the cutoffs, the brief, the evidence states and the filing reader.

## Limits

- Someone has to enter the evidence. [sec.py](sec.py) reads revenue and income only, so cash flow, debt and shares are not filled in by themselves yet.
- Words are compared letter by letter. A filing that says in other words what a report later gave up stays *verified*. A person has to notice that.
- A report that two publishers copied from a third one looks like two. Whoever enters it must name the first publisher.
- The card compares no companies and knows no sector. For a bank, free cash flow and net debt mean little.
- An assumed price is not a market price. No price source is connected.


## Replaying an earlier brief

Build each research export from the item history at its own cutoff. The research reader displays one statement with several links. In the export, `available_at` means the time the assembled statement became available, using the latest receipt known for that key. The edition keeps the original times for individual sources. Reusing an evening export in the morning can omit an earlier story, so regenerate the morning export from the original records.

- A later withdrawal can change the conclusion even if the surviving source is old.
- A withdrawn page stays withdrawn until its publisher reissues that page. A new article elsewhere cannot restore it. An intervening copy remains excluded.
- Disagreeing accounts at one address produce one disputed link in research. The full evidence record retains both versions.
- A report that changes wording it shared with a filing still puts that filing under review. The engine cannot distinguish a paraphrase from a correction.

Each edition resolves evidence once at the prior close and once at publication. The company pages and cards reuse the same conclusions. No saved edition is rewritten.

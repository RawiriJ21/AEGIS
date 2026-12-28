# Shadow journal: every opportunity, written down first

Research only, with invented data. It places no orders, asks for nothing and is separate from the monthly paper test. It extends
[SHADOW_SETUP.md](SHADOW_SETUP.md), which freezes one batch and calculates its result.

Run `python3.13 -B shadow_journal.py --demo`. The demo uses a temporary folder and keeps nothing.

## What one journal holds

One frozen strategy: its rule, adapter, the checksum of its code, score version, universe rule, longest hold, costs and fill model. Any change needs a new journal.

| Record | When | What it fixes |
| --- | --- | --- |
| `start` | Before the close of the first session | The strategy |
| `session` | After the close, before the next open | One verdict for **every** instrument in the universe, and the facts it was based on |
| `missed` | After the next open | A session nobody decided. It can never be filled in later |
| `results` | One hour after the last close of the longest trade | Entered trades and hypothetical ones, in separate groups |

A verdict is a plan (`enter`, `abstain` or `capacity`), or `no setup`, `not eligible` or `unknown` with a reason. A session without opportunities is still a record.
Each plan holds the score, regime, side, invalidation, target, longest hold and reason. The entry rule and the costs come from the start record.

## How it stays honest

- **The clock decides, not the caller.** The journal stamps the decision itself. Each input needs the exact time it was available, and nothing newer may be used.
- **Nothing can be left out quietly.** Every instrument needs exactly one verdict, every session exactly one record, and anyone who joins or leaves the universe needs a reason.
- **Quick exits get no head start.** Reports stop before the first session that still waits for results. Otherwise early targets would count and slow losses would not.
- **A known result never changes.** Only an unknown one can be completed later, and the first version stays.
- **The decisions can be repeated.** `verify` works every record out again. With the frozen adapter it repeats its choices from the saved facts too.
- **The comparison knows the full list.** M1, M3 and the [opportunity comparison](OPPORTUNITY_VALUE.md) get exactly the frozen candidates.

## Receipts and recovery

Each record leaves a small receipt file, meant for another drive. A shortened, rewritten, deleted or old journal no longer matches them. If the program stops during
a save, `recover` undoes the unfinished part. If it stops just before the receipt, `recover` writes that receipt and marks it `late`. `copy` makes a checked copy.

## What it cannot show

- **A real point in time.** Anyone who holds both the journal and all receipts could make a new pair, with the computer's clock turned back. Only a receipt kept by someone else rules that out. That needs Rawiri's approval.
- **That the facts were true or complete.** It saves their source, time and checksum. A share missing from the source itself is not seen, but its later appearance needs a reason.
- **That a fill was possible.** Fills, costs and borrowing are assumptions.
- **Any profit or probability.** Everything here is invented.

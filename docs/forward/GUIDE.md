# Forward swing: the daily guide

29 December 2026 NZ · Claude · **today it runs on invented data only**. The part for real evenings describes what is built and still locked.

## Try it now

```bash
python3.13 -B forward_run.py --page ~/Desktop/aegis-forward.html
```

It makes the daily page of an invented run, in about 40 seconds, and needs no internet. Open the file in a browser. Delete it when you like.

| Command | What it does |
| --- | --- |
| `python3.13 -B forward_run.py --schedule` | An example with your New Zealand times, as if practice began at the next session. Add a US date for another start |
| `python3.13 -B forward_run.py --readiness` | What is missing before a real start |
| `python3.13 -B forward_run.py --rehearse` | Practice until it passes, then 14 counted sessions, with 250 invented companies in a folder that disappears |

## An evening, once it is switched on

US sessions run at night in New Zealand. The session of Monday can be decided on **Tuesday from 7 pm to 3.30 am** in the NZ summer.

1. **After 7 pm:** the prices and corporate actions are fetched once and saved.
2. **The decision** is saved with a receipt on another drive.
3. **Trades that are over** are calculated twice and saved.
4. **The page** is made. Read the warnings first, then new setups, then open trades.
5. Nothing to do is a normal evening.

There is no command for a real evening yet. It needs the approved connection first, and that is a change of its own.

## From practice to counting

There is no start date. The page of a practice run shows a list, **Ready to count?** When every line has passed, and you have approved it, the counted run can begin at the next session. If a line fails, practice goes on. Nothing is lost, and nothing has to be repeated from the beginning.

## If something goes wrong

| What you see | What it means | What to do |
| --- | --- | --- |
| "is not saved yet" | The evening is still open | Run it before the time shown |
| "was missed" | The opening has passed | Record it as missed, with the reason. It cannot be added later |
| "SPY has no usable price" | No company can be scored | Wait for the source, within the evening. Never type a price |
| "Call recover" | The Mac stopped between the record and its receipt | Recover writes the receipt again and marks it as late |
| "damaged" or "Records were lost" | A file changed or is missing | Stop. Keep everything. Compare with the backup and ask Claude or Thena |
| "Practice has not passed yet" | At least one line is open | Read which one. Go on practising |
| "withheld" | The two calculations differ | The result stays out until the reason is found |
| "contradicted later" | A source changed a price after the result | The result stands. Look at the reason |
| "another experiment" | The code changed after the start | Go back to the frozen version. Never continue with new code |

## Backup

Once a week: a full copy on another drive. AEGIS opens the copy and works everything out again before it counts. Keep the receipts on a drive that is not this Mac. To restore, copy the folder back and check it. A journal that is older than its receipts refuses to go on.

## Reading the page

- **Unknown is not zero.** It means that nobody can say.
- **A fill is assumed.** No order was sent, and none can be.
- **A short profit is a model.** Nobody checked whether the share could be borrowed.
- **Before 100 closed trades the averages say almost nothing.**

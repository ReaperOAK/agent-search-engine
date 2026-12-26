# Benchmark runs

We have **50 practice runs and 1 final**, shared by team name and IP address. Only the lead (A) starts runs. The service also allows 3 submissions a minute and 10 an hour.

Ask for a run in the team chat once your fix is merged. Before each run:

1. `main` is green and pulled.
2. We know what changed since the last run.
3. No engine is running on port 8787, because the runner starts its own.

After each run, A adds a row, posts the failure reasons, and shares what the grader sent.

| # | Time (IST) | Commit | Solved | Median tokens | What changed | Failed tasks and reasons |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 26 Dec, 15:12 | 86ccc98 | 12 of 40 | 11,235 | First version | 28 failed: 19 `missing_fact`, 3 `wrong_order`, 2 `too_much_text`, 2 `wrong_value`, 1 `wrong_text`, 1 `wrong_source` |
| 2 | 26 Dec, 16:49 | ed3a6b5 | 21 of 40 | 2,078 | The best passages of a page come first; release, reference and official sources | 19 failed: 7 `no_reply`, 5 `missing_fact`, 4 `too_much_text`, 1 `wrong_value`, 1 `wrong_order`, 1 `wrong_source` |

## What we learned

**Run 1.** On web pages the grader opens only the first slice of each outline. Our answer was often in the second or third.

**Run 2.** The seven `no_reply` tasks never reached our server. The run took 7 minutes, and the last tasks were cut off when it ended. Our calls were slow because the grader plays several tasks at once: half of all `/inspect` calls took over 7 seconds. We now parse pages in worker processes and use each parsed page twice.

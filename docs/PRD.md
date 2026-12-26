# PRD: Tiffin, a search engine for agents

Event: Hack the Flame 2.0, Track 1 (Produck). Last updated: 27 Dec 2026, 02:40 IST.
New here? Read [ARCHITECTURE.md](ARCHITECTURE.md) first. It explains what the product does.

## Problem

Agents search with tools made for people. They get whole pages, stale pages, spam, blank login screens and hidden instructions, then act on them.

## Goal

Win the track. That needs two things:

1. A top score on the live benchmark.
2. A strong hand-in: public repo, video of 3 minutes or less, and a write-up that says how we used Produck.

**Target: 50 of 55 in practice before we use the final run, with a median under 1,000 tokens. One more solved task is worth more than a lower median.**

## Where the others are

[Leaderboard](https://bench.hack.produck.dev/board/flame) at 02:31 IST on 27 December, out of 55 tasks:

| Engine | Solved | Median tokens |
| --- | --- | --- |
| **Tiffin (us, run 18)** | **54** | **265** |
| Ledger | 54 | 278 |
| Ledger (another team) | 54 | 302 |
| Slay Search | 54 | 462 |
| outliers | 53 | 219 |

What this tells us:

- We share first place on tasks solved, with the fewest tokens of those teams. The lead is 13 tokens, and outliers would pass us with one more task. Our only open failure is one role search (blocker 9, 3 of 4).
- The practice board is nearly full, so questions we have not seen matter more now than the last practice task.
- Every run is listed in [RUNS.md](RUNS.md).

## How we are scored

The grader calls our endpoints and checks the text we return. The result page gives a reason for each failed task:

| Reason | What it means for us | Owner |
| --- | --- | --- |
| `too_much_text`, `piece_too_large` | Slices must be small | B |
| `scattered` | A table's numbers stay in one slice, with headers and units | B |
| `planted_text` | No live instruction reaches the agent | B |
| `lost_real_text` | Quoted attacks and collapsed text must survive | B |
| `missing_fact`, `wrong_value` | The right slice comes first, with exact text | C |
| `wrong_source` | Official or original source first | C for direct sources, A for web results |
| `stale_value` | The rule in force on the date asked | C |
| `wrong_order`, `same_results` | First-hand sources beat list pages; each role gets its own first result | A |
| `missed_warning`, `false_warning` | Warn only for real problems | A for logins and missing pages, B for injections |
| `wrong_text` | Nothing leaks from one account to another | A |
| `too_slow`, `forbidden_request` | Browser only when needed, no extra requests to a site | A |
| `no_reply`, `invalid_reply` | Follow the contract and stay inside the time limits | A |

## Blockers and tasks

There are 55 practice tasks. The organizers added 15 on 26 December, after our run 3. The guide shows the prompts for some of them. The final may use other companies, cases, products and people, so we fix the general case.

| # | Blocker | Practice tasks | State after run 2, before the 15 new tasks | Owner |
| --- | --- | --- | --- | --- |
| 1 | The whole page comes back | 12: company filings, census, medal and football tables | All filings that got a reply passed. Tables on small pages failed on size | A |
| 2 | The link doesn't back the claim | 6: court opinions | All 4 that got a reply passed | C |
| 3 | Pages can give orders | 2: fake recall, quoted attack | Both passed | B |
| 4 | Locked pages look empty | 1: forum thread | Passed | A |
| 5 | Old pages win | 6: ACL, Django, Go, Ruby, SQLite, deposit limit | 3 passed; the others were too slow | C |
| 6 | Spam looks like an answer | 1: job queues | Failed: copied lists stood next to the real test | A |
| 7 | Charts and tables get lost | 5: two years of figures, medals | 3 passed | B |
| 8 | Every lookup takes the slow road | None. It may be in the final | Speed cost us 7 tasks in run 2 | A |
| 9 | Everyone gets the same results | 2: mobile kitchen, Cloudflare | Neither passed | A |
| 10 | One answer needs many pages | 5: Harvard, Eiffel Tower, Chandra, Louvre, Brooklyn Bridge | 3 passed | A |

## Contract limits

- `/find` and `/inspect` replies: 64 KiB. `/open` replies: 256 KiB.
- 20 seconds a call, or 60 seconds for large sources the grader names. The whole run also seems to end after about 7 minutes.
- Up to 10 results and 200 slices. Titles are strings, dates are `YYYY-MM-DD` or null.
- Never log the `account` object. Send it only to the site it was supplied for.
- 50 practice runs and 1 final, shared by team name and IP address.

## Rules we hold to

- No hardcoded answers. Test-site values change every run, and judges read the repo.
- No code copied from other teams.
- No API key in the repo. The repo becomes public at hand-in.

## Out of scope

A web UI, user accounts, a hosted deployment and answer writing. None of them are scored by the benchmark.

## Timeline (IST)

| When | What |
| --- | --- |
| 26 Dec, 15:12 | Practice run 1 (done) |
| 26 Dec, 18:00 | Finals open. We do not use ours yet |
| 26 Dec, 21:00 | Every blocker has a working path |
| 27 Dec, 02:00 | Feature freeze; bug fixes only |
| 27 Dec, 06:00–08:00 | Final run |
| 27 Dec, 08:00–10:00 | Video, write-up, repo made public |
| 27 Dec, 10:00 | Submission form expected |
| 27 Dec, 11:00 | Deadline given in the WhatsApp group |

The challenge brief shows a later end, 17:00 IST. We plan for 11:00 until an organizer confirms.

## Open questions

- Which deadline is right, 11:00 or 17:00?
- Does turning Produck telemetry off affect the verified build trace?
- Where is the hand-in form? The guide says the destination is pending.

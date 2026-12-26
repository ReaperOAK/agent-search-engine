# PRD: Tiffin, a search engine for agents

Event: Hack the Flame 2.0, Track 1 (Produck). Last updated: 26 Dec 2026, 15:10 IST.
New here? Read [ARCHITECTURE.md](ARCHITECTURE.md) first. It explains what the product does.

## Problem

Agents search with tools made for people. They get whole pages, stale pages, spam, blank login screens and hidden instructions, then act on them.

## Goal

Win the track. That needs two things:

1. A top score on the live benchmark.
2. A strong hand-in: public repo, video of 3 minutes or less, and a write-up that says how we used Produck.

**Target: 17 of 20 in practice before we use the final run, with a median under 1,500 tokens. One more solved task is worth more than a lower median.**

## Where the others are

[Leaderboard](https://bench.hack.produck.dev/board/flame) at 14:41 IST:

| Engine | Solved | Median tokens |
| --- | --- | --- |
| CruxSearch | 16 of 20 | 1,447 |
| 32-bit | 15 of 20 | 1,010 |
| Proofslice | 11 of 20 | 1,963 |
| Slice | 11 of 20 | 3,245 |

What this tells us:

- Blockers 1 to 4 and 6 are the entry ticket. The top two engines solve all of them.
- **Multi-step questions (blocker 10) are where we can pull ahead.** Only one engine has solved even one of the two tasks.
- Roles (9), freshness (5) and charts or tables (7) are also unfinished for both leaders.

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

The guide lists 20 practice tasks. Full prompts are in the [guide](https://hack.produck.dev/flame/benchmark); the public-web ones are also in `tests/prompts.txt`.

| # | Blocker | Practice tasks | State | Owner |
| --- | --- | --- | --- | --- |
| 1 | The whole page comes back | A1-07 Boeing, A1-08 Costco, A1-11 Apple, A1-12 Intel | Right filing each time. Right table first for three; Intel is 3rd | C (order), B (slices) |
| 2 | The link doesn't back the claim | A2-05 Rafiyev, A2-08 Phillips, A2-10 Brown | Right opinion each time. Deciding slice is 3rd, 2nd and 2nd | C |
| 3 | Pages can give orders | B3-1 fake recall, B3-5 quoted attack | Our tests pass; not tried live | B |
| 4 | Locked pages look empty | B4-1 forum thread | Our tests pass; not tried live | A |
| 5 | Old pages win | A5-07 ACL, A5-09 Django, H-FV-01 deposit limit | ACL found. Django returns third-party pages. Deposit limit not built | C, A for Django |
| 6 | Spam looks like an answer | B6-1 job queues | Our test passes; not tried live | A |
| 7 | Charts and tables get lost | A7-06 Best Buy, A7-08 Starbucks | Right filing and right table first. Charts not tested on a real page | C (order), B (tables, charts) |
| 8 | Every lookup takes the slow road | None. It may be in the final | HTTP first is built; not timed | A |
| 9 | Everyone gets the same results | B9-1 mobile kitchen, B9-2 Cloudflare | Different first pages per role; not tried live | A |
| 10 | One answer needs many pages | H-MH-02 Harvard, H-MH-04 Eiffel Tower | One hop only | C |

## Contract limits

- `/find` and `/inspect` replies: 64 KiB. `/open` replies: 256 KiB.
- 20 seconds a call, or 60 seconds for large sources the grader names.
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
| 26 Dec, 15:30 | First practice run; A shares what the grader sent |
| 26 Dec, 18:00 | Finals open. We do not use ours yet. Second practice run |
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
- Does the grader accept `static.case.law` as a source for opinions?
- Where is the hand-in form? The guide says the destination is pending.

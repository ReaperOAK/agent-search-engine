# PRD: Search engine for agents

Event: Hack the Flame 2.0, Track 1 (Produck). Last updated: 26 Dec 2026, 14:45 IST.

## Problem

Agents search with tools made for people. They get whole pages, stale pages, spam, blank login screens and hidden instructions, then act on them.

## Goal

Win the track. That needs two things:

1. A top score on the live benchmark.
2. A strong hand-in: public repo, video of 3 minutes or less, and a write-up that says how we used Produck.

Target: at least 12 of 14 in practice before we use the final run. At 14:15 the leader had 11 of 14.

## How we are scored

The grader calls our three endpoints and checks the text we return. We never write an answer. The benchmark's result page gives one reason for each failed task:

| Reason | What it means for us | Owner |
| --- | --- | --- |
| `too_much_text`, `piece_too_large` | Slices must be small | B |
| `scattered` | A table's numbers stay in one slice, with headers and units | B |
| `planted_text` | No live instruction reaches the agent | B |
| `lost_real_text` | Quoted attacks and collapsed text must survive | B |
| `wrong_source`, `missing_fact`, `wrong_value` | Primary source first, exact text | C |
| `stale_value` | The rule in force on the date asked | C |
| `wrong_order`, `same_results` | First-hand sources beat list pages; each role gets its own first result | A |
| `missed_warning`, `false_warning` | Warn only for real login walls and missing pages | A |
| `wrong_text` | Nothing leaks from one account to another | A |
| `too_slow`, `forbidden_request` | Browser only when needed, no extra requests to a site | A |
| `no_reply`, `invalid_reply` | Follow the contract and stay inside the time limits | A |

## Blockers

| # | Blocker | Practice tasks | State of the baseline | Owner |
| --- | --- | --- | --- | --- |
| 1 | The whole page comes back | A1-07, A1-08 | Works locally | B |
| 2 | The link doesn't back the claim | A2-05, A2-08 | Finds the opinion, slice choice unproven | C |
| 3 | Pages can give orders | B3-1, B3-5 | Unit tests pass, not tried live | B |
| 4 | Locked pages look empty | B4-1 | Unit tests pass, not tried live | A |
| 5 | Old pages win | A5-07, H-FV-01 | ACL found; law with amendments not built | C |
| 6 | Spam looks like an answer | B6-1 | Unit test passes, not tried live | A |
| 7 | Charts and tables get lost | A7-06 | Right filing, wrong table first | B |
| 8 | Every lookup takes the slow road | None, so expect it in the final | HTTP first is built, not timed | A |
| 9 | Everyone gets the same results | B9-1, B9-2 | B9-2 works locally | A |
| 10 | One answer needs many pages | H-MH-02 | Not tried | C |

## Contract limits

- `/find` and `/inspect` replies: 64 KiB. `/open` replies: 256 KiB.
- 20 seconds a call, or 60 seconds for large sources the grader names.
- Up to 10 results and 200 slices. Titles are strings, dates are `YYYY-MM-DD` or null.
- Never log the `account` object. Send it only to the site it was supplied for.

## Rules we hold to

- No hardcoded answers. Test-site values change every run, and judges read the repo.
- No code copied from other teams.
- No API key in the repo. The repo becomes public at hand-in.

## Out of scope

A web UI, user accounts, a hosted deployment and answer writing. None of them are scored by the benchmark.

## Timeline (IST)

| When | What |
| --- | --- |
| 26 Dec, 15:30 | First practice run, logs shared |
| 26 Dec, 18:00 | Finals open. We do not use ours yet |
| 26 Dec, 21:00 | All 10 blockers have a working path |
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

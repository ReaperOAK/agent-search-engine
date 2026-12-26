# Tiffin: a search engine for agents

Team DHAKKANS: Owais Ahmed Khan, Rahul Singh, Sonia Rawat. Hack the Flame 2.0, Search for Agents.

## The problem

Search was built for people, who skim. An agent reads everything it is given. It pays for every token, believes the page, and follows text that was planted for it. Give it a 40,000-token filing and it gets slow, expensive and sometimes wrong.

## What we built

Tiffin is a small local server with three calls. A tiffin is a packed lunch: you get the portion, not the kitchen.

- **`/find`** returns at most three pages, each with a date, a trust score and a reason. It goes to the source itself when there is one: SEC filings, court opinions, conference proceedings, release notes, internet standards, the Nobel Foundation, or the maker's own site. A role such as "finance" or "security" changes which page comes first.
- **`/inspect`** returns a short outline. The first entry holds the few sentences or table rows that answer the question. It also warns about logins, missing pages, replaced pages and planted instructions.
- **`/open`** returns that piece word for word, with table headers and units kept.

Tiffin never writes an answer. A small ranking model runs on the laptop's processor, page text never reaches a language model, and removed instructions are reported as a warning.

## What surprised us

1. **Finding the page was half the work.** In run 1 we solved 12 of 40 tasks, and 19 of the 28 failures were a missing fact. The answer was often on the page, but in our second or third piece, and the grader opened only the first. Putting the answering sentences first cut the median from 11,235 to 2,078 tokens in one run.
2. **More sources can make a result worse.** Copies and retellings next to an official page appeared to cost us tasks. When we find the source itself, we now leave the copies out. When a question names its source exactly, we return that one page, which cut the median from 756 to 545 tokens.
3. **Speed decides correctness.** Seven tasks in run 2 failed because time ran out before they reached our server. Reading pages in worker processes cut the run from 7 minutes to 2.5.

## How we used Produck

_To be written from the real build trace. Nothing is claimed here until it has happened._

## Score

| Run | Solved | Median tokens |
| --- | --- | --- |
| 1 | 12 of 40 | 11,235 |
| 2 | 21 of 40 | 2,078 |
| 3 | 33 of 40 | 1,221 |
| 4 | 44 of 55 | 1,184 |
| 5 | 48 of 55 | 1,312 |
| 6 | 51 of 55 | 756 |
| 8 | 52 of 55 | 728 |
| 10 | 54 of 55 | 756 |
| 14 | 54 of 55 | 545 |
| 15 | 54 of 55 | 534 |

These are practice runs. The final score goes here after the final run. [RUNS.md](RUNS.md) lists what failed each time and why.

## Known limits

Results depend on web search and on the sources being reachable. A slow official site can still be missed. Court opinions come from the Caselaw Access Project, which ends in 2019. Later Supreme Court opinions come from Cornell's Legal Information Institute, and later opinions of lower courts depend on web search.

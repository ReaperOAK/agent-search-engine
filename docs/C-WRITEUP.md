# Tiffin: a search engine for agents

Team DHAKKANS: Owais Ahmed Khan, Rahul Singh, Sonia Rawat. Hack the Flame 2.0, Search for Agents.

## The problem

Search was built for people, who skim. An agent reads everything it is given. It pays for every token, believes the page, and follows text that was planted for it. Give it a 40,000-token filing and it gets slow, expensive and sometimes wrong.

## What we built

Tiffin is a small local server with three calls. A tiffin is a packed lunch: you get the portion, not the kitchen.

- **`/find`** returns at most three pages, each with a date, a trust score and a reason. When the question names its source, it returns that one page. It goes to the source itself when there is one: SEC filings, court opinions, conference proceedings, release notes, internet standards, the Nobel Foundation, or the maker's own site. A role such as "finance" or "security" changes which page comes first.
- **`/inspect`** returns a short outline. The first entry holds the few sentences or table rows that answer the question. It also warns about logins, missing pages, replaced pages and planted instructions.
- **`/open`** returns that piece in the page's own words, with table headers and units kept. Links and section references that lead nowhere are left out.

Tiffin never writes an answer. A small ranking model runs on the laptop's processor, page text never reaches a language model, and removed instructions are reported as a warning.

## What surprised us

1. **Finding the page was half the work.** In run 1 we solved 12 of 40 tasks, and 19 of the 28 failures were a missing fact. The answer was often on the page, but in our second or third piece, and the grader opened only the first. Putting the answering sentences first cut the median from 11,235 to 2,078 tokens in one run.
2. **More sources can make a result worse.** Copies and retellings next to an official page appeared to cost us tasks. When we find the source itself, we now leave the copies out. When a question names its source exactly, we return that one page, which cut the median from 756 to 545 tokens.
3. **Speed decides correctness.** Seven tasks in run 2 failed because time ran out before they reached our server. Reading pages in worker processes cut the run from 7 minutes to 2.5.
4. **Short is easy, short and complete is not.** In run 16 we halved the tokens and lost eight tasks, because brief pieces held half sentences and page furniture. After we fixed how sentences are cut and what counts as text, run 18 had all eight back at 265 tokens. Later we removed the spaces from tables to save a little more, and lost tasks at once, because two cells then read as one word. Careful cuts brought the median to 132 tokens with every practice task kept, and then the final showed what they had cost.
5. **A good practice score is not a good engine.** We solved 54 of 55 practice tasks and 23 of 51 hidden ones. We kept shortening replies while the practice score stayed the same, and took that as proof that nothing was lost.

## How we used Produck

Questions such as "the newest Java LTS release on this date" need the official announcement, and every product publishes it in its own way. That is the same kind of work again and again, so it was the right work to save.

| Session | What Produck did | Result |
| --- | --- | --- |
| 1 | We searched for a workflow first and found none that fits. After the work was reviewed, we saved it as `add-official-release-source`: show the miss, check the official address, find the general cause, write a failing test, make the smallest fix, run every test, check live on two dates | PHP 8.4, Node.js LTS, .NET and Laravel, [pull request 2](https://github.com/ReaperOAK/agent-search-engine/pull/2) |
| 2, new, with none of our earlier conversation | It found the saved workflow and followed it | Java, Angular and TypeScript in 7 minutes, [pull request 4](https://github.com/ReaperOAK/agent-search-engine/pull/4) |
| 3, new again | It found the workflow and followed it for seven products. The live check on two dates caught an error that the tests had missed | Swift, MySQL, Redis, Ubuntu, Debian, WordPress and Symfony in 17 minutes, [pull request 5](https://github.com/ReaperOAK/agent-search-engine/pull/5) |

What the reuse gave us: the second session checked addresses before it wrote code, and looked for the general cause before it added a product. That turned "Angular 19 is missing" into a fix for every project that changed how it writes its tags.

**Does the saved workflow beat a cold start?** We gave the same job, adding Fedora, FreeBSD and Blender, to two new sessions on the same commit. One had the saved workflow and one did not. We had fixed eight check questions before either began, and the engine answered none of them at that point.

| | With the saved workflow | Without |
| --- | --- | --- |
| Check questions right | 8 of 8 | 8 of 8 |
| Existing tests | all 280 pass | all 280 pass |
| Time | 5.7 minutes | 6.7 minutes |
| Turns | 58 | 55 |
| Cost | $2.07 | $1.78 |

The replay was a minute faster and cost 29 cents more, with the same quality. This is one pair, so it is a hint and not proof. The cold session was also not fully cold: our repository already holds the tests and notes that earlier sessions left. Later we took Blender out again, because its site asks AI agents to stay away.

What did not work: the workflow said an address that answers 200 is good, but one site answers 200 for versions that do not exist. Three causes it listed were already fixed. We tried to save an improved version from session 2, and Produck refused because it judged the session to hold sensitive content. We did not work around that. Its status is still "unverified", because its checks ask the agent for evidence and do not run by themselves.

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
| 16 | 46 of 55 | 271 |
| 17 | 52 of 55 | 246 |
| 18 | 54 of 55 | 265 |
| 19 | 53 of 55 | 264 |
| 20 | 54 of 55 | 265 |
| 24 | 54 of 55 | 202 |
| 25 | 50 of 55 | 177 |
| 26 | 54 of 55 | 175 |
| 28 | 54 of 55 | 153 |
| 30 | 54 of 55 | 146 |
| 33 | 54 of 55 | 135 |
| 34 | 54 of 55 | 134 |
| 37 | 54 of 55 | 132 |
| **Final, 51 hidden tasks** | **23 of 51** | **769** |
| 38, after the final | 54 of 55 | 394 |

All rows but the final are practice runs. The final used tasks we had never seen, and we solved fewer than half of them. The engine had learned the practice set too well: replies cut to one passage, and a list of official sites that covers what the practice tasks needed. [RUNS.md](RUNS.md) lists what failed each time and why.

The practice set does not show what happens with other questions, so we wrote 56 of our own about companies, court cases, standards and products that are not in it. The engine answered 42 of them at first. We fixed what those questions showed us, so 42 is the honest measure of a first try. Later we wrote 56 more that no fix had seen, and the engine answered 50 at the first try. In our latest check it answers 55 of the first set and 54 of the second. The final shows that these questions were too close to the practice tasks to be a fair test.

**What we changed after the final.** A cited opinion now gets several passages and not one. A question about a program's manual now leads to the program's own site, which we find through its encyclopedia page and not through a list. We tested this on 30 new questions that we did not look at while we worked. The engine of the final answers 18 of them and the new one 21. Among the 12 court opinions in that set it went from 3 to 6, so this is better and not yet good. The replies are longer: the practice median rose from 132 to 394 tokens with the same 54 tasks solved. The final score above is from before these changes.

## Known limits

Results depend on web search and on the sources being reachable. A slow official site can still be missed. Court opinions come from the Caselaw Access Project, which ends in 2019. Later Supreme Court opinions come from Cornell's Legal Information Institute, and later opinions of lower courts depend on web search.

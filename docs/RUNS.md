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
| 3 | 26 Dec, 17:20 | c91d960 | 33 of 40 | 1,221 | Worker processes, shorter replies, the subject's own article first, no copied lists | 7 failed: 3 `same_results`, 2 `too_much_text`, 1 `missing_fact`, 1 `wrong_source` |
| 4 | 26 Dec, 17:46 | 11c8465 | 44 of 55 | 1,184 | The thing's page and the person's page lead different steps; Sonia's court opinion ranking | 11 failed: 10 `missing_fact`, 1 `wrong_source` |
| 5 | 26 Dec, 18:10 | 0a0f2ec | 48 of 55 | 1,312 | Laureates, Python proposals and official sites found directly; reference pages first for role searches | 7 failed: 5 `missing_fact`, 2 `wrong_source` |
| 6 | 26 Dec, 18:32 | 838de80 | 51 of 55 | 756 | Each page's own address, no copies next to the source, short fact boxes kept whole | 4 failed: 3 `missing_fact`, 1 `wrong_source` |
| 7 | 26 Dec, 19:05 | 3f70bc5 | 49 of 55 | 699 | Sentences that answer, one copy of each page, slow official sites kept | 6 failed: 3 `wrong_source`, 2 `wrong_order`, 1 `missing_fact` |
| 8 | 26 Dec, 19:16 | f699aa8 | 52 of 55 | 728 | The version asked for wins, a page beats its text copy, the plain fact leads | 3 failed: 2 `missing_fact`, 1 `wrong_source` |
| 9 | 26 Dec, 19:27 | f8298a4 | 53 of 55 | 756 | The role that ranked a page best stays with it, only the laureates asked for | 2 failed: 2 `missing_fact` |
| 10 | 26 Dec, 19:39 | 75a40fa | 54 of 55 | 756 | Each piece names its page, more products in the release source (pull request 2) | 1 failed: 1 `missing_fact` |
| 11 | 26 Dec, 20:33 | 095bd6f | 53 of 55 | 761 | Report periods, recent Supreme Court opinions, statement tables, founding years, more product sites | 2 failed: 1 `missing_fact`, 1 `wrong_order` |
| 12 | 26 Dec, 20:43 | test switch, not committed | 52 of 55 | 761 | Experiment: a much longer first piece for role searches | 3 failed: 3 `missing_fact` |
| 13 | 26 Dec, 20:47 | test switch, not committed | 53 of 55 | 764 | Experiment: a somewhat longer first piece for role searches | 2 failed: 1 `missing_fact`, 1 `wrong_source` |
| 14 | 26 Dec, 21:02 | 50b5a10 | 54 of 55 | 545 | Only the exact source when a question names it by number, date or registry | 1 failed: 1 `missing_fact` |
| 15 | 26 Dec, 21:36 | de82bbb | 54 of 55 | 534 | Shorter piece ids and outlines, Java, Angular and TypeScript releases, the demo page | 1 failed: 1 `missing_fact` |
| 16 | 27 Dec, 00:25 | 5ec1fd0 | 46 of 55 | 271 | A page that is the only source returns a brief piece; one page when its table settles the question | 9 failed: 9 `missing_fact` |
| 17 | 27 Dec, 01:35 | b59c5b3 | 52 of 55 | 246 | Whole sentences, whole entries for a named setting, a second passage that covers what the first leaves open | 3 failed: 3 `missing_fact` |
| 18 | 27 Dec, 02:27 | 9271b09 | 54 of 55 | 265 | Trails and contents lists dropped, a larger budget for standards than for cited cases, public PDFs kept for half a day | 1 failed: 1 `missing_fact` |
| 19 | 27 Dec, 03:00 | aaba52d | 53 of 55 | 264 | Filings of companies that were bought or renamed, shorter pieces for cited cases | 2 failed: 2 `missing_fact` |
| 20 | 27 Dec, 03:12 | 37d0ed6 | 54 of 55 | 265 | Index files of the direct sources kept for half a day | 1 failed: 1 `missing_fact` |
| 21 | 27 Dec, 03:50 | 80e4e97 | 54 of 55 | 265 | Security roles look for encryption at rest; products rank before their named variants | 1 failed: 1 `missing_fact` |
| 22 | 27 Dec, 04:11 | 919b73c | 53 of 55 | 201 | No empty columns, no near-miss rows, no repeats once the question is covered | 2 failed: 2 `missing_fact` |
| 23 | 27 Dec, 04:22 | 9456b79 | 53 of 55 | 201 | A lower limit for weak passages | 2 failed: 2 `missing_fact` |
| 24 | 27 Dec, 04:35 | 10625c9 | 54 of 55 | 202 | When a passage does not fit, a smaller one gets its place | 1 failed: 1 `missing_fact` |
| 25 | 27 Dec, 04:55 | 626ee01 | 50 of 55 | 177 | Tables without any padding, no page title on a sole source | 5 failed: 5 `missing_fact` |
| 26 | 27 Dec, 05:19 | 9b66ef3 | 54 of 55 | 175 | Spaces between table cells and the page title are back | 1 failed: 1 `missing_fact` |
| 27 | 27 Dec, 05:29 | 7de9fd5 | 53 of 55 | 162 | One passage for a cited case when it clearly leads; title words name no table row | 2 failed: 2 `missing_fact` |
| 28 | 27 Dec, 05:39 | 4a45150 | 54 of 55 | 153 | The row with the years counts as column names; busy sites are asked again | 1 failed: 1 `missing_fact` |
| 29 | 27 Dec, 05:48 | 8484784 | 54 of 55 | 148 | Only the named columns of a wide table | 1 failed: 1 `missing_fact` |
| 30 | 27 Dec, 06:00 | e6b5f7a | 54 of 55 | 146 | One shared check for orders in shortened text | 1 failed: 1 `missing_fact` |
| 31 | 27 Dec, 06:06 | ac3c538 | 53 of 55 | 136 | No caption that the column names repeat | 2 failed: 2 `missing_fact` |
| 32 | 27 Dec, 06:16 | 8ca10db | 53 of 55 | 136 | Experiment: the last place goes to a second publisher | 2 failed: 2 `missing_fact` |
| 33 | 27 Dec, 06:33 | 7f30f8f | 54 of 55 | 135 | A document of which we only read a snippet ranks a little lower; no label on a choice of one | 1 failed: 1 `missing_fact` |
| 34 | 27 Dec, 06:41 | 2f0008f | 54 of 55 | 134 | A page title is recognised by its acronym | 1 failed: 1 `missing_fact` |
| 35 | 27 Dec, 07:02 | 316f268 | 54 of 55 | 134 | Long headings are not cut mid-word; a section number only when asked | 1 failed: 1 `missing_fact` |
| 36 | 27 Dec, 07:09 | first version of c02fa60 | 54 of 55 | 133 | Shorter slice IDs when the question names the page | 1 failed: 1 `missing_fact` |
| 37 | 27 Dec, 07:13 | c02fa60 | 54 of 55 | 132 | The elision mark stands in front of the sentence it introduces | 1 failed: 1 `missing_fact` |
| **Final** | 27 Dec, 07:17 | c02fa60 | **23 of 51** | **769** | Same commit as run 37, on hidden tasks | 28 failed; the final gives no reasons |
| 38 | 27 Dec, 09:17 | 120223f | 54 of 55 | 394 | After the final: fuller replies for cited cases, a program's own site for questions about its manual, Fedora and FreeBSD releases | 1 failed: 1 `missing_fact` |
| 39 | 27 Dec, 09:38 | c02fa60 | 54 of 55 | 132 | No change: the version that played the final, once more | 1 failed: 1 `missing_fact` |

## What we learned

**The final.** We expected the practice tasks again. The final had 51 other tasks, and we solved 23. Nothing broke: every call was answered, and no search came back empty. The engine had learned the practice set too well. From the request log we see these causes, without the grader's reasons to confirm them:

- **Too brief.** On practice tasks, one passage of a cited opinion was enough. On a new opinion, the one passage we returned was a hypothetical and not the holding. Runs 27 to 37 saved 40 tokens a task and removed the second passage that would have covered this.
- **Official sites we did not know.** Several well-known projects are missing from our list, so blogs came first. We had added sites when a practice question or one of our own needed them.
- **Questions in several steps.** Each step must name the right person or flight before the next one can work, and one wrong page loses the task.
- **The invented test sites** ask for more kinds of judgement than the few in the practice set.

Filings and reference tables still look right in the log. Our own 112 questions did not warn us, because we wrote them in the style of the practice tasks. If we started again, we would keep a set of questions written by somebody else, never tune on it, and stop cutting tokens when it drops.

**After the final.** We repaired the first two causes and measured the repair on new questions. We wrote 34 questions on court opinions, program manuals and releases and used them to find the faults. Then we wrote 30 more and ran them for the first time when the work was done.

| Questions | Engine of the final | Engine after the repair |
| --- | --- | --- |
| 34 used for the repair | 22 | 30 |
| 30 kept apart | 18 | 21 |
| The 12 court opinions among those 30 | 3 | 6 |
| Answer in the first result, of those 30 | 10 | 16 |

The set we kept apart shows the real gain, and it is smaller. Half of its court opinions still fail. Longer replies cost tokens: run 38 has the same 54 tasks as run 37, at a median of 394 instead of 132. We think that is the right trade, and we did not play the final again, because each team has one. The leaderboard shows the latest of our runs with 54 tasks, so for run 39 we ran the version of the final again. The board therefore shows that version, in practice and in the final. The code on `main` is the newer one, with the 394 tokens of run 38. Results depend on live web search, so a question or two can change from one check to the next.

**Run 1.** On web pages the grader opens only the first slice of each outline. Our answer was often in the second or third.

**Run 2.** The seven `no_reply` tasks never reached our server. The run took 7 minutes, and the last tasks were cut off when it ended. Our calls were slow because the grader plays several tasks at once: half of all `/inspect` calls took over 7 seconds. We now parse pages in worker processes and use each parsed page twice.

**Run 3.** The run took 2.5 minutes, and nothing timed out. `same_results` came from multi-step questions: the results for "who is it named after" and "when was that person born" started with the same page. The first now leads with the thing and the second with the person.

**Run 4.** Nine of the eleven failures were new tasks. Searches with a role put the product under words such as "launch review", so we now search the maker's own site for the product and the role.

**Run 5.** All 42 tasks outside blockers 9 and 10 passed. The remaining failures had three causes:

- We returned old or campaign addresses of a page. The grader did not seem to accept them, although the text was right. We now return the address the page gives for itself.
- We listed third-party copies next to an official source. Both `wrong_source` tasks had this, and the similar task that passed did not. When the source itself is found, we now leave copies out. This also cut the local median from 1,502 to 941 tokens.
- We cut short fact boxes in half and lost the year of a prize. Short boxes are now returned whole.

**Run 6.** This run took 6.4 minutes because other work ran on the same laptop. Run nothing else during a run. The four failures and what we changed for run 7:

- We cut the sentence that answered, such as the one that says you can bring your own key. More answer patterns now protect such sentences.
- We never showed a small table with the memory each size needs. Small tables now come whole.
- The bridge's own site took longer than our 5-second limit. A slow official page is now ranked by its search excerpt, and its download finishes in the background for the next call.
- A page about another winner of the same prize stood next to the right one. It is now left out.

**Run 7.** Two tasks that passed before now failed. Both came from the new rule that keeps one copy of each page:

- The question named version 18 of a product. We merged the page for version 18 into the page for the current version. The version in the question now decides.
- The plain-text copy of a page took the place of the page itself. The page now wins.

Two older tasks moved from `missing_fact` to `wrong_source` or `wrong_order`, so the grader now finds the facts. For run 8, the page that is about the thing asked comes before a page that only mentions it, a page we could not read in time no longer comes first, and a laureate's biography is offered next to the facts page.

**Run 8.** The bridge task and the Cloud Run task passed for the first time. One task broke: `/inspect` is not told who is asking, so the server remembers the role from `/find`. Finance ranked the price page first and engineering ranked it second, and the later search overwrote the earlier one. The page now keeps the role that ranked it best.

**Run 9.** Removing pages about other people changed the laureate task from `wrong_source` to `missing_fact`. The page title says "Sir Howard Florey" and the text says "Sir Howard Walter Florey". Our piece did not include the title.

**Run 10.** A piece now starts with the page's title when the text does not contain it, and the laureate task passed. The last failure is one role search about AWS Lambda. As far as we can see, the three pages are right and the three facts are in the text we return, so we do not know yet which wording the grader wants.

**Run 11.** Between runs 10 and 11 we wrote 56 questions of our own, on companies, court cases, standards and products that are not in the practice set. The engine answered 42 of them. After general fixes it answers 55. The run itself lost one task: a new pattern for time limits also changed the order of the Cloud Run pages. The pattern now only chooses lines within a page. We also found that Windows halves the speed of a program whose window is not in front, so the server now asks for full speed.

**Runs 12 and 13.** Two experiments on the AWS Lambda task. With almost the whole text of the three right pages in the first piece, it still failed with `missing_fact`, and the three other teams with 54 also have one failure in that group. We stopped working on it. The runs also showed that the grader does not open a first piece that is too long: it opened one of about 1,170 tokens and skipped one of about 1,610.

**Run 14.** When a question names its source exactly, such as an RFC number, a report date or a registry, we now return that one page and no neighbours. The median fell from 756 to 545 tokens and no task was lost.

**Run 15.** The same score a second time, on code with many small changes. Our own 56 questions now all pass. We also sent 78 questions, 10 at a time: nothing failed, the slowest `/find` took 12.7 seconds of the 20 allowed, and no browser was left open. We looked at the Lambda task once more. The three facts stand in plain words in the pieces the grader opened, and the pricing page reads the same with and without a browser, so we leave it.

**Run 16.** We halved the tokens and lost eight tasks. When a page is the only source we return, the piece may be brief. But a line break in a page's source counted as the end of a sentence, so many brief pieces held half a sentence. Our own checks had passed, because they looked for fewer facts than the grader does. We now read a source line break as a space, and our checks ask for every fact.

**Run 17.** Seven of the eight came back. In the last one, junk had taken the place of text: a trail of links, a list of contents, the header of a proposal. One task was newly lost, because the rule that prefers new information hurt searches with a role. It no longer applies there.

**Run 18.** The best score so far: 54 tasks at a median of 265 tokens. The one failure is the AWS Lambda task. The proceedings site took up to 15 seconds to answer that night, so the engine now keeps public PDFs and that site's volume list on disk for half a day. Pages behind a login, pages the site marks as private and addresses with a query are never kept.

**Run 19.** The proceedings task failed again. We had limited the kept documents to 40 files, other PDFs pushed the proceedings out, and the slow site did not answer in time. The limit is now 1 GB, and the index files of all direct sources are kept too. In our own checks the slowest `/find` fell from 17 to 11 seconds.

**Runs 21 to 24.** Run 21 returned all three AWS Lambda facts in the words of the AWS pages, in the first piece of each, and the task still failed. No team on the board has solved all 55. We closed it. Runs 22 and 23 lost one other task. A useful passage was one token over the budget, and the engine stopped there. It now looks for a smaller passage that fits. We started run 23 before we had checked the fix on our own copy of the task, so that run was wasted.

**Run 25.** Two cuts at once cost four tasks. We had removed every space from tables, so `|Module|Replacement|` read as one word, and we had removed the page title from pieces that come from a single source. Comparing the replies of runs 24 and 25 showed the cause for each task. Both came back in run 26. The words of two cells must stay apart.

**Runs 27 and 31.** One task about a space telescope failed in two runs and passed in the others, with the same code. A PDF and the encyclopedia page had almost the same score, 2.01 and 1.98, and the speed of the sites decided which came third. We had read the page but only a snippet of the PDF. A document we did not read now ranks a little lower. Run 32 tried another cure, a place for a second publisher. It mended that search and broke the next one, so we took it out.

**Runs 28 to 34.** Small cuts, checked on our own questions before a run: only the columns that the question names in a wide table, no "except per share amounts" for rows that are not about shares, no label where there is only one choice. A check on our own questions caught one bad cut before it reached a run: "population change" is not only the column "Change". The median is now 134 tokens. Two quoted sentences set that number, so there is little left to cut.

**A second set of our own questions.** Before run 16 we wrote 56 more questions that no fix had seen. The engine answered 50 of them at the first try, against 42 for the first set. It now answers 54, after we learned to find filings of companies that were bought or renamed. The open ones are two products whose pages differ by role.

After run 3 the organizers added 15 practice tasks, so later runs are out of 55. The new ones ask about RFCs, Python proposals, IANA registries, PostgreSQL, AWS Lambda, Google Cloud Run and Nobel laureates.

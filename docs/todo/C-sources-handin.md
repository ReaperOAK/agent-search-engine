# C: Slice order, sources, freshness, multi-step questions and hand-in

**Your job:** the slice that settles the question comes first, from the original source, and true on the date asked.

**Your files:** `sources.py`, and `find.py` above `# web search` (`rank_slices`, `row_match`, `ASK`, `bm25`, `rerank`).
**Failure reasons you own:** `missing_fact`, `wrong_value`, `stale_value`, and `wrong_source` for filings, cases and proceedings.

## Done

- [x] SEC filings by company and period: right filing for all 6 filing tasks
- [x] Case law by citation: right opinion for all 3 case tasks
- [x] ACL Anthology, newest two editions

## 1. Start here: the deciding sentence is not first (by 16:30)

Rank of the slice that settles the question, measured on 26 December:

| Task | First version | Now |
| --- | --- | --- |
| A1-07 Boeing, A1-08 Costco | 1 | 1 |
| A1-11 Apple | 2 | 1 |
| A7-06 Best Buy | 14 | 1 |
| A7-08 Starbucks | 17 | 1 |
| A1-12 Intel | 6 | 3 |
| A2-10 Brown | 5 | 2 |
| A2-08 Phillips | 2 | 2 |
| A2-05 Rafiyev | 3 | 3 |

**Done for filings.** `ASK` cut the real question off at the word "give"; it now cuts only endings such as "Answer in millions of dollars". The ranking model now reads a table's title, columns and row labels without the numbers (`gist`). A table whose title is named in the query gets a plus (`named_in`).

**Left for you: opinions.** The words around the claim ("a brief cites", "answer supported or contradicted") add noise. Using only the quoted claim puts Rafiyev 1st but Phillips 8th, so neither form is enough alone.

- [x] Test and fix for `ASK`; compact text and title bonus for tables
- [ ] For a quoted claim, rank with the claim and with the full query, then combine the scores
- [ ] Prefer the court's own ruling: "we hold", "we conclude", "we affirm", "we reverse". Go easy on passages that describe another court or a party ("argues that", "contends that")
- [ ] Try five other opinions, so that we do not tune for three cases
- [ ] Intel: wait for B's title cleanup, then measure again. Its balance sheet is titled after an image file and the wrong statement
- [ ] If filings still go wrong after that: each newer filing folder has a `FilingSummary.xml` that lists its main statements by name. It costs one more request, and older filings may not have it

```bash
python ask.py --all A2
python ask.py --rank "URL of the page" "the full prompt" "words from the slice you want"
```

**Done when:** the right slice is first in all 9 filing and case tasks, and no task got worse.

## 2. H-MH-02 and H-MH-04: one answer needs several pages (by 20:00)

**Why it matters:** only one team had solved even one of these at 14:41. This is our best chance to pull ahead.

**What happens:** `/find` searches for the whole question at once. The Harvard question returns five pages, four of them about Harvard's history. None is about the river or the explorer it is named after.

- [ ] Ask A what the grader sends (task 1 in A's file). If it calls `/find` once per step, make sure each step works alone. If it calls once with the whole question, continue here
- [ ] Split the question into parts with simple rules: names, "the person whom ... is named after", "was born", "founded", "dedication"
- [ ] Search each part at the same time, then mix the results so each part has a page in the first three or four
- [ ] Some parts depend on others: the river must be known before the explorer. Search for the first part, take the names and links from the best page's opening paragraph, then search for the next part
- [ ] Consider Wikipedia's search API as a direct source. We tried it: 0.5 to 1 second, no key. It finds the right article for "Eiffel Tower named after", "Statue of Liberty dedication" and "Harvard University founded". It does **not** find the river from its description, so that step needs normal web search
- [ ] Prefer pages that state the fact plainly, such as an encyclopedia entry. Britannica refused our plain request with 403; Wikipedia answers in about 0.5 seconds
- [ ] The slice with the birth year or founding year must come first on its page
- [ ] Test with two questions of your own, on other topics

**Limits:** `/find` has 19 seconds in total. The split happens in `find`, which is A's part of the file, so put your code in `sources.py` and agree on the one line that calls it.

**Done when:** for both questions, the first four results cover every fact needed.

## 3. H-FV-01: the rule in force on a given date (by 22:00)

**What the task does:** a county's deposit limit was changed by amendments, then suspended, and will change again later. The question asks for the limit on one day.

- [ ] Build a small test site: the original rule, two amendments with effective dates, a suspension notice with start and end dates, and a future change. Add a search page, because the grader gives us `source.search_url`
- [ ] Search must return the suspension and every amendment, not only the page with the best word match
- [ ] Read the date in the question. Never prefer the newest page only because it is new: compare each rule's effective dates with the date asked
- [ ] The agent needs the dates to decide. Keep "effective from" and "suspended until" in the same slice as the number
- [ ] Say it in `why`, for example "Takes effect 1 Jan 2027, after the date asked"
- [ ] A page about a future change must not come before the rule in force
- [ ] Warn `outdated` only if the page itself says it was replaced
- [ ] Ask B for help if `find_date` returns the wrong kind of date

**Done when:** a test asks about three different days and the right page comes first each time.

## 4. Gaps in the direct sources (by 00:00)

The final may use other companies, cases and conferences.

- [ ] Filings: try 5 other companies, including one that was bought or renamed. The SEC list has only current tickers
- [ ] Filings: try a 10-Q, and a company whose fiscal year ends in January
- [ ] Cases: `static.case.law` may not have recent opinions. Find a fallback that works without a key. CourtListener's API needs a token; Justia and OpenJurist refused our requests
- [ ] Cases: try a district court citation (F. Supp.) and one with two opinions on the same page
- [ ] If a direct source fails, normal web search must still return something

## 5. Hand-in: Produck, write-up and diagram (yours)

**Today**

- [ ] Ask on the Produck Discord: is the deadline 11:00 or 17:00 IST? Where do we hand in? Does turning telemetry off affect the build trace?
- [ ] Set up the Produck plugin in a separate Claude profile with no work history. It reads your prompts and tool calls and sends masked workflow data to Produck
- [ ] Save at least one workflow from this build and reuse it. Judges look at the build trace and at reuse
- [ ] Keep notes of what broke and how we fixed it. They become the write-up

**27 December, 08:00–10:00**

- [ ] Write-up, one page: the problem, what we built, three things that surprised us, how we used Produck, our score
- [ ] Final scores and the diagram in the README
- [ ] Read everything once as a judge who has never seen the project

## Starter prompt for Claude Code

> Read CLAUDE.md, docs/ARCHITECTURE.md and docs/todo/C-sources-handin.md. Work on task 1, the part about opinions. First run `python ask.py --all A2` and note where the deciding slice ranks. In find.py, when the query holds a quoted claim, score slices with the claim and with the full query, and combine them. Write a failing test first, with an invented opinion. Run the whole suite, then compare the ranks for all three cases and for the filings in `python ask.py --all A7`.

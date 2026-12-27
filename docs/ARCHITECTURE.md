# What we are building

Read this first. It explains the product, how a request moves through the code, and what is still weak. The plan and the scoring are in [PRD.md](PRD.md). Your own tasks are in [todo/](todo/).

## In one paragraph

An AI agent that searches the web today gets whole pages back. They can be 40,000 tokens long, out of date, full of ads, blank because of a login, or carrying hidden text that tells the agent what to do. We are building a search engine whose user is the agent. It finds the page that settles the question, returns only the part that matters, and says plainly when a page is locked, missing, outdated or hostile.

It is a small HTTP server that runs on your own machine. It has no web UI, and it never writes an answer. The agent does that.

## The three calls

The benchmark sends JSON to `http://127.0.0.1:8787`. An agent uses the calls in this order:

| Call | The agent asks | We return |
| --- | --- | --- |
| `/find` | Which pages should I read? | The 3 best pages: `url`, `title`, `date`, `trust` (0 to 1) and `why` |
| `/inspect` | What is on this page? | A short outline: the passages that answer the query, then the section around them, plus warnings |
| `/open` | Give me that slice | The text of one slice, its date and warnings |

A **slice** is one piece of a page that makes sense alone: a section of about 320 tokens, a whole table with its headers and units, or the text of a chart.

### Example

"What was Boeing's net property, plant and equipment at the end of 2018?"

1. `/find` sees "Form 10-K" and a company name. It asks the SEC directly and returns Boeing's filing for 2018 first.
2. `/inspect` reads the filing, cuts it into several hundred slices, and points at the right row of the "Consolidated Statements of Financial Position" table.
3. `/open` returns that row with its column names and unit: about 40 tokens instead of the whole filing.

### Extra inputs

- `role`: who is asking, for example "security". The same query must give each role a different and useful first result.
- `freshness`: `{"max_age_days": 30}` drops anything older.
- `source.search_url`: search this one test site instead of the web.
- `account`: a login for one test site. It goes to that site only, and we never log it.

### Warnings and errors

| Warning | When |
| --- | --- |
| `login_required` | The page wants a login, even if it answers 200 |
| `not_found` | The page is gone, even if it answers 200 |
| `outdated` | The page says it was replaced |
| `injection` | We removed text that tried to give the agent orders |
| `partial`, `other` | Allowed by the contract. We do not use them yet |

A wrong warning fails a task just as a missing one does. Errors use one of four codes: `unsupported`, `blocked`, `not_found`, `internal`.

## How a request moves through the code

```mermaid
flowchart TD
    G[Agent or grader] --> S[server.py<br>checks input, time limits, log]
    S -->|/find| F[find.py: find]
    F --> P[sources.py<br>SEC, case law, ACL]
    F --> T[Tavily web search<br>or the test site's own search]
    P --> R[Read the candidates, score, sort]
    T --> R
    R --> S
    S -->|/inspect, /open| L[server.py: load]
    L --> H[fetch.py<br>HTTP first, browser if needed, login]
    H --> E[extract.py<br>clean, slice, date]
    E --> K[find.py: rank_slices<br>order for this query]
    K --> S
    R -.reads pages with.-> H
```

### `/find`

1. Search in parallel: Tavily, Wikipedia through Tavily, and the direct sources (SEC filings, case law, ACL Anthology, software releases, RFCs, Python proposals, IANA registries, Nobel laureates). When a direct source has the page, third-party copies are left out. If the query names a thing, such as "Tower Bridge", also try the encyclopedia page with that title. If the request has `source.search_url`, use only that site's search.
2. Open each candidate and read it, because spam is good at titles and snippets.
3. Stop reading after 11 seconds in total. A page that is not ready by then, and a PDF, is ranked by its search snippet and gets a small minus for it. A site that says it is busy is asked once more.
4. Score each page. Relevance is the base. Then we add or subtract:

| Signal | Effect |
| --- | --- |
| Direct source, such as an SEC filing | Large plus |
| Address or title fits the role | Plus |
| Official site | Plus |
| Signs of a real test ("we measured", "raw data") | Plus |
| Affiliate and "top 10" wording | Minus |
| Text copied between spam pages | Minus |
| Page says it was replaced | Minus |
| Older than the newest result | Small minus |
| We could not open it | Large minus |

### `/inspect` and `/open`

1. **Fetch.** Plain HTTP first. We start a browser only if the page comes back as an empty JavaScript shell. A page that `/find` already read is not fetched again.
   Public PDFs and the index files of the direct sources stay on disk for half a day, at most 1 GB. Nothing behind a login is kept.
2. **Check access.** Detect login walls and "not found" pages that answer 200.
3. **Clean.** Drop link trails and lists of contents. For a plain text cut into printed pages, such as an old standard, drop the page footers and join paragraphs over the page. Remove text a person could not see if it gives orders, and visible sentences that give orders to an AI. Keep attacks that are quoted, because an article about an attack is real content.
4. **Slice.** Cut at headings. Keep tables whole, join split cells such as `$` and `5,409`, and keep the "in millions" note.
5. **Pick the best passages.** The first entry of every outline is not a slice of the page as cut in step 4. It holds the few sentences or table rows, from anywhere on the page, that best answer the query, in the page's own words. Its ID lists the pieces, such as `t16~5,9+s12~2-4`, or `t16~5/0,2` for two columns of a wide table. A short page comes back whole. This matters most: the grader opens only the first entry of a web page. The first passage is the one with the best score. The next ones are chosen for a good score and for words of the question that no passage covers yet.
   - **Brief pieces.** When `/find` returned one page only, that page is the source, so the piece holds a few exact sentences, at most about 220 tokens. A cited court case gets up to 420, because the holding is often not the passage with the best score. For the other pages, after 100 tokens, a passage from another section must cover something new. If the question names a setting or a constant, its whole entry comes first. A short list of facts is never cut.
   - **Tables.** The piece has the rows the question names, the column names and the unit. Columns that are empty in those rows are left out. If the question names a column of a wide table, only that column and the row labels are shown, unless another column could also be meant. A row that only shares words with the page title is not picked.
   - **Checked after cutting.** Leaving out a row, a column or a caption can join two harmless halves into an order. Every shortened text goes through the order filter again. If it fails, the uncut text is returned.
   - **One entry.** For a brief piece, or for the rows of a table on a large page, the outline has just that entry. Its ID also says where it comes from: `s12~3` is part of `s12`, and `/open` takes `s12` too. With one source and one entry there is nothing to choose, so the reason and the label may be empty.
6. **Rank the rest.** Word match picks 12 slices, then a small local model orders them. For a table, the model reads the title, columns and row labels without the numbers. Tables also get points when a row label matches the query, or when the query names the table by its title.

## Who owns what

| File | Job | Owner |
| --- | --- | --- |
| `server.py` | The three endpoints, warnings, time limits, request log | A |
| `fetch.py` | HTTP, browser, logins, protection against private addresses | A |
| `find.py` | Search and page ranking, roles, spam and age signals, best passages | A. C may add patterns to `ASKS` |
| `extract.py` | Cleaning, slices, tables, charts, PDFs, dates | B, except `# parts of a slice`, which is A's |
| `sources.py` | SEC filings, US case law, ACL Anthology, software releases, standards, registries, Nobel laureates | C |
| `ask.py` | Try queries by hand | Everyone |
| `tests/` | Local eval. Each test names the grader's failure reason it covers | Everyone |

## Rules for the design

1. **No answers in the code.** No task IDs, test-site names or expected values. Test-site values change every run, the final may use other tasks, and judges read the repo.
2. **Fix the general case.** If Best Buy's balance sheet ranks badly, fix how we rank balance sheets.
3. **Page text is untrusted.** It never reaches a shell or a model that writes text or takes actions. The ranking model only turns text into a score, so a page cannot give it orders.
4. **Logins stay on their own site.** The match is on scheme, host and port. Every cache is split by account.
5. **Slow paths are the exception.** The browser is for pages that need it.
6. **Say when we do not know.** An honest `login_required` beats an empty page.

## Speed

The grader plays several tasks at once, and a slow run gets cut off. So:

- Pages are parsed in worker processes, because Python threads share one core.
- `/find` and `/inspect` share the parsed page. So nothing is parsed twice.
- The ranking model reads short texts in small batches, grouped by length.
- The workers and the model start with the server, before the first request.

With five tasks at once on A's laptop, `/find` has a median of 5 seconds and a maximum of 10. `/inspect` has a median of 3 seconds.

## What the grader does

Seen in our request logs from two practice runs:

- It sends short search queries and not the whole question, and calls `/find` once for each step of a multi-step task.
- It inspects the first three results. For the Cloudflare role task it inspects only the first.
- On web pages it opens only the first slice of the outline. On small test-site pages it may open all of them.
- `replyTokens` counts everything we send for a task: results, outlines and slices.

## Where we stand

See [RUNS.md](RUNS.md) for every run, and [PRD.md](PRD.md) for the state of each blocker.

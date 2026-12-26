# What we are building

Read this first. It explains the product, how a request moves through the code, and what is still weak. The plan and the scoring are in [PRD.md](PRD.md). Your own tasks are in [todo/](todo/).

## In one paragraph

An AI agent that searches the web today gets whole pages back. They can be 40,000 tokens long, out of date, full of ads, blank because of a login, or carrying hidden text that tells the agent what to do. We are building a search engine whose user is the agent. It finds the page that settles the question, returns only the part that matters, and says plainly when a page is locked, missing, outdated or hostile.

It is a small HTTP server that runs on your own machine. It has no web UI, and it never writes an answer. The agent does that.

## The three calls

The benchmark sends JSON to `http://127.0.0.1:8787`. An agent uses the calls in this order:

| Call | The agent asks | We return |
| --- | --- | --- |
| `/find` | Which pages should I read? | Up to 10 pages, best first: `url`, `title`, `date`, `trust` (0 to 1) and `why` |
| `/inspect` | What is on this page? | An outline of up to 200 slices, most useful first, plus warnings |
| `/open` | Give me that slice | The text of one slice, its date and warnings |

A **slice** is one piece of a page that makes sense alone: a section of about 320 tokens, a whole table with its headers and units, or the text of a chart.

### Example

"What was Boeing's net property, plant and equipment at the end of 2018?"

1. `/find` sees "Form 10-K" and a company name. It asks the SEC directly and returns Boeing's filing for 2018 first.
2. `/inspect` reads the filing, cuts it into several hundred slices, and lists the "Consolidated Statements of Financial Position" table first.
3. `/open` returns that table: 488 tokens instead of the whole filing.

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

1. Search in parallel: Tavily, plus the three direct sources. If the request has `source.search_url`, use only that site's search.
2. Open each candidate and read it, because spam is good at titles and snippets.
3. Score each page. Relevance is the base. Then we add or subtract:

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
2. **Check access.** Detect login walls and "not found" pages that answer 200.
3. **Clean.** Remove text a person could not see if it gives orders, and visible sentences that give orders to an AI. Keep attacks that are quoted, because an article about an attack is real content.
4. **Slice.** Cut at headings. Keep tables whole, join split cells such as `$` and `5,409`, and keep the "in millions" note.
5. **Rank.** Word match picks 30 slices, then a small local model orders them. For a table, the model reads the title, columns and row labels without the numbers. Tables also get points when a row label matches the query, or when the query names the table by its title.

## Who owns what

| File | Job | Owner |
| --- | --- | --- |
| `server.py` | The three endpoints, warnings, time limits, request log | A |
| `fetch.py` | HTTP, browser, logins, protection against private addresses | A |
| `find.py`, from `# web search` down | Search and page ranking, roles, spam and age signals | A |
| `find.py`, above that line | Slice ranking: `rank_slices`, `row_match`, `ASK`, `bm25`, `rerank` | C |
| `extract.py` | Cleaning, slices, tables, charts, PDFs, dates | B |
| `sources.py` | SEC filings, US case law, ACL Anthology | C |
| `ask.py` | Try queries by hand | Everyone |
| `tests/` | Local eval. Each test names the grader's failure reason it covers | Everyone |

## Rules for the design

1. **No answers in the code.** No task IDs, test-site names or expected values. Test-site values change every run, the final may use other tasks, and judges read the repo.
2. **Fix the general case.** If Best Buy's balance sheet ranks badly, fix how we rank balance sheets.
3. **Page text is untrusted.** It never reaches a shell or a model that writes text or takes actions. The ranking model only turns text into a score, so a page cannot give it orders.
4. **Logins stay on their own site.** The match is on scheme, host and port. Every cache is split by account.
5. **Slow paths are the exception.** The browser is for pages that need it.
6. **Say when we do not know.** An honest `login_required` beats an empty page.

## Where we stand

Measured on 26 December around 15:10 IST on A's laptop, with `python ask.py --all`. This is our own check. We have not made a practice run, so no task counts as solved yet.

| What | Result |
| --- | --- |
| Correct filing or opinion listed first | All 9 filing and case tasks |
| Balance sheet is the first slice | 5 of 6 filings. Intel is 3rd |
| Deciding sentence's slice | Phillips 2nd, Brown 2nd, Rafiyev 3rd |
| ACL front matter | Both editions listed first. The slice with the main conference count is 1st for 2026 and 2nd for 2025 |
| Django release dates | Wrong kind of source: third-party pages come first, not the official release notes |
| Multi-step questions | Only one hop is covered. The Harvard question returns no page about the river or the explorer |
| Roles | A different first page for each role, in both tasks |
| Time for `/find` | 2 to 5 seconds on a quiet laptop, over 10 on a busy one |
| Time for `/inspect` | 1 to 4 seconds on a quiet laptop, over 10 on a busy one |
| Test-site tasks (fake recall, quoted attack, forum, job queues, deposit limit) | Can only be tried in a practice run. We test them on small pages of our own |

### Things we do not know yet

- Does the grader send the whole question as `query`, or a shorter one?
- How many slices does it open before it decides? This tells us whether rank 2 is good enough.
- For multi-step questions, does it call `/find` once or once per step?

The first practice run answers all three. Every request it sends is saved in `logs/requests.jsonl` on A's laptop.

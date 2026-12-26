# C: Sonia. Direct sources, dates, Produck and the write-up

**Your job:** the answer comes from the original source and is true on the date asked. A took over the hand-in text and Produck on 26 December at 18:40, so your engine tasks come first.

**Your file:** `sources.py`. In `find.py`, only the patterns in `ASKS`, which say how a sentence that answers a question reads.
**Failure reasons you own:** `stale_value`, and `wrong_source` for filings, cases, proceedings and releases.

**How the file works:** each function in `CONNECTORS` gets the query and returns pages, or an empty list if the query is not for it. All of them run at the same time, with a limit of 12 seconds.

## Done since this file was first written

- [x] The passage that answers the query is always the first slice. All 4 court cases that got a reply in run 2 passed
- [x] `releases`: official announcements for Go, Ruby, Python, Django, Node.js, PostgreSQL, Rust, Kubernetes, PHP and SQLite
- [x] Multi-step questions: the grader calls `/find` once per step, so we do not need to split them
- [x] The deposit limit task (rule in force on a date) passed in run 2

## 1. Start here: gaps in the releases source

The final may ask about other products. These return nothing today:

- [x] "newest Node.js LTS release as of March 1 2025": the 1 in the date was read as version 1. LTS is now also judged on the day asked, not today
- [x] "PHP 8.4 initial release announcement": PHP now has two address templates, because 8.4 exists only at `/releases/8.4/en.php`
- [x] .NET (blog post, or the notes on GitHub) and Laravel (one official page for each series)
- [x] Java (the OpenJDK tag for general availability), Angular 19 and later (the project changed how it writes its tags) and TypeScript (series from npm, the announcement from Microsoft's blog)
- [x] Swift, MySQL, Redis, Ubuntu, Debian, WordPress and Symfony. MySQL used to lead to the notes of its latest patch under the date of the first release. An address that answers 200 now counts only if its title or final address names the version
- [ ] Ubuntu 20.04 and other releases with a one-off post address lead to the release notes of the whole series, which do not state the day of the release
- [ ] MySQL 5.7 and older return nothing: the day in the lifecycle data is not the day in MySQL's own notes
- [ ] Redis: the notes also list the release candidates, and the first passage may show one of those with its date (passage choice is in `find.py`, for A)
- [ ] "Swift" is also a name: "Taylor Swift newest release" leads to the language
- [ ] A 429 answer stays in the fetcher's cache, so a page we were refused once stays refused (`fetch.py`, for A)
- [ ] Java 8, 9 and 10 return nothing: OpenJDK has no such tag for them, and openjdk.org and oracle.com/java answer our fetcher with 403
- [ ] Vue works by hand but has no test
- [ ] For each product, test the newest and the one before it, on two different dates

```bash
python ask.py "newest Go release as of March 1 2025 official Go blog"
```

**Done when:** a test covers each new product, with saved replies and no network.

## 2. Filings, cases and proceedings beyond the practice tasks

- [ ] Filings: try 5 other companies, including one that was bought or renamed. The SEC list has only current tickers
- [ ] Filings: try a 10-Q, and a company whose fiscal year ends in January
- [ ] Cases: `static.case.law` may not have recent opinions. Find a fallback that works without a key. CourtListener's API needs a token; Justia and OpenJurist refused our requests
- [ ] Cases: try a district court citation (F. Supp.) and one with two opinions on the same page
- [ ] Proceedings: try EMNLP and NAACL, with "the edition before the most recent"
- [ ] If a direct source fails, normal web search must still return something

## 3. The rule in force on a date

- [ ] Build a small test site: the original rule, two amendments with effective dates, a suspension notice with start and end dates, and a future change
- [ ] Ask about three different days. The page the agent needs must be in the first three results each time, and the dates must be in the same slice as the number
- [ ] Warn `outdated` only if the page itself says it was replaced

## 4. Hand-in: Produck, write-up and diagram (A does these now; please review)

**Today**

- [ ] Ask on the Produck Discord: is the deadline 11:00 or 17:00 IST? Where do we hand in? Does turning telemetry off affect the build trace?
- [x] **Do this first: judges look at the build trace.** Accept the track terms on the event page, pair the plugin with the team, run `/draw-theme`, then `produck check`
- [x] Set up the Produck plugin in a separate Claude profile with no work history. It reads your prompts and tool calls and sends masked workflow data to Produck
- [x] Save at least one workflow from this build and reuse it. It was reused in two new sessions (pull requests 4 and 5)
- [x] Start the write-up from [RUNS.md](../RUNS.md). It already says what broke and what fixed it

**27 December, 08:00–10:00**

- [x] Write-up, one page (add the final score after the final run): the problem, what we built, three things that surprised us, how we used Produck, our score
- [ ] Final scores and the diagram in the README
- [ ] Read everything once as a judge who has never seen the project

## Starter prompt for Claude Code

> Read CLAUDE.md, docs/ARCHITECTURE.md and docs/todo/C-sources-handin.md. Work on task 1. Look at `releases` in sources.py and run it for "newest Node.js LTS release as of March 1 2025". Write a failing test that uses saved replies and no network. Fix the general case, run the whole suite, and check the result by hand with ask.py.

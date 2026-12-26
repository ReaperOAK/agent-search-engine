# How we work

We are three people: team **DHAKKANS**. Our engine is called **Tiffin**, because it hands over packed portions and not the whole kitchen.

| Role | Person | Engine work | Hand-in work | TODO |
| --- | --- | --- | --- | --- |
| A: Lead | Owais Ahmed Khan, @ReaperOAK | Page search and ranking, roles, logins, speed | Benchmark runs, final run, repo made public | [A-lead.md](todo/A-lead.md) |
| B: Extraction | Rahul Singh, @InMostCalmness-Rahul | Slices, tables, PDFs, charts, injection safety | Demo video | [B-extraction.md](todo/B-extraction.md) |
| C: Sources | Sonia Rawat, @Sonia-Rawat | Slice order, direct sources, freshness, multi-step questions | Produck, write-up, diagram | [C-sources-handin.md](todo/C-sources-handin.md) |

B and C may swap roles before they start. Change this table if you do.

## Your first 15 minutes

0. Accept the GitHub invitation to the repo.

1. Read [ARCHITECTURE.md](ARCHITECTURE.md), then your TODO file.
2. Set up with the [README](../README.md). Get your own Tavily key with the organizers' code, and put it in `.env`.
3. Run `python -m pytest -q tests`. All tests should pass.
4. Run `python server.py --port 8787` in one terminal and `python ask.py --all A1-08` in another.
5. Start the task marked **Start here**.

## Working rules

- Work on a branch named for your role, such as `b/pdf-tables`. Open a small pull request. A merges.
- Stay in your own files. `find.py` is shared: C has the part above `# web search`, A has the rest.
- Write the failing test first, in `tests/`. Fix the general problem, not the one page.
- Tick your own TODO file in the same pull request as the work.
- Commit at least once an hour, so the history shows how we built it.
- `main` must always pass `python -m pytest -q tests`.
- Stuck for 30 minutes? Say so in the team chat and move to your next task.

## Check-ins

Post three lines in the team chat at 18:00, 21:00, 00:00 and 02:00: what you finished, what is next, what blocks you.

## Tools for testing by hand

```bash
python ask.py "query" [role]              # first results, outline, first slice
python ask.py --all                       # every public practice prompt, about 5 minutes
python ask.py --all A7                    # only tasks that start with A7
python ask.py --rank URL "query" "regex"  # where the slices that match rank in the outline
```

Restart the server after you change code.

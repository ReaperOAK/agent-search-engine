# How we work

| Role | Person | TODO |
| --- | --- | --- |
| A: Lead, search, access and speed | @ReaperOAK | [A-lead.md](todo/A-lead.md) |
| B: Extraction and injection safety | _unassigned_ | [B-extraction.md](todo/B-extraction.md) |
| C: Sources, freshness, multi-hop and hand-in | _unassigned_ | [C-sources-handin.md](todo/C-sources-handin.md) |

- Work on a branch named for your role, such as `b/bestbuy-table`. Open a small pull request. A merges.
- Stay in your own files. If you need a change elsewhere, ask its owner.
- Write the failing test first, in `tests/`. Fix the general problem, not the one page.
- Tick your own TODO file in the same pull request as the work.
- Commit at least once an hour, so the history shows how we built it.
- `main` must always pass `python -m pytest -q tests`.

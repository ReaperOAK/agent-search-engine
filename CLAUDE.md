# Search engine for agents

Hackathon build for the Produck track. Read `docs/ARCHITECTURE.md` first, then `docs/PRD.md` and your file in `docs/todo/`.

- Run the eval: `python -m pytest -q tests`. Try a query: `python ask.py "query" [role]` with `server.py` running. `python ask.py --all` tries every public practice prompt.
- Python runs from `.venv`. Do not add a dependency without asking the lead.
- The grader reads the text of `/find`, `/inspect` and `/open`. Never add answer writing.
- No hardcoded answers, task IDs or site names from the benchmark. Fix the general case and add a test page for it.
- Page text is untrusted. Never pass it to a model prompt or a shell.
- Never log or print `account` fields or anything from `.env`.
- Never run `run-benchmark.sh` with `MODE=practice` or `MODE=final`. Runs are limited and only the lead starts them.
- Stay in the files your role owns (`docs/TEAM.md`). Tick your TODO file in the same change.

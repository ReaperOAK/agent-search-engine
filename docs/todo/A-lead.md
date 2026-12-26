# A: Lead, search and ranking

Files: `server.py`, `find.py`. Reasons you own: `wrong_order`, `same_results`, `no_reply`, `invalid_reply`.

- [x] Baseline engine with all three endpoints
- [x] Different first result per role (Cloudflare: finance, engineering, security)
- [x] Pass `MODE=check` with the official runner
- [ ] Practice run 1, then share what the grader sends (from `logs/requests.jsonl`)
- [ ] B6-1: a small blog with a real test beats three copied lists
- [ ] B9-1: "what is a mobile kitchen" gives a different first result to each of the three roles. Works locally, needs a practice run
- [ ] Keep `/find` under 10 seconds; it takes 3 to 9 now
- [ ] Merge pull requests and keep `docs/RUNS.md` and the PRD's blocker table current
- [ ] Final run, 27 Dec 06:00–08:00

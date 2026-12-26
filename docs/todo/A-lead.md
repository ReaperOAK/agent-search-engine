# A: Lead, search, access and speed

Files: `server.py`, `find.py`, `fetch.py`. Reasons you own: `wrong_order`, `same_results`, `no_reply`, `invalid_reply`, `missed_warning`, `false_warning` for logins and missing pages, `wrong_text`, `too_slow`, `forbidden_request`.

- [x] Baseline engine with all three endpoints
- [x] Pass `MODE=check` with the official runner
- [x] Different first result per role (Cloudflare: finance, engineering, security)
- [x] Login with a form or cookie, kept apart per account
- [x] Fix the 10 findings of the security review (redirects, private addresses, logging, hidden text)
- [ ] Practice run 1, then share what the grader sends (from `logs/requests.jsonl`)
- [ ] B4-1: forum thread behind a login that answers 200. Test a cookie-only account, an expired cookie and a wrong password
- [ ] B6-1: a small blog with a real test beats three copied lists
- [ ] B9-1: "what is a mobile kitchen" gives a different first result to each of the three roles. Works locally, needs a practice run
- [ ] Blocker 8: time 10 plain pages against 1 page that needs a browser. Plain pages should take under 1 second
- [ ] Soft 404 pages with a lot of menu text around them
- [ ] Keep `/find` under 10 seconds; it takes 4 to 9 now
- [ ] Merge pull requests and keep `docs/RUNS.md` and the PRD's blocker table current
- [ ] Final run, 27 Dec 06:00–08:00

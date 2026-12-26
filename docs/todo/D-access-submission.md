# D: Access, speed and hand-in

File: `fetch.py`, and the tests in `tests/`. Reasons you own: `missed_warning`, `false_warning`, `wrong_text`, `too_slow`, `forbidden_request`.

## Engine

- [x] Login with a form or cookie, kept apart per account
- [x] Browser only when plain HTTP returns an empty shell
- [ ] **Start here.** Run the setup in the README on your machine and fix anything unclear
- [ ] Blocker 8: time 10 plain pages against 1 page that needs a browser. Plain pages should take under 1 second
- [ ] B4-1: forum thread behind a login that answers 200. Test a cookie-only account, an expired cookie and a wrong password
- [ ] Soft 404 pages with a lot of menu text around them
- [ ] Check that we never request a page the caller did not ask for

## Hand-in

- [ ] Ask on the Produck Discord: the deadline, and whether telemetry off affects the build trace
- [ ] Pair the Produck plugin, open the brief with `/draw-theme`, and save one workflow from this build
- [ ] Video of 3 minutes or less. Start with a 40,000-token page against our slice, then show a blocked injection
- [ ] Write-up: what it does and how we used Produck
- [ ] Architecture diagram and final scores in the README
- [ ] 27 Dec, 08:00: scan the history for secrets, then make the repo public

Before you install the plugin: it hooks your Claude Code prompts and tool calls and sends masked workflow data to Produck. Use a separate Claude profile with no work history in it.

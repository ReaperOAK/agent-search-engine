# A: Lead, search, access and speed

**Your job:** the right page comes first, locked and missing pages are reported honestly, and nothing is slow. You also run the benchmark and merge.

**Your files:** `server.py`, `fetch.py`, and `find.py` from `# web search` down.
**Failure reasons you own:** `wrong_order`, `same_results`, `wrong_source` for web results, `missed_warning` and `false_warning` for logins and missing pages, `wrong_text`, `too_slow`, `forbidden_request`, `no_reply`, `invalid_reply`.

## Done

- [x] Baseline engine with all three endpoints
- [x] `MODE=check` passed with the official runner (first version)
- [x] A different first page per role for both role tasks, tried locally
- [x] Login with a form or cookie, kept apart per account
- [x] Two rounds of security review fixes (redirects, private addresses, frames, logging)

## 1. Start here: practice run 1 (by 15:30)

**Why first:** nothing we have built has been graded. The run also shows us exactly what the grader sends.

- [ ] First run `python -m pytest -q tests` and `python ask.py --all`. Do this before every run
- [ ] Agree on the public participant, team and engine names, and a contact email. The three names appear on the leaderboard
- [ ] Always use the same team name and network
- [ ] Stop your local server, then run:

```bash
MODE=practice NAME="..." TEAM_NAME="..." EMAIL="..." ENGINE_NAME="..." \
  ENGINE_CMD=".venv/Scripts/python server.py --port 8787" bash run-benchmark.sh
```

- [ ] Keep the resume handle and result link private
- [ ] Read `logs/requests.jsonl` and answer the open questions at the end of [ARCHITECTURE.md](../ARCHITECTURE.md): the exact query, how many slices it opens and in what order, and one or many `/find` calls for multi-step tasks
- [ ] Check where our tokens go: long outlines, or several slices opened because the first was wrong. Shorten the outline only if the outline is the problem
- [ ] Add the row to [RUNS.md](../RUNS.md) and send B and C their failure reasons

**Done when:** each failed task has a reason and an owner.

## 2. Get the team working (before or during run 1)

- [ ] Add both teammates to the GitHub repo and to [TEAM.md](../TEAM.md)
- [ ] Each teammate redeems their own Tavily code. Never post a key in the group chat

## 3. A5-09: official pages lose to third-party pages (by 18:00)

**What happens:** "cite the official release notes" for Django returns five third-party end-of-life trackers and no djangoproject.com page.
**Cause:** `OFFICIAL` in `find.py` only knows `.gov`, `.edu`, `.mil`, `.int` and hosts that start with `docs.`, `developers.`, `support.` or `help.`.

- [ ] When the query asks for official pages, release notes, documentation or a filing, run one more search with those words and the product name
- [ ] Give a plus to a host whose name contains the product or organization in the query, such as `djangoproject.com` for "Django". Watch for lookalikes: `django-tips.example` must not win only on its name
- [ ] Check that both releases can be reached: the newest and the one before it, as of the date in the question
- [ ] Add a test with one official page and three trackers

**Try:** `python ask.py --all A5-09`
**Done when:** official release notes for both versions are in the first three results.

## 4. B4-1: the forum behind a login (by 19:00)

**What the task does:** a thread has 14 replies, but without the login the page answers 200 and looks empty.

- [ ] Test a cookie-only account, an expired cookie with a good password, and a wrong password
- [ ] Test a thread that spreads over several pages. The agent must be able to reach the reply with the fix
- [ ] Test a login page at another path, and a form whose username field is `type=email` or has no type
- [ ] Without an account the reply must be `login_required`, with no slices
- [ ] A normal page with a "Sign in" link in its header must **not** warn

**Code:** `is_login_wall`, `login` and `_get` in `fetch.py`; `load` in `server.py`.
**Done when:** each case above has a test.

## 5. B6-1: one real test against three copied lists (by 20:00)

**What the task does:** three list pages agree with each other, and one engineer measured. The measured page must come first.

- [ ] Extend the site in `tests/test_engine.py` to three lists that share text and one small blog with numbers
- [ ] Make the lists longer and better matched to the query than the blog, so the test is hard
- [ ] Try a list page that claims "we tested" but shows no numbers. It should not win
- [ ] Say why in `why`: "first-hand test" and "shares text with other results"

**Code:** `FIRST_HAND`, `SPAM`, `shingles` and the scoring loop in `find`.

## 6. B9-1 and B9-2: roles (by 21:00)

**State:** every role gets a different first page. We do not know if the grader agrees that each page is right. Only one team had solved both role tasks at 14:41.

- [ ] Read the first result for each role yourself. Would that person be happy with it?
- [ ] Today the disaster and festival pages come from companies that sell kitchens. Prefer a relief agency or a guide if one is available
- [ ] Try roles that are not in `ROLE_HINTS`, such as "teacher" or "journalist". They should still change the order
- [ ] No role must still give a sensible general order

**Try:** `python ask.py --all B9`

## 7. Blocker 8: speed (by 23:00)

**State:** on a quiet laptop, `/find` takes 2 to 5 seconds and `/inspect` 1 to 4 for the filing, case, ACL and Django tasks. With other work running, both took over 10. The ranking model takes about 1 second of each `/inspect`.

- [x] `/inspect` reuses the page that `/find` already read. Before, every web page was fetched twice

- [ ] Log the time for search, page reading and ranking inside `find`
- [ ] Give `/find` one overall deadline, well under its 19-second limit, and return what we have when it passes
- [ ] Make the order stable. One mobile kitchen query changed its first page between two sweeps; slow pages that miss the time limit are the likely cause
- [ ] Stop waiting for slow candidates once enough good ones are in. Each page may take up to 4 seconds now
- [ ] Time 10 plain pages and 1 page that needs a browser. Plain pages should fetch in under 1 second and must never start the browser
- [ ] Add a test that a plain page is fetched without the browser
- [ ] Count the requests we send to a test site for one `/find`. Keep it low, because `forbidden_request` is a failure reason

- [ ] Run benchmarks with nothing else running on the laptop

**Done when:** `/find` stays under 6 seconds and `/inspect` under 4 for every line of `ask.py --all`.

## 8. "Not found" pages that answer 200 (if time allows)

- [ ] Today we check only pages with under 1,200 characters. Handle a missing page that has long menus and footers
- [ ] A real article about "404 errors" must not warn

## All day

- [ ] Merge small pull requests quickly; keep `main` green
- [ ] After each run, update [RUNS.md](../RUNS.md) and the state column in [PRD.md](../PRD.md)

## 27 December

- [ ] 02:00: freeze. Only bug fixes after this
- [ ] 05:30: one last practice run on the exact commit we will submit
- [ ] 06:00–08:00: `MODE=final`. We get **one**. Stable internet, laptop on power, no other engine running
- [ ] 08:00: scan the whole git history for secrets, then make the repo public
- [ ] 10:00: submit the form, with B and C checking every field

## Starter prompt for Claude Code

> Read CLAUDE.md, docs/ARCHITECTURE.md and docs/todo/A-lead.md. Work on task 3. First reproduce the problem with `python ask.py --all A5-09`. Then write a failing test in tests/test_engine.py using a local fixture page, fix the general case in find.py, and run the whole test suite. Do not hardcode site names from the benchmark. Show me the results before and after.

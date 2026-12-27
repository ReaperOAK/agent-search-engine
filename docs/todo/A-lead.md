# A: Owais. Search, ranking, speed and the benchmark

**Your job:** the right page and the right passage come first, and nothing is slow. You also run the benchmark and merge.

**Your files:** `server.py`, `fetch.py`, `find.py`, and the part of `extract.py` under `# ---------- parts of a slice`.
**Failure reasons you own:** `missing_fact`, `wrong_value`, `wrong_order`, `same_results`, `too_much_text`, `wrong_source` for web results, `missed_warning` and `false_warning` for logins and missing pages, `wrong_text`, `too_slow`, `forbidden_request`, `no_reply`, `invalid_reply`.

## Done

- [x] All three endpoints, logins, two role tasks, repo and team set up
- [x] Practice runs 1 to 5. See [RUNS.md](../RUNS.md)
- [x] The best passages of a page are the first slice
- [x] Official sites and the subject's own article rank first
- [x] Parsing in worker processes, one parse per page, a deadline inside `/find`
- [x] Three results and a short outline, because the grader reads no more than that
- [x] Four rounds of security review fixes

## 1. Practice runs until the score is stable

- [x] After each run, compare every task with the run before it and record the run in [RUNS.md](../RUNS.md)
- [x] Give each failed task a cause before you change code
- [x] Watch for tasks that pass in one run and fail in the next. They may fail in the final too

## 2. Fewer tokens

- [x] Bring the median under 1,000 without losing a solved task. Run 14: 545, by returning only the exact source when a question names it
- [x] Return fewer results when a direct source already settles the question

## 3. Questions we have not seen

The final may use other tasks. Before the freeze:

- [x] Write questions of our own on other topics. We wrote 56; 55 pass (Angular is left for the Produck reuse session)
- [ ] Try roles that are not in `ROLE_HINTS`, such as "teacher" or "journalist"
- [ ] A cookie-only account, an expired cookie with a good password, and a wrong password

## All day

- [x] Merge small pull requests quickly; keep `main` green
- [x] Keep the state column in [PRD.md](../PRD.md) current

## 27 December

- [x] 02:00: freeze. Only bug fixes after this (moved to 07:00, because shorter replies kept passing every check)
- [ ] 05:30: one last practice run on the exact commit we will submit
- [ ] 06:00–08:00: `MODE=final`. We get **one**. Stable internet, laptop on power, nothing else running
- [ ] 08:00: scan the whole git history for secrets, then make the repo public
- [ ] 10:00: submit the form, with B and C checking every field
- [ ] After the event: replace the Tavily key

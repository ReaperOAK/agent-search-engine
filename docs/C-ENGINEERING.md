# C Engineering Log

## Baseline

- Initial local suite: 60 tests passed.
- A2 Rafiyev, Phillips and Brown ranked their direct opinion pages correctly. Their deciding slices were not all first.
- A7 Best Buy and Starbucks balance-sheet tables ranked first after the existing table ranking changes.
- Intel ranked an offset table first because the source title came from an image filename.

## Changes

- Combined quoted-claim and full-query ranking for opinion slices.
- Added general judicial-holding, prior-court-summary and party-attribution signals.
- Added deterministic multi-part question decomposition and concurrent Wikipedia search fallback.
- Added date extraction and rule-status scoring for effective, suspension and future-amendment periods.
- Normalized image-derived balance-sheet titles to `Consolidated Balance Sheets` when the table contains balance-sheet row labels.
- Added invented-opinion, prior-court, date-boundary, decomposition and table-title regressions.

## Validation

- Final local command: `python -m pytest -q tests`
- Result: 85 tests passed.
- Live H-MH-02 search found the Fraser River page and its Simon Fraser naming passage.
- Live A2 checks kept Rafiyev, Phillips and Brown deciding passages at the top.
- Live A7 checks kept the Best Buy and Starbucks balance-sheet tables at the top.

## Remaining limitations

- H-MH-04 is not fully validated because Wikipedia search can return list pages instead of the namesake or birth page.
- The H-FV-01 date ranking has unit coverage but no complete local deposit-rule site fixture.
- Historical SEC names, recent court fallback sources and district-court cases require further live validation.
- Produck deadline, workflow reuse and any official benchmark score remain manual/unverified items.

## After the merge into main (26 December, 17:45 IST)

Replaying the practice queries on the same laptop gave these results:

| Version | Solved locally | Slowest `/inspect` |
| --- | --- | --- |
| This branch as merged in PR 1 | 34 of 38 | 22.4 s |
| `main` with the web search flow from run 3 | 36 of 38 | 9.6 s |

Kept: quoted-claim ranking, the holding and attribution signals, and the balance-sheet title fix.

Left out, and why:

- Question splitting and the Wikipedia API call. The grader calls `/find` once per step, and the API refuses our requests with 403.
- Two phrases that held answers to practice tasks. Our rules do not allow answers in the code.
- Rule-status ranking for dates. No endpoint called it, and the deposit limit task already passes without it. It is in git history if a new date question needs it.

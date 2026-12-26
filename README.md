# Tiffin: a search engine for agents

A local HTTP engine that hands an agent the right piece of the right page. Built for the Search for Agents track at Hack the Flame 2.0.

| Call | Returns |
| --- | --- |
| `POST /find` | Up to 10 ranked sources, with date, trust and the reason for each |
| `POST /inspect` | An outline of the page, most relevant slice first, plus warnings |
| `POST /open` | One slice: a section, a table or a chart |

## Set up

Needs Python 3.12, Node.js 22 or newer, and Bash (Git Bash on Windows).

```bash
python -m venv .venv
source .venv/bin/activate          # Windows Git Bash: source .venv/Scripts/activate
pip install -r requirements.txt
playwright install chromium
cp .env.example .env               # then add your Tavily key
```

## Run

```bash
python server.py --port 8787                           # start the engine
python ask.py "Cloudflare Workers paid plan" Finance   # try a query, with an optional role
python ask.py --all                                    # every public practice prompt
python -m pytest -q tests                              # local eval
```

Check the contract with the official runner. Stop your own server first, because the runner starts one.

```bash
ENGINE_CMD="python server.py --port 8787" QUERY="Cloudflare Workers pricing" bash run-benchmark.sh
```

Do not run `MODE=practice` or `MODE=final` yourself. See [docs/RUNS.md](docs/RUNS.md).

## Where things are

| File | Job |
| --- | --- |
| `server.py` | HTTP contract, warnings, request log |
| `find.py` | Slice ranking, web and site search, roles, spam and age signals |
| `sources.py` | SEC filings, US case law, ACL Anthology |
| `fetch.py` | HTTP first, browser only when needed, logins kept apart |
| `extract.py` | Hidden-text and injection cleaning, slices, tables, charts, dates |
| `tests/` | Local eval, named after the grader's failure reasons |

What we are building: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md). Plan: [docs/PRD.md](docs/PRD.md). Work split: [docs/TEAM.md](docs/TEAM.md).

## Search coverage

- Primary sources: SEC filings, Caselaw Access Project opinions, and ACL proceedings.
- Opinion slices combine the quoted claim and the full question, with a small preference for court holdings and a penalty for party or prior-court summaries.
- Tables preserve headers and units and normalize balance-sheet titles that appear only as image filenames.
- Multi-part questions decompose recognizable river, namesake, founding and dedication forms and combine concurrent Wikipedia and normal-web results.
- Date-sensitive rules extract asked dates and effective, suspension and future amendment periods before ranking.
- Known limitation: coverage and live result quality depend on the direct source and the public web; no practice or final benchmark score is claimed without an official run.

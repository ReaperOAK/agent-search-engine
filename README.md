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

- Direct sources: SEC filings, US court opinions, ACL proceedings, software release notes, RFCs, Python proposals and IANA registries.
- Official sites of well-known products and institutions rank above pages about them.
- For a quoted claim about an opinion, slices are ranked with the claim and with the full question. The court's own holding gets a plus; a party's argument gets a minus.
- Tables keep their headers and units. A balance sheet titled after an image file gets its proper name.
- Known limit: results depend on the direct sources and the public web being reachable.

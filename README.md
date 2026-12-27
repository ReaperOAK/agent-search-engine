# Tiffin: a search engine for agents

A local HTTP engine that hands an agent the right piece of the right page. Built for the Search for Agents track at Hack the Flame 2.0.

| Call | Returns |
| --- | --- |
| `POST /find` | Up to 3 ranked sources, with date, trust and the reason for each |
| `POST /inspect` | An outline of the page, most relevant slice first, plus warnings |
| `POST /open` | One slice: a section, a table or a chart |

```mermaid
flowchart LR
    A[Agent] -->|question, role| F["/find<br>3 pages with date, trust, reason"]
    F -->|page| I["/inspect<br>short outline and warnings"]
    I -->|piece| O["/open<br>the exact words"]
    F --- S[Direct sources<br>SEC, courts, standards, releases, Nobel]
    F --- M[Maker's own site]
    F --- W[Web search]
    I --- C[Clean, cut into pieces,<br>rank on this laptop]
```

## Score

On the Flame benchmark, tokens are the median a solved task costs the agent over all its calls.

| Run | Solved | Median tokens |
| --- | --- | --- |
| 1 | 12 of 40 | 11,235 |
| 10 | 54 of 55 | 756 |
| 20 | 54 of 55 | 265 |
| 37 | 54 of 55 | 132 |
| **Final, 51 hidden tasks** | **23 of 51** | **769** |
| 38, after the final: the code on `main` | 54 of 55 | 394 |

The final used tasks we had never seen, and it shows that we tuned the engine too closely to the practice set. On 112 questions we wrote ourselves it answers 109, but those resemble the practice tasks. After the final we made the replies fuller. On 30 new questions that we kept apart until the end, right answers rose from 18 to 21. The leaderboard shows the version of the final (commit c02fa60). Every run and what it taught us: [docs/RUNS.md](docs/RUNS.md).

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

See it work: start `python demo/demo.py` and open http://127.0.0.1:8790. The page calls the same three endpoints as an agent and shows how much of the source page the agent reads.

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
| `sources.py` | SEC filings, US case law, ACL Anthology, releases, standards, Nobel laureates |
| `fetch.py` | HTTP first, browser only when needed, logins kept apart |
| `extract.py` | Hidden-text and injection cleaning, slices, tables, charts, dates |
| `demo/` | A page to try the engine by hand; the benchmark never uses it |
| `tests/` | Local eval, named after the grader's failure reasons |

What we are building: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md). Plan: [docs/PRD.md](docs/PRD.md). Work split: [docs/TEAM.md](docs/TEAM.md).

## Search coverage

- Direct sources: SEC filings, US court opinions, ACL proceedings, software release notes, RFCs, Python proposals, IANA registries and Nobel laureates.
- Official sites of well-known products and institutions rank above pages about them.
- For a quoted claim about an opinion, slices are ranked with the claim and with the full question. The court's own holding gets a plus; a party's argument gets a minus.
- Tables keep their headers and units. A balance sheet titled after an image file gets its proper name.
- Known limit: results depend on the direct sources and the public web being reachable.

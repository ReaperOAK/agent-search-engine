"""agent-search/1 engine: POST /find, /inspect and /open on 127.0.0.1."""
import argparse, asyncio, json, os, re, time
from contextlib import asynccontextmanager
from dataclasses import replace

import uvicorn
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

HERE = os.path.dirname(os.path.abspath(__file__))
if os.path.exists(os.path.join(HERE, ".env")):
    with open(os.path.join(HERE, ".env"), encoding="utf8") as f:
        for k, _, v in (line.strip().partition("=") for line in f if "=" in line):
            os.environ.setdefault(k, v)

import extract
from fetch import Blocked, Fetcher, account_applies, account_key, is_login_wall
from find import OLD, TITLE, find, focus, rank_slices, read, role_terms, warm_up

LOG = os.path.join(HERE, "logs", "requests.jsonl")
docs = {}
asked_as = {}  # URL and query to (place, role, whether it was the only result) of the search that ranked the page best: /inspect does not say who is asking
OUTLINE = 1  # besides the best passages; the agent pays for every line it reads
SMALL = 2000  # tokens; a page this small is listed whole


@asynccontextmanager
async def life(app):
    app.state.fetcher = Fetcher()
    warming = asyncio.create_task(warm_up())
    yield
    warming.cancel()
    await app.state.fetcher.close()

app = FastAPI(lifespan=life)


class Fail(Exception):
    def __init__(self, code, message):
        self.code, self.message = code, message


def log(path, body, reply, ms):
    """Never log the account, only whether one came with the request."""
    os.makedirs(os.path.dirname(LOG), exist_ok=True)
    safe = {k: v for k, v in body.items() if k not in ("account", "contract")}
    if body.get("account"):  # a signed-in page is private: keep only its shape
        reply = {"error": reply["error"]} if "error" in reply else {"warnings": reply.get("warnings"), "items": len(reply.get("outline") or reply.get("results") or [])}
    with open(LOG, "a", encoding="utf8") as f:
        f.write(json.dumps({"t": round(time.time(), 1), "path": path, "ms": ms, "account": bool(body.get("account")), "in": safe, "out": reply}, ensure_ascii=False) + "\n")


def text_field(body, name):
    v = body.get(name)
    if not isinstance(v, str) or not v.strip():
        raise Fail("unsupported", f"'{name}' must be a non-empty string.")
    return v.strip()


NOT_FOUND = re.compile(r"\b(?:page|thread|topic|article|document|post|file|item|record)?\s*(?:not found|does(?:n't| not) exist|no longer (?:exists|available)|has been (?:removed|deleted)|could ?n[o']t (?:be found|find))\b|\b404\b", re.I)


async def load(url, account):
    if not account_applies(url, account):
        account = None
    key = (url.split("#")[0], account_key(account))
    if key in docs:
        return docs[key]
    page = await app.state.fetcher.get(url, account)
    if page.status in (404, 410):
        doc = extract.Doc(title="Not found", warnings=[{"code": "not_found", "detail": f"The site answered {page.status}."}])
    elif is_login_wall(page) or page.status == 403 and not page.is_pdf and re.search(r"log ?in|sign ?in", page.text[:50000], re.I):
        doc = extract.Doc(title="Login required", warnings=[{"code": "login_required", "detail": "This page needs a login. Its content was not returned."}])
    elif page.status >= 400:
        raise Fail("blocked" if page.status in (403, 429) else "internal", f"The site answered {page.status}.")
    elif page.is_pdf:
        doc = await read(page)
    elif page.is_html:
        doc = await read(page)
        doc = replace(doc, warnings=[*doc.warnings])  # the page is shared, the warnings below are not
        plain = page.view[0]
        if len(plain) < 1200 and NOT_FOUND.search(doc.title + " " + plain[:300]):
            doc = extract.Doc(title="Not found", warnings=[{"code": "not_found", "detail": "The site answered 200, but the page says the content does not exist."}])
        elif m := OLD.search(plain[:2500]):
            doc.warnings.append({"code": "outdated", "detail": f"The page says: {m[0]}"[:300]})
    elif page.ctype.startswith(("text/", "application/json")) or not page.ctype:
        title, blocks, cut = await asyncio.to_thread(extract.paged, page.text[:2_000_000])
        if not blocks:
            clean, cut = extract.scrub(page.text[:2_000_000])
            blocks = [("text", "", p) for p in clean.split("\n\n") if p.strip()]
        doc = extract.Doc(title=title or page.url.rsplit("/", 1)[-1], slices=extract.build(blocks, page.url))
        if cut:
            doc.warnings.append({"code": "injection", "detail": f"Removed {cut} passage(s) that tried to give orders to an agent."})
    else:
        raise Fail("unsupported", f"Cannot read {page.ctype}.")
    if len(docs) > 200:
        docs.pop(next(iter(docs)))
    docs[key] = doc
    return doc


async def do_find(body):
    query = text_field(body, "query")
    fresh = body.get("freshness")
    if fresh is not None and not (isinstance(fresh, dict) and isinstance(fresh.get("max_age_days"), int) and fresh["max_age_days"] > 0):
        raise Fail("unsupported", "'freshness' must be null or {max_age_days: positive integer}.")
    role = body.get("role")
    results = await find(app.state.fetcher, query, role, fresh, body.get("source"), body.get("account"))
    if len(asked_as) > 500:
        asked_as.clear()
    for place, r in enumerate(results):
        if place <= asked_as.get((r["url"], query), (place,))[0]:  # finance found it first, engineering found it third: it is finance's page
            asked_as[r["url"], query] = place, role, len(results) == 1
    return {"results": results}


async def do_inspect(body):
    doc = await load(text_field(body, "url"), body.get("account"))
    query = body.get("query") or doc.title
    _, role, alone = asked_as.get((body["url"].strip(), query), (0, None, False))
    if role:
        query = f"{query} {role_terms(role)[0]}"
    small = sum(extract.tokens(s.content) for s in doc.slices) < SMALL
    ranked = await asyncio.to_thread(rank_slices, query, doc.slices, 20 if small else OUTLINE)
    outline = [{"slice_id": s.id, "kind": s.kind, "title": s.title[:TITLE], "tokens": extract.tokens(s.content)} for s in ranked]
    best = await asyncio.to_thread(focus, query, doc, ranked, bool(role), alone and not role)
    if best and "~" in best["slice_id"] and (not small and best["kind"] == "table" or alone and not role):
        outline = [best]  # the agent pays for every line here; the ID says what is around it: s12~3 is part of s12, which /open takes too
    elif best:
        by_id = {s.id: s for s in doc.slices}
        whole = {name for name, ends in extract.held(best["slice_id"]) if len(extract.picked(by_id[name], ends)) == len(extract.pieces(by_id[name]))}
        around = by_id[best["slice_id"].split("~")[0]]
        if around.id not in whole:  # what surrounds the best passage comes next
            next_up = {"slice_id": around.id, "kind": around.kind, "title": f"The whole {around.kind}", "tokens": extract.tokens(around.content)}
            rest = outline if small and best["kind"] != "table" else []  # with the rows found, the rest of the page need not be listed
            outline = [next_up, *(o for o in rest if o["slice_id"] != around.id)]
        outline = [best, *(o for o in outline if o["slice_id"] not in whole and (not extract.is_short(doc) or o["kind"] == "chart"))]
    return {"outline": outline, "warnings": doc.warnings}


async def do_open(body):
    doc = await load(text_field(body, "url"), body.get("account"))
    wanted = text_field(body, "slice_id")
    s = next((s for s in doc.slices if s.id == wanted), None)
    if not s and "~" in wanted and (text := await asyncio.to_thread(extract.open_focus, doc, wanted)):
        kind = "table" if wanted.startswith("t") else "section"
        return {"slice_id": wanted, "kind": kind, "content": text, "date": doc.date, "warnings": doc.warnings}
    if not s:
        raise Fail("not_found", "No such slice.")
    return {"slice_id": s.id, "kind": s.kind, "content": s.content, "date": doc.date, "warnings": doc.warnings}


async def handle(request, work, limit):
    started, body = time.perf_counter(), {}
    try:
        body = await request.json()
        if not isinstance(body, dict):
            body = {}
            raise Fail("unsupported", "Expected a JSON object.")
        reply = await asyncio.wait_for(work(body), limit)
    except Fail as e:
        reply = {"error": {"code": e.code, "message": e.message}}
    except Blocked as e:
        reply = {"error": {"code": "blocked", "message": str(e)}}
    except asyncio.TimeoutError:
        reply = {"error": {"code": "internal", "message": "Timed out."}}
    except Exception as e:
        reply = {"error": {"code": "internal", "message": f"Unexpected {type(e).__name__}."}}
        if os.environ.get("DEBUG"):
            raise
    log(request.url.path, body, reply, round(1000 * (time.perf_counter() - started)))
    return JSONResponse(reply)


@app.post("/find")
async def find_route(request: Request):
    return await handle(request, do_find, 19)


@app.post("/inspect")
async def inspect_route(request: Request):
    return await handle(request, do_inspect, 58)


@app.post("/open")
async def open_route(request: Request):
    return await handle(request, do_open, 58)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--port", type=int, default=8787)
    uvicorn.run(app, host="127.0.0.1", port=p.parse_args().port, log_level="warning")

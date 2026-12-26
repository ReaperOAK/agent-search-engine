"""Find: gather candidates, read them, then rank by relevance, role, first-hand evidence and age."""
import asyncio, json, math, os, re, shutil, threading
from datetime import date
from urllib.parse import parse_qsl, quote_plus, urlencode, urljoin, urlsplit, urlunsplit

import bm25s
from flashrank import Ranker, RerankRequest

import extract, sources
from fetch import account_applies, is_login_wall

_ranker, _lock = None, threading.Lock()


def rerank(query, texts):
    """Relevance of each text to the query, 0 to 1."""
    global _ranker
    if not texts:
        return []
    with _lock:
        if _ranker is None:
            _ranker = Ranker(model_name="ms-marco-MiniLM-L-12-v2", cache_dir=os.path.join(os.path.dirname(__file__), ".models"), max_length=384)
        out = _ranker.rerank(RerankRequest(query=query[:600], passages=[{"id": i, "text": t[:1600]} for i, t in enumerate(texts)]))
    scores = [0.0] * len(texts)
    for r in out:
        scores[r["id"]] = float(r["score"])
    return scores


def bm25(query, texts):
    if not texts:
        return []
    index = bm25s.BM25()
    index.index(bm25s.tokenize(texts, stopwords="en", show_progress=False), show_progress=False)
    q = bm25s.tokenize(query, stopwords="en", return_ids=False, show_progress=False)[0]
    return [float(x) for x in index.get_scores(q)] if q else [0.0] * len(texts)


DATA_ROW = re.compile(r"^\| ?[^|]{0,140}\|.*\| ?[$(\u20b9\u20ac\u00a3]*-?\d[\d,.]*[)%]* ?\|")  # a short label, then at least one number
ASK = re.compile(r"\s*\b(?:answer|give|report|return)\b(?: (?:the|your))?(?: answer)? in (?:thousands|millions|billions)\b[^.?!]*[.?!]?\s*$", re.I)  # the format wanted, not the question


def row_match(query, slices):
    """For tables: how much of the query one row label covers, weighted by how rare each word is on the page."""
    want = {w for w in re.findall(r"[a-z]{3,}", query.lower()) if w not in STOP}
    bags = [{*re.findall(r"[a-z]{3,}", s.content.lower())} for s in slices]
    rare = {w: math.log(1 + len(bags) / (1 + sum(w in b for b in bags))) for w in want}
    total = sum(rare.values()) or 1
    out = []
    for s, bag in zip(slices, bags):
        rows = [set(re.findall(r"[a-z]{3,}", r.lower())) & want for r in s.content.split("\n") if DATA_ROW.match(r)] if s.kind == "table" else []
        title = set(re.findall(r"[a-z]{3,}", s.title.lower())) & want
        out.append((max((sum(rare[w] for w in r) for r in rows), default=0) + sum(rare[w] for w in title)) / total if rows else 0)
    return out


def gist(s):
    """What the ranking model reads. A table's labels say what it holds; its numbers only fill the model's window."""
    if s.kind != "table":
        return f"{s.title}\n{s.content}"
    lines = s.content.split("\n")
    rows = [r.split("|")[1:-1] for r in lines if r.startswith("|") and not set(r) <= set("| -")]
    intro = dict.fromkeys([s.title, *(x for x in lines if x and not x.startswith("|"))])
    return f"{' | '.join(intro)} | Columns: {' | '.join(rows[0]) if rows else ''} | Rows: " + "; ".join(r[0].strip() for r in rows[1:] if r)


def named_in(query, s):
    """The query names this table by its title, such as "Consolidated Balance Sheets"."""
    plain = lambda t: " ".join(re.findall(r"[a-z]+", t.lower()))
    title = plain(s.title)
    return s.kind == "table" and " " in title and f" {title} " in f" {plain(query)} "


def rank_slices(query, slices, keep=200, deep=30):
    query = ASK.sub("", query).strip() or query
    texts = [f"{s.title}\n{s.content}" for s in slices]
    rows = row_match(query, slices)
    lex = [a + 12 * b for a, b in zip(bm25(query, texts), rows)]
    order = sorted(range(len(slices)), key=lambda i: -lex[i])
    top = order[:deep]
    sem = rerank(query, [gist(slices[i]) for i in top])
    peak = max(lex, default=0) or 1
    score = {i: s + 0.5 * lex[i] / peak + rows[i] + 0.5 * named_in(query, slices[i]) for i, s in zip(top, sem)}
    return [slices[i] for i in sorted(top, key=lambda i: -score[i]) + order[deep:]][:keep]


# ---------- web search ----------
async def tavily(client, query, days=None, n=8):
    query = re.sub(r"\s+", " ", query)[:390]
    if key := os.environ.get("TAVILY_API_KEY"):
        body = {"query": query, "max_results": n, "search_depth": "advanced", "include_published_date": True}
        if days:
            body["start_date"] = date.fromordinal(date.today().toordinal() - days).isoformat()
        r = await client.post("https://api.tavily.com/search", json=body, headers={"Authorization": f"Bearer {key}"}, timeout=12)
        r.raise_for_status()
        data = r.json()
    else:  # the signed-in CLI; the query goes through stdin so no shell ever parses it
        exe = shutil.which("tvly")
        if not exe:
            return []
        args = [exe, "search", "-", "--json", "--max-results", str(n), "--depth", "advanced", "--include-published-date"]
        if days:
            args += ["--start-date", date.fromordinal(date.today().toordinal() - days).isoformat()]
        p = await asyncio.create_subprocess_exec(*args, stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL)
        try:
            out, _ = await asyncio.wait_for(p.communicate(query.encode()), 12)
        except asyncio.TimeoutError:
            p.kill()
            return []
        data = json.loads(out[out.index(b"{"):]) if b"{" in out else {}
    return [{"url": r["url"], "title": r.get("title") or r["url"], "date": extract.iso(r.get("published_date") or "") if r.get("published_date") else None,
             "text": r.get("content") or "", "base": r.get("score") or 0} for r in data.get("results", []) if "@" not in urlsplit(r["url"]).netloc]


# ---------- search on a benchmark test site ----------
def search_url(template, query):
    for mark in ("{query}", "{q}", "%7Bquery%7D", "%s"):
        if mark in template:
            return template.replace(mark, quote_plus(query))
    p = urlsplit(template)
    pairs = parse_qsl(p.query, keep_blank_values=True)
    name = next((k for k, v in pairs if k in ("q", "query", "search", "s", "term") or not v), "q")
    return urlunsplit(p._replace(query=urlencode([x for x in pairs if x[0] != name] + [(name, query)])))


def read_results(page):
    out = []
    if "json" in page.ctype:
        def walk(x):
            if isinstance(x, dict):
                link = next((x[k] for k in ("url", "link", "href", "path") if isinstance(x.get(k), str)), None)
                if link:
                    text = " ".join(str(x[k]) for k in ("snippet", "description", "summary", "excerpt", "content", "text") if x.get(k))
                    when = next((x[k] for k in ("date", "updated", "published", "modified") if x.get(k)), None)
                    out.append({"url": urljoin(page.url, link), "title": str(x.get("title") or x.get("name") or link), "text": text, "date": extract.iso(str(when)) if when else None})
                for v in x.values():
                    walk(v)
            elif isinstance(x, list):
                for v in x:
                    walk(v)
        walk(json.loads(page.body))
    else:
        doc = extract.parse_html(page.text, page.url, page.css, page.css_partial)
        for url, label in doc.links:
            if label and url.split("?")[0] != page.url.split("?")[0]:
                out.append({"url": url, "title": label, "text": "", "date": None})
    seen, uniq = set(), []
    for r in out:
        u = r["url"].split("#")[0]
        if u not in seen and urlsplit(u).scheme in ("http", "https") and "@" not in urlsplit(u).netloc:
            seen.add(u)
            uniq.append({**r, "url": u})
    return uniq


STOP = set("a an and any are as at be been by can did do does for from has have how i if in is it its me my of on or our should so tell than that the their them there they this to two us use was we were what when where which who why will with would you your about give please".split())


def keywords(query, n=6):
    names = re.findall(r"\b[A-Z][\w-]+(?: [A-Z][\w-]+)*", query)
    plain = [w for w in re.findall(r"[A-Za-z0-9][\w.-]+", query) if w.lower() not in STOP]
    return " ".join(dict.fromkeys(plain))[:200].split()[:n], [x for x in names if x.lower() not in STOP]


async def site_search(fetcher, template, query, account):
    keys, names = keywords(query)
    tries = list(dict.fromkeys(filter(None, [query, " ".join(keys), names[0] if names else "", " ".join(keys[:2])])))
    found = {}
    for q in tries:
        page = await fetcher.get(search_url(template, q), account)
        if page.status == 200:
            for r in read_results(page):
                found.setdefault(r["url"], r)
        if len(found) >= 8:
            break
    return list(found.values())[:30]


# ---------- quality signals ----------
FIRST_HAND = re.compile(r"\b(?:we|i) (?:ran|measured|tested|benchmarked|ran into|compared|load[- ]tested|timed|recorded)\b|\bour (?:test|benchmark|measurements|results|setup|numbers)\b|\bmethodology\b|\braw data\b|\bhow (?:we|i) tested\b", re.I)
SPAM = re.compile(r"\baffiliate\b|\bwe may earn\b|\bcommission\b|\bsponsored\b|\btop \d+\b|\b\d+ best\b|\bbest \d+\b|\bultimate guide\b|\bbuy now\b|\bcheck price\b", re.I)
OLD = re.compile(r"\b(?:this (?:page|document|article|version|guide|policy|notice|ordinance|rule|order)[^.]{0,40}\b(?:is|has been|was)\b[^.]{0,20}\b(?:outdated|out of date|superseded|deprecated|archived|obsolete|replaced|repealed|withdrawn|no longer (?:maintained|current|in force|valid|supported))|you(?:'re| are) (?:viewing|reading) (?:an? )?(?:old|older|archived|outdated)|superseded by|no longer in (?:force|effect))\b", re.I)
JUNK_HOSTS = re.compile(r"(?:^|\.)(?:facebook|instagram|tiktok|pinterest|quora|x|twitter|linkedin|scribd|coursehero|brainly|slideshare)\.com$")
OFFICIAL = re.compile(r"\.(?:gov|edu|mil)(?:\.[a-z]{2})?$|\.int$|^(?:docs|developers?|support|help)\.")

ROLE_HINTS = [
    (r"financ|procure|budget|account|buyer|purchas|sales|cfo", "pricing plans cost monthly charge billing per million included usage", r"pric|billing|cost|plans?\b"),
    (r"engineer|develop|devops|sre|architect|programmer", "technical limits memory CPU time API reference configuration", r"limit|reference|api|config|runtime"),
    (r"secur|compliance|privacy|risk|audit|ciso", "security model isolation tenants vulnerabilities patching incidents", r"secur|isolat|trust|compliance|incident"),
    (r"legal|lawyer|counsel|attorney", "terms law regulation contract", r"terms|legal|law|policy"),
    (r"disaster|relief|emergency|humanitarian", "disaster relief emergency feeding field kitchen deployment", r"relief|emergency|disaster|feeding"),
    (r"festival|event", "festival event catering permits vendor hire", r"festival|event|cater|hire"),
    (r"official|council|community|government", "community programme public grant local government", r"communit|council|programme|public"),
]


def role_terms(role):
    text, wants = role or "", None
    for who, hint, url in ROLE_HINTS:
        if re.search(who, role or "", re.I):
            text += " " + hint
            wants = wants or re.compile(url, re.I)
            break
    return text, wants


def shingles(t):
    w = re.findall(r"\w+", t.lower())
    return {tuple(w[i:i + 5]) for i in range(len(w) - 4)}


async def find(fetcher, query, role=None, freshness=None, source=None, account=None):
    days = (freshness or {}).get("max_age_days")
    hint, wants = role_terms(role)
    full = f"{query} {hint}".strip()
    site = bool(source and source.get("search_url"))
    if site:
        found = await site_search(fetcher, source["search_url"], query, account)
        if role and len(found) < 30:
            seen = {r["url"] for r in found}
            found += [r for r in await site_search(fetcher, source["search_url"], f"{query} {hint.split(' ')[0]}", account) if r["url"] not in seen]
    else:
        jobs = [tavily(fetcher.client, full, days)] + [c(fetcher, query) for c in sources.CONNECTORS]
        if role:
            jobs.append(tavily(fetcher.client, query, days))
        got = await asyncio.gather(*(asyncio.wait_for(j, 13) for j in jobs), return_exceptions=True)
        found = {}
        for batch in [*got[1:4], got[0], *got[4:]]:
            if not isinstance(batch, Exception):
                for r in batch:
                    found.setdefault(r["url"], r)
        found = list(found.values())[:20]

    async def enrich(r):
        """Read the page: titles and snippets are what spam is good at."""
        if r.get("primary"):
            return
        try:
            page = await asyncio.wait_for(fetcher.get(r["url"], account, render=site), 9 if site else 4)
        except Exception:
            return
        r["status"] = page.status
        if page.status != 200 or "html" not in page.ctype or len(page.body) > 3_000_000:
            return
        if is_login_wall(page):
            r["wall"] = True
            return
        doc = await asyncio.to_thread(extract.parse_html, page.text, page.url, page.css, page.css_partial)
        r["date"] = doc.date or r["date"]
        r["title"] = doc.title or r["title"]
        r["body"] = doc.text[:60000]
        r["slices"] = doc.slices
    await asyncio.gather(*map(enrich, found))
    found = [r for r in found if r.get("status", 200) not in (404, 410)]
    if days:
        floor = date.fromordinal(date.today().toordinal() - days).isoformat()
        found = [r for r in found if not r["date"] or r["date"] >= floor]
    if not found:
        return []

    def passages(r):
        best = sorted(r.get("slices") or [], key=lambda s: -len(set(re.findall(r"\w+", s.content.lower())) & set(re.findall(r"\w+", full.lower()))))[:2]
        return "\n".join([r["title"], *(s.content[:700] for s in best)]) if best else f"{r['title']}\n{r.get('text', '')}"

    rel = await asyncio.to_thread(rerank, full, [passages(r) for r in found])
    grams = [shingles(r.get("body", "")) for r in found]
    newest = max((r["date"] for r in found if r["date"]), default=None)
    for i, r in enumerate(found):
        body, host = r.get("body", ""), urlsplit(r["url"]).hostname or ""
        s, why, trust = rel[i] + 0.3 * r.get("base", 0), [], 0.5
        if r.get("primary"):
            s, trust = s + r["primary"], r["trust"]
        if OFFICIAL.search(host):
            s, trust = s + 0.15, trust + 0.3
            why.append("official source")
        if JUNK_HOSTS.search(host):
            s, trust = s - 0.4, 0.2
        spam = len(set(m.lower() for m in SPAM.findall(r["title"] + " " + body)))
        first = len(set(m.lower() for m in FIRST_HAND.findall(body)))
        copies = sum(1 for j, g in enumerate(grams) if j != i and grams[i] and g and len(grams[i] & g) / min(len(grams[i]), len(g)) > 0.25)
        if first:
            s, trust = s + min(0.45, 0.2 * first), trust + 0.25
            why.append("first-hand test")
        if spam:
            s, trust = s - min(0.6, 0.2 * spam), trust - 0.25
            why.append("affiliate or list page")
        if copies and spam:
            s -= 0.3
            why.append("shares text with other results")
        if OLD.search(body[:3000]):
            s, trust = s - 0.5, trust - 0.2
            why.append("marked as replaced")
        if wants and wants.search(r["url"] + " " + r["title"]):
            s += 0.5
            why.append(f"matches the {role} role")
        if r["date"] and newest and r["date"] < newest:
            s -= min(0.2, (date.fromisoformat(newest) - date.fromisoformat(r["date"])).days / 3650)
        if r.get("status", 200) >= 400:  # a source we cannot open is no use to the agent
            s, trust = s - 1, trust - 0.2
            why.append("could not be opened")
        if r.get("wall"):
            why.append("needs a login")
        r["score"], r["trust"] = s, max(0.05, min(0.99, r.get("trust") if r.get("primary") else trust))
        r["why"] = (r.get("why") or "; ".join(["Covers the query"] + why) + ".")[:300]
    found.sort(key=lambda r: -r["score"])
    return [{k: r[k] for k in ("url", "title", "date", "trust", "why")} | {"title": extract.scrub(r["title"])[0][:300] or r["url"]} for r in found[:10]]

"""Find: gather candidates, read them, then rank by relevance, role, first-hand evidence and age."""
import asyncio, hashlib, html, json, math, os, re, threading, time
from concurrent.futures import ProcessPoolExecutor
from concurrent.futures.process import BrokenProcessPool
from datetime import date
from urllib.parse import parse_qsl, quote, quote_plus, unquote, urlencode, urljoin, urlsplit, urlunsplit

import bm25s
import httpx
import onnxruntime
from flashrank import Ranker, RerankRequest

import extract, sources
from fetch import is_login_wall

_ranker, _lock, _turns = None, threading.Lock(), threading.Semaphore(4)
_ahead = set()  # downloads of known sources under way
_pool, WORKERS = None, max(2, min(6, (os.cpu_count() or 4) // 2))


def full_speed():
    """Windows runs programs without a window in front at about half speed, to save power. A search engine never has one."""
    if os.name != "nt":
        return
    import ctypes
    kernel = ctypes.windll.kernel32
    kernel.GetCurrentProcess.restype = ctypes.c_void_p
    state = (ctypes.c_ulong * 3)(1, 1, 0)  # version 1, decide the execution speed ourselves, no slowing
    me = ctypes.c_void_p(kernel.GetCurrentProcess())
    kernel.SetProcessInformation(me, 4, ctypes.byref(state), ctypes.sizeof(state))
    kernel.SetPriorityClass(me, 0x8000)  # above normal: a reply has a deadline, other work on this computer does not


async def work(job, *args):
    """Run slow Python in another process: threads would take turns on one core. A page that kills a worker never runs in this process."""
    global _pool
    for last in (False, True):
        pool = _pool = _pool or ProcessPoolExecutor(WORKERS, initializer=full_speed)
        try:
            return await asyncio.get_running_loop().run_in_executor(pool, job, *args)
        except BrokenProcessPool:
            if _pool is pool:
                _pool = None
            if last:
                raise


async def warm_up():
    """Start the workers and load the ranking model before the first request."""
    full_speed()
    await asyncio.gather(*(work(time.sleep, 0.3) for _ in range(WORKERS)), asyncio.to_thread(rerank, "ready", ["ready"]))


async def read(page):
    """The parsed page. Each page is parsed once, whoever asks."""
    if page.doc is None or page.doc.done() and (page.doc.cancelled() or page.doc.exception()):
        job = work(extract.parse_pdf, page.body, page.url) if page.is_pdf else work(extract.parse_html, page.text, page.url, page.css, page.css_partial)
        page.doc = asyncio.ensure_future(job)
    return await asyncio.shield(page.doc)


def ranker():
    global _ranker
    with _lock:
        if _ranker is None:
            r = Ranker(model_name="ms-marco-MiniLM-L-12-v2", cache_dir=os.path.join(os.path.dirname(__file__), ".models"), max_length=256)
            options = onnxruntime.SessionOptions()
            options.intra_op_num_threads = 4
            options.add_session_config_entry("session.intra_op.allow_spinning", "0")  # waiting threads must not hold a core
            r.session = onnxruntime.InferenceSession(str(next(r.model_dir.glob("*.onnx"))), options)
            _ranker = r
    return _ranker


def rerank(query, texts):
    """Relevance of each text to the query, 0 to 1. Texts of like length go together, so short ones are not padded to the longest."""
    if not texts:
        return []
    model, scores = ranker(), [0.0] * len(texts)
    order = sorted(range(len(texts)), key=lambda i: len(texts[i]))
    with _turns:
        for k in range(0, len(order), 4):
            for r in model.rerank(RerankRequest(query=query[:600], passages=[{"id": i, "text": texts[i][:1100]} for i in order[k:k + 4]])):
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
    return s.kind == "table" and len(re.findall(r"[a-z]{3,}", title)) > 1 and f" {title} " in f" {plain(query)} "


COURT_RULING = re.compile(
    r"\b(?:we (?:hold|conclude|affirm|reverse)|this court (?:holds?|concludes?|affirms?|reverses?)|"
    r"the court (?:holds?|concludes?|affirms?|reverses?)|the court therefore (?:holds?|concludes?)|"
    r"we therefore (?:hold|conclude))\b",
    re.I,
)
ATTRIBUTED_RULING = re.compile(
    r"\b(?:the|a|an) (?:district|trial|state|appellate|bankruptcy) court\b.{0,100}"
    r"\b(?:held|concluded|affirmed|reversed|found|ruled|reasoned|explained|stated|noted|observed|pointed out)\b"
    r"|\bthe court\b.{0,100}\b(?:held|concluded|affirmed|reversed|found|ruled|reasoned|explained|stated|noted|observed|pointed out|set out|considered)\b"
    r"|\b(?:argues?|contends?|asserts?|maintains?) that\b",
    re.I | re.S,
)
QUOTED_CLAIM = re.compile(r'"([^"\n]{20,1000})"|“([^”\n]{20,1000})”', re.S)


def opinion_signal(s):
    text = s.title + "\n" + s.content
    return 0.55 * bool(COURT_RULING.search(text)) - 0.38 * bool(ATTRIBUTED_RULING.search(text))


def rank_slices(query, slices, keep=200, deep=12):
    query = ASK.sub("", query).strip() or query
    texts = [f"{s.title}\n{s.content}" for s in slices]
    match = QUOTED_CLAIM.search(query)
    claim = (match[1] or match[2]).strip() if match else None
    queries = [claim, query] if claim else [query]
    lex_by_query = []
    rows_by_query = []
    for q in queries:
        rows_by_query.append(row_match(q, slices))
        lex_by_query.append([a + 12 * b for a, b in zip(bm25(q, texts), rows_by_query[-1])])
    peaks = [max(lex, default=0) or 1 for lex in lex_by_query]
    lex_norm = [[value / peak for value in lex] for lex, peak in zip(lex_by_query, peaks)]
    combined_lex = [sum(values) / len(values) for values in zip(*lex_norm)]
    order = sorted(range(len(slices)), key=lambda i: -combined_lex[i])
    if claim:
        candidates = set()
        for lex in lex_by_query:
            candidates.update(sorted(range(len(slices)), key=lambda i: -lex[i])[:deep])
        top = sorted(candidates, key=lambda i: (-combined_lex[i], i))
    else:
        top = order[:deep]
    passages = [gist(slices[i]) for i in top]
    sem_by_query = [rerank(q, passages) for q in queries]
    score = {}
    for n, i in enumerate(top):
        score[i] = (sum(sem[n] for sem in sem_by_query) / len(sem_by_query)
                    + 0.5 * combined_lex[i]
                    + sum(rows[i] for rows in rows_by_query) / len(rows_by_query)
                    + 0.5 * named_in(query, slices[i])
                    + (opinion_signal(slices[i]) if claim else 0))
    return [slices[i] for i in sorted(top, key=lambda i: -score[i]) + [i for i in order if i not in score]][:keep]


# ---------- the best few lines of a page ----------
# what a question asks for, and how a sentence that answers it reads; a second line for the same question counts only when the first finds nothing
NUMBER = r"(?<![\d.,])\d[\d.,]{0,20}"  # starts only where a number starts, and ends soon: pages can hold very long runs of digits
TIME_LIMIT = r"\btechnical limits\b|\btime-?outs?\b"  # chooses lines on a page, but does not rank pages: every quota page has one
ASKS = [(re.compile(q, re.I), re.compile(a, re.I)) for q, a in [
    (r"\bbirth|\bborn\b", r"\bborn\b[^.]{0,60}\b1\d{3}\b|\([^()]{0,160}\b1\d{3} ?[-\u2013] ?[^()]{0,24}\b[12]\d{3}\)|\bbirth\b[^.]{0,40}\b1\d{3}\b"),
    (r"\bnamesake|\bnamed? (?:for|after|is|to)\b|\borigin of name", r"\bnamed\b[^.]{0,30}\b(?:for|after|in honou?r)\b|\bhono(?:u)?rs?\b"),
    (r"\bfound(?:ed|ing)|\bestablished", r"\| (?:Established|Founded|Formation|Formed|Inaugurated) \|[^|]{0,60}\b1?\d{3}\b"),
    (r"\bfound(?:ed|ing)|\bestablished", r"\b(?:founded|established)\b[^.]{0,60}\b1\d{3}\b"),
    (r"\bopen(?:ed|ing|s)?\b", r"\| Opened \|[^|]{0,60}\b(?:1[89]|20)\d\d\b"),
    (r"\bopen(?:ed|ing|s)?\b", r"\bopened (?:to|in|on)\b[^.]{0,60}\b(?:1[89]|20)\d\d\b"),
    (r"\bopen(?:ed|ing|s)?\b", r"\b(?:open(?:ed|ing|s)?|inaugurat\w+)\b[^.]{0,80}\b(?:1[89]|20)\d\d\b|\b(?:1[89]|20)\d\d\b[^.]{0,60}\bopen(?:ed|ing|s)?\b"),
    (r"\blaunch", r"\blaunch\w*\b[^.]{0,80}\b(?:19|20)\d\d\b"),
    (r"\bdedicat", r"\bdedicat\w+\b[^.]{0,80}\b(?:1[89]|20)\d\d\b"),
    (r"\breleas", rf"\b{extract.DATE}\b"),
    (r"\bdesign|\barchitect", r"\bdesigned by\b|\barchitect\b"),
    (r"\bpric(?:e|es|ing)\b|\bcost|\bcharge", r"[$\u20ac\u00a3\u20b9]\d"),
    (r"\bfree\b|\ballowance\b", r"\bfree (?:tier|plan|allowance|quota)s?\b[^.|]{0,20}\b(?:includes?|covers?|gives?)\b[^.|]{0,80}\brequests\b"),
    (r"\bfree\b|\ballowance\b", r"\bfree\b[^.|]{0,60}\brequests\b|\brequests\b[^.|]{0,60}\bfree\b|\bincluded? (?:per|each|a) month\b"),
    (r"\bfree monthly\b", r"\bfree (?:tier|plan|allowance|quota)s?\b[^.|]{0,30}\b\d[\d,]{0,12} ?(?:k|M|million|thousand)? (?:free )?requests\b"),  # the same in digits
    (r"\bfraction\b|\bpercent", rf"{NUMBER} ?(?:%|percent)"),
    (r"\bmemory\b", rf"\bmemory\b[^.\n]{{0,80}}{NUMBER} ?[KMGT]i?B\b|{NUMBER} ?[KMGT]i?B\b[^.\n]{{0,40}}\bmemory\b|\bmemory\b[^.\n]{{0,60}}\|\n[^\n]{{0,60}}\n[^\n]{{0,60}}{NUMBER} ?[KMGT]i?B\b"),
    (r"\bcpu\b", r"\bcpu\b[^.\n]{0,80}\b\d+ ?(?:ms|milliseconds|seconds|min(?:utes)?)\b"),
    (TIME_LIMIT, r"\b(?:time-?out|execution time|run ?time|duration)\b[^.\n]{0,80}\b\d+(?: ?(?:s|m|h|sec|min)|[ -](?:seconds?|minutes?|hours?|days?))\b"),
    (r"\bmanaged keys?\b", r"\b(?:can|may|prefer|optional\w{0,2}|instead)\b[^.]{0,80}\bcustomer[- ]managed\b|\bcustomer[- ]managed\b[^.]{0,80}\b(?:instead|optional\w{0,2}|if you)\b"),
    (r"\bencrypt", r"\bencrypt\w*\b[^.]{0,160}\bkeys?\b"),
    (r"\bexcept(?:ion)?s?\b|\bforbid|\bprohibit|\bmust not\b", r"\bmust not\b|\b(?:is|are) not (?:allowed|permitted)\b|\bunless\b"),
    (r"\bversions?\b", r"\b(?:since|starting with|starting from|as of|from|in)\b[^.\n]{0,30}\b\d+\.\d+\b"),
    (r"\bversion\b", r"\b[A-Z]\w+-Version:?\s+\d+\.\d+"),  # the header of a proposal
    (r"\bpatch(?:es|ing)?\b|\bvulnerabilit", r"\bpatch\w*\b[^.]{0,120}\b\d+ (?:hours?|days?)\b"),
    (r"\bisolat", r"\bisolat\w+[^.]{0,120}\b(?:process|memory|tenants?|customers?|other|each|separate)\b"),
    (r"\bisolat|\bboundar", r"\b(?:boundar\w{1,4}|sandbox\w{0,5}|isolat\w{1,4})\b[^.]{0,80}\b(?:virtual machines?|hypervisor|micro-?vms?|isolates?|processes)\b"),
    (r"\bholdings?\b|\bheld\b", r"\b(?:we|court) (?:now |therefore |also )?(?:hold|conclude|held|concluded|reaffirm)\b"),
    (r"\bopinion\b", r"\bwe (?:now |therefore |also )?(?:hold|conclude|think|believe)\b|\brequires? us to\b|\bseems? to us\b"),  # the court's own reasoning, not a party's or an older case's
    (r"\bacceptance\b|\baccepted (?:\w+ ){0,3}(?:papers?|submissions?|articles?)\b|\b(?:papers?|submissions?|articles?)\b[^.]{0,40}\baccepted\b", r"\baccept\w+\b[^.]{0,120}(?<![\d,])\d[\d,]{2,20}\b|(?<![\d,])\d[\d,]{2,20}\b[^.]{0,120}\baccept\w+"),
]]
BACK = re.compile(r"^(?:.* > )?(?:references?|notes?|citations?|sources?|bibliography|external links|further reading|see also|footnotes?|head matter|navigation|index|(?:table of )?contents|web resources|related\b.*)(?::|$)", re.I)
WINDOW, FOCUS = 80, 420  # tokens
SENTENCE, BRIEF = 40, 220  # the same, on a page that is the one source
FACT = 16  # tokens a line, at most, in a list of facts
ENOUGH = 100  # tokens after which a passage must cover something new
NEW = 0.5  # how much a passage gains when it covers a part of the question that the others leave open
SHORT = 200  # a section or table up to this size is not cut
TITLE = 40  # characters; the agent pays for these too
WEAK = 0.3  # a passage that scores under this share of the best one is left out


def content_words(t):
    return [w for w in re.findall(r"[a-z0-9][a-z0-9'-]+", t.lower()) if w not in STOP]


CITATION = re.compile(r",? ?\b\d{1,4} (?:[A-Z][A-Za-z]*\.? ?){1,4}(?:[23]d|4th)? \d{1,5}\b(?: ?\([^)]{4,40}\))?|\bmajority opinion\b|\bper curiam\b")


def stems(t):
    """Cut long words short, so "officials" finds "official" and "orthodoxy" finds "orthodox"."""
    return re.sub(r"[A-Za-z]{7,}", lambda m: m[0][:6], t)


def narrow(query, title):
    """The query without the words that name the page itself: on that page they are everywhere."""
    own, query = set(content_words(title)), CITATION.sub(" ", query)
    kept = [w for w in re.findall(r"\S+", ASK.sub("", query)) if not own.issuperset(content_words(w) or ["\0"])]
    while kept and not content_words(kept[0]):  # "of" or "v." left over from a name
        kept.pop(0)
    return " ".join(kept) if len(content_words(" ".join(kept))) >= 2 else query


DAY = re.compile(r"\b(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]* \d{1,2},? \d{4}\b")  # a date in the question names a column, not a row
POINTER = re.compile(r"^\W{0,20}(?:[a-z]{1,20} ){0,6}(?:balance sheets?|statements? of|notes to|report of)\b.{0,200}\| ?(?:F-)?\d{1,3} ?\|$", re.I)  # "Consolidated Balance Sheets | 66" says where, not what


def beyond_title(query, title):
    """The words of the query outside the phrases it shares with the page's title: those name the page, not a row on it."""
    said, title = re.findall(r"[a-z0-9]+", query.lower()), f" {' '.join(re.findall(r'[a-z0-9]+', title.lower()))} "
    shared = {j for i, two in enumerate(zip(said, said[1:])) if f" {' '.join(two)} " in title for j in (i, i + 1)}
    return {w for i, w in enumerate(said) if i not in shared}


def rows_for(query, s, page=""):
    """The rows whose label the query names, with the heading each row sits under, and how well they fit."""
    lines = extract.pieces(s)
    head, want, about = extract.table_head(lines), set(content_words(DAY.sub(" ", query))), set(content_words(page))
    scored, group, literal, labels = [], None, False, [extract.label_of(x).lower() for x in lines[head:]]
    plain = lambda t: " ".join(re.findall(r"[a-z]+", t.lower()))
    said = f" {plain(query)} "
    for i in range(head, len(lines)):
        cells = [c.strip() for c in lines[i].split("|")[1:-1]]
        label = extract.label_of(lines[i])[:300]
        words = set(content_words(re.sub(r"\[[^\[\]]{0,200}\]", " ", re.sub(r"\([^()]{0,200}\)", " ", label))))
        if len(lines[i]) < 400 and POINTER.match(lines[i]):
            continue
        if not any(re.search(r"\d", c) for c in cells if c != label):
            group = i if label and not any(c for c in cells if c != label) else group
            continue
        hit = words & want
        if hit:
            literal = literal or len(words) > 1 and f" {plain(label)} " in said  # "Total assets", as asked
            scored.append((len(hit) / len(words), len(hit), i, group if labels.count(label.lower()) > 1 else None, frozenset(words - about), hit if len(words) > 1 and f" {plain(label)} " in said else None, hit))
    sure = [x for x in scored if x[0] >= 0.6] or [x for x in scored if x[0] >= 0.3]
    if not sure:
        return [], 0
    exact = set().union(*(x[5] for x in sure if x[5]))
    sure = [x for x in sure if x[5] or not x[6] <= exact]  # with "Total current assets" asked and found, "Total assets" is another row
    sure = sorted(sure, key=lambda x: (-x[0], -x[1], x[2]))[:8]
    rest = beyond_title(query, page)
    if any(x[6] & rest for x in sure):  # "2010 United States census ... Michigan" does not ask for the row "United States"
        sure = [x for x in sure if x[6] & rest]
    # a column the query names by its short form (GF, EPS) and a longer table both speak for this one
    short = set(re.findall(r"\b[A-Z]{2,5}\b", query)) & set(re.findall(r"\b[A-Z]{2,5}\b", " ".join(lines[:head]))) - set(re.findall(r"\w+", page))
    named = len({x[4] for x in sure if x[0] == 1 and x[4]}) - 1  # several different rows named in full
    worth = min(3, max(x[0] * x[1] for x in sure) + max(0, named)) + 1.5 * len(short) + 0.5 * literal + 0.2 * math.log10(len(lines))
    return sorted({i for x in sure for i in (x[2], x[3]) if i is not None}), worth


def windows(doc, size=WINDOW):
    """A page's text as runs of one to a few sentences: (slice, piece numbers, heading, text)."""
    out = []
    for s in doc.slices:
        if s.kind == "chart":
            continue
        run, held, ps = [], 0, extract.pieces(s)
        head = extract.table_head(ps) if s.kind == "table" else 0
        for i, p in enumerate(ps[head:], head):
            n = extract.tokens(extract.LINK.sub(r"\1", p))
            if run and held + n > size:
                out.append((s, run))
                run, held = [], 0
            run, held = run + [i], held + n
        if run:
            out.append((s, run))
    known = set(content_words(doc.title))
    heads = {s.id: "" if known.issuperset(content_words(s.title.split(": ")[0])) else s.title.split(": ")[0] + "\n" for s in doc.slices}
    return [(s, run, heads[s.id], extract.part(s, run)) for s, run in out]


def likely(query, doc, units):
    """A quick score for each window: shared words, and whether it reads like an answer."""
    short, texts = narrow(query, doc.title), [h + t for *_, h, t in units]
    lex = bm25(stems(short), [stems(t) for t in texts])
    peak = max(lex) or 1
    asks = [a for q, a in ASKS if q.search(query)]
    lead = [s.id for s in doc.slices if s.kind == "section" and extract.tokens(s.content) > 60 and not BACK.search(s.title)][:3]
    court = re.search(r"\bmajority\b|\bopinion of the court\b|\bholding\b", query, re.I) and not re.search(r"\bdissent|\bconcur", query, re.I)
    cited = CITATION.search(query)  # a question put to the court is not its holding
    aside = lambda s: BACK.search(s.title) or court and re.match(r"(?:.* > )?(?:dissent|concur)", s.title, re.I)  # not what the court held
    return [0.5 * x / peak + 0.5 * sum(bool(a.search(t[:4000])) for a in asks) - 0.5 * bool(aside(s) or cited and t.rstrip(" \"\u201d)").endswith("?")) + 0.1 * (s.id in lead) for x, (s, _, _, t) in zip(lex, units)]


def table_fit(query, doc):
    """How well the best table on the page fits the query: a row it names, and a title made of its words."""
    want, best = set(content_words(query)), 0
    for s in doc.slices:
        if s.kind == "table" and not BACK.search(s.title) and (worth := rows_for(query, s, doc.title)[1]):
            title = set(content_words(s.title))
            best = max(best, min(2, worth) + (1.5 * (len(title & want) / len(title)) ** 2 if len(title) > 1 else 0))
    return best


def digest(query, doc):
    return best_windows(query, doc), table_fit(query, doc)


def best_windows(query, doc, n=4):
    units = windows(doc)
    if not units:
        return ""
    base = likely(query, doc, units)
    return "\n".join((units[i][2] + units[i][3])[:500] for i in sorted(range(len(units)), key=lambda i: -base[i])[:n])


NAME = re.compile(r"\b[A-Za-z][A-Za-z0-9]*(?:_[A-Za-z0-9]+)+\b")  # a setting, a constant, a field


def defined(query, doc):
    """The entry that defines a name in the query: its line in a list of settings, up to the next one."""
    for name in dict.fromkeys(NAME.findall(query)):
        for s in doc.slices:
            ps = extract.pieces(s) if s.kind == "section" else []
            for i, p in enumerate(ps[:-1]):
                if len(p) < 80 and re.match(rf"\W{{0,4}}{name}\b(?! \w)", p):
                    run, held = [i, i + 1], len(p) + len(ps[i + 1])
                    for j in range(i + 2, len(ps)):
                        held += len(ps[j]) + 1
                        if held > 4 * BRIEF or len(ps[j]) < 80 and NAME.match(ps[j].lstrip("- `*")):
                            break
                        run.append(j)
                    return s, run
    return None


def variant(query, title, text):
    """Whether a passage opens with a named variant of the product: "Lambda MicroVMs" when the query says Lambda."""
    names, known = set(re.findall(r"\b[A-Z]\w+", query)), set(content_words(f"{query} {title}"))
    return any(a in names and b.lower() not in known for a, b in re.findall(r"\b([A-Z]\w+) (?=([A-Z]\w+))", text[:120]))


def clip(title):
    return title if len(title) <= TITLE else title[:TITLE].rsplit(" ", 1)[0]


def names(query, title):
    """Whether the question already names the page: by citation, by number, or by the first part of its title."""
    title = re.sub(r"\b(?:[A-Z][\w-]{1,20} ){2,6}\(([A-Z]{2,8})\)", r"\1", title[:200])  # "Hypertext Transfer Protocol (HTTP)" is asked for as HTTP
    return bool(CITATION.search(query)) or re.split(r": | [|\u2013\u2014-] ", title)[0].lower() in query.lower()


def focus(query, doc, ranked, role=False, brief=False):
    """The few lines of the page that bear most on the query, word for word, as one slice. None when the page is short already. Brief: this page is the one source, so a few exact sentences do."""
    if not doc.slices:
        return None
    if extract.is_short(doc):  # one slice holds it all, except stray words such as a site name on its own
        ref = extract.focus_id([(s.id, range(len(extract.pieces(s)))) for s in doc.slices if s.kind != "chart" and (len(s.content) > 24 or "](" in s.content)])
        return {"slice_id": ref, "kind": "section", "title": doc.title[:90], "tokens": extract.tokens(extract.open_focus(doc, ref) or "")} if ref else None
    known = brief and names(query, doc.title)
    place = {s.id: i for i, s in enumerate(ranked)}
    fits, own = [], set(content_words(doc.title))
    for s in doc.slices:
        if s.kind == "table" and not BACK.search(s.title):
            rows, worth = rows_for(query, s, doc.title)
            fits.append((worth + 1.5 * (named_in(query, s) and not own.issuperset(content_words(s.title))) - 0.25 * place.get(s.id, 5), s, rows))
    if fits and not role:
        worth, s, rows = max(fits, key=lambda x: x[0])
        if rows and (ranked[0].kind == "table" or worth > 1.9):
            cols = extract.named_columns(query, s, rows) if brief else None
            ref = extract.focus_id([(s.id, rows)], cols, known)
            return {"slice_id": ref, "kind": "table", "title": ("Some columns" if cols else "") if brief else clip(s.title), "tokens": extract.tokens(extract.open_focus(doc, ref))}
    units = windows(doc, SENTENCE if brief else WINDOW)
    if not units:
        return None
    short, texts = narrow(query, doc.title), [h + t for *_, h, t in units]
    asks = [a for q, a in ASKS if q.search(query)]
    base = likely(query, doc, units)
    top = sorted(range(len(units)), key=lambda i: -base[i])[:24]
    sem = rerank(short, [texts[i] for i in top])
    score = {i: r + base[i] - 0.2 * (role and variant(query, doc.title, texts[i])) for i, r in zip(top, sem)}
    order = sorted(top, key=lambda i: -score[i])
    must = {}
    for q, a in ASKS:  # one passage for each thing asked
        if q.search(query) and must.get(q.pattern) is None:
            must[q.pattern] = next((i for i in order if a.search(units[i][3][:4000])), None)
    must = {i for i in must.values() if i is not None}
    good = max(score.values()) * WEAK
    must.discard(order[0])
    first, rest = [order[0], *sorted(must, key=lambda i: -score[i])], [i for i in order[1:] if i not in must and score[i] >= good]
    has = {i: set(content_words(stems(texts[i]))) for i in top}
    asked = {w: math.log(1 + len(top) / n) for w in set(content_words(stems(short))) if (n := sum(w in h for h in has.values()))}  # rare words say more
    news = lambda i: sum(v for w, v in asked.items() if w in has[i] and w not in seen) / (sum(asked.values()) or 1)
    picks, used, told, seen = {}, 0, [], set()
    cited = bool(CITATION.search(query))
    budget, enough = (BRIEF, ENOUGH) if brief and not cited else (FOCUS, FOCUS)  # a holding is often not the best-scored passage of an opinion
    if entry := defined(query, doc):
        text = extract.part(*entry)
        picks, used, told = {entry[0].id: entry[1]}, extract.tokens(text), [set(content_words(text))]
        seen = set(content_words(stems(text)))
    if entry and brief and sum(v for w, v in asked.items() if w in seen) > 0.6 * sum(asked.values()):
        first, rest = [], []  # the entry says it all
    while first or rest:  # next comes what is good and speaks of a part of the question not yet covered
        i = first.pop(0) if first else rest.pop(max(range(len(rest)), key=lambda k: score[rest[k]] + NEW * (not role) * news(rest[k])))
        s, run, head, text = units[i]
        n, words = extract.tokens(text if s.id in picks else head + text), set(content_words(text))
        if any(len(words & t) > 0.6 * len(words) for t in told):  # a summary and the text it sums up say the same thing
            continue
        if brief and used and len(words - own) < 2:  # only the name of the page again
            continue
        if brief and used >= enough and s.id not in picks and not news(i):  # a new place that adds nothing asked for
            break
        if used and used + n > budget:
            if brief:
                break
            continue  # a smaller one may still fit
        size = extract.tokens(s.content)
        if s.kind != "chart" and size <= SHORT and (not brief or s.kind == "table" or s.content.startswith("## ") and size < FACT * len(extract.pieces(s))):
            if s.id not in picks or len(picks[s.id]) < len(extract.pieces(s)):  # half of a short fact box misleads: take all of it
                picks[s.id], n = list(range(len(extract.pieces(s)))), size if brief else n
                if brief:
                    words = set(content_words(s.content))
                    seen |= set(content_words(stems(s.content)))
        else:
            picks.setdefault(s.id, []).extend(run)
        used += n
        told.append(words)
        seen |= has[i]
    ref, first = extract.focus_id(list(picks.items()), known=known), next(s for s in doc.slices if s.id == next(iter(picks)))
    heading = first.title.split(": ")[0].split(" > ")[-1]
    if brief and heading.lower() in query.lower():  # the one piece of the one page, just as asked: a label would tell the agent its own words
        heading = ""
    if brief and (number := re.match(r"(\d+(?:\.\d+)+)\.? ", heading)):
        heading = number[1] if re.search(r"\bsections?\b", query, re.I) else ""
    return {"slice_id": ref, "kind": "section", "title": clip(heading), "tokens": extract.tokens(extract.open_focus(doc, ref))}


# ---------- web search ----------
CACHE = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".cache")


TRACKING = re.compile(r"(?:utm_\w+|gclid|fbclid|msclkid|hl|pli|trk|reqsrc|\w+_web_repair)=[^&]*|source=post_page[^&]*", re.I)


def untracked(url):
    """The address without the parts that say who shared it or which language the menus had."""
    parts = urlsplit(url)
    return urlunsplit(parts._replace(query="&".join(x for x in parts.query.split("&") if not TRACKING.fullmatch(x)))) if parts.query else url


async def tavily(client, query, days=None, n=8, domains=(), depth="advanced"):
    """Search results, and in `hint` the names a search summary mentions. Results are kept on disk for a day: searches are metered."""
    body = {"query": re.sub(r"\s+", " ", query)[:390], "max_results": n, "search_depth": depth, "include_published_date": True, "include_answer": "basic"}
    if days:
        body["start_date"] = date.fromordinal(date.today().toordinal() - days).isoformat()
    if domains:
        body["include_domains"] = list(domains)
    kept = os.path.join(CACHE, hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest() + ".json")
    if os.path.exists(kept) and time.time() - os.path.getmtime(kept) < 86400:
        with open(kept, encoding="utf8") as f:
            data = json.load(f)
    else:
        if not (key := os.environ.get("TAVILY_API_KEY")):
            return []
        r = await client.post("https://api.tavily.com/search", json=body, headers={"Authorization": f"Bearer {key}"}, timeout=12)
        r.raise_for_status()
        data = r.json()
        os.makedirs(CACHE, exist_ok=True)
        with open(kept, "w", encoding="utf8") as f:
            json.dump(data, f)
    out = [{"url": untracked(r["url"]), "title": r.get("title") or r["url"], "date": extract.iso(r.get("published_date") or "") if r.get("published_date") else None,
            "text": r.get("content") or "", "base": r.get("score") or 0} for r in data.get("results", []) if "@" not in urlsplit(r["url"]).netloc]
    if out:
        out[0]["hint"] = data.get("answer") or ""
    return out


WIKI = "en.wikipedia.org"
PERSON = re.compile(r"\b(?:who|whom|person|namesake|architect|engineer|designer|explorer|inventor|founder|author|scientist|\w*physicist|\w*(?:olog|chem|botan)ist|artist|painter|sculptor|composer|president|king|queen|chief|name[ds]? (?:for|after|is|to|it))\b", re.I)


LIFE = re.compile(r"\bbirth|\bborn\b|\bbiograph|\bdied\b|\bdeath\b", re.I)


LIVED = re.compile(r"\| Born \||\(born\b|\((?:[^()]{0,60}\W)?(?:\d{1,2} [A-Z][a-z]+|[A-Z][a-z]+ \d{1,2},) \d{4}\s*[\u2013-]|\((?:c\. ?)?1\d{3}\s*[\u2013-]\s*[12]\d{3}\)")


def people_in(hint, query):
    """Names a search summary gives for someone the query only describes. They steer the search and are never shown as an answer."""
    known, out = query.lower(), []
    word = r"(?:[A-Z]\.|[A-Z][a-z\u00c0-\u024f'\u2019-]+[A-Za-z\u00c0-\u024f-]*)"
    for m in re.finditer(rf"\b{word}(?: ?(?:(?:de|la|van|von|der|du|bin|al) )?{word})+", hint):
        name = re.sub(r"['\u2019]s$", "", m[0])
        if not all(w.lower() in known for w in name.split()) and name not in out and name.split()[0].lower() not in STOP:
            out.append(name)
    return out[:2]


def titles_in(query):
    """Things the query names outright. An encyclopedia often has a page with just that title."""
    out = []
    for m in re.finditer(r"\b(?:\d{4} )?[A-Z][\w'\u2019-]*\.?(?: (?:(?:of|the|and) )?[A-Z][\w'\u2019-]*\.?)+", query):
        words = m[0].split()
        out += [(m[0], ""), (" ".join(words[:-1]), m[0])] if len(words) > 2 else [(m[0], "")]
    return dict(reversed(out[:4]))  # a name cut short comes with the whole one, which wins if it has a page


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
        tree = extract.HTML(page.text)
        for item in tree.css("li,article,.result"):
            a, p, when = item.css_first("a[href]"), item.css_first("p"), item.css_first("time[datetime]")
            if a and p and len(item.css("li,article,.result")) < 2:
                out.append({"url": urljoin(page.url, a.attributes["href"]), "title": extract.squash(a.text()), "text": extract.squash(p.text(separator=" ")),
                            "date": extract.iso(when.attributes["datetime"]) if when else None})
        for url, label in [] if out else extract.parse_html(page.text, page.url, page.css, page.css_partial).links:
            if label and url.split("?")[0] != page.url.split("?")[0] and not re.search(r"/(?:log|sign)-?(?:in|up|out)\b", url):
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


async def site_search(fetcher, template, query, account, role=None):
    """Several wordings at once: a small site's search matches words as typed, and pads short lists with noise."""
    keys, names = keywords(query)
    plain = " ".join(keys)
    other = re.sub(r"(\w+)$", lambda m: m[1][:-1] if m[1].endswith("s") else m[1] + "s", plain)
    who = " ".join(content_words(role or ""))
    tries = list(dict.fromkeys(filter(None, [query, plain, other, names[0] if names else "", " ".join(keys[:2]), f"{plain} {who}" if who else "", f"{other} {who}" if who else ""])))
    pages = await asyncio.gather(*(fetcher.get(search_url(template, q), account) for q in tries), return_exceptions=True)
    lists = [read_results(p) for p in pages if not isinstance(p, Exception) and p.status == 200]
    found = {}
    for rank in range(max(map(len, lists), default=0)):  # the first of every list, then the second
        for one in lists:
            if rank < len(one):
                found.setdefault(one[rank]["url"], one[rank])
    return list(found.values())[:40]


# ---------- quality signals ----------
FIRST_HAND = re.compile(r"\b(?:we|i) (?:ran|measured|tested|benchmarked|ran into|compared|load[- ]tested|timed|recorded)\b|\bour (?:test|benchmark|measurements|results|setup|numbers)\b|\bmethodology\b|\braw data\b|\bhow (?:we|i) tested\b", re.I)
SPAM = re.compile(r"\baffiliate\b|\bwe may earn\b|\bcommission\b|\bsponsored\b|\btop \d+\b|\b\d+ best\b|\bbest \d+\b|\bultimate guide\b|\bbuy now\b|\bcheck price\b", re.I)
OLD = re.compile(r"\b(?:this (?:page|document|article|version|guide|policy|notice|ordinance|rule|order)[^.]{0,40}\b(?:is|has been|was)\b[^.]{0,20}\b(?:outdated|out of date|superseded|deprecated|archived|obsolete|replaced|repealed|withdrawn|no longer (?:maintained|current|in force|valid|supported))|you(?:'re| are) (?:viewing|reading) (?:an? )?(?:old|older|archived|outdated)|superseded by|no longer in (?:force|effect))\b", re.I)
JUNK_HOSTS = re.compile(r"(?:^|\.)(?:facebook|instagram|tiktok|pinterest|quora|x|twitter|linkedin|scribd|coursehero|brainly|slideshare)\.com$")
OFFICIAL = re.compile(r"\.(?:gov|edu|mil)(?:\.[a-z]{2})?$|\.int$|^(?:docs|developers?|support|help)\.")

ROLE_HINTS = [
    (r"financ|procure|budget|account|buyer|purchas|sales|cfo", "pricing plans minimum monthly charge cost per additional million requests free monthly allowance included usage", r"pric|billing|cost|plans?\b"),
    (r"engineer|develop|devops|sre|architect|programmer", "technical limits quotas memory limit for services CPU time per request API reference configuration", r"limit|quota|reference|api|config|runtime"),
    (r"secur|compliance|privacy|risk|audit|ciso", "security design overview isolation boundary data encryption at rest customer managed key patch time", r"secur|isolat|encrypt|trust|compliance|incident"),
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


RESULTS = 3  # the agent pays for every result it reads
TABULAR = re.compile(r"\b(?:tables?|rows?|rank(?:ings?|ed)?|standings|census|registry)\b", re.I)  # one matching row settles these, so fewer pages do
READ, LAST_CALL = 7, 20  # seconds we wait for one page, and seconds a slow official page may keep loading after that
PATIENCE = 11  # seconds for searching and reading; ranking comes on top


def shingles(t):
    w = re.findall(r"\w+", t.lower())
    return {tuple(w[i:i + 5]) for i in range(len(w) - 4)}


SHARED_HOSTS = re.compile(r"(?:^|\.)(?:github|gitlab|blogspot|wordpress|medium|substack|netlify|vercel|pages|workers|web|firebaseapp|herokuapp|readthedocs|notion|wixsite|weebly|tumblr)\.(?:io|com|app|dev|site)$")


def owns(host, query):
    """The address carries a name from the query, such as sqlite.org for SQLite. Anyone can register a name, so this is a hint and not proof."""
    if SHARED_HOSTS.search(host) and host.count(".") > 1 and not host.startswith("www."):
        return False
    name = re.sub(r"^www\.", "", host).split(".")
    label = re.sub(r"-?(?:project|lang|language|hq|foundation)$", "", name[-2]) if len(name) > 1 else ""
    names = {"".join(w).lower() for name in re.findall(r"\b[A-Z][\w-]*(?: [A-Z][\w-]*)*", query) for ws in [name.split()] for i in range(len(ws)) for w in [ws[i:i + n] for n in (1, 2, 3)]}
    return len(label) > 1 and label in names - STOP  # a name, not a plain word such as "history"


HOSTING = re.compile(r"(?:^|\.)(?:google|archive|youtube|youtu|reddit|flickr|angelfire|geocities|squarespace|webflow|godaddysites|linktr|patreon|kickstarter|gofundme|sourceforge|codeberg|bitbucket|launchpad|savannah|sr)\.(?:com|org|net|be|io|ee|ht)$")
WEBSITE = re.compile(r'<th[^>]{0,200}>(?:<[^>]{0,200}>)?Website.{0,400}?href="(https?://[^"]+)"', re.S)


MANUAL = re.compile(r"\b(?:documentation|docs|reference|manual|man page|config(?:uration)?|directives?|options?|settings?|commands?|defaults?|guide|specification)\b", re.I)
SOFTWARE = re.compile(r">(?:Stable release|Repository|Written in|Initial release|Preview release)\b")


def tools_in(query):
    """The first names in a question about a manual, such as "sqlite" or "Vim". They need no capital letter."""
    words = [w for w in re.findall(r"[A-Za-z][\w.+-]*", query) if w.lower() not in STOP | {"official", "how", "latest"} and not MANUAL.fullmatch(w)]
    return words[:2] if MANUAL.search(query) else []


FRONT = re.compile(r"/(?:(?:[a-z]{2}(?:[-_][a-z]{2})?|home|index|main)/)?", re.I)  # "/en/" is still the front page


def at_home(url, host, folder):
    """Is this page on the thing's own site, and not where anyone can write?"""
    at = urlsplit(url)
    return f".{(at.hostname or '').lower()}".endswith("." + host) and at.path.startswith(folder) and not sources.OPEN_TO_ALL.search(url)


async def official(fetcher, query, days):
    """Pages from the site of the thing itself, such as a bridge, a museum or a program. Its encyclopedia page names that site."""
    async def one(name, tool=False):
        for title in dict.fromkeys([name, name.upper(), f"{name} (software)"]) if tool else [name]:  # "Vim" alone could be anything
            page = await fetcher.get(f"https://{WIKI}/wiki/{quote(title.replace(' ', '_'))}", render=False)
            site = WEBSITE.search(page.text) if page.status == 200 and (not tool or SOFTWARE.search(page.text)) else None
            if site:
                break
        host = re.sub(r"^www\.", "", (urlsplit(site[1]).hostname or "").lower()) if site else ""
        folder = re.sub(r"[^/]*\.(?:html?|php|aspx?|jsp)$", "", urlsplit(site[1]).path, flags=re.I).rstrip("/") + "/" if site else "/"  # "host.org/pump": the neighbours belong to others
        folder = "/" if FRONT.fullmatch(folder) else folder
        if not host or SHARED_HOSTS.search(host) or JUNK_HOSTS.search(host) or HOSTING.search(host) or sources.OPEN_TO_ALL.search(site[1]):
            return []  # anyone can have a page there
        return [r | {"own": name, "home": (host, folder)} | ({"tool": True} if tool else {}) for r in await tavily(fetcher.client, query, days, 6, (host,), "basic")
                if at_home(r["url"], host, folder)]
    got = await asyncio.gather(*(one(n) for n in titles_in(query)), *(one(n, True) for n in tools_in(query)), return_exceptions=True)
    return next((g for g in got if isinstance(g, list) and g), [])


async def gather_web(fetcher, query, role, hint, days):
    jobs = [tavily(fetcher.client, f"{query} {hint}".strip(), days),
            tavily(fetcher.client, query, days) if role else tavily(fetcher.client, query, days, 5, (WIKI,), "basic")]
    jobs += [c(fetcher, query) for c in sources.CONNECTORS]
    named, domains = " ".join(dict.fromkeys(re.findall(r"\b[A-Z][\w.+-]*(?: [A-Z][\w.+-]*)*", query))), sources.homes(query)
    jobs += [tavily(fetcher.client, f"{named} {hint}" if role else query, days, 6, (domain,), "basic") for domain in domains]
    if (titles_in(query) or tools_in(query)) and not role and not domains:
        jobs.append(official(fetcher, query, days))
    got = [[] if isinstance(b, BaseException) else b for b in await asyncio.gather(*(asyncio.wait_for(j, 12) for j in jobs), return_exceptions=True)]
    found, summary = {}, " ".join(r.get("hint", "") for r in got[0][:1])
    wiki = [r for r in got[1] if role or re.search(r"/wiki/[^:?]+$", r["url"])][:3]
    for batch in [*got[2:], got[0], wiki]:
        for r in batch:
            found.setdefault(r["url"], r)
    if PERSON.search(query) and not role:
        for i, name in enumerate(people_in(summary, query)):
            url = f"https://{WIKI}/wiki/{quote(name.replace(' ', '_'))}"
            found.setdefault(url, {"url": url, "title": name, "date": None, "text": name, "base": 0.6})["person"] = name
    if not role and not any(r.get("primary") for r in found.values()):
        address = lambda name: f"https://{WIKI}/wiki/{quote(name.replace(' ', '_'))}"
        for name, whole in titles_in(query).items():
            url, whole = address(name), whole and address(whole)
            if url in found:
                found[url]["titled"] = whole
            else:
                found[url] = {"url": url, "title": name, "date": None, "text": "", "base": 0, "titled": whole}
    people = [r for r in found.values() if r.get("person") or "titled" in r]
    return people + [r for r in found.values() if not (r.get("person") or "titled" in r)][:15]


def own_address(page, named=frozenset()):
    """The address a page gives for itself, if it is a plain one on the same site. The page wrote it, so it is checked like any other text."""
    here = urlsplit(page.url)
    kept = urlunsplit(here._replace(fragment=""))
    if here.hostname != WIKI and (sources.OPEN_TO_ALL.search(page.url) or SHARED_HOSTS.search(here.hostname or "")):
        return kept  # many authors share this site: one must not pass for another. The encyclopedia writes the tag itself
    tag = next((t for t in re.findall(r"<link\b[^<>]{1,2000}>", page.text[:100000]) if 'rel="canonical"' in t), "")
    m = re.search(r'\bhref="(https?://[A-Za-z0-9.:-]+(?:/[\w.~!$&\'()*+,;=:@%/?-]*)?)"', tag)
    if not m or len(m[1]) > 500:
        return kept
    if set(re.findall(r"/v?(\d+(?:\.\d+)*)(?=/)", here.path)) & named - set(re.findall(r"/v?(\d+(?:\.\d+)*)(?=/)", m[1])):
        return kept  # the question names this version, and the page calls another address its main one
    try:
        there = urlsplit(html.unescape(m[1]))
        same = there.netloc.lower() == here.netloc.lower() and (there.scheme == here.scheme or there.scheme == "https")
    except ValueError:
        return kept
    said = urlunsplit(there._replace(path=quote(there.path, safe="/%~!$&'()*+,;=:@"), query=quote(there.query, safe="%~!$'()*+,;=:@/?&"), fragment=""))
    if not same or here.hostname != WIKI and sources.OPEN_TO_ALL.search(said) or extract.is_order(re.sub(r"[-_/+.=&?]+|%20", " ", unquote(said))):
        return kept
    return said


def same_name(doc, query):
    """The page a list of people with one name points to for this query."""
    if not re.search(r"\bmay refer to\b|\bcan refer to\b", doc.text[:3000]):
        return None
    lines = [x for s in doc.slices for x in s.content.split("\n") if f"]({'https://' + WIKI}/wiki/" in x and not BACK.search(s.title)]
    score = bm25(stems(query), [stems(x) for x in lines]) if lines else [0]
    if max(score) <= 0:
        return None
    return re.search(r"\]\((https://[^\s]+?)\)(?:\s|,|$|\.)", lines[score.index(max(score))] + " ")


LOCALE = re.compile(r"(?<=/)(?:[a-z]{2}|[a-z]{2}[-_][A-Za-z]{2})/")


def one_of_each(found):
    """Best first, without copies of a page kept already: the same site in another language, or the same text at another address."""
    kept, spots = [], {}
    for r in found:
        p = urlsplit(r["url"])
        path, plain = re.subn(r"(?:/index)?\.md$", "", LOCALE.sub("", p.path, count=1))  # docs sites serve each page again as plain text
        spot, grams = (p.hostname, path.rstrip("/"), "" if plain else p.query), r.get("grams") or set()
        if spot in spots or any(k["host"] == p.hostname and grams and k["grams"] and len(grams & k["grams"]) > 0.9 * max(len(grams), len(k["grams"])) for k in kept):
            if spots.get(spot) and not plain:  # the page itself stands for its plain-text copy
                spots[spot].update(url=r["url"], title=r["title"])
                spots[spot] = None
            continue
        kept.append(r | {"host": p.hostname, "grams": grams})
        spots[spot] = kept[-1] if plain else None
    return kept


async def find(fetcher, query, role=None, freshness=None, source=None, account=None):
    started, days = time.monotonic(), (freshness or {}).get("max_age_days")
    hint, wants = role_terms(role)
    full = f"{query} {hint}".strip()
    site, versions = bool(source and source.get("search_url")), set(re.findall(r"\b\d+(?:\.\d+)*\b", query))
    found = await site_search(fetcher, source["search_url"], query, account, role) if site else await gather_web(fetcher, query, role, hint, days)

    async def ahead(url):
        await read(await fetcher.get(url))

    async def enrich(r):
        """Read the page: titles and snippets are what spam is good at."""
        if r.get("primary"):  # a known source: download and parse it while the agent still reads the results
            job = asyncio.ensure_future(asyncio.wait_for(ahead(r["url"]), 55))
            _ahead.add(job)  # the event loop keeps only a weak reference
            return job.add_done_callback(lambda j: (_ahead.discard(j), j.cancelled() or j.exception()))
        try:
            job = asyncio.ensure_future(asyncio.wait_for(fetcher.get(r["url"], account, render=site), LAST_CALL))
            job.add_done_callback(lambda j: j.cancelled() or j.exception())
            page = await asyncio.wait_for(asyncio.shield(job) if r.get("own") else job, 9 if site else READ)  # the agent will want a slow official page next: let it arrive
        except (asyncio.TimeoutError, httpx.TimeoutException):
            r["slow"] = True
            return
        except Exception:  # no such host, a bad certificate, a refused connection
            r["status"] = 599
            return
        r["status"], r["final"] = page.status, page.url
        r["final"] = own_address(page, versions)
        if r.get("home") and not (at_home(page.url, *r["home"]) and at_home(r["final"], *r["home"])):  # it led somewhere else
            r.pop("own"), r.pop("tool", None)
        if page.status != 200 or "html" not in page.ctype or len(page.body) > 3_000_000:
            return
        if is_login_wall(page):
            r["wall"] = True
            return
        if not site and (urlsplit(r["final"]).path.strip("/") or not urlsplit(r["url"]).path.strip("/")):
            r["asked"], r["url"] = r["url"], r["final"]  # the page's own name for itself: old and campaign addresses lead to the same page
        doc = await read(page)
        if r.get("person") and not r.get("moved") and (m := same_name(doc, query)):
            r.update(url=m[1], moved=True)
            return await enrich(r)
        if r.get("person") and not LIVED.search(doc.text[:25000]):  # a river or a bridge can carry a person's name
            del r["person"]
        r["date"] = doc.date or r["date"]
        r["title"] = doc.title or r["title"]
        r["body"] = doc.text[:60000]
        r["best"], r["fit"] = await work(digest, full, doc)
    jobs = {asyncio.ensure_future(enrich(r)): r for r in found}
    if jobs:
        _, late = await asyncio.wait(jobs, timeout=max(3, PATIENCE - (time.monotonic() - started)))
        for job in late:
            job.cancel()
            jobs[job]["slow"] = True
    found = [r for r in found if r.get("status", 200) not in (404, 410, 599)]
    if days:
        floor = date.fromordinal(date.today().toordinal() - days).isoformat()
        found = [r for r in found if not r["date"] or r["date"] >= floor]
    alive = {u for r in found if r.get("status") == 200 for u in (r["url"], r.get("asked"))}
    same = {}
    for r in found:  # one page can have several addresses
        first = same.setdefault(re.sub(r"^https?://(?:www\.)?|#.*|/$", "", r.get("final") or r["url"]).lower(), r)
        if r.get("person"):
            first["person"] = r["person"]
        if "titled" in r:
            first["exact"] = first.get("exact") or r["titled"] not in alive
    found = list(same.values())
    if not found:
        return []

    passages = [f"{r['title']}\n{r.get('best') or r.get('text', '')}" for r in found]
    rel = await asyncio.to_thread(rerank, query if site else full, passages)
    fit = await asyncio.to_thread(rerank, f"{' '.join(keywords(query)[0])} for a {role}", passages) if site and role else None
    grams = [shingles(r.get("body", "")) for r in found]
    asks = [a for q, a in ASKS if q.search(full) and q.pattern != TIME_LIMIT]
    newest = max((r["date"] for r in found if r["date"]), default=None)
    tabular = not role and not site and TABULAR.search(query)
    for i, r in enumerate(found):
        body, host = r.get("body", ""), urlsplit(r["url"]).hostname or ""
        s, why, trust = rel[i] + 0.3 * r.get("base", 0), [], 0.5
        if fit:  # the same topic, told for this reader
            s = 2 * (rel[i] + 0.03) * (fit[i] + 0.05) + 0.3 * rel[i]
        s += 0.2 * sum(bool(a.search(r.get("best") or r.get("text", ""))) for a in asks) / len(asks) if asks else 0  # reads like an answer
        if r.get("primary"):
            s, trust = s + r["primary"], r["trust"]
        if OFFICIAL.search(host):
            s, trust = s + 0.15, trust + 0.3
            why.append("official source")
        if sources.at_home(r["url"], query):
            s, trust = s + 0.5, trust + 0.4
            why.append("published by the source itself")
            if role:  # a reader with a job to do needs the reference page, not the announcement
                s += -0.4 if re.search(r"/blogs?/|//blog\.|/whats-new/|/news/", r["url"]) else 0.4
                if {w.lower() for w in re.findall(r"\b[A-Z][\w-]+", query)} & set(urlsplit(r["url"]).path.lower().split("/")[1:3]):
                    s += 0.6  # /lambda/pricing is about Lambda, /systems-manager/pricing is not
        elif r.get("own"):
            s, trust = s + (0.2 if r.get("tool") else 0.4), trust + 0.15  # a program's site also holds old release notes; anyone can edit an encyclopedia: a hint, like a name in the address
            why.append(f"website listed on the Wikipedia page of {r['own']}"[:90])
        elif owns(host, query):
            s, trust = s + 0.4, trust + 0.15
            why.append("address matches a name in the query")
        elif host == WIKI:
            s, trust = s + 0.2, trust + 0.25
            why.append("reference work")
        r["named"] = bool(versions & set(re.findall(r"\d+(?:\.\d+)*", f"{r['title']} {unquote(urlsplit(r['url']).path)}")))
        if tabular:  # the table of the year asked about, with all the rows asked for, before a list of the first ten
            s += 0.5 * min(3, r.get("fit", 0)) + 0.3 * r["named"]
        if r.get("exact") and not LIFE.search(query):
            s += 0.35
        elif r.get("titled") and r["titled"] in alive:
            s -= 0.4  # "Golden Gate" when "Golden Gate Bridge" has a page
        if r.get("person"):  # the person's own page answers a question about a life; other questions are about the thing
            s += 1.5 if LIFE.search(query) else 0
            why.append(f"about {r['person']}")
        if JUNK_HOSTS.search(host):
            s, trust = s - 0.6, 0.2
        spam = 0 if host == WIKI or OFFICIAL.search(host) else len(set(m.lower() for m in SPAM.findall(r["title"] + " " + body)))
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
            r["copied"] = True
        if OLD.search(body[:3000]):
            s, trust = s - 0.5, trust - 0.2
            why.append("marked as replaced")
        if wants and wants.search(r["url"] + " " + r["title"]):
            s += 0.7 if wants.search(urlsplit(r["url"]).path.rstrip("/").rsplit("/", 1)[-1]) else 0.5  # the page is about it, not only its folder
            why.append(f"matches the {role} role"[:80])
        if r["date"] and newest and r["date"] < newest and not r.get("primary"):
            s -= min(0.2, (date.fromisoformat(newest) - date.fromisoformat(r["date"])).days / 3650)
        if r.get("status", 200) >= 400:  # a source we cannot open is no use to the agent
            s, trust = s - 1.5, trust - 0.2
            why.append("could not be opened")
        if r.get("slow"):
            s -= 0.2 if r.get("own") else 0.4
        elif not body and not site and not r.get("primary"):  # a PDF, say: only its snippet was read, and a snippet promises more than a page
            s -= 0.1
        if r.get("wall"):
            why.append("needs a login")
        r["score"], r["trust"] = s, round(max(0.05, min(0.99, r.get("trust") if r.get("primary") else trust)), 2)
        r["why"] = (r.get("why") or re.sub(r"^\w", lambda m: m[0].upper(), "; ".join(why) or "covers the query") + ".")[:300]
        if versions & set(re.findall(r"/v?(\d+(?:\.\d+)*)(?=/)", urlsplit(r["url"]).path)):
            r["score"] += 0.3  # the version asked for
        elif not r.get("primary") and re.search(r"/(?:[\w-]+@|v)?\d+\.\d+(?=/)", urlsplit(r["url"]).path):
            r["score"] -= 0.4  # a page kept for a version nobody asked about
        if query.isascii() and re.match(r"/(?!en\b)[a-z]{2}(?:-[a-z]{2,4})?/", urlsplit(r["url"]).path, re.I) and re.search(r"[^\x00-\u024f\u2000-\u2fff]{3}", r["title"]):
            r["score"] -= 0.6  # a translation
        r["first_hand"], r["grams"] = bool(first and not spam), grams[i]
    found = one_of_each(sorted(found, key=lambda r: -r["score"]))
    if found[0].get("primary"):  # the source itself: copies and retellings add nothing but reading
        found = [r for r in found if r.get("primary") or sources.at_home(r["url"], query) or urlsplit(r["url"]).hostname == urlsplit(found[0]["url"]).hostname]
        if found[0].get("alone"):  # exactly the page asked for, by number, date or name: its neighbours on that site are not the answer
            found = [r for r in found if r.get("primary")]
        found = found[:max(2, sum(bool(r.get("primary")) for r in found))]
    if found[0]["first_hand"]:  # lists that copy each other would outvote the one page that measured
        found = [r for r in found if not r.get("copied")]
    few = RESULTS
    top = found[0]
    if tabular and top.get("fit", 0) > 1.2:  # its rows match
        sure = top["fit"] > 2.2 or top["named"] and names(query, top["title"]) or sum(r["named"] for r in found[:RESULTS]) == 1
        few = 1 if sure and (top["named"] or not versions) else 2  # one page settles it: the right table, for the year or version asked about
    if few == 1 or len(found) == 1 and top.get("primary"):  # nothing to choose from, so nothing to say about the choice
        top["why"] = ""
    return [{k: r[k] for k in ("url", "title", "date", "trust", "why")} | {"title": extract.scrub(r["title"])[0][:90] or r["url"]} for r in found[:few]]

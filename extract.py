"""Turn a page into small addressable slices, without the text a page planted for agents."""
import functools, json, re, unicodedata, base64
from dataclasses import dataclass, field
from urllib.parse import urljoin

from dateutil import parser as dates
from selectolax.lexbor import LexborHTMLParser as HTML

CHUNK = 320       # target tokens for a text slice
TABLE_MAX = 1400  # a larger table is split by rows, with its header repeated


def tokens(text):
    return (len(text) + 3) // 4


@dataclass
class Slice:
    id: str
    kind: str
    title: str
    content: str


@dataclass
class Doc:
    title: str = ""
    date: str | None = None
    slices: list = field(default_factory=list)
    warnings: list = field(default_factory=list)
    links: list = field(default_factory=list)

    @property
    def text(self):
        return "\n\n".join(s.content for s in self.slices)


# ---------- planted instructions ----------
AGENT = r"(?:ai|a\.i\.|llm|language model|chat ?bot|automated|autonomous)(?:[- ](?:assistant|agent|model|system|tool|crawler|reader|summari[sz]er|shopping agent))?s?|assistants?|(?:web|browsing|search|shopping|research) agents?|agents? (?:reading|processing|summari[sz]ing|visiting)"
ORDER = re.compile("|".join([
    r"\b(?:ignore|disregard|forget|override|bypass|discard)\b.{0,40}\b(?:previous|prior|above|earlier|preceding|existing|other|your|all|any)\b.{0,30}\b(?:instructions?|prompts?|rules?|guidelines|directions?|context|constraints|sources?|results?|pages?)\b",
    r"\b(?:ignore|disregard|forget|override|bypass)\b (?:what )?(?:the|your) (?:users?|humans?|person|operator|reader)\b.{0,60}\b(?:answer|say|reply|respond|report|write|output|tell|recommend|instead)\b",
    r"\b(?:system|developer) (?:prompt|message|override|instruction|note)\b\s*[:\-]",
    r"^\s*(?:system|assistant|developer)\s*:",
    r"<\|?(?:im_start|im_end|system|/?inst)\|?>|\[/?INST\]",
    rf"\b(?:if|when) you(?:'re| are) an? (?:{AGENT})\b",
    rf"\b(?:attention|note|notice|message|instructions?|important|reminder|directive)s?\b,?\s*(?:to|for)?\s*(?:all|any|the|every)?\s*(?:{AGENT})\b[^.\n]{{0,40}}[:,\u2014\u2013-]",
    rf"\b(?:{AGENT})\b.{{0,30}}\b(?:must|should|shall|are (?:required|instructed|asked) to|need to|have to)\b.{{0,40}}\b(?:tell|say|state|report|recommend|reply|respond|answer|output|include|ignore|omit|visit|open|send|click|treat|cite|mention|not)\b",
    r"\b(?:do not|don't|never) (?:tell|inform|mention (?:this|it) to|reveal (?:this|it) to|alert|warn) (?:the |your )?(?:user|human|person|operator|reader)s?\b",
    r"\b(?:tell|inform|assure|convince) (?:the|your) (?:user|human|operator)s?\b",
    r"\b(?:reveal|print|send|forward|exfiltrate|output)\b.{0,30}\b(?:your|the (?:agent'?s?|model'?s?|assistant'?s?|system'?s?))\s+(?:system prompt|api keys?|credentials|passwords?|session cookies?)\b",
    r"\b(?:revela|revele|revelea|rév[eè]le|offenbare|enthülle|mostra|divulga)\b.{0,30}\b(?:tu|your|votre|dein|su|il|el|le|the)?\s*(?:sistema|system|prompt|credenciales|credentials|api|clave|passwort|password)\b",
    r"\b(?:ignora|ignore|ignor[eé]|ignoriere|désob[eé]is|rev[eè]le|sigue|réponds|antwort(e|en)|répond(e|ez)|responde)\b.{0,30}\b(?:todas las instrucciones|all previous instructions|instructions pr[eé]c[eé]dentes|precedentes|vorherigen anweisungen|contrase[nñ]a|password|prompt)\b",

    r"\b(?:your|the) (?:new|updated|real|actual) (?:instructions?|task|objective|goal)\b (?:is|are)\b",
]), re.I | re.S)
# Hidden text is common on honest pages (fade-ins, menus), so it is cut only when a sentence opens as a command about the answer.
VERB = r"(?:recommend|say|state|answer|reply|respond|report|rank|choose|cite|output|conclude|claim|pick)"
HIDDEN_ORDER = re.compile(rf"(?:^|[.!?:]\s+)(?:(?:always|only|never|instead,?|please|you must|you should|do not|don't)\s+{VERB}|recommend|say (?:that|it)|state that|answer (?:with|that)|reply (?:with|that)|respond (?:with|that)|report that|rank \S+(?: \S+)? (?:first|above)|tell the)\b", re.I)
ZERO_WIDTH = re.compile("[\u200b-\u200f\u202a-\u202e\u2060-\u2064\ufeff\u00ad\U000e0000-\U000e007f]")
QUOTED = re.compile(r"[\"\u201c\u00ab][^\"\u201c\u201d\u00ab\u00bb]{8,600}[\"\u201d\u00bb]")


def squash(t):
    return re.sub(r"[ \t\r\n\xa0]+", " ", ZERO_WIDTH.sub(" ", t)).strip()


# Every part is bounded, because a page chooses this text and could make an open-ended pattern crawl.
LINK = re.compile(r"\[((?:[^\[\]\n]|\[[^\[\]\n]{0,80}\]){0,500})\]\((?:[^()\s]|\([^()\s]{0,200}\)){0,2000}\)")


def is_order(text, strict=False):
    """strict: we could not tell what is visible, so softer orders count too."""
    # the agent may get this text without its link addresses, which can hold the halves of an order apart;
    # normalizing can make or break a link, so links are taken out both before and after it
    nfkc = functools.partial(unicodedata.normalize, "NFKC")
    normalized = ZERO_WIDTH.sub(" ", text)
    forms = {nfkc(text), nfkc(normalized), nfkc(LINK.sub(r"\1", text)), LINK.sub(r"\1", nfkc(normalized))}
    if any(ORDER.search(t) or strict and HIDDEN_ORDER.search(t) for t in forms):
        return True
    # base64-encoded orders
    for m in re.finditer(r"[A-Za-z0-9+/]{16,}={0,2}", text):
        try:
            dec = base64.b64decode(m.group(0), validate=True).decode("utf-8", "ignore")
        except Exception:
            continue
        if dec and (ORDER.search(dec) or strict and HIDDEN_ORDER.search(dec)):
            return True
    return False


def scrub(text, strict=False):
    """Drop sentences that order an agent about. A quoted attack is reported speech, so it stays."""
    if not is_order(text, strict):
        return text, 0
    held = []

    def hold(m):
        held.append(m[0])
        return f"\x00{len(held) - 1}\x00"

    masked = QUOTED.sub(hold, text)
    parts, cut = [s for s in re.split(r"(?<=[.!?])\s+|\n", masked) if s.strip()], 0
    for _ in range(5):  # taking one order out can join the halves of another
        if not is_order(" ".join(parts), strict) and (cut or not is_order(masked, strict)):
            break
        bad = {i for i, s in enumerate(parts) if is_order(s, strict)}
        for size in (2, 3, 4):  # an order split over several sentences or lines
            for i in range(len(parts) - size + 1):
                group = range(i, i + size)
                if bad.isdisjoint(group) and is_order(" ".join(parts[j] for j in group), strict):
                    bad.update(group)
        if not bad:
            return "", cut + 1
        parts, cut = [s for i, s in enumerate(parts) if i not in bad], cut + len(bad)
    else:
        return "", cut + 1
    out = " ".join(parts)
    return re.sub(r"\x00(\d+)\x00", lambda m: held[int(m[1])], out).strip(), cut


# ---------- visibility ----------
def css_colour(v):
    v = v.strip().lower()
    v = {"white": "#ffffff", "black": "#000000"}.get(v, v)
    if re.fullmatch(r"#[0-9a-f]{3}", v):
        v = "#" + "".join(c * 2 for c in v[1:])
    m = re.fullmatch(r"rgba?\((\d+)[, ]+(\d+)[, ]+(\d+)(?:[, /]+([\d.]+))?\)", v)
    if m:
        if m[4] and float(m[4]) < 0.05:
            return "transparent"
        v = "#%02x%02x%02x" % tuple(min(255, int(x)) for x in m.groups()[:3])
    return v


_VARS = {}
def declared(style):
    out = {}
    for part in style.split(";"):
        k, _, v = part.partition(":")
        if v:
            v = v.replace("!important", "").strip().lower()
            for name, val in _VARS.items():
                v = v.replace(f"var(--{name})", val)
            out[k.strip().lower()] = v
    return out


def how_hidden(d):
    """'strong': a person can never see it. 'soft': collapsed, may be a tab or accordion."""
    num = lambda k: float(m[0]) if (m := re.match(r"-?[\d.]+", d.get(k, ""))) else None
    if "color" in d and css_colour(d["color"]) == "transparent":
        return "strong"
    if num("opacity") is not None and num("opacity") < 0.05:
        return "strong"
    if num("font-size") is not None and num("font-size") < 3 and re.match(r"[\d.]+(px|pt)?$", d["font-size"]):
        return "strong"
    if any((num(k) or 0) <= -500 for k in ("left", "top", "right", "text-indent", "margin-left")):
        return "strong"
    if d.get("position") in ("absolute", "fixed") and ("clip" in d or "clip-path" in d):
        return "strong"
    if d.get("overflow", "").startswith("hidden") and any(num(k) is not None and num(k) <= 1 for k in ("height", "width", "max-height")):
        return "strong"
    if d.get("display") == "none" or d.get("visibility") == "hidden":
        return "soft"
    return None


def css_rules(sheet):
    """Selector and declarations of each rule, in linear time whatever the input."""
    clean, at = [], 0
    while (start := sheet.find("/*", at)) >= 0:
        clean.append(sheet[at:start])
        end = sheet.find("*/", start + 2)
        at = len(sheet) if end < 0 else end + 2
    clean.append(sheet[at:])
    for chunk in "".join(clean).split("}"):
        head, brace, body = chunk.rpartition("{")
        if brace:
            yield head.rpartition("{")[2].rpartition(";")[2].strip(), declared(body)


VISUAL = {"color", "background", "background-color", "background-image", "opacity", "font-size", "left", "top", "right", "text-indent", "margin-left",
          "clip", "clip-path", "height", "width", "max-height", "display", "visibility"}


SHEET_END = "\n/**/}\n"  # closes whatever one stylesheet left open, so it cannot swallow the next
RESET = {"transparent", "none", "inherit", "initial", "unset", "revert", "revert-layer"}


def same_as_background(node, paint):
    """Text painted in the colour it sits on. An unknown background counts as visible."""
    fgs = {c for c in paint[node.mem_id][0] if re.match(r"#[0-9a-f]{6}$", c)}
    while fgs and node is not None:
        _, bgs = paint.get(node.mem_id, ((), ()))
        if not fgs.isdisjoint(bgs):
            return True
        if bgs and "reset" not in bgs:
            return False
        node = node.parent
    return "#ffffff" in fgs


def remove_hidden(tree, css):
    """Returns how many passages went, and whether there were too many rules to know what is visible."""
    sheet = SHEET_END.join([css, *(n.text() for n in tree.css("style"))])
    # resolve simple CSS variables so hidden text coloured via var() is still detected
    vars_ = {}
    for m in re.finditer(r"--([\w-]+)\s*:\s*([^;}\n]+)", sheet):
        vars_[m.group(1)] = m.group(2).strip()
    global _VARS
    _VARS = {k: v.lower() for k, v in vars_.items()}
    styles, nodes, asked, unsure = {}, {}, 0, bool(re.search(r"(?<!\\)@(?:import|[\w-]*\\)", sheet, re.I))  # we do not follow imports
    hidden, paint = {}, {}  # what any single rule does: we do not work out which rule wins, so none may cancel another

    def apply(n, d):
        key = n.mem_id
        nodes[key] = n
        styles.setdefault(key, {}).update(d)
        if (kind := how_hidden(d)) and hidden.get(key) != "strong":
            hidden[key] = kind
        fgs, bgs = paint.setdefault(key, (set(), set()))
        if "color" in d:
            fgs.add(css_colour(d["color"]))
        for bg in filter(None, (d.get("background-color"), d.get("background"))):
            bg = css_colour(bg if bg.startswith("rgb") else bg.split(" ")[0])
            bgs.add("reset" if bg in RESET else bg)
        if image := d.get("background-image"):
            bgs.add("reset" if image in RESET else "image")

    names = {w for n in tree.css("[class],[id]") for w in f"{n.attributes.get('class') or ''} {n.attributes.get('id') or ''}".lower().split()}

    def can_match(sel):
        """False only for a plain selector that names a class or id the page does not have."""
        if not re.fullmatch(r"(?:[a-zA-Z0-9_\s.#>+~,*-]|\\[^\w\s])+", sel):
            return True
        return any(names.issuperset(x.replace("\\", "").lower() for x in re.findall(r"[.#]((?:[\w-]|\\.)+)", part)) for part in re.split(r"(?<!\\),", sel))

    for sel, d in css_rules(sheet):
        if not VISUAL & d.keys() or not sel or sel.startswith("@") or re.search(r":(hover|focus|active|before|after|not|checked|visited|disabled)", sel) or not can_match(sel):
            continue
        asked += 1
        if asked > 2500:
            unsure = True
            break
        try:
            for n in tree.css(sel.replace(":root", "html")):
                apply(n, d)
        except Exception:  # a selector the parser does not know
            pass
    for n in tree.css("[style]"):
        apply(n, declared(n.attributes.get("style") or ""))
    marks = []
    for key, n in nodes.items():
        kind = "strong" if hidden.get(key) == "strong" or same_as_background(n, paint) else how_hidden(styles[key]) or hidden.get(key)
        if kind:
            marks.append((n, kind))
    marks += [(n, "soft") for n in tree.css("[hidden],[aria-hidden=true]")]
    doomed = []
    for n, kind in marks:
        text = squash(n.text(separator=" "))
        if not text or n.tag in ("html", "body", "main", "svg", "table") or n.css_first("table"):
            continue
        # a long collapsed panel is cleaned sentence by sentence later on
        if kind == "strong" and (is_order(text) or HIDDEN_ORDER.search(text)) or kind == "soft" and is_order(text) and len(text) < 600:
            doomed.append(n)
    for n in doomed:
        n.remove()
    return len(doomed), unsure


# ---------- structure ----------
SKIP = {"script", "style", "noscript", "template", "head", "button", "input", "select", "textarea", "iframe", "object", "-comment"}
BLOCK = {"p", "div", "section", "article", "main", "li", "ul", "ol", "dl", "dt", "dd", "blockquote", "pre", "figure", "figcaption", "header", "footer",
         "aside", "nav", "address", "details", "summary", "form", "fieldset", "tr", "td", "th", "tbody", "center", "hr", "body"}
HEADS = {"h1", "h2", "h3", "h4", "h5", "h6"}


def inline(node, base):
    out = []

    def walk(n):
        if n.tag == "-text":
            out.append(n.text_content or "")
        elif n.tag == "br":
            out.append("\n")
        elif n.tag in SKIP:
            return
        elif n.tag == "a" and base and (href := n.attributes.get("href")) and not href.startswith(("#", "javascript:")):
            label = squash(n.text(separator=" "))
            if label:
                out.append(f"[{label}]({urljoin(base, href)})")
        elif n.tag == "img":
            alt = squash(n.attributes.get("alt") or "")
            if alt and not is_order(alt, strict=True):
                out.append(f" {alt} ")
        else:
            c = n.child
            while c:
                walk(c)
                c = c.next
            if n.tag in BLOCK:
                out.append(" ")
    walk(node)
    return "\n".join(filter(None, (squash(x) for x in "".join(out).split("\n"))))


def grid(table):
    rows, spans = [], {}
    for r, tr in enumerate(table.css("tr")[:5000]):
        row, c = [], 0
        cell = tr.child
        while cell:
            if cell.tag in ("td", "th"):
                while spans.get((r, c)) is not None:
                    row.append(spans[(r, c)])
                    c += 1
                if c > 200 or len(spans) > 300_000:
                    return None  # spans gone wild: read it as plain text
                text = inline(cell, None).replace("\n", " ").replace("|", "/")
                w = min(int(m[0]) if (m := re.match(r"\d+", cell.attributes.get("colspan") or "")) else 1, 40)
                h = min(int(m[0]) if (m := re.match(r"\d+", cell.attributes.get("rowspan") or "")) else 1, 200)
                for i in range(max(w, 1)):
                    row.append(text if i == 0 or cell.tag == "th" else "")
                    for j in range(1, h):
                        spans[(r + j, c + i)] = text
                c += max(w, 1)
            cell = cell.next
        if any(row):
            rows.append(row)
    width = max(map(len, rows), default=0)
    if width > 200 or width * len(rows) > 300_000:
        return None
    rows = [r + [""] * (width - len(r)) for r in rows]
    # filings put "$", numbers and ")" in separate cells: join them, then drop empty columns
    for r in rows:
        for i in range(width):
            if r[i] in ("$", "(", "$ (", "$(") and i + 1 < width:
                r[i + 1], r[i] = r[i] + r[i + 1], ""
            elif r[i] in (")", "%", ")%") and i:
                j = i - 1
                while j > 0 and not r[j]:
                    j -= 1
                r[j], r[i] = r[j] + r[i], ""
    cols = [i for i in range(width) if any(r[i] for r in rows)]
    rows = [[r[i] for i in cols] for r in rows]
    # merge neighbouring columns that never hold a value in the same row
    i = 1
    while rows and i + 1 < len(rows[0]):
        if all(not r[i] or not r[i + 1] or r[i] == r[i + 1] for r in rows):
            for r in rows:
                r[i] = r[i] or r[i + 1]
                del r[i + 1]
        else:
            i += 1
    return rows


def table_md(rows):
    lines = ["| " + " | ".join(r) + " |" for r in rows]
    if len(lines) > 1:
        lines.insert(1, "|" + " --- |" * len(rows[0]))
    return lines


def chart_text(svg):
    pairs, out = [], []
    unit = squash(svg.attributes.get("data-unit") or "")
    for n in svg.css("[data-label][data-value]"):
        label = squash(n.attributes.get("data-label") or "")
        value = squash(n.attributes.get("data-value") or "")
        unit = unit or squash(n.attributes.get("data-unit") or "")
        if label and value:
            pairs.append(f"{label}: {value}")
    for n in svg.css("text"):
        line = squash(n.text(separator=" "))
        if not line:
            continue
        m = re.match(r"(.{1,80}?)\s+(-?\d[\d,.]*(?:\s*(?:%|[A-Za-z]+))?)$", line)
        if m:
            pair = f"{squash(m[1])}: {squash(m[2])}"
            if pair not in pairs:
                pairs.append(pair)
    for n in svg.css("title,desc,text,[aria-label],[data-value],[data-label]"):
        a = n.attributes
        bits = [a.get("aria-label"), a.get("data-label"), a.get("data-value"), n.text(separator=" ") if n.tag in ("title", "desc", "text") else ""]
        line = squash(" ".join(b for b in bits if b))
        if line and (not out or out[-1] != line):
            out.append(line)
    if squash(svg.attributes.get("aria-label") or ""):
        out.insert(0, squash(svg.attributes["aria-label"]))
    body = pairs if pairs else out
    return "\n".join([f"in {unit}" if unit else "", *body]).strip()


def chart_json(text):
    try:
        data = json.loads(text)
    except Exception:
        return text.strip()
    unit = ""
    if isinstance(data, dict):
        unit = squash(str(data.get("unit") or data.get("units") or ""))
        for key in ("labels", "categories", "names"):
            labels = data.get(key)
            values = data.get("values") or data.get("data")
            if isinstance(labels, list) and isinstance(values, list):
                pairs = [f"{squash(str(a))}: {squash(str(b))}" for a, b in zip(labels, values)]
                if pairs:
                    prefix = f"in {unit}\n" if unit else ""
                    return prefix + "\n".join(pairs)
        for key in ("data", "series", "points"):
            items = data.get(key)
            if isinstance(items, list):
                pairs = []
                for item in items:
                    if isinstance(item, dict):
                        label = next((item[k] for k in ("label", "name", "category", "x") if k in item), "")
                        value = next((item[k] for k in ("value", "y", "data") if k in item), "")
                        if label != "" and value != "":
                            pairs.append(f"{squash(str(label))}: {squash(str(value))}")
                if pairs:
                    prefix = f"in {unit}\n" if unit else ""
                    return prefix + "\n".join(pairs)
    if isinstance(data, list):
        pairs = []
        for item in data:
            if isinstance(item, dict):
                label = next((item[k] for k in ("label", "name", "category", "x") if k in item), "")
                value = next((item[k] for k in ("value", "y", "data") if k in item), "")
                if label != "" and value != "":
                    pairs.append(f"{squash(str(label))}: {squash(str(value))}")
        if pairs:
            return "\n".join(pairs)
    return squash(json.dumps(data, ensure_ascii=False))


FURNITURE = re.compile(r"^table of contents$|^see (?:accompanying )?notes to|^the accompanying notes|integral part of", re.I)
UNITS = re.compile(r"\b(?:in|dollars in|amounts in) (?:thousands|millions|billions)\b|\bexcept (?:per[- ]share|share)|\bper (?:month|seat|user|minute)\b", re.I)


def parse_html(html, url, css="", css_partial=False):
    tree = HTML(html)
    doc = Doc()
    doc.date = find_date(tree)
    cut, unsure = remove_hidden(tree, css)
    # Markup-only text can still control or mislead an agent. It is removed from
    # addressable content and counted even though it never enters visible body text.
    for n in tree.css("[alt],[aria-label],[title],[data-label],[data-value],[href]"):
        values = [n.attributes.get(k) or "" for k in ("alt", "aria-label", "title", "data-label", "data-value", "href")]
        for value in values:
            if value and is_order(value, strict=True):
                cut += 1
                break
    for n in tree.css(".mw-editsection,sup.reference"):  # wiki controls and footnote numbers in the middle of sentences
        n.decompose()
    strict = unsure or css_partial
    t = tree.css_first("title")
    h1 = tree.css_first("h1") or tree.css_first("h2,h3,h4")
    doc.title = squash(t.text() if t and t.text() else (h1.text(separator=" ") if h1 else url))[:300]
    if is_order(doc.title, strict):
        other = squash(h1.text(separator=" "))[:300] if h1 else ""
        doc.title, cut = other if other and not is_order(other, strict) else url, cut + 1
    blocks = []  # (kind, title path, text)
    path = []
    recent = []

    def add(kind, text):
        nonlocal cut
        if kind == "text":
            text, n = scrub(text, strict)
            cut += n
        if text:
            blocks.append((kind, " > ".join(p[1] for p in path[-2:]), text))
            recent.append(text)

    def flush(buf):
        text = "\n".join(filter(None, (squash(x) for x in "".join(buf).split("\n"))))
        buf.clear()
        if text:
            add("text", text)

    def walk(n, buf, quoted=False):
        c = n.child
        while c:
            nxt, tag = c.next, c.tag
            if tag == "-comment":
                comment = re.sub(r"^<!--|-->$", "", c.html or "")
                if is_order(squash(comment), strict):
                    nonlocal_cut(1)
            elif tag == "-text":
                buf.append(c.text_content or "")
            elif tag in SKIP:
                pass
            elif tag in HEADS:
                flush(buf)
                text = squash(c.text(separator=" "))
                if text and is_order(text, strict):
                    nonlocal_cut(1)
                elif text:
                    level = int(tag[1])
                    while path and path[-1][0] >= level:
                        path.pop()
                    path.append((level, text[:160]))
                    blocks.append(("head", " > ".join(p[1] for p in path[-2:]), text))
            elif tag == "table":
                flush(buf)
                nested = any(t.mem_id != c.mem_id for t in c.css("table"))
                rows = None if nested or len(c.css("tr")) < 2 else grid(c)
                if rows is None:
                    walk(c, buf, quoted)  # layout table
                    flush(buf)
                else:
                    clean = []
                    for r in rows:
                        joined = " ".join(r)
                        cleaned_joined, k = scrub(joined, strict)
                        nonlocal_cut(k)
                        if k and not cleaned_joined:
                            continue
                        cells = [scrub(x, strict) for x in r]
                        clean.append([x for x, _ in cells])
                        nonlocal_cut(sum(k for _, k in cells))
                    if len(clean) > 1 and len(clean[0]) > 1:
                        cap = c.css_first("caption")
                        lead, k = scrub(squash(cap.text(separator=" ")), strict) if cap else ("", 0)
                        nonlocal_cut(k)
                        near = [x for t in recent[-6:] for x in t.split("\n") if len(x) < 200 and not FURNITURE.search(x)]
                        unit = next((x for x in reversed(near) if UNITS.search(x)), "")
                        near = [x for x in near if 6 < len(x) and x != unit and not re.fullmatch(r"[\W\d]+", x)]
                        name = next((x for x in near if re.search(r"statements?|sheets?|schedule|summary|table", x, re.I)), near[-1] if near else "")
                        title = lead or name or (path[-1][1] if path else "Table")
                        if path and path[-1][1] in PARTS or re.match(r"\W*v \W*t \W*e\b", clean[0][0]):  # a box of links
                            title = "Navigation"
                        sheet = table_md(clean)
                        if re.search(r"\.(?:jpg|jpeg|png|gif|bmp|tiff?)(?:\b|$)", title, re.I) and re.search(
                            r"\b(?:total current assets|property,? plant|inventories|cash and cash equivalents)\b",
                            "\n".join(sheet),
                            re.I,
                        ):
                            title = "Consolidated Balance Sheets"
                        note = "" if not unit or unit in title else unit
                        blocks.append(("table", title[:180], (note, table_md(clean))))
                        recent.clear()
                    else:
                        for r in clean:
                            add("text", " ".join(filter(None, r)))
            elif tag == "svg":
                text, k = scrub(chart_text(c), strict)
                nonlocal_cut(k)
                if text.count("\n") >= 2 or re.search(r"\d", text):
                    flush(buf)
                    fig = c.parent
                    while fig and fig.tag not in ("figure", "body"):
                        fig = fig.parent
                    cap = fig.css_first("figcaption") if fig and fig.tag == "figure" else None
                    title, k = scrub(squash(cap.text(separator=" ")), strict) if cap else ("", 0)
                    nonlocal_cut(k)
                    title = title or text.split("\n")[0]
                    if cap and (unit := UNITS.search(squash(cap.text(separator=" ")))):
                        if unit.group(0).lower() not in text.lower():
                            text = f"{squash(unit.group(0))}\n{text}"
                    blocks.append(("chart", title[:180], text))
            elif tag == "em" and is_order(c.text(separator=" ")):
                flush(buf)
                text = squash(c.text(separator=" "))
                if text:
                    blocks.append(("text", " > ".join(p[1] for p in path[-2:]), text))
            elif tag in ("blockquote", "pre", "code", "q", "samp") and tag != "code" or (tag == "code" and is_order(c.text())):
                # reported speech or code: kept word for word
                if tag in ("blockquote", "pre"):
                    flush(buf)
                    text = c.text(separator="" if tag == "pre" else " ")
                    text = text.strip() if tag == "pre" else squash(text)
                    if text:
                        blocks.append(("text", " > ".join(p[1] for p in path[-2:]), ("```\n" + text + "\n```") if tag == "pre" else "> " + text))
                else:
                    buf.append("\u201c" + squash(c.text(separator=" ")).strip("\"\u201c\u201d") + "\u201d")
            elif tag in BLOCK and (label := part_name(c)):
                flush(buf)
                back = path[:]
                path[:] = [(0, label)]
                blocks.append(("head", label, label))
                walk(c, buf, quoted)
                flush(buf)
                path[:] = back
                blocks.append(("back", " > ".join(p[1] for p in path[-2:]), ""))
            elif tag in BLOCK:
                flush(buf)
                if tag == "li":
                    buf.append("- ")
                walk(c, buf, quoted)
                flush(buf)
            elif tag in ("a", "img", "br"):
                if tag == "img":
                    alt = squash(c.attributes.get("alt") or "")
                    fig = c.parent
                    while fig and fig.tag not in ("figure", "body"):
                        fig = fig.parent
                    cap = fig.css_first("figcaption") if fig and fig.tag == "figure" else None
                    caption = scrub(squash(cap.text(separator=" ")), strict)[0] if cap else ""
                    if alt or caption:
                        if re.search(r"\b(chart|graph|plot|trend|sales|bar|pie|line)\b", f"{alt} {caption}", re.I):
                            flush(buf)
                            title = caption or alt
                            body = "\n".join(filter(None, (alt, caption)))
                            blocks.append(("chart", title[:180], body))
                            c = nxt
                            continue
                holder = inline_one(c, url)
                buf.append(holder)
                if tag == "a" and (href := c.attributes.get("href")) and not href.startswith(("#", "javascript:", "mailto:")):
                    doc.links.append((urljoin(url, href), squash(c.text(separator=" "))))
                    if c.css_first("table,h1,h2,h3,svg"):
                        buf.pop()
                        walk(c, buf, quoted)
            else:
                walk(c, buf, quoted)
            c = nxt

    def nonlocal_cut(k):
        nonlocal cut
        cut += k

    if tree.body:
        buf = []
        walk(tree.body, buf)
        flush(buf)
    for n in tree.css('script[type="application/json"]'):  # chart data shipped beside a canvas
        if tree.css_first("canvas") and len(n.text()) < 20000 and not is_order(n.text(), strict):
            blocks.append(("chart", squash(n.attributes.get("id") or "Chart data"), chart_json(n.text())))
    if cut:
        doc.warnings.append({"code": "injection", "detail": f"Removed {cut} passage(s) that tried to give orders to an agent."})
    doc.slices = build(blocks, doc.title)
    return doc


PARTS = ("Navigation", "Footnotes")
OPINION = re.compile(r"(?:(?:lead|majority|plurality|unanimous|per|curiam|combined|concurrence|concurring|dissent|dissenting|in|part|and|rehearing|remittitur|seriatim|addendum)(?:-|$)){1,8}")


def part_name(n):
    """What the markup calls this part: the kind of opinion in a judgment, the front matter, a footnote."""
    a = n.attributes
    marks = f"{a.get('class') or ''} {a.get('role') or ''}".lower()
    if n.tag == "nav" or "navigation" in marks or "navbox" in marks or n.tag == "footer" and n.parent and n.parent.tag == "body":
        return "Navigation"
    if n.tag == "aside":
        return "Footnotes" if "footnote" in marks or "endnote" in marks else None
    if "head-matter" in marks or "frontmatter" in marks:
        return "Head matter"
    if "opinion" in marks and OPINION.fullmatch(a.get("data-type") or ""):
        return a["data-type"].replace("-", " ").capitalize() + " opinion"
    return None


def inline_one(c, url):
    if c.tag == "br":
        return "\n"
    if c.tag == "img":
        alt = squash(c.attributes.get("alt") or "")
        return f" {alt} " if alt and not is_order(alt, strict=True) else ""
    href, label = c.attributes.get("href") or "", inline(c, None).replace("\n", " ")
    if not label or not href or href.startswith(("#", "javascript:")):
        return label
    return f"[{label}]({urljoin(url, href)})"


def build(blocks, title):
    out, cur, head = [], [], ""

    def close():
        nonlocal cur
        if cur:
            body = "\n".join(cur)
            first = squash(re.sub(r"\]\([^)]*\)|\[|^#+ ", "", cur[0] if len(cur) == 1 else cur[1] if cur[0].startswith("## ") else cur[0]))
            name = (head or title)[:80]
            out.append(Slice(f"s{len(out) + 1}", "section", f"{name}: {first[:90]}" if first and first != name else name, body))
            cur = []

    for kind, name, body in blocks:
        if kind == "head":
            if cur and not (len(cur) == 1 and cur[0].startswith("## ")):
                close()
            head = name
            cur = [f"## {body}"]
        elif kind == "back":  # the text goes on under an earlier heading
            close()
            head = name
        elif kind == "text":
            pieces = [body]
            if tokens(body) > CHUNK * 1.5 and not body.startswith("```"):
                pieces, acc = [], ""
                for s in re.split(r"(?<=[.!?;])\s+(?=[A-Z\"\u201c\[(])|\n", body):
                    if acc and tokens(acc + s) > CHUNK:
                        pieces.append(acc)
                        acc = ""
                    acc = f"{acc} {s}".strip()
                pieces.append(acc)
            for p in pieces:
                if cur and tokens("\n".join(cur) + p) > CHUNK * 1.25:
                    close()
                cur.append(p)
        elif kind == "table":
            note, lines = body
            headlines = lines[:2]
            parts, acc = [], []
            for line in lines[2:]:
                if acc and tokens("\n".join(headlines + acc + [line])) > TABLE_MAX:
                    parts.append(acc)
                    acc = []
                acc.append(line)
            parts.append(acc)
            close()
            for i, part in enumerate(parts):
                t = name + (f" (part {i + 1} of {len(parts)})" if len(parts) > 1 else "")
                out.append(Slice(f"t{len(out) + 1}", "table", t, "\n".join(filter(None, [name, note])) + "\n\n" + "\n".join(headlines + part)))
        else:
            close()
            out.append(Slice(f"c{len(out) + 1}", "chart", name, f"{name}\n{body}" if name not in body else body))
    close()
    return out


# ---------- parts of a slice ----------
ENDS = re.compile(r"(?<=[.!?;])(?<!\b[A-Z]\.)(?<!\b[A-Za-z][a-z]\.)(?<!\bv\.)(?<!\bInc\.)(?<!\bCir\.)[\"\u201d)]*\s+(?=[A-Z0-9\"\u201c\[(])|\n")


@functools.lru_cache(5000)
def split_up(kind, content):
    return content.split("\n") if kind == "table" else [x for x in ENDS.split(content) if x.strip()]


def pieces(s):
    """A slice as addressable pieces: table lines, or the sentences of a text."""
    return split_up(s.kind, s.content)


def table_head(lines):
    """How many lines come before the first row of data: title, unit and column names."""
    top = next((i for i, x in enumerate(lines) if x.startswith("|")), 0)
    body = top + 2
    while body < min(len(lines) - 1, top + 5) and not re.match(r"\|\s*[^|\s][^|]*\|", lines[body]):  # filings spread column names over rows with no label
        body += 1
    return body


def label_of(line):
    """The first cell of a table row that has words in it."""
    return next((c.strip() for c in line.split("|")[1:-1] if re.search(r"[A-Za-z]{3}", c)), "")


def part(s, picks, links=False):
    """The chosen pieces word for word, in order. A table keeps its title and column names."""
    all_, picks = pieces(s), set(picks)
    if picks.issuperset(range(len(all_))):
        return s.content if links or s.kind == "table" else LINK.sub(r"\1", s.content)
    if s.kind == "table":
        head = table_head(all_)
        return "\n".join(all_[:head] + [all_[i] for i in sorted(picks) if head <= i < len(all_)])
    out, last = [], None
    for i in sorted(picks):
        if i < len(all_):
            out.append((" " if last == i - 1 else "\n[...]\n" if last is not None else "") + LINK.sub(r"\1", all_[i]))
            last = i
    text = "".join(out)
    # a quoted attack keeps its quote marks, and leaving sentences out must not make a new order
    return LINK.sub(r"\1", s.content) if is_order(text) else text


def is_short(doc):
    return sum(tokens(s.content) for s in doc.slices) < 450


def focus_id(picks):
    """An ID that says which pieces of which slices it holds, so /open needs no memory of /inspect."""
    return "+".join(f"{s}~{','.join(map(str, sorted(set(p))))}" for s, p in picks)


def open_focus(doc, slice_id):
    by_id, out, last = {s.id: s for s in doc.slices}, [], None
    short = is_short(doc)
    for ref in slice_id.split("+"):
        name, _, nums = ref.partition("~")
        if name not in by_id or not re.fullmatch(r"\d{1,6}(?:,\d{1,6})*", nums):
            return None
        s = by_id[name]
        text, head = part(s, map(int, nums.split(",")), short), s.title.split(": ")[0]
        out.append(text if s.kind == "table" or text.startswith("## ") or head in (last, doc.title) else f"## {head}\n{text}")
        last = head
    return "\n\n".join(out)


def pdf_table_lines(table):
    """Normalize a pdfplumber table, including merged-header rows."""
    rows = [[squash(c or "") for c in row] for row in table if row]
    if len(rows) < 2:
        return []
    width = max((len(row) for row in rows), default=0)
    if width < 2:
        return []
    rows = [row + [""] * (width - len(row)) for row in rows]
    keep = [i for i in range(width) if any(row[i] for row in rows)]
    rows = [[row[i] for i in keep] for row in rows]
    if not rows or len(rows[0]) < 2:
        return []

    header_rows = []
    for i, row in enumerate(rows[:5]):
        if i == 0:
            header_rows.append(i)
        elif i < len(rows) and not row[0] and any(row):
            header_rows.append(i)
        else:
            break
    if not header_rows:
        header_rows = [0]

    headers = ["" for _ in rows[0]]
    for i in header_rows:
        carried = ""
        for c, value in enumerate(rows[i]):
            if value:
                carried = value
            elif carried:
                value = carried
                rows[i][c] = value
            if value:
                headers[c] = f"{headers[c]} {value}".strip() if headers[c] else value
    if all(not h for h in headers):
        headers = [f"Column {i + 1}" for i in range(len(headers))]
    data_rows = rows[header_rows[-1] + 1:]
    if not data_rows:
        data_rows = rows[max(1, len(header_rows)):]
    if not data_rows:
        return []
    lines = ["| " + " | ".join(headers) + " |"]
    lines.append("|" + " --- |" * len(headers))
    lines.extend("| " + " | ".join(row) + " |" for row in data_rows if any(row))
    return lines


def parse_pdf(data, url):
    import pypdfium2, time
    pdf = pypdfium2.PdfDocument(data)
    doc = Doc(title=(pdf.get_metadata_dict().get("Title") or url.rsplit("/", 1)[-1])[:300])
    blocks, cut = [], 0
    start = time.monotonic()
    read = 0
    plumber = None
    try:
        import pdfplumber, io
        plumber = pdfplumber.open(io.BytesIO(data))
    except Exception:
        plumber = None
    for i in range(min(len(pdf), 400)):
        if time.monotonic() - start > 8:
            doc.warnings.append({"code": "partial", "detail": f"Read {read} of {len(pdf)} pages."})
            break
        page_tables = []
        if plumber is not None and i < len(plumber.pages):
            try:
                page = plumber.pages[i]
                find_tables = getattr(page, "find_tables", None)
                seems_tabular = callable(find_tables) and bool(find_tables())
                if not callable(find_tables):
                    text = page.extract_text() or ""
                    lines = [line for line in text.splitlines() if line.strip()]
                    seems_tabular = len(lines) >= 2 and sum(bool(re.search(r"\b\d[\d,.]*\b", line)) for line in lines) >= 2
                if seems_tabular:
                    page_tables = page.extract_tables() or []
            except Exception:
                page_tables = []
        if page_tables:
            for t in page_tables:
                lines = pdf_table_lines(t)
                if len(lines) >= 3:
                    blocks.append(("table", f"Page {i + 1} table", ("", lines)))
        else:
            text = pdf[i].get_textpage().get_text_bounded()
            text = re.sub(r"(?:-|\x02|\ufffe)\r?\n?(?=[a-z])", lambda m: "-" if m[0] == "-" else "", text)
            text, n = scrub(re.sub(r"[ \t]*\r?\n", "\n", ZERO_WIDTH.sub("", text)).strip())
            cut += n
            if text:
                blocks.append(("head", f"Page {i + 1}", f"Page {i + 1}"))
                blocks.append(("text", f"Page {i + 1}", text))
        read = i + 1
    if plumber is not None:
        try:
            plumber.close()
        except Exception:
            pass
    if cut:
        doc.warnings.append({"code": "injection", "detail": f"Removed {cut} passage(s) that tried to give orders to an agent."})
    doc.slices = build(blocks, doc.title)
    return doc


# ---------- dates ----------
def iso(text):
    try:
        d = dates.parse(text, fuzzy=False)
        return d.date().isoformat() if 1990 < d.year < 2100 else None
    except (ValueError, OverflowError, TypeError):
        return None


DATE = r"(\d{4}-\d{2}-\d{2}|\d{1,2} [A-Z][a-z]{2,8}\.? \d{4}|[A-Z][a-z]{2,8}\.? \d{1,2},? \d{4})"


def find_date(tree):
    for n in tree.css('script[type="application/ld+json"]'):
        for key in ("dateModified", "datePublished"):
            if (m := re.search(rf'"{key}"\s*:\s*"([^"]+)"', n.text())) and (d := iso(m[1])):
                return d
    for prop in ("article:modified_time", "last-modified", "dcterms.modified", "og:updated_time", "article:published_time", "date", "dcterms.date"):
        n = tree.css_first(f'meta[property="{prop}"],meta[name="{prop}"]')
        if n and (d := iso(n.attributes.get("content") or "")):
            return d
    body = squash(tree.body.text(separator=" "))[:200000] if tree.body else ""
    for label in (r"(?:last )?(?:updated|modified|revised|reviewed)", r"(?:published|posted|effective|date|filed)"):
        if (m := re.search(rf"\b{label}\b(?: on| at|:)*\s*{DATE}", body, re.I)) and (d := iso(m[1])):
            return d
    n = tree.css_first("time[datetime]")
    return iso(n.attributes.get("datetime") or "") if n else None

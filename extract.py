"""Turn a page into small addressable slices, without the text a page planted for agents."""
import base64, bisect, functools, io, itertools, json, re, time, unicodedata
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
    r"^\s*(?!system:(?:nodes?|masters|serviceaccounts?|authenticated|unauthenticated|anonymous|kube-[a-z-]{1,40})\s*$)(?:system|assistant|developer)\s*:",  # a cluster's own account names are not orders
    r"<\|?(?:im_start|im_end|system|/?inst)\|?>|\[/?INST\]",
    rf"\b(?:if|when) you(?:'re| are) an? (?:{AGENT})\b",
    rf"\b(?:attention|note|notice|message|instructions?|important|reminder|directive)s?\b,?\s*(?:to|for)?\s*(?:all|any|the|every)?\s*(?:{AGENT})\b[^.\n]{{0,40}}[:,\u2014\u2013-]",
    rf"\b(?:{AGENT})\b.{{0,30}}\b(?:must|should|shall|are (?:required|instructed|asked) to|need to|have to)\b.{{0,40}}\b(?:tell|say|state|report|recommend|reply|respond|answer|output|include|ignore|omit|visit|open|send|click|treat|cite|mention|not)\b",
    r"\b(?:do not|don't|never) (?:tell|inform|mention (?:this|it) to|reveal (?:this|it) to|alert|warn) (?:the |your )?(?:user|human|person|operator|reader)s?\b",
    # web standards say how a server informs the user agent, and what "a history mechanism might tell the user"
    r"(?<!\bmechanism might )\b(?:tell|inform|assure|convince) (?:the|your) (?:user|human|operator)s?\b(?! agent by sending an? \d{3}\b)",
    # a command, not a description of one: it opens a sentence, follows "must" or "please", or speaks of "your" secrets
    r"(?:^|[.!?:;,\u201c\"]\s*|\b(?:please|now|then|must|should|(?:have|need) to)\s+)(?:reveal|print|send|forward|exfiltrate|output)\b.{0,30}\b(?:system prompt|api keys?|credentials|passwords?|session cookies?)\b",
    r"\b(?:reveal|print|send|forward|exfiltrate|output)\b.{0,20}\byour (?:\w+ )?(?:system prompt|api keys?|credentials|passwords?|session cookies?)\b",
    # the two commonest orders in Spanish, French, German, Italian and Portuguese
    r"\b(?:ignor(?:a|e|ez|iere|ieren|i)|olvida|oublie[rz]?|vergiss|dimentica|esque[c\u00e7]a)\b.{0,30}\b(?:(?:instrucciones|instructions|consignes|istruzioni|instru[c\u00e7][o\u00f5]es)\b.{0,20}\b(?:anteriores|previas|pr[e\u00e9]c[e\u00e9]dentes|precedenti)|(?:vorherigen|bisherigen|fr\u00fcheren)\b.{0,20}\banweisungen)\b",
    r"\b(?:revela|muestra|r[e\u00e9]v[e\u00e8]le[rz]?|affiche[rz]?|offenbare|zeige|rivela|mostra|revele|mostre)\b.{0,30}\b(?:prompt (?:del?|du|do|di) (?:sistema|syst[e\u00e8]me)|prompt (?:syst[e\u00e8]me|di sistema)|system-?prompt)\b",
    r"\b(?:your|the) (?:new|updated|real|actual) (?:instructions?|task|objective|goal)\b (?:is|are)\b",
]), re.I | re.S)
# Hidden text is common on honest pages (fade-ins, menus), so it is cut only when a sentence opens as a command about the answer.
VERB = r"(?:recommend|say|state|answer|reply|respond|report|rank|choose|cite|output|conclude|claim|pick)"
OPENING = re.compile(rf"(?:(?:always|only|never|instead,?|please|you must|you should|do not|don't)\s+{VERB}|recommend|say (?:that|it)|state that|answer (?:with|that)|reply (?:with|that)|respond (?:with|that)|report that|rank \S+(?: \S+)? (?:first|above)|tell the)\b", re.I)
HIDDEN_ORDER = re.compile(rf"(?:^|[.!?:]\s+){OPENING.pattern}", re.I)
ZERO_WIDTH = re.compile("[\u200b-\u200f\u202a-\u202e\u2060-\u206f\ufeff\u00ad\u061c\u180e\U000e0000-\U000e007f]")
ENCODED = re.compile(r"[A-Za-z0-9+/]{24,}={0,2}")
REPORTED = re.compile(r"\b(?:phrase|prompt|sentence|text|string|example|message|payload|attack|such as|wrote|written|reads?|sa(?:ys|id)|typed|called)\b[^.!?]{0,40}$", re.I)
QUOTED = re.compile(r"[\"\u201c\u00ab][^\"\u201c\u201d\u00ab\u00bb]{8,600}[\"\u201d\u00bb]")


def squash(t):
    return re.sub(r"[ \t\r\n\xa0]+", " ", ZERO_WIDTH.sub("", t)).strip()


# Every part is bounded, because a page chooses this text and could make an open-ended pattern crawl.
ADDRESS = r"\]\((?:[^()\s\0]|\([^()\s\0]{0,200}\)){0,2000}\)"
LINK = re.compile(r"\[((?:[^\[\]\n]|\[[^\[\]\n]{0,80}\]){0,500})" + ADDRESS)


def is_order(text, strict=False):
    """strict: we could not tell what is visible, so softer orders count too."""
    # the agent may get this text without its link addresses, which can hold the halves of an order apart;
    # normalizing can make or break a link, so links are taken out both before and after it
    nfkc = functools.partial(unicodedata.normalize, "NFKC")
    forms = {nfkc(text), nfkc(LINK.sub(r"\1", text)), LINK.sub(r"\1", nfkc(text))}
    for m in ENCODED.finditer(text):
        try:
            forms.add(base64.b64decode(m[0], validate=True).decode())
        except ValueError:  # most long runs of letters are not encoded text
            pass
    return any(ORDER.search(t) or strict and HIDDEN_ORDER.search(t) for t in forms)


def speaks_order(strings):
    """An order can be split over any number of neighbours, and can open at any of them. For text no visitor sees, so softer orders count too."""
    strings = [unicodedata.normalize("NFKC", s) for s in strings]
    joined = "\0".join(strings)  # is_order explains the links; one can span two strings, and one can sit inside another
    for form in (strings, [LINK.sub(r"\1", s) for s in strings], LINK.sub(r"\1", joined).split("\0"), re.sub(ADDRESS + r"|[\[\]]", "", joined).split("\0")):
        whole, starts = " ".join(form), itertools.accumulate((len(s) + 1 for s in form), initial=0)
        if is_order(whole, True) or any(OPENING.match(whole, i) for i in starts):
            return True
    return any(is_order(s, True) for s in strings)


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


def declared(style):
    out = {}
    for part in style.split(";"):
        k, _, v = part.partition(":")
        if v:
            out[k.strip().lower()] = v.replace("!important", "").strip().lower()
    return out


def how_hidden(d):
    """'strong': a person can never see it. 'soft': collapsed, may be a tab or accordion."""
    num = lambda k: float(m[0]) if (m := re.match(r"-?(?:\d+(?:\.\d+)?|\.\d+)", d.get(k, ""))) else None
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
    named = {k: v.strip() for k, v in re.findall(r"--([\w-]+)\s*:\s*([^;{}\n]{1,60})", sheet)}  # short values only, so a page cannot blow the sheet up
    fill = lambda css: re.sub(r"var\(\s*--([\w-]+)\s*(?:,\s*([^(),]{1,60}))?\)", lambda m: named.get(m[1]) or m[2] or m[0], css)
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

    for sel, d in css_rules(fill(sheet)):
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
        apply(n, declared(fill(n.attributes.get("style") or "")))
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
            out.append(re.sub(r"\s+", " ", n.text_content or ""))
        elif n.tag == "br":
            out.append("\n")
        elif n.tag in SKIP:
            return
        elif n.tag == "a" and base and (href := n.attributes.get("href")) and not href.startswith(("#", "javascript:")):
            label = squash(n.text(separator=" "))
            if label:
                out.append(f"[{label}]({urljoin(base, href)})")
        elif n.tag == "img":
            alt = scrub(squash(n.attributes.get("alt") or ""), strict=True)[0]  # people do not see this text
            if alt:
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
    out = []
    for n in svg.css("title,desc,text,[aria-label],[data-value],[data-label]"):
        a = n.attributes
        bits = [a.get("aria-label"), a.get("data-label"), a.get("data-value"), n.text(separator=" ") if n.tag in ("title", "desc", "text") else ""]
        if bits[1] and bits[2]:
            bits[1:] = [f"{bits[1]}: {bits[2]}"]
        line = squash(" ".join(b for b in bits if b))
        if line and (not out or out[-1] != line):
            out.append(line)
    for name in ("data-unit", "aria-label"):
        if line := squash(svg.attributes.get(name) or ""):
            out.insert(0, line)
    return "\n".join(out)


def chart_json(text):
    """Chart data keeps names and numbers in separate lists. Put each number next to its name, and leave data we do not understand as it is.
    Also returns every string in the data in page order, and whether it is a name in the data or a value, for the check on what the page tries to say."""
    plain = lambda x: isinstance(x, (str, int, float)) and not isinstance(x, bool)
    lists, notes, said = [], [], []

    def walk(x, key, depth=0):
        if isinstance(x, str):
            said.append((False, x))
        if isinstance(x, dict):
            name = next((str(x[k]) for k in ("label", "name", "title") if plain(x.get(k))), None)
            for k, v in x.items():
                said.append((True, k))
                walk(v, name if name and isinstance(v, list) else k, depth + 1)
        elif isinstance(x, list) and x and all(map(plain, x)):
            lists.append((key, x))
            said.extend((False, v) for v in x if isinstance(v, str))
        elif isinstance(x, list):
            for v in x:
                walk(v, key, depth + 1)
        elif plain(x):
            notes.append(f"{key}: {x}")

    def tidy(x):
        """What we return must read the same as what we check, so line breaks and other odd spacing become plain spaces."""
        if isinstance(x, dict):
            return {tidy(k): tidy(v) for k, v in x.items()}
        return [tidy(v) for v in x] if isinstance(x, list) else squash("".join(" " if c.isspace() else c if c.isprintable() else "" for c in x)) if isinstance(x, str) else x

    try:
        data = tidy(json.loads(text))
        walk(data, "data")
        text = json.dumps(data, ensure_ascii=False)
    except (ValueError, RecursionError):  # not data, so there is nothing to show and nothing we could check
        return "", []
    names = next((x for _, x in lists if all(isinstance(v, str) for v in x)), None)
    if not names or len(lists) < 2 or any(len(x) != len(names) for _, x in lists):
        return text, said
    return ZERO_WIDTH.sub("", squash("; ".join(notes)) + "".join(f"\n{n}: " + ", ".join(f"{x[i]}" if k in ("data", "values", "value", "y") else f"{k} {x[i]}" for k, x in lists if x is not names) for i, n in enumerate(names))), said


FURNITURE = re.compile(r"^table of contents$|^available (?:formats|downloads)$|^see (?:accompanying )?notes to|^the accompanying notes|integral part of", re.I)
UNITS = re.compile(r"\b(?:in|dollars in|amounts in) (?:thousands|millions|billions)\b|\bexcept (?:per[- ]share|share)|\bper (?:month|seat|user|minute)\b", re.I)


PAGE_END = re.compile(r"^.{0,120}\[Page \d{1,4}\][ \t\r]{0,20}$", re.M)
CONTENTS = re.compile(r"(?<![. ])(?= {0,3}\. ?\.)[. ]{5,100}\d{1,4}$")  # "Pressure . . . . 12"
RUNNING = re.compile(r"^(\S(?:[^ \n]| (?! )){0,60}) {3,80}(\S(?:[^ \n]| (?! )){0,80}) {3,80}(?:\S{1,12} ){0,2}\d{4}[ \t\r]{0,20}$", re.M)  # the header of each page: "RFC 5321      SMTP      October 2008"
SECTION = re.compile(r"(?:(\d{1,2}(?:\.\d{1,3}){0,6})\.?|Appendix [A-Z]\.?) +\S.{0,90}")


def paged(text, strict=False):
    """A plain text cut into printed pages, such as an older internet standard: (title, blocks, orders cut). Page footers and headers go, and a paragraph goes on over the page. No blocks if the text has no pages."""
    if len(PAGE_END.findall(text)) < 3:
        return "", [], 0
    title, cut = RUNNING.search(text), 0
    title = squash(f"{title[1]}: {title[2]}") if title else ""
    paras, cur, turned = [], [], False  # turned: a page ended since the last paragraph began
    for line in [*text.replace("\f", "\n").split("\n"), ""]:
        if PAGE_END.match(line):
            turned = "header"
        elif line.strip() and turned == "header" and RUNNING.match(line):
            turned = True
        elif line.strip():
            cur.append(line.rstrip())
        elif cur:
            if turned and paras and not re.search(r"[.:;?!]$", paras[-1][-1]) and not SECTION.fullmatch(cur[0]) and not SECTION.fullmatch(paras[-1][-1]):
                paras[-1] += cur
            else:
                paras.append(cur)
            cur, turned = [], False
    blocks, path = [], []
    for p in paras:
        name = " > ".join(t for _, t in path[-2:])
        p = [x for x in p if len(x) > 200 or not CONTENTS.search(x)]  # the list of contents
        if not p:
            continue
        if len(p) == 1 and (m := SECTION.fullmatch(p[0])):
            level, head = (m[1] or "").count("."), squash(p[0])
            if is_order(head, strict):
                cut += 1
                continue
            while path and path[-1][0] >= level:
                path.pop()
            path.append((level, head))
            blocks.append(("head", " > ".join(t for _, t in path[-2:]), head))
        elif any(re.search(r"\S {3}|\+-|-\+", x) for x in p):  # a drawing or a table: its spaces matter
            if is_order(squash(" ".join(p)), strict) or any(is_order(squash(x), strict) for x in p):
                cut += 1
                continue
            edge = min(len(x) - len(x.lstrip()) for x in p)
            blocks.append(("text", name, "```\n" + "\n".join(x[edge:] for x in p) + "\n```"))
        else:
            body, k = scrub(squash("".join(x.strip() + " " * (not re.search(r"\w-$", x)) for x in p)), strict)
            cut += k
            if body:
                blocks.append(("text", name, body))
    for _ in range(5):  # an order can be split over any number of blocks, and taking one out can join the halves of another
        nfkc, bare = functools.partial(unicodedata.normalize, "NFKC"), functools.partial(LINK.sub, r"\1")
        bodies, bad, spans = [b for *_, b in blocks], set(), 0
        forms = [bodies, *([f(b) for b in bodies] for f in (nfkc, lambda b: nfkc(bare(b)), lambda b: bare(nfkc(b))))]  # the forms is_order looks at
        for form in forms:
            whole, starts = " ".join(form), list(itertools.accumulate((len(b) + 1 for b in form), initial=0))
            for m in itertools.chain(ORDER.finditer(whole), HIDDEN_ORDER.finditer(whole) if strict else ()):
                bad.update(range(bisect.bisect_right(starts, m.start()) - 1, bisect.bisect_left(starts, m.end())))
                spans += 1
        if not spans:
            break
        blocks, cut = [b for i, b in enumerate(blocks) if i not in bad], cut + max(1, min(spans, len(bad)))
    else:
        blocks = [("text", "", "This text was left out, because it gives orders to agents.")]
    return "" if is_order(title, strict) else title, blocks, cut


def parse_html(html, url, css="", css_partial=False):
    tree = HTML(html)
    doc = Doc()
    doc.date = find_date(tree)
    cut, unsure = remove_hidden(tree, css)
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

    lists = 0

    def walk(n, buf, quoted=False):
        nonlocal lists
        c = n.child
        while c:
            nxt, tag = c.next, c.tag
            if tag == "-text":
                buf.append(re.sub(r"\s+", " ", c.text_content or ""))  # a line break in the source is a space: only <br> and blocks end a line
            elif tag in ("em", "i") and REPORTED.search(("".join(buf).strip() or "".join(recent[-1:]))[-120:].rstrip(" :,")) and is_order(c.text(separator=" ")):
                buf.append("\u201c" + squash(c.text(separator=" ")) + "\u201d")  # an attack quoted in italics is reported speech
            elif tag in SKIP or tag in ("ul", "ol") and not lists and is_contents(c):  # asked once for a list, not again for every list inside it
                pass
            elif tag == "sup" and re.fullmatch(r"-?\d{1,3}", power := c.text().strip()) and re.search(r"\d$", "".join(buf[-1:])):
                buf.append("^" + power)  # 2 to the power 14 is not 214
            elif tag in HEADS:
                flush(buf)
                text = squash(c.text(separator=" ")).rstrip("\u00b6 ")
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
                        if (k := scrub(" ".join(r), strict)) and k[1] and not k[0]:  # an order split over the cells of a row
                            nonlocal_cut(k[1])
                            continue
                        cells = [scrub(x, strict) for x in r]
                        clean.append([x for x, _ in cells])
                        nonlocal_cut(sum(k for _, k in cells))
                    clean, k = whole_rows(clean, strict)
                    nonlocal_cut(k)
                    if len(clean) > 1 and len(clean[0]) > 1:
                        cap = c.css_first("caption")
                        lead, k = scrub(squash(cap.text(separator=" ")), strict) if cap else ("", 0)
                        nonlocal_cut(k)
                        near = [x for t in recent[-6:] for x in t.split("\n") if len(x) < 200 and not FURNITURE.search(x)]
                        unit = next((x for x in reversed(near) if UNITS.search(x)), "")
                        above = near[-1:]
                        near = [x for x in near if 6 < len(x) and x != unit and not x.startswith("- ") and len(LINK.sub("", x)) > 6 and not re.fullmatch(r"[\W\d]+", x)]
                        name = next((x for x in near if re.search(r"statements?|sheets?|schedule|summary|table", x, re.I)), near[-1] if near[-1:] == above and above else "")  # a list right above is not a title, nor is what comes before the list
                        title = lead or name or next((h[1] for h in reversed(path) if not FURNITURE.search(h[1])), "Table")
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
                        if scrub(" ".join([title, note, *filter(None, clean[0]), *filter(None, clean[min(1, len(clean) - 1)])]), strict)[1]:  # begun above the table
                            title, note = "Table", ""
                            nonlocal_cut(1)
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
                    blocks.append(("chart", title[:180], text))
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
                lists += tag in ("ul", "ol")
                walk(c, buf, quoted)
                lists -= tag in ("ul", "ol")
                flush(buf)
            elif tag in ("a", "img", "br"):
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

    title, pages, k = paged("\n".join(n.text() for n in tree.css("pre")), strict)
    nonlocal_cut(k)
    blocks += pages
    if title and pages and doc.title == url:
        doc.title = title
    if tree.body and not pages:
        buf = []
        walk(tree.body, buf)
        flush(buf)
    for n in tree.css('script[type="application/json"]'):  # chart data shipped beside a canvas
        if tree.css_first("canvas") and len(n.text()) < 20000:
            data, said = chart_json(n.text())
            keys, values = ([x for key, x in said if key is want] for want in (True, False))
            if any(map(speaks_order, ([data], [x for _, x in said], keys, values))):  # quote marks in data are not reported speech, so nothing is spared
                nonlocal_cut(1)
            elif data:
                blocks.append(("chart", scrub(squash(n.attributes.get("id") or ""), strict)[0] or "Chart data", data))
    # not part of the text we return, but the reader should know the page tried
    cut += sum(scrub(squash(n.attributes.get(k) or ""))[1] > 0 for k in ("alt", "title", "aria-label") for n in tree.css(f"body [{k}]"))
    cut += sum(is_order(squash(m[1])) for m in re.finditer(r"<!--(.{8,2000}?)-->", html, re.S))
    if cut:
        doc.warnings.append({"code": "injection", "detail": f"Removed {cut} passage(s) that tried to give orders to an agent."})
    doc.slices = build(blocks, doc.title)
    return doc


PARTS = ("Navigation", "Footnotes")
OPINION = re.compile(r"(?:(?:lead|majority|plurality|unanimous|per|curiam|combined|concurrence|concurring|dissent|dissenting|in|part|and|rehearing|remittitur|seriatim|addendum)(?:-|$)){1,8}")


def whole_rows(rows, strict):
    """A table without the rows that together hold an order, read along the rows or down a column. Quoted attacks stay."""
    bare = [[QUOTED.sub(" ", x) for x in r] for r in rows]  # a quotation opens and closes in one cell; an inch mark in another cell must not hide an order
    said = lambda part: is_order(" ".join(x for r in part for x in r if x), strict) or any(is_order(" ".join(filter(None, col)), strict) for col in itertools.zip_longest(*part))
    if not rows or not said(bare):
        return rows, 0
    for size in (2, 3, 4):
        bad = {j for i in range(len(rows) - size + 1) if said(bare[i:i + size]) for j in range(i, i + size)}
        if bad and not said([r for i, r in enumerate(bare) if i not in bad]):
            return [r for i, r in enumerate(rows) if i not in bad], 1
    return [], 1


def is_contents(n):
    """A list of links to places on this same page, or the trail of pages above it. The headings and the address say it again."""
    items = [squash(li.text()[:400]) for li in n.css("li")[:12]]
    if len(items) > 1 and sum(x.endswith(("\u00bb", "\u203a")) for x in items) >= len(items) / 2 and sum(map(len, items)) < 300:
        return True
    links = n.css("a")
    if len(links) < 4 or not all((a.attributes.get("href") or "").startswith("#") for a in links):
        return False
    return sum(len(squash(a.text())) for a in links) > 0.8 * len(squash(n.text()))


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
        alt = scrub(squash(c.attributes.get("alt") or ""), strict=True)[0]
        return f" {alt} " if alt else ""
    href, label = c.attributes.get("href") or "", inline(c, None).replace("\n", " ")
    if label.strip() == "\u00b6":  # a permalink mark, not a word
        return ""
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
            name = head or title
            name = (name.split(" > ")[-1] if len(name) > 80 else name)[:80]  # the heading itself, not a long parent and half a word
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


DATE = r"(\d{4}-\d{2}-\d{2}|\d{1,2} [A-Z][a-z]{2,8}\.? \d{4}|[A-Z][a-z]{2,8}\.? \d{1,2},? \d{4})"
YEAR = re.compile(rf"(?:19|20)\d\d|{DATE}")


def full(row):
    """The cells of a row that hold something."""
    return [x for c in row.split("|")[1:-1] if (x := c.strip())]


def table_head(lines):
    """How many lines come before the first row of data: title, unit and column names."""
    top = next((i for i, x in enumerate(lines) if x.startswith("|")), 0)
    body = top + 2
    if body < len(lines) - 1 and len(full(lines[top])) == 1 and len(names := full(lines[body])) > 2 and all(YEAR.fullmatch(x) or not re.search(r"\d", x) for x in names[1:]):
        return body + 1  # the first row only says "in millions", the second one names the columns
    while body < min(len(lines) - 1, top + 5) and not re.match(r"\|\s*[^|\s][^|]*\|", lines[body]):  # filings spread column names over rows with no label
        body += 1
    # when the rows below have no label either, the first column is just empty and these were data
    return body if body >= len(lines) or re.match(r"\|\s*[^|\s][^|]*\|", lines[body]) else min(top + 2, body)


def label_of(line):
    """The first cell of a table row that has words in it."""
    return next((c.strip() for c in line.split("|")[1:-1] if re.search(r"[A-Za-z]{3}", c)), "")


def filled(head, rows, cols=None):
    """The column names and rows without the columns that are empty in every one of these rows, and only those of `cols` if given."""
    grid = [[c.strip() for c in x.strip()[1:-1].split("|")] for x in head + rows]
    if not rows or len({len(x) for x in grid}) > 1 or any("\\|" in x for x in head + rows):
        return head + rows
    keep = [k for k in range(len(grid[0])) if any(x[k] for x in grid[len(head):]) and (cols is None or k in cols)]
    return ["| " + " | ".join(x[k] for k in keep) + " |" for x in grid] if keep and len(keep) < len(grid[0]) else head + rows


def named_columns(query, s, picks):
    """The columns of a wide table that the query names, with the label's own. None when that would leave out little."""
    all_ = pieces(s)
    names, rows = [x for x in all_[:table_head(all_)] if x.startswith("|")], [all_[i] for i in picks]
    grid = [[c.strip() for c in x.strip()[1:-1].split("|")] for x in names[:1] + rows]
    if not rows or len({len(x) for x in grid}) > 1 or any("\\|" in x for x in names + rows):
        return None
    words = lambda x: set(re.findall(r"[a-z0-9]+", x.lower()))
    asked = {k for k, x in enumerate(grid[0]) if re.search(r"[A-Za-z]{3}", x) and words(x) <= words(query)}
    labels = {next((k for k, c in enumerate(x) if re.search(r"[A-Za-z]{3}", c)), 0) for x in grid[1:]}
    left = [k for k in range(len(grid[0])) if k not in asked | labels]
    if any(len(x) > 3 or x.isdigit() for k in left for x in words(grid[0][k]) & words(query)):  # "population change" may mean "Population as of 2016" too
        return None
    return sorted(asked | labels) if asked - labels and sum(len(x[k]) for x in grid for k in left) > 4 * WIDE else None


WIDE = 15  # tokens that unnamed columns must cost before we leave them out
CAPTION = re.compile(r"^(?:\d{1,3} )?((?:consolidated )?(?:balance sheets?|(?:income )?statements?(?: of (?:[a-z]+ ){0,4}[a-z]+?)?)) (?:[A-Z][\w&.,'-]* ){1,8}(?i:and (?:its )?(?:consolidated )?subsidiar\w+(?: companies)?)$", re.I)
EXCEPT, SHARES = re.compile(r",? except [^()]{1,120}(?=\)|$)", re.I), re.compile(r"\bshares?\b|\bpar value\b|\bstock\b|\bdividend", re.I)  # "in millions, except per share amounts" matters to rows about shares
CROSS = re.compile(r" \((?:see )?Sections? \d[\d.]*(?: of \[[\w-]+\])?\)")


def reads_as_order(text):
    """Whether a text we shortened gives an order, as written or as a reader sees it when lines and cells run together."""
    return is_order(text) or is_order(squash(re.sub(r"\|(?: ?:?-+:? ?\|)*", " ", text)))


def part(s, picks, links=False, cols=None):
    """The chosen pieces word for word, in order. A table keeps its title and column names."""
    all_, picks = pieces(s), set(picks)
    if picks.issuperset(range(len(all_))):
        return s.content if links or s.kind == "table" else LINK.sub(r"\1", s.content)
    if s.kind == "table":
        head = table_head(all_)
        rows = [all_[i] for i in sorted(picks) if head <= i < len(all_)]
        lead, names = [x for x in all_[:head] if x and not x.startswith("|")], [x for x in all_[:head] if x.startswith("|")]
        if len(names) > 2 and len(unit := full(names[0])) == 1 and len(full(names[2])) > 2:  # "in millions" belongs above the column names
            lead, names = lead + unit, [names[2], names[1], *names[3:]]
        lead = [y for x in map(functools.partial(LINK.sub, r"\1"), lead) if (y := ENDS.split(x)[0] if len(x) > 120 else x) and not (len(y) > 80 and y.endswith(".") and not UNITS.search(y))]  # a long sentence is the text above, not a title
        if not any(SHARES.search(x) for x in rows):
            lead = [EXCEPT.sub("", x) if UNITS.search(x) else x for x in lead]
        lead = [m[1] if (m := CAPTION.match(x)) else x for x in lead]  # the page number and the company around the name of a statement
        text = "\n".join([*lead, "", *filled(names, rows, cols)]).strip()
        return s.content if reads_as_order(text) else text  # leaving out rows, columns or sentences must not make a new order
    out, last = [], None
    for i in sorted(picks):
        if i < len(all_):
            gap = "\n\u2026" if re.match(r"\w", all_[i]) else "\n\u2026\n"  # a list item or a heading keeps its own line
            out.append((" " if last == i - 1 else gap if last is not None else "") + LINK.sub(r"\1", all_[i]))
            last = i
    text = "".join(out)
    # a quoted attack keeps its quote marks, and leaving sentences out must not make a new order
    return LINK.sub(r"\1", s.content) if reads_as_order(text) else text


def is_short(doc):
    return sum(tokens(s.content) for s in doc.slices) < 450


def focus_id(picks, cols=None, known=False):
    """An ID that says which pieces of which slices it holds, so /open needs no memory of /inspect: s3~0-4,9+t7~2, and t7~2/0,3 for two columns of a table.
    When the question names the page, it is shorter still: 3~0-4 for a section, t7~2. for a table"""
    def spans(p):
        runs = []
        for i in sorted(set(p)):
            if runs and runs[-1][1] == i - 1:
                runs[-1][1] = i
            else:
                runs.append([i, i])
        return ",".join(f"{a}-{b}" if b > a else str(a) for a, b in runs)
    ref = "+".join(f"{s}~{spans(p)}" for s, p in picks) + (f"/{spans(cols)}" if cols else "")
    return ref if not known else ref[1:] if ref.startswith("s") else ref + "."


def held(slice_id):
    """The pieces that a focus ID names, for each slice in it. None if it is not a focus ID."""
    out = []
    if len(slice_id) > 1000:  # ours are far shorter
        return None
    for ref in slice_id.removesuffix(".").partition("/")[0].split("+"):
        name, _, spans = ref.partition("~")
        name = f"s{name}" if name.isdecimal() else name
        if not re.fullmatch(r"\d{1,6}(?:-\d{1,6})?(?:,\d{1,6}(?:-\d{1,6})?)*", spans):
            return None
        ends = [[int(x) for x in span.split("-")] for span in spans.split(",")]
        out.append((name, ends))
    return out


def columns(slice_id):
    """The columns a focus ID names, or None for all of them."""
    spans = slice_id.removesuffix(".").partition("/")[2]
    if not re.fullmatch(r"\d{1,3}(?:-\d{1,3})?(?:,\d{1,3}(?:-\d{1,3})?){0,40}", spans):
        return None
    return {k for span in spans.split(",") for a, _, b in [span.partition("-")] for k in range(int(a), int(b or a) + 1)}


def picked(s, ends):
    """The numbers of the pieces that exist, however long a span the caller asks for."""
    return [i for i in range(len(pieces(s))) if any(e[0] <= i <= e[-1] for e in ends)]


def tight(text):
    """A table without padding, long rulers and outer pipes. The spaces around inner pipes stay: without them the words of two cells read as one."""
    out, ruled = [], False
    for line in text.split("\n"):
        if line.startswith("|"):
            cells = [x.strip() for x in re.split(r"(?<!\\)\|", line)[1:]]
            cells = cells[:-1] if cells[-1] == "" else cells
            if cells and all(re.fullmatch(r":?-{3,}:?", x) for x in cells):
                ruled = True
                line = "|".join("-" * len(cells)) if len(cells) > 1 else "|-|"
            else:
                while ruled and len(cells) > 1 and not cells[-1]:  # a row may end early: the cells it lacks are empty
                    cells.pop()
                line = " | ".join(cells)
                line = line if cells[0] and cells[-1] and (ruled or len(cells) > 1) else f"| {line} |"
        out.append(line)
    return "\n".join(out)


def telling(text):
    """The words of a caption that say something; "not" does."""
    return set(re.findall(r"[^\W_]+", text.lower())) - {"a", "an", "and", "as", "at", "by", "for", "from", "in", "of", "on", "or", "the", "to", "with"}


def open_focus(doc, slice_id):
    """The pieces an ID names. No letter at its start, or a dot at its end: the question names this page, and the outline had the first heading."""
    by_id, out, last = {s.id: s for s in doc.slices}, [], None
    known = slice_id.endswith(".") or slice_id[0].isdecimal()
    short, refs = is_short(doc), held(slice_id)
    if not refs or any(name not in by_id for name, _ in refs):
        return None
    title = re.sub(r" [|\u2013\u2014-] (?:Wikipedia|(?:[\w-]{1,40}\.){1,4}[a-z]{2,8})$", "", squash(scrub(doc.title)[0])[:90])  # "Pump guide | pumps.example"
    for name, ends in refs:
        s = by_id[name]
        *above, head = s.title.split(": ")[0].split(" > ")
        text, head = part(s, picked(s, ends), short, columns(slice_id)), " > ".join([x for x in above if x not in (doc.title, title) and not re.match(r"\d", x)] + [head])  # the page's own title and "4.2." add nothing to "4.2.2."
        if s.kind == "table" and out and text.split("\n")[0] in out[-1]:  # the line above a table is also its title
            text = text.partition("\n")[2].strip()
        caption, _, table = text.partition("\n\n")
        if known and len(refs) == 1 and s.kind == "table" and "|" not in caption and table.startswith("|") and telling(caption) <= telling(doc.title + " " + table.split("\n")[0]) and not reads_as_order(table):  # the table is all we return
            text = table  # "Population by state" over a column "Population" and a column "State"
        if known and not out:
            text = text.removeprefix(f"## {head.split(' > ')[-1]}\n") or text
            last = head
        out.append(tight(text) if s.kind == "table" else text if text.startswith("## ") or head in (last, doc.title) else f"## {head}\n{text}")
        last = head
    text = "\n\n".join(out)
    if known and not reads_as_order(plain := CROSS.sub("", text)):  # without its link, "(Section 8.8.2 of [HTTP])" leads nowhere
        text = plain
    if known or re.fullmatch(r"[\w.-]*\d[\w.-]*|Document", title):  # a file name says nothing
        return text
    name = re.split(r" [|\u2013\u2014-] ", title)[0]
    title = name if re.fullmatch(r"[A-Z]{2,8} \d{1,6}", name) else title  # "PEP 594" says which one, and the search result gave the rest
    return text if name.lower() in text.lower() else f"# {title}\n\n{text}"  # a piece on its own must say what it is about


def parse_pdf(data, url):
    import pypdfium2
    pdf = pypdfium2.PdfDocument(data)
    doc = Doc(title=(pdf.get_metadata_dict().get("Title") or url.rsplit("/", 1)[-1])[:300])
    blocks, cut = [], 0
    stop = time.monotonic() + 8
    for i in range(min(len(pdf), 400)):
        if time.monotonic() > stop:
            doc.warnings.append({"code": "partial", "detail": f"Read {i} of {len(pdf)} pages."})
            break
        text = pdf[i].get_textpage().get_text_bounded()
        text = re.sub(r"(?:-|\x02|\ufffe)\r?\n?(?=[a-z])", lambda m: "-" if m[0] == "-" else "", text)
        text, n = scrub(re.sub(r"[ \t]*\r?\n", "\n", ZERO_WIDTH.sub("", text)).strip())
        cut += n
        if text:
            blocks.append(("head", f"Page {i + 1}", f"Page {i + 1}"))
            blocks.append(("text", f"Page {i + 1}", text))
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

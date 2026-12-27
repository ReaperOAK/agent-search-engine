"""Primary-source lookups that need no key: SEC filings, US case law, the ACL Anthology and software release notes."""
import asyncio, json, math, re
from datetime import date, timedelta
from urllib.parse import quote, urljoin, urlsplit

SEC = "https://www.sec.gov"


async def load(fetcher, url):
    page = await fetcher.get(url, render=False, listing=True)
    return json.loads(page.body) if page.status == 200 else None


def words(t):
    return re.findall(r"[a-z0-9]+", t.lower().replace("'s", "").replace("\u2019s", ""))


SUFFIX = {"inc", "corp", "corporation", "co", "company", "ltd", "plc", "the", "new", "de", "holdings", "group", "llc", "lp", "sa", "nv"}


def core(title):
    return " ".join(w for w in words(title) if w not in SUFFIX)


async def former(fetcher, query):
    """A company that was bought, renamed or taken off the exchange. The ticker list has none of them, the search of the filing archive does."""
    name = re.split(r"\b(?:FY ?\d*|fiscal|form|annual|consolidated|(?:19|20)\d\d|10-[KQ]|20-F|8-K)\b", query, maxsplit=1, flags=re.I)[0]
    if not core(name):
        return None
    got = await load(fetcher, "https://efts.sec.gov/LATEST/search-index?keysTyped=" + quote(" ".join(words(name)[:6]))) or {}
    q = f" {' '.join(words(query))} "
    named = [x for x in got.get("hits", {}).get("hits", []) if (key := core(x["_source"]["entity"])) and f" {key} " in q]
    best = max(named, key=lambda x: (len(core(x["_source"]["entity"])), x["_source"].get("rank") or 0), default=None)
    return {"cik_str": int(best["_id"]), "title": best["_source"]["entity"]} if best else None


async def sec(fetcher, query):
    form = re.search(r"\b(10-K|10-Q|20-F|8-K)\b", query, re.I) or re.search(r"\bannual report\b", query, re.I)
    if not form:
        return []
    form = form[0].upper() if form[0][0].isdigit() else "10-K"
    companies = await load(fetcher, SEC + "/files/company_tickers.json") or {}
    q = " " + " ".join(words(query)) + " "
    best = None
    for c in companies.values():
        key = core(c["title"])
        if key and f" {key} " in q and (best is None or len(key) > len(best[0])):
            best = (key, c)
    if not best:  # a filing index lists IBM under its full name
        best = next(((c["ticker"], c) for c in companies.values() if len(c["ticker"]) > 2 and re.search(rf"\b{re.escape(c['ticker'])}\b", query)), None)
    if not best and not (best := (gone := await former(fetcher, query)) and ("", gone)):
        return []
    cik = best[1]["cik_str"]
    subs = await load(fetcher, f"https://data.sec.gov/submissions/CIK{cik:010d}.json")
    if not subs:
        return []
    batches = [subs["filings"]["recent"]]
    year = re.search(r"\b(?:FY|fiscal(?: year)?)?\s?((?:19|20)\d\d)\b", query)
    ends = re.findall(r"\b([A-Z][a-z]+ \d{1,2},? \d{4})\b", query)
    from extract import iso
    ends = sorted(filter(None, map(iso, ends)), reverse=True)
    want = ends[0] if ends else (year[1] if year else None)
    for f in subs["filings"].get("files", []):
        if want and f["filingFrom"][:4] <= str(int(want[:4]) + 1) and f["filingTo"][:4] >= want[:4]:
            batches.append(await load(fetcher, "https://data.sec.gov/submissions/" + f["name"]) or {})
    hits = []
    for b in batches:
        for i, kind in enumerate(b.get("form", [])):
            if kind == form:
                hits.append((b["reportDate"][i], b["filingDate"][i], b["accessionNumber"][i], b["primaryDocument"][i]))
    if want:
        near = [h for h in hits if ends and h[0] and abs((date.fromisoformat(h[0]) - date.fromisoformat(want)).days) < 7]
        exact = [h for h in hits if h[0] == want] or near or [h for h in hits if h[0].startswith(want[:4])]
        # a fiscal year may end early in the next calendar year
        hits = exact or [h for h in hits if h[0][:4] == str(int(want[:4]) + 1)]
    sure, out = bool(ends and hits and abs((date.fromisoformat(hits[0][0]) - date.fromisoformat(want)).days) < 7), []  # the report for the very date asked for
    for report, filed, acc, main in sorted(hits, reverse=True)[:2]:
        folder = f"{SEC}/Archives/edgar/data/{cik}/{acc.replace('-', '')}"
        if form == "10-K":  # some companies file the statements as an annual report beside a short form
            files = {f["name"]: int(f["size"] or 0) for f in ((await load(fetcher, folder + "/index.json") or {}).get("directory", {}).get("item", [])) if re.search(r"\.html?$", f["name"]) and not f["name"].startswith("R")}
            largest = max(files, key=files.get, default=main)
            main = largest if files.get(largest, 0) > 2 * files.get(main, 0) else main
        out.append({"url": f"{folder}/{main}", "title": f"{subs['name']} {form} {report}",
                    "date": filed, "trust": 0.99, "why": f"The filing.", "text": query, "primary": 2, "alone": sure})
    return out


REPORTERS = {"f3d": "f3d", "f2d": "f2d", "us": "us", "fsupp": "f-supp", "fsupp2d": "f-supp-2d", "fsupp3d": "f-supp-3d", "f": "f", "sct": "s-ct"}


async def recent_opinion(fetcher, query, vol):
    """The Caselaw Access Project ends in 2019. Later Supreme Court opinions are filed under their docket number, which Oyez knows."""
    year = re.search(r"\((?:[^()]{0,20} )?(20\d\d)\)", query)
    parties = lambda t: set(words(t)) - SUFFIX - {"v", "of", "and"}
    asked = parties(query)
    for term in (int(year[1]) - 1, int(year[1])) if year else ():
        for c in await load(fetcher, f"https://api.oyez.org/cases?per_page=0&filter=term:{term}") or []:
            sides = [parties(x) for x in c["name"].split(" v. ")]
            if str((c.get("citation") or {}).get("volume")) == vol and all(x & asked for x in sides) and re.fullmatch(r"[\w-]{3,12}", c.get("docket_number") or ""):
                return [{"url": f"https://www.law.cornell.edu/supremecourt/text/{c['docket_number']}", "title": f"{c['name']}, No. {c['docket_number']}", "date": None, "trust": 0.95,
                         "why": "The opinion.", "text": query, "primary": 2}]
    return []


async def case_law(fetcher, query):
    """An opinion by its citation. The title leaves out the names of the parties when the question gives them, like "RFC 9111" for a standard."""
    out = []
    for vol, rep, page in re.findall(r"\b(\d{1,4}) ((?:F\.|U\.|S\.)[A-Za-z0-9. ]{0,12}?) (\d{1,5})\b", query)[:3]:
        slug = REPORTERS.get(re.sub(r"[^a-z0-9]", "", rep.lower()))
        if not slug:
            continue
        if slug == "us" and int(vol) > 572:
            out += await recent_opinion(fetcher, query, vol)
            continue
        for c in await load(fetcher, f"https://static.case.law/{slug}/{vol}/CasesMetadata.json") or []:
            if any(x["cite"].split()[-1] == page and x["cite"].startswith(vol) for x in c["citations"]):
                out.append({"url": f"https://static.case.law/{slug}/{vol}/html/{c['file_name']}.html", "title": f"{vol} {rep} {page}" if all(x.lower() in query.lower() for x in c["name_abbreviation"].split(" v. ")) else f"{c['name_abbreviation']}, {vol} {rep} {page}",
                            "date": c["decision_date"] if len(c["decision_date"]) == 10 else None, "trust": 0.97,
                            "why": "The opinion.", "text": query, "primary": 2})
    return out


async def anthology(fetcher, query):
    m = re.search(r"\b(ACL|EMNLP|NAACL|EACL|AACL)\b", query)
    if not m or not re.search(r"proceedings|accepted|papers?|conference|front ?matter", query, re.I):
        return []
    venue = m[1].lower()
    page = await fetcher.get(f"https://aclanthology.org/venues/{venue}/", render=False, listing=True)
    if page.status != 200:
        return []
    years = sorted({int(y) for y in re.findall(rf"/volumes/(\d{{4}})\.{venue}-(?:long|main)/", page.text)}, reverse=True)
    asked = [int(y) for y in re.findall(r"\b(20\d\d)\b", query)]
    years = [y for y in years if y in asked] or years[:2]
    if EARLIER.search(query):
        years = years[1:2] + years[:1] + years[2:]
    out = []
    for y in years[:3]:
        vol = "main" if f"/volumes/{y}.{venue}-main/" in page.text else "long"
        out.append({"url": f"https://aclanthology.org/{y}.{venue}-{vol}.0.pdf", "title": f"{m[1]} {y} proceedings, front matter", "date": None,
                    "trust": 0.98, "why": f"Front matter of the {m[1]} {y} proceedings, with the chairs' acceptance counts.", "text": query, "primary": 2 - 0.1 * len(out)})
    return out


EARLIER = re.compile(r"\b(?:previous|prior) to\b|\bsecond[- ](?:newest|latest)\b|\bbefore (?:the )?(?:most recent|newest|latest|last|that|it)\b|\bpreceding\b", re.I)
EOL = "https://endoflife.date/api/v1/products/"
# Where each project announces the first release of a series. {v} 3.4, {_} 3_4, {-} 3-4, {n} 34, {short} 3 for 3.0, {code} its code name, {day} 2024/12/25, {ymd} 2024/20241225
ANNOUNCED = {
    "go": ["https://go.dev/blog/go{v}"],
    "ruby": ["https://www.ruby-lang.org/en/news/{day}/ruby-{-}-0-released/"],
    "python": ["https://www.python.org/downloads/release/python-{n}0/"],
    "django": ["https://docs.djangoproject.com/en/{v}/releases/{v}/"],
    "nodejs": ["https://nodejs.org/en/blog/release/v{v}.0.0"],
    "postgresql": ["https://www.postgresql.org/docs/release/{v}.0/"],
    "rust": ["https://blog.rust-lang.org/{day}/Rust-{v}.0/", "https://blog.rust-lang.org/{day}/Rust-{v}.0.html"],
    "kubernetes": ["https://kubernetes.io/blog/{day}/kubernetes-v{-}-release/"],
    "php": ["https://www.php.net/releases/{_}_0.php", "https://www.php.net/releases/{v}/en.php"],
    "dotnet": ["https://devblogs.microsoft.com/dotnet/announcing-dotnet-{v}/", "https://github.com/dotnet/core/blob/main/release-notes/{v}.0/{v}.0.0/{v}.0.0.md"],
    "sqlite": ["https://www.sqlite.org/releaselog/{_}_0.html"],
    "java": ["https://inside.java/{day}/the-arrival-of-java-{v}/", "https://inside.java/{day}/the-arrival-of-java{v}/", "https://github.com/openjdk/jdk/releases/tag/jdk-{v}-ga"],  # openjdk.org and oracle.com/java refuse us
    "typescript": ["https://devblogs.microsoft.com/typescript/announcing-typescript-{-}/"],
    "swift": ["https://www.swift.org/blog/swift-{v}-released/", "https://www.swift.org/blog/swift-{short}-released/", "https://www.swift.org/blog/announcing-swift-{short}/"],
    "mysql": ["https://dev.mysql.com/doc/relnotes/mysql/{v}/en/news-{-}-0.html"],
    "wordpress": ["https://wordpress.org/documentation/wordpress-version/version-{-}/"],  # the site limits requests, so do not guess
    "redis": ["https://raw.githubusercontent.com/redis/redis/{v}.0/00-RELEASENOTES"],  # the file as it was on the day of the release, with its date
    # the posts state the day. The release notes cover the whole series
    "ubuntu": ["https://ubuntu.com/blog/canonical-releases-ubuntu-{-}-{code}", "https://ubuntu.com/blog/canonical-releases-ubuntu-{-}-lts-{code}", "https://ubuntu.com/blog/ubuntu-{-}-lts-released", "https://documentation.ubuntu.com/release-notes/{v}/"],
    "debian": ["https://www.debian.org/News/{ymd}", "https://chronicles.debian.org/www/News/{ymd}"],  # older news moved to the second address
    "fedora": ["https://fedoramagazine.org/announcing-fedora-linux-{v}/", "https://fedoramagazine.org/announcing-fedora-{v}/"],
    "freebsd": ["https://www.freebsd.org/releases/{v}R/announce/", "https://www.freebsd.org/releases/{v}.0R/announce/"],
    "blender": ["https://developer.blender.org/docs/release_notes/{v}/"],  # www.blender.org refuses us
}
# Products the lifecycle data does not list under the name people use. "data" names the entry with the same releases
UNLISTED = [{"name": "java", "label": "Java", "aliases": ["JDK", "OpenJDK"], "data": "oracle-jdk"}, {"name": "typescript", "label": "TypeScript", "aliases": []}, {"name": "swift", "label": "Swift", "aliases": []}]


def newest_first(names):
    return sorted(names, key=lambda n: [int(x) for x in re.findall(r"\d+", n)], reverse=True)


async def sqlite_series(fetcher):
    """SQLite's own chronology: its lifecycle data only knows major versions."""
    page = await fetcher.get("https://www.sqlite.org/chronology.html", render=False)
    rows = re.findall(r"(\d{4}-\d\d-\d\d)(?:(?!\d{4}-\d\d-\d\d)[\s\S]){0,400}?>\s*(\d+\.\d+)\.0\s*<", page.text)
    return [{"name": v, "releaseDate": d} for d, v in rows]


def first_of_series(versions):
    """A series begins with its first version that is not a beta or a release candidate."""
    first = {}
    for day, v in sorted((day, v) for v, day in versions if re.fullmatch(r"\d+\.\d+(?:\.\d+)?", v)):
        first.setdefault(".".join(v.split(".")[:2]), day[:10])
    return [{"name": v, "releaseDate": d} for v, d in first.items()]


async def typescript_series(fetcher):
    return first_of_series((await load(fetcher, "https://registry.npmjs.org/typescript") or {}).get("time", {}).items())


async def swift_series(fetcher):
    return first_of_series((r["name"], r["date"]) for r in await load(fetcher, "https://www.swift.org/api/v1/install/releases.json") or [])


OWN_SERIES = {"sqlite": sqlite_series, "typescript": typescript_series, "swift": swift_series}


def spelled(v):
    """The pattern for a version in an address, where 3.4 may be written 3-4 or 3_4."""
    return re.escape(v).replace(r"\.", "[._-]")


def is_release_page(page, v):
    """A 200 proves nothing: an old address may lead to an index, and the first page of a series may be about a preview. The title or the final address has to name the version."""
    title = re.search(r"<title[^>]*>([^<]*)", page.text)
    title = title[1] if title else ""
    named = rf"(?<!\d)(?<!\d[._-])(?:{spelled(v)}(?!\d)|{spelled(v.removesuffix('.0'))}(?![._-]?\d))"
    return bool(re.search(named, f"{title} {page.url}")) and not re.search(r"\bmilestone\b|\brelease candidate\b", title, re.I)


async def releases(fetcher, query):
    """Official notes for the first release of the newest series, or the one before it, on the date asked about."""
    if not re.search(r"\breleas|\bLTS\b|\bstable\b|\b(?:newest|latest) (?:[\w.]+ ){0,3}version", query, re.I):
        return []
    products = (await load(fetcher, EOL) or {}).get("result", []) + UNLISTED
    hits = [(len(n), p) for p in products for own in [p["label"].removeprefix("Microsoft ")]  # people say ".NET"
            for n in [p["label"], own, *p["aliases"], p["name"]]
            if re.search(rf"(?<![\w.-]){re.escape(n)}(?![\w-])", query, 0 if len(n) < 4 or n in (p["label"], own) else re.I)]
    if not hits:
        return []
    product = max(hits, key=lambda x: x[0])[1]
    name = product["name"]
    series = await OWN_SERIES[name](fetcher) if name in OWN_SERIES else (await load(fetcher, EOL + product.get("data", name) + "/") or {}).get("result", {}).get("releases", [])
    from extract import DATE, iso
    asked = re.search(rf"\b(?:as of|on|at|by|before) {DATE}", query)
    day = asked and iso(asked[1]) or date.today().isoformat()
    line = re.search(r"\b(\d+)\.x\b", query)
    undated = re.sub(DATE, " ", query)  # a day of the month is not a version
    exact = {r["name"] for r in series if re.search(rf"(?<![\d.]){re.escape(r['name'])}(?:\.0)*(?![\d]|\.\d)", undated)}
    # isLts tells how things are today, so the day long-term support began decides when it is known
    lts_from = lambda r: r.get("ltsFrom") or (r["releaseDate"] if r.get("isLts") else "9")
    series = [r for r in series if r.get("releaseDate") and r["releaseDate"] <= day and (not line or r["name"].split(".")[0] == line[1])
              and (not re.search(r"\bLTS\b", query) or lts_from(r) <= day)]
    by_name = {r["name"]: r for r in series if not exact or r["name"] in exact}
    order = newest_first(v for v in by_name if f"{v}.0" not in by_name)[:2]  # some lists have the first release twice, as 3 and as 3.0
    if EARLIER.search(query):
        order.reverse()

    async def notes(v):
        r = by_name[v]
        first = date.fromisoformat(r["releaseDate"])
        shapes = ANNOUNCED.get(name, [])
        urls = [u.format(v=v, _=v.replace(".", "_"), n=v.replace(".", ""), short=v.removesuffix(".0"), code=(r.get("codename") or "").lower().replace(" ", "-"),
                         day=(first + timedelta(d)).strftime("%Y/%m/%d"), ymd=(first + timedelta(d)).strftime("%Y/%Y%m%d"), **{"-": v.replace(".", "-")})
                for u in shapes for d in ((0, 1, -1) if "{day}" in u or "{ymd}" in u else (0,))]
        latest, what = r.get("latest") or {}, "first release"
        link = latest.get("link") or ""
        last = latest.get("name") and rf"(?<!\d){spelled(latest['name'])}(?!\d)"
        if not shapes and last and (written := re.search(last, link)):
            # a project may begin or stop writing "v" in its tags between the first release and the latest
            sep = re.search(r"[._-]|$", written[0])[0] or "."
            urls += [re.sub(f"v?{last}", mark + x.replace(".", sep), link) for mark in ("v", "") for x in (f"{v}.0", v, f"{v}.0.0")]
        elif not shapes and re.search(rf"(?<![\d.]){re.escape(v)}(?!\d|\.\d)", link):  # one page for the whole series
            urls, what = [link], "release notes"

        async def read(urls):
            got = await asyncio.gather(*(fetcher.get(u, render=False) for u in urls), return_exceptions=True)
            return [p for p in got if not isinstance(p, Exception) and p.status == 200]

        pages = await read(urls)
        if not any(is_release_page(p, v) for p in pages):  # the page of a preview may list the release that came out on the day, on a page beside it
            listed = [(p.url, re.search(rf'href="([^":/]+)"[^>]*>[^<]*{re.escape(v)}\.\d+ \({r["releaseDate"]}\)', p.text)) for p in pages]
            pages = await read([urljoin(base, m[1]) for base, m in listed if m])
        url = next((p.url for p in pages if is_release_page(p, v)), None)
        return url, r["releaseDate"], "release notes" if url and url.endswith((f"/release-notes/{v}/", f"/release_notes/{v}/")) else what

    out = []
    for v, (url, when, what) in zip(order, await asyncio.gather(*map(notes, order))):
        if url:
            out.append({"url": url, "title": f"{product['label']} {v} {what}", "date": when, "trust": 0.97,
                        "why": f"Official {'page for the first release' if what == 'first release' else what} of {product['label']} {v}.", "text": query, "primary": 2 - 0.1 * len(out)})
    return out


def stem(w):
    return re.sub(r"(?:ies|es|s|y|e)$", "", w)


async def standards(fetcher, query):
    """Standards by number, and IANA registries by name."""
    out = [(f"https://www.rfc-editor.org/rfc/rfc{int(n)}.html", f"RFC {int(n)}", "The standard.") for n in re.findall(r"\bRFC[ -]?(\d{1,5})\b", query)]
    out += [(f"https://peps.python.org/pep-{int(n):04d}/", f"PEP {int(n)}", "The proposal.") for n in re.findall(r"\bPEP[ -]?(\d{1,4})\b", query)]
    guess = not out
    if not out and re.search(r"\bPython\b", query) and re.search(r"\bproposal|\bPEPs?\b|\baccepted\b", query):
        index = await load(fetcher, "https://peps.python.org/api/peps.json") or {}
        titles = {n: {stem(w) for w in words(p["title"])} for n, p in index.items() if n != "0" and p.get("status") in ("Accepted", "Final", "Active", "Provisional")}
        rare = {w: math.log(len(titles) / n) for w in {stem(w) for w in words(query)} if (n := sum(w in t for t in titles.values()))}
        fit = lambda n: sum(rare.get(w, 0) for w in titles[n]) / (len(titles[n]) + 2) ** 0.5
        best, second = [*sorted(titles, key=fit, reverse=True), None, None][:2]
        if best and len(titles[best] & set(rare)) > 1:
            guess = not titles[best] <= set(rare) and bool(second) and fit(best) < 1.4 * fit(second)  # sure when the query has the whole title, or no other title is close
            out.append((f"https://peps.python.org/pep-{int(best):04d}/", f"PEP {best}: {index[best]['title']}", "The proposal."))
    if re.search(r"\bIANA\b", query):
        page = await fetcher.get("https://www.iana.org/protocols", render=False)
        asked, best = " ".join(stem(w) for w in words(query)), (0, 0, 0)
        for path, name in re.findall(r'<a href="(/assignments/[^"#]+)[^"]*">([^<]+)</a>', page.text) if page.status == 200 else []:
            slug = path.split("/")[2]
            # "Hypertext Transfer Protocol (HTTP)" is asked for as HTTP, "Resource Record (RR)" by its words, and some rows only make sense with the address
            for called in (re.sub(r"(?:[A-Z][\w-]* )+\(([A-Z][\w/-]*)\)", r"\1", name), re.sub(r" \([^()]*\)", "", name), slug):
                title = [w for w in (stem(w) for w in words(called)) if w not in ("iana", "registr", "the", "of", "for", "and")]
                both = len(set(title) & set(asked.split()))
                fit = (both, f" {' '.join(title)} registr" in asked, both / len(title)) if title else (0, 0, 0)
                if fit > best and fit[2] >= 0.6 and both > 1:
                    best, hit = fit, (f"https://www.iana.org/assignments/{slug}/{slug}.xhtml", name, "The registry.")
        guess = best[2] < 0.75
        out += [hit] if best[0] else []
    return [{"url": u, "title": t, "date": None, "trust": 0.99, "why": why, "text": query, "primary": 2 - 0.1 * i, "alone": not guess} for i, (u, t, why) in enumerate(dict.fromkeys(out))][:3]


PRIZES = {"physics": r"\bphysic", "chemistry": r"\bchemi", "medicine": r"\bmedicin|\bphysiolog", "literature": r"\bliteratur", "peace": r"\bpeace\b", "economic": r"\beconomic"}
_laureates = []


async def nobel(fetcher, query):
    """The Nobel Foundation's page about a laureate, found by name, prize, birthplace or the reason for the prize."""
    if not re.search(r"\bNobel\b", query):
        return []
    if not _laureates:
        en, rows = lambda x: (x or {}).get("en") or "", []
        for x in (await load(fetcher, "https://api.nobelprize.org/2.1/laureates?limit=1200") or {}).get("laureates", []):
            name, place = en(x.get("fullName")) or en(x.get("orgName")), ((x.get("birth") or x.get("founded") or {}).get("place") or {})
            kind = {"female": "woman mother daughter wife", "male": "man father son husband"}.get(x.get("gender"), "organization")
            for prize in x.get("nobelPrizes", []):
                page = next((u["href"] for u in prize.get("links", []) if "laureate facts" in (u.get("class") or [])), None)
                if page:
                    about = f"{name} {en(x.get('knownName'))} {kind} {en(place.get('city'))} {en(place.get('cityNow'))} {en(place.get('country'))} {en(place.get('countryNow'))} {en(prize.get('motivation'))} {prize['awardYear']}"
                    rows.append((page, f"{en(x.get('knownName')) or name}, {en(prize.get('categoryFullName'))} {prize['awardYear']}", en(prize.get("category")).lower(), prize["awardYear"], {stem(w) for w in words(about)}))
        _laureates[:] = rows  # in one step: two requests may both have loaded the list
    fields = [k for k, pattern in PRIZES.items() if re.search(pattern, query, re.I)]
    person = re.search(r"\bborn\b|\bbirth|\bwoman\b|\bman\b", query, re.I)  # organizations are founded, not born
    pool = [x for x in _laureates if (not fields or any(f in x[2] for f in fields)) and not (person and "organization" in x[4])]
    want = {stem(w) for w in words(query)} - {"nobel", "priz", "the", "of", "for", "and", "in", "born", "birth", "year", "laureate", "award", "co", "a", "an", "who"} - {stem(w) for f in fields for w in (f, f + "s")}
    weight = {w: math.log(len(pool) / n) for w in want if (n := sum(w in x[4] for x in pool))}
    first = re.search(r"\bfirst Nobel\b", query) and min((x[3] for x in pool), default=None)
    scored = sorted(((sum(weight[w] for w in weight if w in x[4]) + 3 * (x[3] == first), x) for x in pool), key=lambda x: -x[0])
    return [{"url": x[0], "title": x[1], "date": None, "trust": 0.98, "why": "Facts about the laureate and the prize, from the Nobel Foundation.", "text": query, "primary": 2 - 0.1 * i, "alone": True}
            for i, (score, x) in enumerate(scored[:2]) if score > 4 and score > 0.8 * scored[0][0]]


CONNECTORS = (sec, case_law, anthology, releases, standards, nobel)

# Where well-known products, projects and institutions publish. A name in an address proves nothing; this list does.
HOMES = [(re.compile(rf"\b(?:{names})\b"), domain) for names, domain in [
    ("AWS|Amazon Web Services|Amazon (?:S3|EC2|RDS|SQS|SNS|ECS|EKS|DynamoDB|Aurora|Redshift|CloudFront|Bedrock|SageMaker|Kinesis|API Gateway|ElastiCache|EventBridge)", "aws.amazon.com"),
    ("Google Cloud|GCP|Cloud Run|BigQuery|Firestore|Pub/Sub|Cloud (?:Functions|Storage|SQL)", "cloud.google.com"), ("Firebase|Firestore", "firebase.google.com"), ("Supabase", "supabase.com"), ("Heroku", "heroku.com"),
    ("DigitalOcean", "digitalocean.com"), ("Neon", "neon.com"), ("Render", "render.com"), ("Railway", "railway.com"), ("Twilio", "twilio.com"), ("Auth0", "auth0.com"), ("Datadog", "datadoghq.com"),
    ("Snowflake", "snowflake.com"), ("Databricks", "databricks.com"), ("OpenAI", "openai.com"), ("Upstash", "upstash.com"), ("Elasticsearch|Elastic Cloud", "elastic.co"), ("Azure", "azure.microsoft.com"), ("Azure", "learn.microsoft.com"), ("Cloudflare", "cloudflare.com"),
    ("Vercel", "vercel.com"), ("Netlify", "netlify.com"), ("Fly\\.io", "fly.io"), ("Stripe", "stripe.com"), ("Docker", "docs.docker.com"), ("Kubernetes", "kubernetes.io"),
    ("GitHub", "docs.github.com"), ("GitLab", "docs.gitlab.com"), ("PostgreSQL|Postgres", "postgresql.org"), ("MySQL", "dev.mysql.com"), ("SQLite", "sqlite.org"), ("Redis", "redis.io"),
    ("MongoDB", "mongodb.com"), ("Django", "djangoproject.com"), ("Node\\.js", "nodejs.org"), ("React", "react.dev"), ("Rust", "rust-lang.org"), ("Go blog|Golang", "go.dev"),
    ("PEP|[Ee]nhancement [Pp]roposal|[Pp]ython\\b.{0,60}\\b[Pp]roposal", "peps.python.org"), ("RFC", "rfc-editor.org"), ("IANA", "iana.org"), ("W3C", "w3.org"), ("Unicode", "unicode.org"),
    ("Nobel", "nobelprize.org"), ("NASA", "nasa.gov"), ("Olympics?|Olympic Games", "olympics.com"), ("UNESCO", "unesco.org"), ("World Health Organization|WHO", "who.int"), ("World Bank", "worldbank.org"),
]]


def homes(query):
    return [domain for names, domain in HOMES if names.search(query)][:2]


# Places on an official domain where anyone can publish
OPEN_TO_ALL = re.compile(r"^https?://(?:[^/]*\.)?(?:community|communities|forums?|discuss|discussions?|answers|groups|lists|wiki|users?|people|pkg|repost|gist|play|playground)\.|/(?:answers|forums?|community|discussions?|questions|wiki|users?|mail|mailman|pipermail|~[^/]+)(?:/|$)", re.I)


def at_home(url, query):
    host = (urlsplit(url).hostname or "").lower()
    return any(host == d or host.endswith("." + d) for d in homes(query)) and not OPEN_TO_ALL.search(url)

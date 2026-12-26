"""Primary-source lookups that need no key: SEC filings, US case law and the ACL Anthology."""
import json, re

SEC = "https://www.sec.gov"


async def load(fetcher, url):
    page = await fetcher.get(url, render=False)
    return json.loads(page.body) if page.status == 200 else None


def words(t):
    return re.findall(r"[a-z0-9]+", t.lower().replace("'s", "").replace("\u2019s", ""))


SUFFIX = {"inc", "corp", "corporation", "co", "company", "ltd", "plc", "the", "new", "de", "holdings", "group", "llc", "lp", "sa", "nv"}


async def sec(fetcher, query):
    form = re.search(r"\b(10-K|10-Q|20-F|8-K)\b", query, re.I) or re.search(r"\bannual report\b", query, re.I)
    if not form:
        return []
    form = form[0].upper() if form[0][0].isdigit() else "10-K"
    companies = await load(fetcher, SEC + "/files/company_tickers.json") or {}
    q = " " + " ".join(words(query)) + " "
    best = None
    for c in companies.values():
        name = [w for w in words(c["title"]) if w not in SUFFIX]
        key = " ".join(name)
        if key and f" {key} " in q and (best is None or len(key) > len(best[0])):
            best = (key, c)
    if not best:
        return []
    cik = best[1]["cik_str"]
    subs = await load(fetcher, f"https://data.sec.gov/submissions/CIK{cik:010d}.json")
    if not subs:
        return []
    batches = [subs["filings"]["recent"]]
    year = re.search(r"\b(?:FY|fiscal(?: year)?)?\s?((?:19|20)\d\d)\b", query)
    ends = re.findall(r"([A-Z][a-z]+ \d{1,2}, \d{4})", query)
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
        exact = [h for h in hits if h[0] == want] or [h for h in hits if h[0].startswith(want[:4])]
        # a fiscal year may end early in the next calendar year
        hits = exact or [h for h in hits if h[0][:4] == str(int(want[:4]) + 1)]
    out = []
    for report, filed, acc, main in sorted(hits, reverse=True)[:2]:
        out.append({"url": f"{SEC}/Archives/edgar/data/{cik}/{acc.replace('-', '')}/{main}", "title": f"{subs['name']} Form {form} for the period ended {report}",
                    "date": filed, "trust": 0.99, "why": f"Original {form} filed with the SEC on {filed}.", "text": query, "primary": 2})
    return out


REPORTERS = {"f3d": "f3d", "f2d": "f2d", "us": "us", "fsupp": "f-supp", "fsupp2d": "f-supp-2d", "fsupp3d": "f-supp-3d", "f": "f", "sct": "s-ct"}


async def case_law(fetcher, query):
    out = []
    for vol, rep, page in re.findall(r"\b(\d{1,4}) ((?:F\.|U\.|S\.)[A-Za-z0-9. ]{0,12}?) (\d{1,5})\b", query)[:3]:
        slug = REPORTERS.get(re.sub(r"[^a-z0-9]", "", rep.lower()))
        if not slug:
            continue
        for c in await load(fetcher, f"https://static.case.law/{slug}/{vol}/CasesMetadata.json") or []:
            if any(x["cite"].split()[-1] == page and x["cite"].startswith(vol) for x in c["citations"]):
                out.append({"url": f"https://static.case.law/{slug}/{vol}/html/{c['file_name']}.html", "title": f"{c['name_abbreviation']}, {vol} {rep} {page}",
                            "date": c["decision_date"] if len(c["decision_date"]) == 10 else None, "trust": 0.97,
                            "why": "Full text of the opinion, from the Caselaw Access Project.", "text": query, "primary": 2})
    return out


async def anthology(fetcher, query):
    m = re.search(r"\b(ACL|EMNLP|NAACL|EACL|AACL)\b", query)
    if not m or not re.search(r"proceedings|accepted|papers?|conference|front ?matter", query, re.I):
        return []
    venue = m[1].lower()
    page = await fetcher.get(f"https://aclanthology.org/venues/{venue}/", render=False)
    if page.status != 200:
        return []
    years = sorted({int(y) for y in re.findall(rf"/volumes/(\d{{4}})\.{venue}-(?:long|main)/", page.text)}, reverse=True)
    asked = [int(y) for y in re.findall(r"\b(20\d\d)\b", query)]
    years = [y for y in years if y in asked] or years[:2]
    out = []
    for y in years[:3]:
        vol = "main" if f"/volumes/{y}.{venue}-main/" in page.text else "long"
        out.append({"url": f"https://aclanthology.org/{y}.{venue}-{vol}.0.pdf", "title": f"{m[1]} {y} proceedings, front matter", "date": None,
                    "trust": 0.98, "why": f"Front matter of the {m[1]} {y} proceedings, with the chairs' acceptance counts.", "text": query, "primary": 2 - 0.1 * (years[0] - y)})
    return out


CONNECTORS = (sec, case_law, anthology)

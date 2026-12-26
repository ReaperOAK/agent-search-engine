"""Try the engine by hand, with server.py running.

python ask.py "query" [role]              the first results, the outline and the first slice
python ask.py --all [task]                every public practice prompt (tests/prompts.txt), or one task
python ask.py --rank URL "query" "regex"  where the slices that match the regex rank in the outline
"""
import json, os, re, sys, time, urllib.request
sys.stdout.reconfigure(encoding="utf8")


def call(path, **b):
    r = urllib.request.Request("http://127.0.0.1:8787" + path, json.dumps({"contract": "agent-search/1", **b}).encode(), {"Content-Type": "application/json"})
    t = time.time()
    reply = json.load(urllib.request.urlopen(r, timeout=70))
    print(f"{path[1:]} {time.time() - t:.1f}s", reply.get("error", ""))
    return reply


def ask(q, role=None, show=1300):
    results = call("/find", query=q, role=role, freshness=None).get("results", [])
    for r in results[:5]:
        print("  ", r["url"], "|", r["title"][:70], "|", r["date"], r["trust"], r["why"][:80])
    if results:
        u = results[0]["url"]
        i = call("/inspect", url=u, query=q)
        print("  ", len(i.get("outline", [])), "slices", i.get("warnings"))
        for s in i.get("outline", [])[:4]:
            print("  ", s)
        if show and i.get("outline"):
            print(call("/open", url=u, slice_id=i["outline"][0]["slice_id"])["content"][:show])


def rank(u, q, pattern):
    for n, s in enumerate(call("/inspect", url=u, query=q).get("outline", [])[:60], 1):
        body = json.dumps({"contract": "agent-search/1", "url": u, "slice_id": s["slice_id"]}).encode()
        text = json.load(urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:8787/open", body, {"Content-Type": "application/json"})))["content"]
        if re.search(pattern, text, re.I | re.S):
            print("  rank", n, s)


if __name__ == "__main__":
    args = sys.argv[1:]
    if args[:1] == ["--rank"]:
        rank(*args[1:4])
    elif args[:1] == ["--all"]:
        for line in open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "tests", "prompts.txt"), encoding="utf8"):
            if not line.startswith("#") and (len(args) == 1 or line.startswith(args[1])):
                task, role, q = (x.strip() for x in line.split("|", 2))
                print(f"\n=== {task} {role}")
                ask(q, role or None, show=0)
    elif args:
        ask(args[0], args[1] if len(args) > 1 else None)
    else:
        print(__doc__)

"""Try the engine by hand: python ask.py "query" [role]"""
import json, sys, urllib.request
sys.stdout.reconfigure(encoding="utf8")


def call(path, **b):
    r = urllib.request.Request("http://127.0.0.1:8787" + path, json.dumps({"contract": "agent-search/1", **b}).encode(), {"Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(r, timeout=70))


if __name__ == "__main__":
    import time
    q, role = sys.argv[1], (sys.argv[2] if len(sys.argv) > 2 else None)
    t = time.time()
    f = call("/find", query=q, role=role, freshness=None)
    print(f"find {time.time() - t:.1f}s", f.get("error", ""))
    for r in f.get("results", [])[:5]:
        print("  ", r["url"], "|", r["title"][:70], "|", r["date"], r["trust"], r["why"][:80])
    if f.get("results"):
        u = f["results"][0]["url"]
        t = time.time()
        i = call("/inspect", url=u, query=q)
        print(f"inspect {time.time() - t:.1f}s", len(i.get("outline", [])), i.get("warnings"), i.get("error", ""))
        for s in i.get("outline", [])[:4]:
            print("  ", s)
        if i.get("outline"):
            print(call("/open", url=u, slice_id=i["outline"][0]["slice_id"])["content"][:1300])

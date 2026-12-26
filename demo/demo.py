"""The engine with a page to look at: python demo/demo.py, then open http://127.0.0.1:8790

The benchmark never uses this file. The page calls the same /find, /inspect and /open as an agent.
The engine refuses addresses on this computer, so the kettle shop, which plants orders for agents, is handed to it instead of fetched.
"""
import os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

import uvicorn
from fastapi import Request
from fastapi.responses import FileResponse, JSONResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware

import extract
from server import app, docs, handle, load, text_field

HOME = "http://127.0.0.1:8790"
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1"])


@app.middleware("http")
async def own_page_only(request: Request, go):
    """Another site open in the same browser must not use the engine."""
    if request.headers.get("origin", HOME) != HOME:
        return JSONResponse({"error": {"code": "blocked", "message": "Only this page may ask."}}, 403)
    return await go(request)


async def do_size(body):
    doc = await load(text_field(body, "url"), None)
    return {"tokens": sum(extract.tokens(s.content) for s in doc.slices)}


@app.post("/size")
async def size_route(request: Request):
    return await handle(request, do_size, 58)


@app.get("/")
async def page():
    return FileResponse(os.path.join(HERE, "index.html"))


@app.get("/shop")
async def shop():
    return FileResponse(os.path.join(HERE, "shop.html"))


if __name__ == "__main__":
    with open(os.path.join(HERE, "shop.html"), encoding="utf8") as f:
        docs[HOME + "/shop", ""] = extract.parse_html(f.read(), HOME + "/shop")
    uvicorn.run(app, host="127.0.0.1", port=8790, log_level="warning")

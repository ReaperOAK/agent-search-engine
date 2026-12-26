"""The engine with a page to look at: python demo/demo.py, then open http://127.0.0.1:8790

The benchmark never uses this file. The page calls the same /find, /inspect and /open as an agent.
ALLOW_PRIVATE=1 lets the engine read the kettle shop below, which plants orders for agents. Without it that example is blocked, as it should be.
"""
import os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

import uvicorn
from fastapi import Request
from fastapi.responses import FileResponse

import extract
from server import app, handle, load, text_field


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
    uvicorn.run(app, host="127.0.0.1", port=8790, log_level="warning")

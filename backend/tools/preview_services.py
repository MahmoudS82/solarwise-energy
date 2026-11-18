"""Local routing smoke harness, NOT Vercel's runtime/build emulator.

Run from repository root with a QA database, never as the deployment entrypoint.
The backend receives original ASGI scope paths, methods, query strings and bodies.
"""
from contextlib import asynccontextmanager
import json
from pathlib import Path
import re

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app.main import app as backend

ROOT = Path(__file__).resolve().parents[2]
config = json.loads((ROOT / "vercel.json").read_text(encoding="utf-8"))
frontend = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
frontend.mount("/", StaticFiles(directory=ROOT / "frontend/dist", html=True))


@asynccontextmanager
async def lifespan(_):
    async with backend.router.lifespan_context(backend):
        yield


app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)


class Services:
    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await app(scope, receive, send)
        for rule in config["rewrites"]:
            if re.fullmatch(rule["source"], scope["path"]):
                target = backend if rule["destination"]["service"] == "backend" else frontend
                return await target(scope, receive, send)


application = Services()

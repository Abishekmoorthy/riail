"""Web app and JSON API."""
import os
import sqlite3
import time
from collections import defaultdict, deque
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import llm
from .search import Index

STATIC = Path(__file__).parent / "static"
LOG = os.getenv("RIAIL_LOG", "riail.db")  # set to an empty string to turn logging off
PER_MINUTE = 30

app = FastAPI(title="Riail", description="Find the rule, see the source.")
index = Index.load()
recent = defaultdict(deque)


class Question(BaseModel):
    question: str = Field(min_length=3, max_length=300)
    regulation: Literal["GDPR", "DORA", "AI Act"] | None = None


def log(question, out):
    """Audit trail: what was asked and which articles were shown."""
    if not LOG:
        return
    with sqlite3.connect(LOG) as db:
        db.execute("CREATE TABLE IF NOT EXISTS questions "
                   "(asked_at TEXT DEFAULT CURRENT_TIMESTAMP, question TEXT, answered INT, sources TEXT)")
        db.execute("INSERT INTO questions (question, answered, sources) VALUES (?, ?, ?)",
                   (question, out["answered"], "; ".join(r["id"] for r in out["results"])))
    db.close()


def check_rate(who):
    now, times = time.monotonic(), recent[who]
    while times and now - times[0] > 60:
        times.popleft()
    if len(times) >= PER_MINUTE:
        raise HTTPException(429, "Too many questions. Wait a minute and try again.")
    times.append(now)


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    if not request.url.path.startswith(("/docs", "/openapi")):
        response.headers["Content-Security-Policy"] = "default-src 'self'; frame-ancestors 'none'; base-uri 'none'"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    return response


@app.post("/api/ask")
def ask(body: Question, request: Request):
    check_rate(request.client.host if request.client else "unknown")
    out = index.ask(body.question, body.regulation)
    out["summary"] = llm.summarise(body.question, out["results"]) if out["answered"] else None
    log(body.question, out)
    return out


@app.get("/api/health")
def health():
    return {"status": "ok", "passages": len(index.passages), "ai_summary": llm.enabled()}


@app.get("/")
def home():
    return FileResponse(STATIC / "index.html")


app.mount("/static", StaticFiles(directory=STATIC), name="static")

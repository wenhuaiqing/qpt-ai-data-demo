"""Web app: the Power BI report, the policy assistant and ask-the-data, with test results and the governance pack.

    uv run --with-requirements app/requirements.txt uvicorn app.main:app --port 8071

Thin handlers; the work is in assistant/. Secrets come from environment
variables (Container Apps secrets) or, locally, from .env and the Azure CLI.
"""
from __future__ import annotations

import json
import os
import re
import sys
import threading
import time
from collections import defaultdict, deque
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from assistant import ask_data, policy_assistant  # noqa: E402
from assistant import azure as az  # noqa: E402

VERSION = os.environ.get("GIT_SHA", "local")
STATIC = Path(__file__).resolve().parent / "static"
PDF_DIR = ROOT / "data" / "policies" / "pdf"
INGEST = ROOT / "data" / "policies" / "ingest_report.json"
EVALS = ROOT / "evals"
GOVERNANCE = ROOT / "docs" / "governance"
SCREENSHOTS = ROOT / "docs" / "screenshots"

PER_IP = int(os.environ.get("RATE_PER_IP", "20"))         # questions per IP per 10 minutes
PER_DAY = int(os.environ.get("RATE_PER_DAY", "400"))      # questions per day, all users
CAPACITY_HOURS = "08:00-18:00 Monday to Friday, Brisbane time"

app = FastAPI(title="QPT AI and data demo", docs_url=None, redoc_url=None)
_lock = threading.Lock()
_ip_hits: dict[str, deque] = defaultdict(deque)
_day = {"date": "", "count": 0}


@app.middleware("http")
async def headers(request: Request, call_next):
    resp = await call_next(request)
    resp.headers["X-Content-Type-Options"] = "nosniff"
    resp.headers["Referrer-Policy"] = "no-referrer"
    resp.headers["Content-Security-Policy"] = (
        "default-src 'self'; script-src 'self' https://cdn.jsdelivr.net; style-src 'self' 'unsafe-inline'; "
        "img-src 'self' data:; frame-src https://app.powerbi.com; connect-src 'self' https://*.powerbi.com "
        "https://*.analysis.windows.net; frame-ancestors 'none'")
    return resp


def limit(request: Request) -> None:
    ip = (request.headers.get("x-forwarded-for") or (request.client.host if request.client else "?")).split(",")[0]
    now, today = time.time(), time.strftime("%Y-%m-%d")
    with _lock:
        if _day["date"] != today:
            _day.update(date=today, count=0)
        q = _ip_hits[ip]
        while q and now - q[0] > 600:
            q.popleft()
        if len(q) >= PER_IP:
            raise HTTPException(429, f"Limit of {PER_IP} questions in 10 minutes reached. Please try again shortly.")
        if _day["count"] >= PER_DAY:
            raise HTTPException(429, "The demo's daily question limit has been reached. Please try again tomorrow.")
        q.append(now)
        _day["count"] += 1


def fabric_unavailable(e: Exception) -> HTTPException:
    print(json.dumps({"event": "fabric_error", "error": str(e)[:300]}), flush=True)
    return HTTPException(503, f"The Fabric capacity is not answering. It runs {CAPACITY_HOURS} to keep costs down; "
                              "outside those hours the report shows screenshots and ask-the-data is paused.")


class PolicyQuestion(BaseModel):
    question: str = Field(min_length=3, max_length=500)
    role: str = "staff"


class DataQuestion(BaseModel):
    question: str = Field(min_length=3, max_length=500)


@app.get("/health")
def health():
    return {"ok": True}


@app.get("/api/meta")
def meta():
    return {"version": VERSION, "chat_model": az.CHAT_DEPLOYMENT, "embedding_model": az.EMBED_DEPLOYMENT,
            "region": "Australia East", "capacity_hours": CAPACITY_HOURS, "extract_date": ask_data.EXTRACT_DATE,
            "roles": sorted(policy_assistant.ROLES), "limits": {"per_ip_10_min": PER_IP, "per_day": PER_DAY}}


@app.post("/api/policy/ask")
def policy_ask(body: PolicyQuestion, request: Request):
    if body.role not in policy_assistant.ROLES:
        raise HTTPException(400, "unknown role")
    limit(request)
    return policy_assistant.ask(body.question, body.role).to_dict()


@app.post("/api/data/ask")
def data_ask(body: DataQuestion, request: Request):
    limit(request)
    try:
        return ask_data.ask(body.question).to_dict()
    except Exception as e:  # Fabric paused or unreachable
        if isinstance(e, az.HttpError):
            raise
        raise fabric_unavailable(e) from None


@app.get("/api/report/embed")
def report_embed():
    import fabric_api as fab
    try:
        ws = fab.workspace_id()
        rep = fab.find_item(ws, "Report", "Trustee operations")
        info = fab.call("GET", f"{fab.PBI}/groups/{ws}/reports/{rep['id']}", scope=fab.SCOPE_PBI)[2]
        # Direct Lake models need the V2 (multi-resource) embed token.
        tok = fab.call("POST", f"{fab.PBI}/GenerateToken",
                       {"datasets": [{"id": info["datasetId"]}], "reports": [{"id": rep["id"]}],
                        "targetWorkspaces": [{"id": ws}]}, scope=fab.SCOPE_PBI)[2]
    except Exception as e:
        raise fabric_unavailable(e) from None
    return {"id": rep["id"], "embedUrl": info["embedUrl"], "token": tok["token"], "expiration": tok["expiration"]}


@app.get("/api/evals")
def evals():
    out = {}
    for name in ("policy", "ask_data", "bias"):
        f = EVALS / f"{name}_status.json"
        out[name] = json.loads(f.read_text()) if f.exists() else None
    return out


@app.get("/api/evals/{name}/cases")
def eval_cases(name: str):
    f = EVALS / f"{name}_cases.json"
    if name not in ("policy", "ask_data", "bias") or not f.exists():
        raise HTTPException(404)
    return json.loads(f.read_text())


@app.get("/api/library")
def library():
    return json.loads(INGEST.read_text()) if INGEST.exists() else []


@app.get("/policies/{name}")
def policy_pdf(name: str):
    indexed = {d["file"] for d in library() if d["indexed"]}
    restricted = {d["file"] for d in library() if d["classification"] != "OFFICIAL"}
    # Quarantined and OFFICIAL:Sensitive documents are never served by the public site.
    if name not in indexed or name in restricted or not (PDF_DIR / name).exists():
        raise HTTPException(404)
    return FileResponse(PDF_DIR / name, media_type="application/pdf")


@app.get("/api/governance")
def governance_index():
    return [{"name": p.stem, "title": (re.search(r"^# (.+)$", p.read_text(), re.M) or [None, p.stem])[1]}
            for p in sorted(GOVERNANCE.glob("*.md"))]


@app.get("/api/governance/{name}", response_class=PlainTextResponse)
def governance_doc(name: str):
    p = GOVERNANCE / f"{name}.md"
    if not re.fullmatch(r"[a-z0-9-]+", name) or not p.exists():
        raise HTTPException(404)
    return p.read_text()


@app.exception_handler(az.HttpError)
def model_error(_request, e: az.HttpError):
    print(json.dumps({"event": "model_error", "status": e.status, "error": e.body[:300]}), flush=True)
    return JSONResponse({"detail": "The AI service did not answer. Please try again in a minute."}, status_code=502)


if SCREENSHOTS.exists():
    app.mount("/screenshots", StaticFiles(directory=SCREENSHOTS), name="screenshots")
app.mount("/", StaticFiles(directory=STATIC, html=True), name="static")

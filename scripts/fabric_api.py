"""Small Fabric / Power BI / OneLake REST client for the build scripts.

Authenticates as the app's service principal: client credentials from the
gitignored .env locally, or from environment variables (Container Apps secrets),
which take precedence. Standard library only, so the build needs no packages.
"""

from __future__ import annotations

import base64
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_ENV_FILE = ROOT / ".env"
ENV = dict(l.split("=", 1) for l in _ENV_FILE.read_text().splitlines()
           if "=" in l and not l.startswith("#")) if _ENV_FILE.exists() else {}
ENV.update({k: v for k, v in os.environ.items() if k.startswith(("AZURE_", "FABRIC_"))})
TENANT, CLIENT, SECRET = (ENV.get(k, "") for k in ("AZURE_TENANT_ID", "AZURE_CLIENT_ID", "AZURE_CLIENT_SECRET"))

FABRIC = "https://api.fabric.microsoft.com/v1"
PBI = "https://api.powerbi.com/v1.0/myorg"
ONELAKE = "https://onelake.dfs.fabric.microsoft.com"
SCOPE_FABRIC = "https://api.fabric.microsoft.com/.default"
SCOPE_PBI = "https://analysis.windows.net/powerbi/api/.default"
SCOPE_STORAGE = "https://storage.azure.com/.default"

WORKSPACE = "QPT AI and Data (demo)"
CAPACITY_NAME = "fcqptai"

_tokens: dict[str, tuple[str, float]] = {}


class ApiError(RuntimeError):
    pass


def token(scope: str) -> str:
    tok, exp = _tokens.get(scope, ("", 0.0))
    if time.time() > exp - 300:
        body = urllib.parse.urlencode({"grant_type": "client_credentials", "client_id": CLIENT,
                                       "client_secret": SECRET, "scope": scope}).encode()
        req = urllib.request.Request(f"https://login.microsoftonline.com/{TENANT}/oauth2/v2.0/token", body)
        r = json.load(urllib.request.urlopen(req))
        tok, exp = r["access_token"], time.time() + int(r["expires_in"])
        _tokens[scope] = (tok, exp)
    return tok


def raw(method: str, url: str, data: bytes | None = None, scope: str = SCOPE_FABRIC,
        headers: dict | None = None):
    h = {"Authorization": f"Bearer {token(scope)}"}
    h.update(headers or {})
    req = urllib.request.Request(url, data, method=method, headers=h)
    try:
        with urllib.request.urlopen(req, timeout=300) as r:
            return r.status, dict(r.headers), r.read()
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers), e.read()


def call(method: str, url: str, body=None, scope: str = SCOPE_FABRIC, ok_missing=False):
    """JSON call. Retries 429s. Returns (status, headers, parsed body)."""
    data = None if body is None else json.dumps(body).encode()
    for attempt in range(8):
        s, h, b = raw(method, url, data, scope, {"Content-Type": "application/json"})
        if s == 429:
            time.sleep(int(h.get("Retry-After", 10)))
            continue
        break
    parsed = None
    if b and b.strip():
        try:
            parsed = json.loads(b)
        except ValueError:
            parsed = b.decode(errors="replace")
    if s >= 400 and not (ok_missing and s == 404):
        raise ApiError(f"{method} {url} -> {s}: {str(parsed)[:800]}")
    return s, h, parsed


def wait_lro(headers: dict):
    loc = headers.get("Location") or headers.get("location")
    while True:
        time.sleep(int(headers.get("Retry-After", 3) or 3))
        s, headers, body = call("GET", loc)
        state = body.get("status") if isinstance(body, dict) else None
        if state == "Succeeded":
            try:
                return call("GET", loc + "/result")[2]
            except ApiError:
                return body
        if state in ("Failed", "Cancelled"):
            raise ApiError(f"operation {state}: {body}")


def b64(obj) -> str:
    if isinstance(obj, bytes):
        return base64.b64encode(obj).decode()
    return base64.b64encode((obj if isinstance(obj, str) else json.dumps(obj, indent=1)).encode()).decode()


# --- items ---

def workspace_id() -> str:
    for w in call("GET", f"{FABRIC}/workspaces")[2]["value"]:
        if w["displayName"] == WORKSPACE:
            return w["id"]
    raise ApiError(f"workspace {WORKSPACE!r} not found; run scripts/day1_check.py first")


def find_item(ws: str, item_type: str, name: str) -> dict | None:
    url = f"{FABRIC}/workspaces/{ws}/items?type={item_type}"
    for it in call("GET", url)[2]["value"]:
        if it["displayName"] == name:
            return it
    return None


def create_or_update_item(ws: str, item_type: str, name: str, definition: dict | None = None,
                          extra: dict | None = None) -> dict:
    """Create an item, or replace its definition if it already exists."""
    it = find_item(ws, item_type, name)
    if it is None:
        body = {"displayName": name, "type": item_type}
        if definition:
            body["definition"] = definition
        body.update(extra or {})
        s, h, it = call("POST", f"{FABRIC}/workspaces/{ws}/items", body)
        if s == 202:
            wait_lro(h)
            it = find_item(ws, item_type, name)
        return it
    if definition:
        s, h, _b = call("POST", f"{FABRIC}/workspaces/{ws}/items/{it['id']}/updateDefinition", {"definition": definition})
        if s == 202:
            wait_lro(h)
    return it


def run_job(ws: str, item_id: str, job_type: str, timeout_s: int = 1800, execution_data: dict | None = None) -> dict:
    body = {"executionData": execution_data} if execution_data else None
    s, h, _b = call("POST", f"{FABRIC}/workspaces/{ws}/items/{item_id}/jobs/instances?jobType={job_type}", body)
    loc = h.get("Location") or h.get("location")
    start = time.time()
    while time.time() - start < timeout_s:
        time.sleep(10)
        _s, _h, inst = call("GET", loc)
        if inst.get("status") in ("Completed", "Failed", "Cancelled", "Deduped"):
            return inst
    raise ApiError(f"job timed out after {timeout_s}s: {loc}")


# --- OneLake (ADLS Gen2 DFS API) ---

def onelake_upload(ws: str, item_id: str, rel_path: str, data: bytes, chunk: int = 8 * 1024 * 1024):
    url = f"{ONELAKE}/{ws}/{item_id}/{urllib.parse.quote(rel_path)}"
    s, _h, b = raw("PUT", url + "?resource=file", b"", SCOPE_STORAGE, {"Content-Length": "0"})
    if s >= 400:
        raise ApiError(f"create {rel_path}: {s} {b[:300]!r}")
    pos = 0
    while pos < len(data):
        part = data[pos:pos + chunk]
        s, _h, b = raw("PATCH", f"{url}?action=append&position={pos}", part, SCOPE_STORAGE,
                       {"Content-Length": str(len(part)), "Content-Type": "application/octet-stream"})
        if s >= 400:
            raise ApiError(f"append {rel_path}@{pos}: {s} {b[:300]!r}")
        pos += len(part)
    s, _h, b = raw("PATCH", f"{url}?action=flush&position={pos}", b"", SCOPE_STORAGE, {"Content-Length": "0"})
    if s >= 400:
        raise ApiError(f"flush {rel_path}: {s} {b[:300]!r}")


def onelake_read(ws: str, item_id: str, rel_path: str) -> bytes | None:
    s, _h, b = raw("GET", f"{ONELAKE}/{ws}/{item_id}/{urllib.parse.quote(rel_path)}", None, SCOPE_STORAGE)
    return None if s == 404 else b if s < 400 else (_ for _ in ()).throw(ApiError(f"read {rel_path}: {s} {b[:300]!r}"))


def _guard(cell: str, stem: str) -> str:
    """Wrap a cell so a failure leaves its traceback in Files/_runs/<stem>.error.txt."""
    body = "".join("    " + l if l.strip() else l for l in cell.splitlines(keepends=True))
    return (f"try:\n{body}\n"
            "except Exception:\n"
            "    import traceback, os\n"
            "    os.makedirs('/lakehouse/default/Files/_runs', exist_ok=True)\n"
            f"    open('/lakehouse/default/Files/_runs/{stem}.error.txt', 'w').write(traceback.format_exc())\n"
            "    raise\n")


def notebook_definition(cells: list[str], ws: str, lakehouse_id: str, lakehouse_name: str, stem: str = "") -> dict:
    """A Fabric Python (non-Spark) notebook, default lakehouse attached at /lakehouse/default."""
    if stem:
        cells = [_guard(c, stem) for c in cells]
    nb = {
        "nbformat": 4, "nbformat_minor": 5,
        "metadata": {
            "kernel_info": {"name": "jupyter", "jupyter_kernel_name": "python3.11"},
            "kernelspec": {"name": "jupyter", "display_name": "Jupyter"},
            "language_info": {"name": "python"},
            "microsoft": {"language": "python", "language_group": "jupyter_python"},
            "dependencies": {"lakehouse": {
                "default_lakehouse": lakehouse_id, "default_lakehouse_name": lakehouse_name,
                "default_lakehouse_workspace_id": ws, "known_lakehouses": [{"id": lakehouse_id}]}},
        },
        "cells": [{"cell_type": "code", "metadata": {}, "execution_count": None, "outputs": [],
                   "source": c.strip("\n").splitlines(keepends=True)} for c in cells],
    }
    return {"format": "ipynb", "parts": [{"path": "notebook-content.ipynb", "payload": b64(nb), "payloadType": "InlineBase64"}]}


def split_cells(source: str) -> list[str]:
    """Notebook source files mark cells with a line '# %% <title>'."""
    cells, cur = [], []
    for line in source.splitlines(keepends=True):
        if line.startswith("# %%") and cur:
            cells.append("".join(cur))
            cur = []
        cur.append(line)
    if cur:
        cells.append("".join(cur))
    return [c for c in cells if c.strip()]

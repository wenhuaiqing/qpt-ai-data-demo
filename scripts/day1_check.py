"""Day 1 check: can the app's service principal do everything the demo needs?

1. Find the F2 capacity in Fabric.
2. Create (or reuse) the demo workspace on it; make fabric-admin a workspace admin.
3. Create a tiny semantic model from a definition (a calculated table, no data source).
4. Refresh it.
5. Run a DAX query through the Execute Queries REST API.
6. Create a blank report bound to the model.
7. Generate an embed token for report + model (app-owns-data).

Each step prints PASS or FAIL. Idempotent: rerunning reuses what exists.

    python3 scripts/day1_check.py
"""

from __future__ import annotations

import base64
import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ENV = dict(l.split("=", 1) for l in (ROOT / ".env").read_text().splitlines() if "=" in l and not l.startswith("#"))
TENANT, CLIENT, SECRET = ENV["AZURE_TENANT_ID"], ENV["AZURE_CLIENT_ID"], ENV["AZURE_CLIENT_SECRET"]
CAPACITY_NAME = "fcqptai"
WORKSPACE = "QPT AI and Data (demo)"
ADMIN_UPN = ENV["FABRIC_ADMIN_UPN"]
FABRIC = "https://api.fabric.microsoft.com/v1"
PBI = "https://api.powerbi.com/v1.0/myorg"
_tokens: dict[str, str] = {}


def token(scope: str) -> str:
    if scope not in _tokens:
        body = urllib.parse.urlencode({"grant_type": "client_credentials", "client_id": CLIENT,
                                       "client_secret": SECRET, "scope": scope}).encode()
        req = urllib.request.Request(f"https://login.microsoftonline.com/{TENANT}/oauth2/v2.0/token", body)
        _tokens[scope] = json.load(urllib.request.urlopen(req))["access_token"]
    return _tokens[scope]


def call(method: str, url: str, body=None, scope="https://api.fabric.microsoft.com/.default"):
    data = None if body is None else json.dumps(body).encode()
    req = urllib.request.Request(url, data, method=method,
                                 headers={"Authorization": f"Bearer {token(scope)}", "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req) as r:
            raw = r.read()
            return r.status, dict(r.headers), (json.loads(raw) if raw.strip() else None)
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers), e.read().decode(errors="replace")


def wait_lro(headers: dict) -> dict | None:
    """Poll a Fabric long-running operation until it finishes; return its result."""
    loc = headers.get("Location") or headers.get("location")
    while True:
        time.sleep(int(headers.get("Retry-After", 3)))
        s, headers, body = call("GET", loc)
        state = (body or {}).get("status") if isinstance(body, dict) else None
        if state in ("Succeeded", "Failed", "Cancelled") or s >= 400:
            if state == "Succeeded":
                s2, _h, res = call("GET", loc + "/result")
                return res if s2 < 400 else body
            raise RuntimeError(f"operation {state}: {body}")


def step(name: str, ok: bool, detail: str = ""):
    print(f"{'PASS' if ok else 'FAIL'}  {name}{('  ' + detail) if detail else ''}")
    if not ok:
        sys.exit(1)


def b64(obj) -> str:
    return base64.b64encode((obj if isinstance(obj, str) else json.dumps(obj)).encode()).decode()


MODEL_BIM = {
    "compatibilityLevel": 1604,
    "model": {
        "culture": "en-AU",
        "defaultPowerBIDataSourceVersion": "powerBI_V3",
        "tables": [{
            "name": "Matters",
            "columns": [
                {"name": "Office", "dataType": "string", "sourceColumn": "[Office]", "isNameInferred": True},
                {"name": "Matter type", "dataType": "string", "sourceColumn": "[Matter type]", "isNameInferred": True},
                {"name": "Open matters", "dataType": "int64", "sourceColumn": "[Open matters]", "isNameInferred": True},
            ],
            "partitions": [{
                "name": "Matters",
                "mode": "import",
                "source": {"type": "calculated", "expression":
                           'DATATABLE("Office", STRING, "Matter type", STRING, "Open matters", INTEGER, '
                           '{{"Brisbane","Deceased estate",412},{"Brisbane","Financial administration",958},'
                           '{"Ipswich","Deceased estate",97},{"Cairns","Financial administration",143}})'},
            }],
            "measures": [{"name": "Total open matters", "expression": "SUM(Matters[Open matters])"}],
        }],
    },
}


def main():
    # 1. capacity
    s, _h, body = call("GET", f"{FABRIC}/capacities")
    cap = next((c for c in (body or {}).get("value", []) if c.get("displayName") == CAPACITY_NAME), None) if s < 400 else None
    step("capacity visible to the service principal", cap is not None, f"{s} {cap and cap['state']}" if cap else str(body)[:300])

    # 2. workspace
    s, _h, body = call("GET", f"{FABRIC}/workspaces")
    ws = next((w for w in body.get("value", []) if w["displayName"] == WORKSPACE), None) if s < 400 else None
    if ws is None:
        s, _h, ws = call("POST", f"{FABRIC}/workspaces", {"displayName": WORKSPACE, "capacityId": cap["id"]})
        step("create workspace", s < 300, str(ws)[:300] if s >= 300 else "")
    elif ws.get("capacityId") != cap["id"]:
        s, _h, b = call("POST", f"{FABRIC}/workspaces/{ws['id']}/assignToCapacity", {"capacityId": cap["id"]})
        step("assign workspace to capacity", s < 300, str(b)[:300])
    wsid = ws["id"]
    step("workspace on capacity", True, wsid)

    # make the human admin a workspace admin so they can open it in the portal
    s, _h, b = call("GET", f"https://graph.microsoft.com/v1.0/users/{urllib.parse.quote(ADMIN_UPN)}",
                    scope="https://graph.microsoft.com/.default")
    if s < 400:
        s, _h, b = call("POST", f"{FABRIC}/workspaces/{wsid}/roleAssignments",
                        {"principal": {"id": b["id"], "type": "User"}, "role": "Admin"})
        print(f"info  fabric-admin workspace role: {'added' if s < 300 else 'exists or skipped (' + str(s) + ')'}")
    else:
        print(f"info  could not look up {ADMIN_UPN} in Graph ({s}); add it to the workspace by hand")

    # 3. semantic model
    s, _h, body = call("GET", f"{FABRIC}/workspaces/{wsid}/semanticModels")
    sm = next((m for m in body.get("value", []) if m["displayName"] == "day1-check"), None)
    if sm is None:
        defn = {"parts": [
            {"path": "model.bim", "payload": b64(MODEL_BIM), "payloadType": "InlineBase64"},
            {"path": "definition.pbism", "payload": b64({"version": "1.0"}), "payloadType": "InlineBase64"},
        ]}
        s, h, sm = call("POST", f"{FABRIC}/workspaces/{wsid}/semanticModels", {"displayName": "day1-check", "definition": defn})
        if s == 202:
            sm = wait_lro(h)
        step("create semantic model from definition", s < 300 and sm is not None, str(sm)[:300])
    smid = sm["id"]
    step("semantic model", True, smid)

    # 4. refresh
    pbi = "https://analysis.windows.net/powerbi/api/.default"
    s, _h, b = call("POST", f"{PBI}/groups/{wsid}/datasets/{smid}/refreshes", {"notifyOption": "NoNotification"}, scope=pbi)
    step("start refresh", s < 300, str(b)[:300] if s >= 300 else "")
    for _ in range(40):
        time.sleep(3)
        s, _h, b = call("GET", f"{PBI}/groups/{wsid}/datasets/{smid}/refreshes?$top=1", scope=pbi)
        status = b["value"][0]["status"] if s < 400 and b.get("value") else "?"
        if status in ("Completed", "Failed", "Disabled"):
            break
    step("refresh completes", status == "Completed", status)

    # 5. DAX through Execute Queries
    dax = 'EVALUATE SUMMARIZECOLUMNS(Matters[Office], "Open", [Total open matters]) ORDER BY Matters[Office]'
    s, _h, b = call("POST", f"{PBI}/groups/{wsid}/datasets/{smid}/executeQueries",
                    {"queries": [{"query": dax}], "serializerSettings": {"includeNulls": True}}, scope=pbi)
    rows = b["results"][0]["tables"][0]["rows"] if s < 400 else []
    step("Execute Queries returns rows", len(rows) == 3, json.dumps(rows) if s < 400 else str(b)[:400])

    # 6. blank report bound to the model
    s, _h, body = call("GET", f"{FABRIC}/workspaces/{wsid}/reports")
    rep = next((r for r in body.get("value", []) if r["displayName"] == "day1-check"), None)
    if rep is None:
        pbir = {"version": "1.0", "datasetReference": {"byConnection": {
            "connectionString": None, "pbiServiceModelId": None,
            "pbiModelVirtualServerName": "sobe_wowvirtualserver", "pbiModelDatabaseName": smid,
            "name": "EntityDataSource", "connectionType": "pbiServiceXmlaStyleLive"}}}
        report_json = {"config": json.dumps({"version": "5.43", "themeCollection": {}}), "layoutOptimization": 0,
                       "resourcePackages": [], "sections": [{
                           "config": "{}", "displayName": "Page 1", "displayOption": 1, "filters": "[]",
                           "height": 720, "width": 1280, "name": "ReportSection", "visualContainers": []}]}
        defn = {"parts": [
            {"path": "definition.pbir", "payload": b64(pbir), "payloadType": "InlineBase64"},
            {"path": "report.json", "payload": b64(report_json), "payloadType": "InlineBase64"},
        ]}
        s, h, rep = call("POST", f"{FABRIC}/workspaces/{wsid}/reports", {"displayName": "day1-check", "definition": defn})
        if s == 202:
            rep = wait_lro(h)
        step("create report from definition", s < 300 and rep is not None, str(rep)[:300])
    step("report", True, rep["id"])

    # 7. embed token (app owns data)
    s, _h, b = call("POST", f"{PBI}/GenerateToken", {
        "datasets": [{"id": smid}], "reports": [{"id": rep["id"]}], "targetWorkspaces": [{"id": wsid}]}, scope=pbi)
    step("embed token for report + model", s < 300 and "token" in (b or {}), f"expires {b.get('expiration')}" if s < 300 else str(b)[:400])
    print("\nAll checks passed: the app identity can build, query and embed on the F2 capacity.")


if __name__ == "__main__":
    main()

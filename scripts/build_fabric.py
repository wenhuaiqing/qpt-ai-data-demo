"""Build the Fabric side of the demo through the REST APIs, as the app's service principal.

    python3 scripts/build_fabric.py lakehouse upload notebooks run:00_probe
Steps run in the order given. Every step is idempotent.
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import fabric_api as f

LAKEHOUSE = "lh_trustee"
NOTEBOOKS = ROOT_NB = f.ROOT / "fabric" / "notebooks"
LANDING = f.ROOT / "data" / "landing"

# First cell of every notebook, added by the build: where the tables live, and
# how to reach them. Delta is written through OneLake (abfss) with the running
# identity's token; the local /lakehouse mount cannot commit Delta logs.
PRELUDE = '''# %% Shared settings (added by scripts/build_fabric.py)
WS_ID = "{ws}"
LH_ID = "{lh}"

def table_uri(name):
    return f"abfss://{{WS_ID}}@onelake.dfs.fabric.microsoft.com/{{LH_ID}}/Tables/{{name}}"

def storage():
    return {{"bearer_token": notebookutils.credentials.getToken("storage"), "use_fabric_endpoint": "true"}}
'''


def lakehouse(ws: str) -> dict:
    lh = f.find_item(ws, "Lakehouse", LAKEHOUSE)
    if lh is None:
        lh = f.create_or_update_item(ws, "Lakehouse", LAKEHOUSE)
        print(f"created lakehouse {lh['id']}")
    return lh


def upload(ws: str, lh: dict):
    files = sorted(LANDING.glob("*.csv")) + [f.ROOT / "data" / "manifest.json"]
    for p in files:
        t = time.time()
        f.onelake_upload(ws, lh["id"], f"Files/landing/{p.name}", p.read_bytes())
        print(f"uploaded {p.name} ({p.stat().st_size // 1024} KiB, {time.time() - t:.1f}s)")


def notebooks(ws: str, lh: dict) -> dict:
    out = {}
    for src in sorted(NOTEBOOKS.glob("*.py")):
        name = f"nb_{src.stem}"
        prelude = PRELUDE.format(ws=ws, lh=lh["id"])
        defn = f.notebook_definition([prelude] + f.split_cells(src.read_text()), ws, lh["id"], LAKEHOUSE, src.stem)
        out[src.stem] = f.create_or_update_item(ws, "Notebook", name, defn)
        print(f"notebook {name} {out[src.stem]['id']}")
    return out


def run(ws: str, lh: dict, stem: str):
    nb = f.find_item(ws, "Notebook", f"nb_{stem}")
    t = time.time()
    inst = f.run_job(ws, nb["id"], "RunNotebook")
    print(f"run nb_{stem}: {inst['status']} in {time.time() - t:.0f}s")
    if inst["status"] != "Completed":
        print(json.dumps(inst.get("failureReason"), indent=1))
        err = f.onelake_read(ws, lh["id"], f"Files/_runs/{stem}.error.txt")
        print(err.decode()[-3000:] if err else "(no traceback written)")
        sys.exit(1)
    report = f.onelake_read(ws, lh["id"], f"Files/_runs/{stem}.json")
    if report:
        print(json.dumps(json.loads(report), indent=1)[:3000])


MODEL = "Trustee operations"
MODEL_TESTS = {
    "matters by type": 'EVALUATE SUMMARIZECOLUMNS ( dim_matter_type[matter_type_name], "Matters", [Matters], "Open", [Open matters] )',
    "estates waiting by stage": 'EVALUATE SUMMARIZECOLUMNS ( fact_estate_stage[current_stage], fact_estate_stage[current_stage_order], "Open", [Open estates at stage], "Median days", [Median days open at stage] ) ORDER BY fact_estate_stage[current_stage_order]',
    "money by financial year": 'EVALUATE SUMMARIZECOLUMNS ( dim_date[financial_year], "In", [Money in], "Out", [Money out] )',
    "dq pass rate by rule": 'EVALUATE SUMMARIZECOLUMNS ( dim_dq_rule[rule_code], "Issues", [Data-quality issues], "Checked", [Records checked], "Pass rate", [Pass rate] )',
    "complaints by office": 'EVALUATE TOPN ( 4, SUMMARIZECOLUMNS ( dim_office[office_name], "Per 1,000", [Complaints per 1,000 matters] ), [Per 1,000] )',
    "referral to grant by office": 'EVALUATE SUMMARIZECOLUMNS ( dim_office[office_name], "Median days", [Median days referral to grant] ) ORDER BY [Median days] DESC',
}


CONNECTION = "conn-qpt-sql-endpoint"


def bind_fixed_identity(ws: str, sm_id: str, server: str, database: str):
    """Read the SQL endpoint as the app's service principal, not with each user's sign-in (SSO).

    The query API and anonymous embedding both refuse a Direct Lake model that
    uses single sign-on, so the model gets a cloud connection with a fixed identity.
    Row-level access is not needed: gold holds no personal details.
    """
    conns = f.call("GET", f"{f.FABRIC}/connections")[2]["value"]
    c = next((c for c in conns if c["displayName"] == CONNECTION), None)
    if c is None:
        c = f.call("POST", f"{f.FABRIC}/connections", {
            "connectivityType": "ShareableCloud", "displayName": CONNECTION,
            "connectionDetails": {"type": "SQL", "creationMethod": "Sql", "parameters": [
                {"dataType": "Text", "name": "server", "value": server},
                {"dataType": "Text", "name": "database", "value": database}]},
            "privacyLevel": "Organizational",
            "credentialDetails": {"singleSignOnType": "None", "connectionEncryption": "NotEncrypted",
                                  "skipTestConnection": False, "credentials": {
                                      "credentialType": "ServicePrincipal", "servicePrincipalClientId": f.CLIENT,
                                      "servicePrincipalSecret": f.SECRET, "tenantId": f.TENANT}}})[2]
    f.call("POST", f"{f.FABRIC}/workspaces/{ws}/semanticModels/{sm_id}/bindConnection", {"connectionBinding": {
        "id": c["id"], "connectivityType": "ShareableCloud",
        "connectionDetails": {"type": "SQL", "path": f"{server};{database}"}}})
    print(f"bound to fixed-identity connection {c['id']}")


def model(ws: str, lh: dict):
    sys.path.insert(0, str(f.ROOT / "fabric"))
    from semantic_model import build_model_bim
    props = f.call("GET", f"{f.FABRIC}/workspaces/{ws}/lakehouses/{lh['id']}")[2]["properties"]["sqlEndpointProperties"]
    # Make the SQL endpoint pick up the new gold tables before the model binds to them.
    s, h, _b = f.call("POST", f"{f.FABRIC}/workspaces/{ws}/sqlEndpoints/{props['id']}/refreshMetadata", {})
    if s == 202:
        f.wait_lro(h)
    bim = build_model_bim(props["connectionString"], props["id"])
    defn = {"parts": [
        {"path": "model.bim", "payload": f.b64(bim), "payloadType": "InlineBase64"},
        {"path": "definition.pbism", "payload": f.b64({"version": "1.0"}), "payloadType": "InlineBase64"},
    ]}
    sm = f.create_or_update_item(ws, "SemanticModel", MODEL, defn)
    print(f"semantic model {sm['id']}")
    bind_fixed_identity(ws, sm["id"], props["connectionString"], props["id"])
    s, _h, _b = f.call("POST", f"{f.PBI}/groups/{ws}/datasets/{sm['id']}/refreshes", {"notifyOption": "NoNotification"}, scope=f.SCOPE_PBI)
    for _ in range(60):
        time.sleep(5)
        b = f.call("GET", f"{f.PBI}/groups/{ws}/datasets/{sm['id']}/refreshes?$top=1", scope=f.SCOPE_PBI)[2]
        st = b["value"][0]["status"]
        if st in ("Completed", "Failed", "Disabled"):
            break
    print(f"refresh (Direct Lake framing): {st}")
    if st != "Completed":
        print(json.dumps(b["value"][0], indent=1)[:2000])
        sys.exit(1)
    for name, dax in MODEL_TESTS.items():
        b = f.call("POST", f"{f.PBI}/groups/{ws}/datasets/{sm['id']}/executeQueries",
                   {"queries": [{"query": dax}]}, scope=f.SCOPE_PBI)[2]
        rows = b["results"][0]["tables"][0]["rows"]
        print(f"\n-- {name} ({len(rows)} rows)")
        for r in rows[:12]:
            print("  " + "  ".join(f"{k.split('[')[-1].rstrip(']')}={v}" for k, v in r.items()))


REPORT = "Trustee operations"


def report(ws: str):
    sys.path.insert(0, str(f.ROOT / "fabric"))
    from report import build_report_parts
    sm = f.find_item(ws, "SemanticModel", MODEL)
    rep = f.create_or_update_item(ws, "Report", REPORT, {"parts": build_report_parts(sm["id"])})
    print(f"report {rep['id']}")


def main(steps: list[str]):
    ws = f.workspace_id()
    lh = lakehouse(ws)
    for s in steps:
        if s == "lakehouse":
            continue
        elif s == "upload":
            upload(ws, lh)
        elif s == "notebooks":
            notebooks(ws, lh)
        elif s == "report":
            report(ws)
        elif s == "model":
            model(ws, lh)
        elif s.startswith("run:"):
            run(ws, lh, s[4:])
        else:
            sys.exit(f"unknown step {s}")


if __name__ == "__main__":
    main(sys.argv[1:] or ["lakehouse"])

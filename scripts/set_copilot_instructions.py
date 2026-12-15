"""Set Copilot's AI instructions on the semantic model from fabric/copilot/instructions.md.

    python3 scripts/set_copilot_instructions.py           # set and verify
    python3 scripts/set_copilot_instructions.py --check   # verify only

"Prep data for AI" stores the instructions as "CustomInstructions" in the
model's linguistic metadata (definition/cultures/en-AU.tmdl), which exists
once Q&A has been turned on for the model. The Copilot/ folder parts the
definition schema describes are accepted by updateDefinition but not stored
(tried 14/12/2026), so this script edits the culture instead.
"""
from __future__ import annotations

import base64
import json
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import build_fabric as bf  # noqa: E402
import fabric_api as f  # noqa: E402

CULTURE = "definition/cultures/en-AU.tmdl"
FIELD = re.compile(r'("CustomInstructions": )(".*?(?<!\\)")(\n)')


def definition(ws: str, sm: str) -> list[dict]:
    s, h, b = f.call("POST", f"{f.FABRIC}/workspaces/{ws}/semanticModels/{sm}/getDefinition", {})
    if s == 202:
        b = f.wait_lro(h)
    return [p for p in b["definition"]["parts"] if p["path"] != ".platform"]


def current(parts: list[dict]) -> str | None:
    culture = next((p for p in parts if p["path"] == CULTURE), None)
    if culture is None:
        sys.exit(f"{CULTURE} not found: turn on Q&A for the model first (model settings, Q&A)")
    m = FIELD.search(base64.b64decode(culture["payload"]).decode())
    return json.loads(m.group(2)) if m else None


def main():
    wanted = (ROOT / "fabric" / "copilot" / "instructions.md").read_text()
    ws = f.workspace_id()
    sm = f.find_item(ws, "SemanticModel", bf.MODEL)["id"]
    parts = definition(ws, sm)
    if "--check" not in sys.argv and current(parts) != wanted:
        for p in parts:
            if p["path"] == CULTURE:
                text = base64.b64decode(p["payload"]).decode()
                if FIELD.search(text):
                    text = FIELD.sub(lambda m: m.group(1) + json.dumps(wanted) + m.group(3), text, count=1)
                else:  # first time: add the field before the end of the metadata object
                    i = text.rindex("\n\t\t\t}")
                    text = text[:i] + ",\n\t\t\t  \"CustomInstructions\": " + json.dumps(wanted) + text[i:]
                p["payload"] = base64.b64encode(text.encode()).decode()
        s, h, _b = f.call("POST", f"{f.FABRIC}/workspaces/{ws}/semanticModels/{sm}/updateDefinition",
                          {"definition": {"parts": parts}})
        if s == 202:
            f.wait_lro(h)
        # A definition update can leave the model unbound from its fixed-identity connection.
        props = f.call("GET", f"{f.FABRIC}/workspaces/{ws}/lakehouses/{bf.lakehouse(ws)['id']}")[2][
            "properties"]["sqlEndpointProperties"]
        bf.bind_fixed_identity(ws, sm, props["connectionString"], props["id"])
        f.call("POST", f"{f.PBI}/groups/{ws}/datasets/{sm}/refreshes", {"notifyOption": "NoNotification"},
               scope=f.SCOPE_PBI)
        for _ in range(60):
            time.sleep(5)
            r = f.call("GET", f"{f.PBI}/groups/{ws}/datasets/{sm}/refreshes?$top=1", scope=f.SCOPE_PBI)[2]["value"][0]
            if r["status"] != "Unknown":
                break
        print(f"updated; refresh {r['status']}")
        parts = definition(ws, sm)
    got = current(parts)
    ok = got == wanted
    print(f"{'PASS' if ok else 'FAIL'} AI instructions on the model match fabric/copilot/instructions.md")
    if not ok:
        print((got or "(none)")[:300])
        sys.exit(1)


if __name__ == "__main__":
    main()

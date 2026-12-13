"""The Fabric data agent over the Trustee operations semantic model, as code.

    python3 fabric/data_agent.py          # create or update, and publish

The agent reads the same AI instructions as Copilot in Power BI
(fabric/copilot/instructions.md). Only business-facing columns and the
governed measures are selected; ids, keys and data-quality flags are not, so
the agent has no column to list records by. Element ids are derived from the
names (uuid5), so the definition is the same on every run.
"""
from __future__ import annotations

import sys
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "fabric"))
sys.path.insert(0, str(ROOT))

import fabric_api as f  # noqa: E402
from semantic_model import MEASURES, TABLES  # noqa: E402

from assistant.ask_data import GROUPABLE  # noqa: E402

NAME = "Trustee operations agent"
MODEL = "Trustee operations"
DESCRIPTION = ("Answers questions about trustee operations (matters, estates, client money, complaints, data quality) "
               "from the Trustee operations semantic model. Synthetic data, extract date 30/06/2026.")
INSTRUCTIONS = (ROOT / "fabric" / "copilot" / "instructions.md").read_text()
SOURCE_INSTRUCTIONS = ("The governed measures carry the business definitions: prefer them to aggregating columns. "
                       "fact_* tables hold events; dim_* tables describe them. Each fact relates to dim_date, "
                       "dim_office and dim_matter_type where it has those keys; dim_client and dim_officer relate "
                       "to fact_matter only.")
NS = uuid.UUID("6f1c8a52-1d7e-4b8f-9a3e-0c5d2b7e4f10")


def eid(*parts: str) -> str:
    return str(uuid.uuid5(NS, "/".join(parts)))


def elements() -> list[dict]:
    tables = []
    for t, (desc, cols) in TABLES.items():
        children = []
        for c, typ, cdesc, _hidden in cols:
            selected = c in GROUPABLE.get(t, []) or (t == "dim_date" and c in ("date", "month_name"))
            children.append({"id": eid(t, c), "display_name": c, "type": "semantic_model.column",
                             "data_type": typ, "description": cdesc, "is_selected": selected})
        for m, _dax, _fmt, mdesc, _folder in MEASURES.get(t, []):
            children.append({"id": eid(t, "measure", m), "display_name": m, "type": "semantic_model.measure",
                             "description": mdesc, "is_selected": True})
        tables.append({"id": eid(t), "display_name": t, "type": "semantic_model.table", "description": desc,
                       "is_selected": True, "children": children})
    return tables


def definition(ws: str, model_id: str) -> dict:
    stage = {"$schema": "1.0.0", "aiInstructions": INSTRUCTIONS}
    source = {"$schema": "1.0.0", "artifactId": model_id, "workspaceId": ws, "displayName": MODEL,
              "type": "semantic_model", "userDescription": "Governed model of trustee operations (gold layer).",
              "dataSourceInstructions": SOURCE_INSTRUCTIONS, "elements": elements()}
    folder = f"semantic-model-{MODEL}"  # the name the service gives the folder
    parts = {"Files/Config/data_agent.json": {"$schema": "2.1.0"},
             "Files/Config/publish_info.json": {"$schema": "1.0.0", "description": DESCRIPTION}}
    for stage_name in ("draft", "published"):
        parts[f"Files/Config/{stage_name}/stage_config.json"] = stage
        parts[f"Files/Config/{stage_name}/{folder}/datasource.json"] = source
    return {"parts": [{"path": p, "payload": f.b64(v), "payloadType": "InlineBase64"} for p, v in parts.items()]}


def main():
    ws = f.workspace_id()
    model = f.find_item(ws, "SemanticModel", MODEL)
    agent = f.create_or_update_item(ws, "DataAgent", NAME, definition(ws, model["id"]), extra={"description": DESCRIPTION})
    print(f"data agent {agent['id']} updated and published")


if __name__ == "__main__":
    main()

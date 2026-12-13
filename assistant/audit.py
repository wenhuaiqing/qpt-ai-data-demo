"""Audit records for both assistants: one JSON line per question.

Written to stdout, which Container Apps sends to the environment's Log
Analytics workspace (ContainerAppConsoleLogs_CL), and to a local file for
development. Records hold the question, what the assistant did and why, never
result values; anything that passes the TFN checksum is masked first.
Retention: 2 years (SCH-040).
"""
from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

from policies.library import mask_tfns

FILE = Path(__file__).resolve().parents[1] / "data" / "audit" / "assistant.jsonl"


def record(event: str, **fields) -> None:
    rec = {"ts": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "event": event, **fields}
    line = mask_tfns(json.dumps(rec, default=str))
    if os.environ.get("AUDIT_STDOUT"):  # set in the container: stdout goes to Log Analytics
        print(line, file=sys.stdout, flush=True)
    try:
        FILE.parent.mkdir(parents=True, exist_ok=True)
        with FILE.open("a") as fh:
            fh.write(line + "\n")
    except OSError:
        pass

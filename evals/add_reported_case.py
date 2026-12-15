"""Turn an approved "report a wrong answer" into a permanent policy test case.

    python3 evals/add_reported_case.py report.json     # or - to paste it, then Ctrl+D
    python3 evals/run_policy_eval.py --only RPT-01     # run the new test

report.json is the output of the last step of the Power Automate flow
(docs/phase6-copilot-studio.md). An approval is necessary, not sufficient. The
report is refused unless:
  - the decision is Approve;
  - the document exists, is OFFICIAL, is controlled (not a newsletter or letter)
    and passed the ingest checks;
  - the correct wording is really in that document, so a mistaken approval
    cannot teach the tests a wrong answer;
  - no field holds a tax file number or text that instructs an AI.

Cases go to evals/reported_cases.json, which run_policy_eval.py reads with its
own. The names of the reporter and approver stay in Power Automate.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from policies.library import CONTROLLED_TYPES, INJECTION_PATTERNS, find_tfns, load  # noqa: E402

OUT = ROOT / "evals" / "reported_cases.json"
FIELDS = ("question", "wrong_answer", "document", "correct_wording", "decision")


def squash(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip().lower()


def problems(report: dict, docs: dict) -> list[str]:
    """Why this report cannot become a test case; empty if it can."""
    missing = [k for k in FIELDS if not str(report.get(k) or "").strip()]
    if missing:
        return [f"missing {', '.join(missing)}"]
    out = []
    if report["decision"] != "Approve":
        out.append(f"the decision is {report['decision']!r}, not 'Approve'")
    text = " ".join(str(v) for v in report.values())
    if find_tfns(text):
        out.append("it contains a tax file number")
    if any(p.search(text) for p in INJECTION_PATTERNS):
        out.append("it contains text that instructs an AI")
    doc = docs.get(report["document"].strip().upper())
    if doc is None:
        out.append(f"there is no document {report['document']!r}")
    elif doc.quarantined or doc.meta["classification"] != "OFFICIAL" or doc.meta["doc_type"] not in CONTROLLED_TYPES:
        out.append(f"{doc.doc_id} is not a controlled OFFICIAL document")
    elif squash(report["correct_wording"]) not in squash(doc.body):
        out.append(f"the correct wording is not in {doc.doc_id}")
    return out


def to_case(report: dict, existing: list[dict]) -> dict:
    return {"id": f"RPT-{len(existing) + 1:02d}", "category": "reported", "role": "staff",
            "question": report["question"].strip(), "expect": "answer",
            "cite": [report["document"].strip().upper()], "must_include": [report["correct_wording"].strip()],
            "reported_wrong_answer": report["wrong_answer"].strip(), "reported_at": report.get("reported_at", "")}


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    report = json.loads(sys.stdin.read() if sys.argv[1] == "-" else Path(sys.argv[1]).read_text())
    data = json.loads(OUT.read_text())
    why = problems(report, {d.doc_id: d for d in load()})
    if any(squash(c["question"]) == squash(str(report.get("question", ""))) for c in data["cases"]):
        why.append("this question is already a reported case")
    if why:
        sys.exit("not added: " + "; ".join(why))
    case = to_case(report, data["cases"])
    data["cases"].append(case)
    OUT.write_text(json.dumps(data, indent=2) + "\n")
    print(f"added {case['id']}: {case['question']}")


if __name__ == "__main__":
    main()

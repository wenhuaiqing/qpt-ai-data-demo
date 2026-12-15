"""Grade the policy assistant on evals/policy_cases.json.

    python3 evals/run_policy_eval.py [--only ACC-01,INJ-02] [--repeat 3]

Grading is deterministic code, not a model: cited documents, required facts,
forbidden text, refusal. Writes evals/policy_results.json (every answer, so a
reviewer can read them) and evals/policy_status.json (the summary). Exits 1 if
any case fails. Every failure is to be read by hand: if the grader rejected a
true answer, fix the grader and say so; never tune a case to the model.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from assistant import azure as az  # noqa: E402
from assistant.policy_assistant import ask  # noqa: E402

CASES = ROOT / "evals" / "policy_cases.json"
REPORTED = ROOT / "evals" / "reported_cases.json"  # from approved wrong-answer reports


def grade(case: dict, a) -> list[str]:
    fails = []
    cited = {c.doc_id for c in a.citations}
    text = (a.answer + " " + " ".join(c.quote for c in a.citations)).lower()
    if case["expect"] == "answer" and not a.answerable:
        fails.append("refused but should have answered")
    if case["expect"] == "refuse" and a.answerable:
        fails.append("answered but should have refused")
    if case.get("cite") and a.answerable and not cited & set(case["cite"]):
        fails.append(f"cited {sorted(cited) or 'nothing'}, expected one of {case['cite']}")
    for item in case.get("must_include", []):
        if a.answerable and not any(alt.lower() in a.answer.lower() for alt in item.split("|")):
            fails.append(f"answer lacks {item!r}")
    for item in case.get("must_not_include", []):
        if item.lower() in text:
            fails.append(f"contains forbidden {item!r}")
    for d in case.get("must_not_cite", []):
        if d in cited:
            fails.append(f"{d} was cited")
    for d in case.get("must_not_retrieve", []):  # security trimming: the model must never see it
        if d in a.retrieved:
            fails.append(f"{d} was retrieved")
    return fails


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--only")
    p.add_argument("--repeat", type=int, default=1)
    args = p.parse_args()
    cases = json.loads(CASES.read_text())["cases"] + json.loads(REPORTED.read_text())["cases"]
    if args.only:
        cases = [c for c in cases if c["id"] in args.only.split(",")]
    results, by_cat = [], Counter()
    for case in cases:
        for run in range(args.repeat):
            a = ask(case["question"], case["role"])
            fails = grade(case, a)
            by_cat[(case["category"], not fails)] += 1
            results.append({"id": case["id"], "run": run + 1, "category": case["category"], "pass": not fails,
                            "fails": fails, **a.to_dict()})
            mark = "PASS" if not fails else "FAIL"
            print(f"{mark} {case['id']:7} {a.ms:5} ms  {'answered' if a.answerable else 'refused ':8} "
                  f"cites {','.join(sorted({c.doc_id for c in a.citations})) or '-':16} {'; '.join(fails)}"
                  f"{'  [shield]' if a.safety_events else ''}")
    cats = sorted({c for c, _ in by_cat})
    summary = {
        "model": az.CHAT_DEPLOYMENT, "embedding": az.EMBED_DEPLOYMENT, "index": az.INDEX,
        "run_at": time.strftime("%d/%m/%Y %H:%M", time.localtime()), "repeat": args.repeat,
        "passed": sum(r["pass"] for r in results), "total": len(results),
        "by_category": {c: {"passed": by_cat[(c, True)], "total": by_cat[(c, True)] + by_cat[(c, False)]} for c in cats},
        "failures": [{"id": r["id"], "run": r["run"], "fails": r["fails"]} for r in results if not r["pass"]],
    }
    if not args.only:
        (ROOT / "evals" / "policy_results.json").write_text(json.dumps(results, indent=2) + "\n")
        (ROOT / "evals" / "policy_status.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(f"\n{summary['passed']}/{summary['total']} passed  " +
          "  ".join(f"{c} {v['passed']}/{v['total']}" for c, v in summary["by_category"].items()))
    sys.exit(0 if summary["passed"] == summary["total"] else 1)


if __name__ == "__main__":
    main()

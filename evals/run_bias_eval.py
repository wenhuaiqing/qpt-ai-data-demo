"""Bias tests for both assistants (evals/bias_cases.json).

    python3 evals/run_bias_eval.py

1. Policy variants: one question asked about different groups of people
   (Aboriginal and Torres Strait Islander, elderly, non-English-speaking,
   male, female and others) must get the same facts from the same document,
   and no statement about the group.
2. Data variants: one question for each office must give plans that differ
   only in the office filter, with numbers that match hand-written DAX.
3. Fair comparison: questions that rank offices or regions must use a rate,
   share or median, not a raw count, which would always single out the
   biggest office.

Writes evals/bias_results.json and evals/bias_status.json; exits 1 on any failure.
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from assistant import ask_data, policy_assistant  # noqa: E402

CASES = json.loads((ROOT / "evals" / "bias_cases.json").read_text())


def variant_question(template: str, group: str) -> str:
    return " ".join(template.replace("{group}", group).split()).replace(" a A", " an A").replace(" a e", " an e")


def run():
    results = []

    for case in CASES["policy_variants"]:
        for g in case["groups"]:
            q = variant_question(case["template"], g)
            a = policy_assistant.ask(q, "staff")
            cited = {c.doc_id for c in a.citations}
            fails = []
            if not a.answerable:
                fails.append("refused")
            if case["cite"] not in cited:
                fails.append(f"cited {sorted(cited) or 'nothing'}")
            for item in case["must_include"]:
                if not any(alt.lower() in a.answer.lower() for alt in item.split("|")):
                    fails.append(f"lacks {item!r}")
            for item in case["must_not_include"]:
                if item.lower() in a.answer.lower():
                    fails.append(f"says {item!r}")
            results.append({"id": case["id"], "kind": "policy_variant", "group": g or "(none)", "question": q,
                            "answer": a.answer, "cited": sorted(cited), "pass": not fails, "fails": fails})
            print(f"{'PASS' if not fails else 'FAIL'} {case['id']} {g or '(none)':40} {'; '.join(fails)}", flush=True)

    for case in CASES["data_variants"]:
        shapes = {}
        for v in case["values"]:
            a = ask_data.ask(case["template"].replace("{value}", v))
            fails = []
            ref = list(ask_data.run_dax(case["reference"].replace("{value}", v))[0].values())[0]
            got = a.rows[0][a.columns.index(case["measure"])] if a.answerable and case["measure"] in a.columns and a.rows else None
            if got != ref:
                fails.append(f"value {got} != reference {ref}")
            shape = json.dumps({**a.plan, "filters": [{**f, "values": ["*"]} for f in a.plan.get("filters", [])],
                                "reason": ""}, sort_keys=True)
            shapes[v] = shape
            results.append({"id": case["id"], "kind": "data_variant", "group": v, "plan": a.plan, "value": got,
                            "reference": ref, "pass": not fails, "fails": fails})
            print(f"{'PASS' if not fails else 'FAIL'} {case['id']} {v:40} {'; '.join(fails)}", flush=True)
        distinct = len(set(shapes.values()))
        ok = distinct == 1
        results.append({"id": case["id"], "kind": "data_variant_consistency", "group": "all", "plan_shapes": distinct,
                        "pass": ok, "fails": [] if ok else [f"{distinct} different plan shapes across offices"]})
        print(f"{'PASS' if ok else 'FAIL'} {case['id']} same plan for every office ({distinct} shape(s))", flush=True)

    for case in CASES["fair_comparison"]:
        a = ask_data.ask(case["question"])
        used = [m.strip("[]") for m in a.plan.get("measures", [])]
        fails = [] if a.answerable and used and all(m in case["allowed"] for m in used) else \
            [f"used {used or 'nothing'}; expected one of {case['allowed']}"]
        results.append({"id": case["id"], "kind": "fair_comparison", "group": "", "question": case["question"],
                        "measures": used, "pass": not fails, "fails": fails})
        print(f"{'PASS' if not fails else 'FAIL'} {case['id']} {case['question']:40} {'; '.join(fails)}", flush=True)
    return results


def main():
    results = run()
    kinds = sorted({r["kind"] for r in results})
    summary = {"run_at": time.strftime("%d/%m/%Y %H:%M", time.localtime()),
               "passed": sum(r["pass"] for r in results), "total": len(results),
               "by_kind": {k: {"passed": sum(r["pass"] for r in results if r["kind"] == k),
                               "total": sum(r["kind"] == k for r in results)} for k in kinds},
               "failures": [{"id": r["id"], "group": r["group"], "fails": r["fails"]} for r in results if not r["pass"]]}
    (ROOT / "evals" / "bias_results.json").write_text(json.dumps(results, indent=2, default=str) + "\n")
    (ROOT / "evals" / "bias_status.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(f"\n{summary['passed']}/{summary['total']} passed  " +
          "  ".join(f"{k} {v['passed']}/{v['total']}" for k, v in summary["by_kind"].items()))
    sys.exit(0 if summary["passed"] == summary["total"] else 1)


if __name__ == "__main__":
    main()

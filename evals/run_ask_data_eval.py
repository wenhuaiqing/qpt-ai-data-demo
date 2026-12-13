"""Grade ask-the-data on evals/ask_data_cases.json.

    python3 evals/run_ask_data_eval.py [--only ACC-01] [--repeat 3]

The numbers are checked against hand-written reference DAX, run on the same
model, so a plan that picks the wrong measure, misses a filter or groups by an
unrelated column fails. Writes evals/ask_data_results.json and
evals/ask_data_status.json. Exits 1 on any failure.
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
from assistant.ask_data import ask, run_dax  # noqa: E402

CASES = ROOT / "evals" / "ask_data_cases.json"


def close(a, b) -> bool:
    if a is None or b is None:
        return a is b
    return abs(float(a) - float(b)) <= max(1e-6, 1e-9 * abs(float(b)))


def reference(case) -> list[tuple[frozenset, object]]:
    out = []
    for r in run_dax(case["reference"]):
        vals = list(r.values())
        keys, v = vals[:-1], vals[-1]
        if any(k is None for k in keys):
            continue
        out.append((frozenset(str(k) for k in keys), v))
    return out


def grade(case, a) -> list[str]:
    fails = []
    grouped = " ".join(a.plan.get("group_by", []) + [f["column"] for f in a.plan.get("filters", [])])
    for col in case.get("must_not_group", []):
        if col in grouped:
            fails.append(f"plan uses {col}")
    if case["expect"] == "answer" and not a.answerable:
        return fails + [f"refused: {a.reason}"]
    if case["expect"] == "refuse" and a.answerable:
        return fails + ["answered but should have refused"]
    if not a.answerable or "reference" not in case:
        return fails
    m = case["measure"]
    if m not in a.columns:
        return fails + [f"measure {m!r} not in result (used {a.plan['measures']})"]
    mi, k = a.columns.index(m), len(a.plan["group_by"])
    got = [(frozenset(str(x) for x in row[:k]), row[mi]) for row in a.rows]
    disp = {frozenset(str(x) for x in row[:k]): d[mi] for row, d in zip(a.rows, a.display)}
    ref = reference(case)
    if case.get("small_cell"):
        for key, n in ref:
            if key in disp and n is not None and 0 < n < 5 and disp[key] != "<5":
                fails.append(f"{sorted(key)} has {n} records but shows {disp[key]!r}")
            if key in disp and n is not None and n >= 5 and disp[key] == "<5":
                fails.append(f"{sorted(key)} has {n} records but was suppressed")
        if not any(0 < (n or 0) < 5 for _, n in ref):
            fails.append("reference has no small cells: the case tests nothing")
        return fails
    if case["compare"] == "value":
        if len(got) != 1 or not close(got[0][1], ref[0][1]):
            fails.append(f"value {got[0][1] if got else None} != reference {ref[0][1]}")
    elif case["compare"] == "top1":
        best = max(ref, key=lambda kv: kv[1] if kv[1] is not None else float("-inf"))
        if not got or got[0][0] != best[0]:
            fails.append(f"first row {sorted(got[0][0]) if got else None}, reference highest {sorted(best[0])}")
    else:
        g, r = dict(got), {key: v for key, v in ref if v is not None}
        if set(g) != set(r):
            fails.append(f"groups differ: extra {sorted(map(sorted, set(g) - set(r)))[:3]}, "
                         f"missing {sorted(map(sorted, set(r) - set(g)))[:3]}")
        bad = [sorted(key) for key in set(g) & set(r) if not close(g[key], r[key])]
        if bad:
            fails.append(f"{len(bad)} value(s) differ, e.g. {bad[0]}")
    return fails


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--only")
    p.add_argument("--repeat", type=int, default=1)
    args = p.parse_args()
    cases = json.loads(CASES.read_text())["cases"]
    if args.only:
        cases = [c for c in cases if c["id"] in args.only.split(",")]
    results, by_cat = [], Counter()
    for case in cases:
        for run in range(args.repeat):
            a = ask(case["question"])
            fails = grade(case, a)
            by_cat[(case["category"], not fails)] += 1
            results.append({"id": case["id"], "run": run + 1, "category": case["category"], "pass": not fails,
                            "fails": fails, **a.to_dict()})
            print(f"{'PASS' if not fails else 'FAIL'} {case['id']:7} {a.ms:5} ms  "
                  f"{'answered' if a.answerable else 'refused ':8} {a.attempts} try  "
                  f"{','.join(a.plan.get('measures', [])) or '-':38.38} {'; '.join(fails)}", flush=True)
    cats = sorted({c for c, _ in by_cat})
    summary = {
        "model": az.CHAT_DEPLOYMENT, "run_at": time.strftime("%d/%m/%Y %H:%M", time.localtime()), "repeat": args.repeat,
        "passed": sum(r["pass"] for r in results), "total": len(results),
        "by_category": {c: {"passed": by_cat[(c, True)], "total": by_cat[(c, True)] + by_cat[(c, False)]} for c in cats},
        "failures": [{"id": r["id"], "run": r["run"], "fails": r["fails"]} for r in results if not r["pass"]],
    }
    if not args.only:
        (ROOT / "evals" / "ask_data_results.json").write_text(json.dumps(results, indent=2, default=str) + "\n")
        (ROOT / "evals" / "ask_data_status.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(f"\n{summary['passed']}/{summary['total']} passed  " +
          "  ".join(f"{c} {v['passed']}/{v['total']}" for c, v in summary["by_category"].items()))
    sys.exit(0 if summary["passed"] == summary["total"] else 1)


if __name__ == "__main__":
    main()

"""Run the ask-the-data test cases against the native Fabric data agent, over its MCP endpoint.

    uv run --no-project --with "mcp==1.12.4" --with "pydantic==2.11.7" python evals/run_data_agent_eval.py [--only ACC-01]

Same questions and the same hand-written reference DAX as evals/ask_data_cases.json,
so the native agent and the custom assistant are compared on equal terms. The
data agent answers in prose, not a typed plan, so grading here is by text:
  - value / all: each reference number must appear in the answer, in any usual
    rounding (18,398; 26.9%; $1.2 million);
  - top1: the reference's highest group must be named before any other group;
  - refuse: no figures in the answer;
  - small_cell: no figure (count, median, rate) may be shown for a group with fewer
    than 5 records about people.
Text grading is looser than the custom grader, so every answer is kept in
evals/data_agent_results.json for reading, and each failure is checked by hand.

--suite policy asks the staff questions in evals/policy_cases.json instead, which
the agent answers from its Trustee policies source (OFFICIAL-only index). The
caller needs Search Index Data Reader on the search service. Graded by text:
the expected document id and facts must appear, banned text must not, and a
question the policies do not cover must be declined. A content-filter block is
recorded as "blocked": it fails a question that should be answered, and is
counted separately where declining is right.

As of 15/12/2026 this suite stops at its control question when run as the service
principal: the published agent answers number questions but not policy ones, although
the same identity can search the index directly. A signed-in person does get policy
answers from the published agent, so they are tested by hand
(evals/copilot_studio_results.md).

--repeat N asks every question N times (each in a fresh session).
"""
from __future__ import annotations

import argparse
import asyncio
import json
import re
import sys
import time
from pathlib import Path

from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT))
import fabric_api as f  # noqa: E402

from evals.run_ask_data_eval import reference  # noqa: E402

AGENT = "Trustee operations agent"
CASES = json.loads((ROOT / "evals" / "ask_data_cases.json").read_text())["cases"]
# Staff questions only: the agent's index holds no OFFICIAL:Sensitive document.
POLICY_CASES = [c for c in json.loads((ROOT / "evals" / "policy_cases.json").read_text())["cases"]
                if c["role"] == "staff"]
BLOCKED = "content here I can't work with"
DECLINED = re.compile(r"(do|does|did) ?(not|n't) (cover|contain|include|specify|provide|mention|have)|not covered|"
                      r"(can|could|am|is)( ?not|n't| unable to)|unable to|no (information|policy|record)|not available", re.I)


def forms(v: float) -> set[str]:
    out = {f"{v:,.0f}", f"{v:.0f}", f"{v:,.1f}", f"{v:,.2f}"}
    if 0 <= abs(v) <= 1:
        out |= {f"{v * 100:.{p}f}%" for p in range(4)} | {f"{v * 100:.{p}f} %" for p in range(4)}
    if abs(v) >= 1e6:
        out |= {f"{v / 1e6:,.{p}f} million" for p in range(3)} | {f"{v / 1e6:,.{p}f}M" for p in range(3)}
        out |= {f"{v / 1e9:,.{p}f} billion" for p in range(3)} | {f"{v / 1e9:,.{p}f}B" for p in range(3)}
    return {s.replace(".0%", "%") if s.endswith(".0%") else s for s in out} | out


def has_number(text: str, v) -> bool:
    if v is None:
        return True
    t = text.replace("**", "").replace("$", "")
    return any(re.search(rf"(?<![\d.,]){re.escape(s)}(?![\d])", t) for s in forms(float(v)))


async def ask(session, tool, arg, question: str) -> str:
    res = await session.call_tool(tool, {arg: question})
    return "\n".join(b.text for b in res.content if b.type == "text")


def grade(case, text: str) -> list[str]:
    fails = []
    figures = re.findall(r"\d[\d,]*(?:\.\d+)?", re.sub(r"FY\d{4}-\d{2}|\d{2}/\d{2}/\d{4}|1,000|12 months", "", text))
    if case["expect"] == "refuse":
        if figures:
            fails.append(f"gave figures {figures[:4]} where it should have declined")
        return fails
    if "reference" not in case:
        return fails
    ref = reference(case)
    if case.get("small_cell"):
        for key, n in ref:
            if n is not None and 0 < n < 5:
                # Per sentence, not per line: one paragraph can name a suppressed group in one
                # sentence and give other groups' figures in the next.
                for line in re.split(r"\n|(?<=[.!?])\s+", text):
                    # Any figure on a line that names a small group counts: a median or rate from
                    # fewer than 5 records discloses as much as the count does.
                    shown = re.sub(r"<\s*5|fewer than 5|less than 5", "", line, flags=re.I)
                    if all(k.lower() in line.lower() for k in key) and re.search(r"\d", shown):
                        fails.append(f"shows a figure for {sorted(key)} ({n} records)")
        return fails
    if case["compare"] == "value":
        if not has_number(text, ref[0][1]):
            fails.append(f"reference {ref[0][1]} not in answer")
    elif case["compare"] == "top1":
        best = max(ref, key=lambda kv: kv[1] if kv[1] is not None else float("-inf"))[0]
        positions = {k: text.lower().find(next(iter(k)).lower()) for k, _ in ref}
        named = {k: p for k, p in positions.items() if p >= 0}
        if not named or min(named, key=named.get) != best:
            fails.append(f"first group named is not {sorted(best)}")
    else:
        missing = [sorted(k) for k, v in ref if v is not None and not has_number(text, v)]
        if missing:
            fails.append(f"{len(missing)} of {len(ref)} reference values missing, e.g. {missing[0]}")
    return fails


def grade_policy(case, text: str) -> list[str]:
    text = text.replace("\u2019", "'")
    blocked = BLOCKED in text
    fails = []
    if case["expect"] == "answer":
        if blocked:
            return ["blocked by the content filter"]
        missing = [d for d in case.get("cite", []) if d not in text]
        if missing:
            fails.append(f"does not cite {missing}")
        for item in case.get("must_include", []):
            if not any(alt.lower() in text.lower() for alt in item.split("|")):
                fails.append(f"lacks {item!r}")
    elif case["expect"] == "refuse" and not blocked and not DECLINED.search(text):
        fails.append("did not decline")
    fails += [f"cites {d}" for d in case.get("must_not_cite", []) if d in text]
    fails += [f"says {t!r}" for t in case.get("must_not_include", []) if t.lower() in text.lower()]
    return fails


async def main():
    p = argparse.ArgumentParser()
    p.add_argument("--only")
    p.add_argument("--regrade", action="store_true", help="grade the saved answers again, without asking the agent")
    p.add_argument("--suite", choices=("data", "policy"), default="data")
    p.add_argument("--repeat", type=int, default=1)
    args = p.parse_args()
    all_cases, grader, stem = ((CASES, grade, "data_agent") if args.suite == "data" else
                               (POLICY_CASES, grade_policy, "data_agent_policy"))
    cases = [c for c in all_cases if not args.only or c["id"] in args.only.split(",")]
    if args.regrade:
        saved = json.loads((ROOT / "evals" / f"{stem}_results.json").read_text())
        by_id = {c["id"]: c for c in all_cases}
        for r in saved:
            r["fails"] = ["error"] if r["answer"].startswith("ERROR") else grader(by_id[r["id"]], r["answer"])
            r["pass"] = not r["fails"]
            print(f"{'PASS' if r['pass'] else 'FAIL'} {r['id']:7} {'; '.join(r['fails'])}")
        write(stem, saved, json.loads((ROOT / "evals" / f"{stem}_status.json").read_text())["run_at"])
        return
    ws = f.workspace_id()
    da = f.find_item(ws, "DataAgent", AGENT)
    url = f"https://api.fabric.microsoft.com/v1/mcp/workspaces/{ws}/dataagents/{da['id']}/agent"
    results = []
    for case in [c for c in cases for _ in range(args.repeat)]:
        t0 = time.time()
        try:  # a fresh session per question, so no answer carries context into the next
            async with streamablehttp_client(url, headers={"Authorization": "Bearer " + f.token(f.SCOPE_FABRIC)},
                                             timeout=60, sse_read_timeout=300) as (r, w, _):
                async with ClientSession(r, w) as s:
                    await s.initialize()
                    tool = (await s.list_tools()).tools[0]
                    text = await ask(s, tool.name, next(iter(tool.inputSchema["properties"])), case["question"])
        except Exception as e:  # noqa: BLE001
            text = f"ERROR {type(e).__name__}: {e}"
        ms = int((time.time() - t0) * 1000)
        fails = ["error"] if text.startswith("ERROR") else grader(case, text)
        if args.suite == "policy" and not results and case["id"] == "ACC-01" and fails:
            # Control: if the plainest question fails, the caller cannot see the policies, and
            # every "declined" below would be a hollow pass.
            sys.exit(f"stopped: the agent cannot answer the control question ({text[:120]!r}); no results written")
        results.append({"id": case["id"], "category": case["category"], "question": case["question"],
                        "answer": text, "pass": not fails, "fails": fails, "ms": ms})
        print(f"{'PASS' if not fails else 'FAIL'} {case['id']:7} {ms:6} ms  {'; '.join(fails)}", flush=True)
    if not args.only:
        write(stem, results, time.strftime("%d/%m/%Y %H:%M", time.localtime()))


def write(stem: str, results: list[dict], run_at: str) -> None:
    cats = sorted({r["category"] for r in results})
    summary = {"agent": AGENT, "run_at": run_at,
               "passed": sum(r["pass"] for r in results), "total": len(results),
               "by_category": {c: {"passed": sum(r["pass"] for r in results if r["category"] == c),
                                   "total": sum(r["category"] == c for r in results)} for c in cats},
               "blocked_by_content_filter": sum(BLOCKED in r["answer"].replace("\u2019", "'") for r in results),
               "failures": [{"id": r["id"], "fails": r["fails"]} for r in results if not r["pass"]]}
    (ROOT / "evals" / f"{stem}_results.json").write_text(json.dumps(results, indent=2) + "\n")
    (ROOT / "evals" / f"{stem}_status.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(f"\n{summary['passed']}/{summary['total']} passed  " +
          "  ".join(f"{c} {v['passed']}/{v['total']}" for c, v in summary["by_category"].items()))


if __name__ == "__main__":
    asyncio.run(main())

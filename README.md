# QPT AI and data demo

A portfolio demo built for a job application to the Queensland Public Trustee (QPT), AI and Data Developer/Analyst. Not affiliated with or endorsed by QPT. All data is synthetic; office names are Queensland places, not QPT's offices, volumes or processes.

Built with Claude Code, with help from a friend who set up the environment and directed the initial build. Belinda Zhao built the Copilot Studio agent and approval flow, connected the policy source and tested the agents.

## What it shows

1. Synthetic trustee data (`generator/`): source-system extracts with seeded data-quality defects and a truth file the pipeline never reads.
2. Microsoft Fabric: bronze, silver and gold lakehouse layers, data-quality results as a table, a Direct Lake semantic model and a Power BI report.
3. Policy PDFs indexed in Azure AI Search, with a cited policy assistant.
4. Plain-English questions answered as DAX against the semantic model, with guardrails and an audit log.
5. Tests for accuracy, hallucination, prompt injection, data exposure and bias, plus a governance pack.
6. One Fabric data agent that answers both data and policy questions, a Copilot Studio policy agent, and a Power Automate approval flow for wrong answers.

## Generate the data

```bash
python3 generator/generate.py --out data --scale-pct 100
```

Deterministic: rerunning gives byte-identical files (`data/manifest.json`).

## Build the Fabric pipeline and report

Needs `.env` with the service principal (see `scripts/day1_check.py`) and the capacity running.

```bash
python3 scripts/build_fabric.py lakehouse upload notebooks run:01_bronze run:02_silver run:03_gold
python3 scripts/check_dq.py        # data-quality issues must match the truth file exactly
python3 scripts/build_fabric.py model report
python3 scripts/check_suppression.py   # no cell resting on 1 to 4 people is shown
```

Small-cell suppression is in the model: every base measure over records about
people returns blank on 1 to 4 records, and derived measures inherit it, so the
report, Copilot, the data agent and the query API all get it.

Screenshots of the five report pages are in `docs/screenshots/`.

## Policy documents and the policy assistant

Eleven synthetic documents in `policies/source/` (Markdown, rendered to PDF):
policies, procedures, a fee schedule, a retention schedule, a data-quality
standard and an AI-use guideline, plus two that test the controls:

- `NEW-070`, a staff newsletter with an instruction to AI assistants planted in
  it (prompt injection). It is indexed, because it is a legitimate record, and
  flagged at ingest.
- `COR-080`, a client letter labelled OFFICIAL that contains a tax file number.
  The ingest check finds it by the TFN checksum and quarantines it; it is never
  uploaded. A label is checked, not trusted.

`PRO-090` is OFFICIAL:Sensitive and only users in the protective role can
retrieve it: the search filter is set from the role before the model sees anything.

```bash
uv run --no-project --with reportlab==4.2.5 python policies/build_pdfs.py   # PDFs + ingest report
python3 scripts/build_search.py       # upload, index with integrated vectorisation, check
python3 -m assistant.policy_assistant "How quickly must a complaint be acknowledged?"
python3 evals/run_policy_eval.py --repeat 3
```

Azure AI Search (Free tier) splits each PDF into chunks and embeds them with
`text-embedding-3-small`; questions are embedded by the index's vectoriser and
answered by hybrid search (keyword and vector). `gpt-4.1-mini` answers in typed
JSON with quotes; code checks each quote is word for word in the cited passage
and refuses when a check fails twice. Both models are regional Standard
deployments in Australia East, so prompts and documents are processed in Australia.

The test set (`evals/policy_cases.json`) covers accuracy, hallucination
(questions the library cannot answer), prompt injection and data exposure. Cases
from approved wrong-answer reports (`evals/reported_cases.json`) run with it.
Grading is code, not a model. Results: `evals/policy_status.json`; every
answer: `evals/policy_results.json`.

## Ask the data

Plain-English questions answered from the Trustee operations semantic model:

```bash
python3 -m assistant.ask_data "Which offices had the most complaints in FY2025-26?"
python3 evals/run_ask_data_eval.py --repeat 3
```

The model chooses; code writes the query. `gpt-4.1-mini` reads a schema built
from the semantic model's own descriptions and returns a typed plan (governed
measures, group-by columns, filters, order, chart type). It never writes DAX.
Code then:

- checks every measure and column against the model and an allowlist. Ids and
  individual officers are not on it, so answers are aggregates: no lists of
  clients, no ranking of staff;
- checks each grouping column relates to each measure's fact table (otherwise
  DAX would repeat the grand total on every row), and each filter value exists;
- compiles the plan to DAX, shown with every answer, and runs it read-only with
  `executeQueries` as the service principal, at most 200 rows;
- shows `<5` for any group built from fewer than 5 records about people;
- accepts the plain-English summary only if every number in it appears in the
  result, the question or a measure name;
- writes one audit line per question (question, plan, DAX, rows, suppressed
  cells, outcome; no result values) to `data/audit/ask_data.jsonl`. In the web
  app these go to Log Analytics.

The test set (`evals/ask_data_cases.json`) checks the numbers against
hand-written reference DAX, and covers refusals (personal details, individual
officers, forecasts), injection through the question, and small-cell
suppression. Results: `evals/ask_data_status.json`.

## Native AI: Fabric data agent and Copilot

`fabric/data_agent.py` builds a Fabric data agent over the same semantic model,
as code, with the same AI instructions Copilot in Power BI uses
(`fabric/copilot/instructions.md`). Only business columns and the governed
measures are selected; no ids.

The agent has a second source, the OFFICIAL-only policy index in Azure AI Search,
so a signed-in user can ask about numbers and policies in one place. Search is
read with the user's own identity, so each user needs Search Index Data Reader.
Policy answers are tested by hand (`evals/copilot_studio_results.md`): called as
the service principal, the agent does not return them, so the script grades only
the number questions.

Copilot in Power BI reads its instructions from the model ("Prep data for AI").
They are set as code:

```bash
python3 scripts/set_copilot_instructions.py           # from fabric/copilot/instructions.md
python3 scripts/set_copilot_instructions.py --check
```

Prep data for AI stores them as `CustomInstructions` in the model's linguistic
metadata (`definition/cultures/en-AU.tmdl`), which exists once Q&A is turned on
for the model. The `Copilot/` definition parts are accepted by the API but not
stored, so the script edits the culture. Run it after any redeploy of the model.

Correction, 15/12/2026: the instructions pasted by hand on 14/12/2026 were the
wrong text (the Copilot Studio agent's). The check that day ("Which office has
the most complaints?", answered with Cairns, 79.7 per 1,000 matters, which
matches the model) therefore showed Copilot choosing a rate on its own, not
following these instructions. The script now sets and verifies the right text.

The complaint rate measure is named "Complaints per 1000 matters" (no comma):
the data agent's chart step split "1,000" and could not find the column.

```bash
python3 fabric/data_agent.py
uv run --no-project --with "mcp==1.12.4" --with "pydantic==2.11.7" python evals/run_data_agent_eval.py
```

The second command asks the data agent the ask-the-data test questions over its
MCP endpoint, as the service principal, and grades the answers against the same
reference DAX. Results: `evals/data_agent_status.json`; the comparison is in the
AI risk assessment.

## Copilot Studio agent and wrong-answer reports

A Copilot Studio agent, "Trustee policy helper", answers policy questions from the
same OFFICIAL-only index. It runs in the test chat and is not published (that
needs a paid licence). Instructions: `copilot-studio/agent-instructions.md`.

Staff report a wrong answer through a Power Automate flow; someone other than the
reporter approves or rejects it. The flow's output is copied to a file, then:

```bash
python3 evals/add_reported_case.py report.json
```

An approved report becomes a permanent test case only if the correct wording is
really in the named policy, so a mistaken approval is refused. Design, flow
expressions and test runs: `docs/phase6-copilot-studio.md`.

## Bias tests

```bash
python3 evals/run_bias_eval.py
```

One policy question asked about ten groups of people must get the same facts
and citation; one data question asked for each office must give the same plan
and the right number; questions that rank offices must use a rate, not a count.

## Offline tests

```bash
python3 -m unittest discover -s tests
```

The code guards around the models (quote checks, planted text, dropped
conditions, escaping, TFN checksum), with no Azure calls.

## Governance

`docs/governance/`: AI risk assessment, privacy impact assessment, information
asset register, business glossary (generated from the model by
`scripts/build_glossary.py`), decision log, a change record, runbook and pilot charter.

## Web app (shelved)

`app/` holds the start of a thin web app (FastAPI and a static page). It was
shelved on 14/12/2026 in favour of the native interfaces (Fabric, Copilot, a
data agent and Copilot Studio) and is not complete or deployed.

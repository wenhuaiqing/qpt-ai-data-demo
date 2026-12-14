# QPT AI and data demo

A portfolio demo built for a job application to the Queensland Public Trustee (QPT), AI and Data Developer/Analyst. Not affiliated with or endorsed by QPT. All data is synthetic; office names are Queensland places, not QPT's offices, volumes or processes.

## What it shows

1. Synthetic trustee data (`generator/`): source-system extracts with seeded data-quality defects and a truth file the pipeline never reads.
2. Microsoft Fabric: bronze, silver and gold lakehouse layers, data-quality results as a table, a Direct Lake semantic model and a Power BI report.
3. Policy PDFs indexed in Azure AI Search, with a cited policy assistant.
4. Plain-English questions answered as DAX against the semantic model, with guardrails and an audit log.
5. Tests for accuracy, hallucination, prompt injection, data exposure and bias, plus a governance pack.
6. A Copilot Studio agent and a Power Automate approval step.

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
(questions the library cannot answer), prompt injection and data exposure.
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

Copilot in Power BI reads its instructions from the model ("Prep data for AI").
They were applied by hand on 14/12/2026 (paste `fabric/copilot/instructions.md`
into Prep data for AI; Q&A must be on for the model). They cannot be set as
code here: the definition API accepts `Copilot/` parts from the service
principal and reports success but does not store them, and the definition it
returns does not include the instructions applied in the UI. After any
redeploy of the model, check they are still there.

Check on 14/12/2026: asked "Which office has the most complaints?", report
Copilot answered Cairns, 79.7 per 1,000 matters, which matches the model. By raw
count it would have been Gold Coast (229 complaints against Cairns' 102); the
instructions ask for rates when comparing groups.

```bash
python3 fabric/data_agent.py
uv run --no-project --with "mcp==1.12.4" --with "pydantic==2.11.7" python evals/run_data_agent_eval.py
```

The second command asks the data agent the ask-the-data test questions over its
MCP endpoint, as the service principal, and grades the answers against the same
reference DAX. Results: `evals/data_agent_status.json`; the comparison is in the
AI risk assessment.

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

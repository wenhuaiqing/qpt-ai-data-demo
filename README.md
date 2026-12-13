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
```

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

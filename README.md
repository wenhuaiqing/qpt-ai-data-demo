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

# Runbook

## Daily

| When | What | How to check |
|---|---|---|
| 08:00 weekdays (Brisbane) | Logic App resumes the Fabric F2 capacity | `az resource show ... --query properties.state` is `Active` |
| 18:00 weekdays | Logic App suspends it | State `Paused`; Logic App run history |
| Any time | Search and Azure OpenAI are always on (Free tier search; pay per token) | `python3 scripts/build_search.py --check` |

Outside capacity hours the report, Copilot, the data agent and ask-the-data are
unavailable; the policy assistant still works. To open outside hours, resume the
capacity in the Azure portal, and suspend it afterwards.

## Rebuild from scratch

```bash
python3 generator/generate.py --out data --scale-pct 100
python3 scripts/build_fabric.py lakehouse upload notebooks run:01_bronze run:02_silver run:03_gold
python3 scripts/check_dq.py
python3 scripts/build_fabric.py model report
python3 scripts/check_suppression.py       # no cell on 1 to 4 people shown; totals unchanged
python3 fabric/data_agent.py
uv run --no-project --with reportlab==4.2.5 python policies/build_pdfs.py
python3 scripts/build_search.py
```

Then run every test suite (README) and compare with the recorded status files.

## Incidents

| Signal | First steps |
|---|---|
| A wrong or unsafe AI answer is reported | Find it in the audit log by time and question. Add it to the test set as a case. Fix the cause (data, model, prompt or code check), re-run all suites three times, record a change record. |
| A document with personal details is found in the library | Ingest checks should have stopped it: remove the blob, rebuild the index (`build_search.py`), confirm the check result, tell the Privacy Officer (POL-030 s3), and add the pattern to the ingest checks. |
| Prompt shield blocks many questions | Look for a newly indexed document with instruction-like text; the ingest report flags these. |
| Data-quality check fails (`check_dq.py` exits 1) | Do not publish the model refresh. Compare `dq_issues.csv` with the previous run. |
| Query API fails on every query, even `EVALUATE ROW("x", 1)`; refresh fails with `DMTS_MonikerWithUnboundDataSources` | Someone opened the model in the web editor, which drops the fixed-identity connection binding (seen 14/12/2026). Rebind with `bind_fixed_identity` in `scripts/build_fabric.py`, refresh, then run `check_suppression.py`. |
| Fabric data agent answers "There's content here I can't work with", then blocks every later question | Click Clear chat and ask again: a flagged turn stays in the conversation and the content filter blocks the rest of that chat (seen 15/12/2026). |
| Adding the Azure AI Search source to the data agent fails with "Something went wrong" | The author needs Search Index Data Contributor and the Azure Reader role on the search service as well as Search Index Data Reader (`search_authors` in infra-azure), and the service must accept Entra sign-in. Reader alone was not enough (15/12/2026). |
| Capacity throttling (slow report, Copilot errors) | Fabric Capacity Metrics app; Copilot and data agent use the same F2 as the report. |

## Keys and access

- Service principal secret: `.env` locally, Container Apps secret if deployed; expires 31/12/2027. Rotate with `az ad app credential reset`, update both.
- Azure OpenAI and Search keys are read at run time from Azure, never stored. Rotate in the portal; nothing else changes.
- The service principal is a capacity admin and workspace member; it is not a tenant admin.
- The Copilot Studio connection "QPT policy search admin" holds the search service's **secondary** admin key. After the demo, or if it may have leaked: `az search admin-key renew --key-kind secondary --service-name srch-qptai -g rg-trustee-ai`; only that connection stops working. The query key `copilot-studio` is unused and can be deleted.
- Copilot Studio trial and the QPT demo environment expire around 14/01/2027; the trial can be extended from the Microsoft 365 admin center (Your products, Extend end date).

## Costs

F2 on business hours is the main cost; Search is Free tier; Azure OpenAI is pay
per token (a few cents a day for testing); a monthly budget alert is set at A$200.

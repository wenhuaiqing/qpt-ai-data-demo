# Information asset register

Synthetic system. Owners and custodians are roles, as they would be in a live register.

| Asset | What it holds | Classification | Owner | Custodian | Location | Retention |
|---|---|---|---|---|---|---|
| Source extracts (landing CSVs) | Clients, matters, milestones, transactions, complaints, officers | OFFICIAL:Sensitive (client names, dates of birth, contact details) | Manager, Client Services | Data platform team | OneLake `lh_trustee/Files/landing` | Replaced each load; prior loads not kept |
| Bronze tables | Extracts as received, all text, with lineage columns | OFFICIAL:Sensitive | Manager, Client Services | Data platform team | OneLake `bronze_*` | Overwritten each load |
| `silver_client_pii` | Names, dates of birth, addresses, phone, email | OFFICIAL:Sensitive | Privacy Officer | Data platform team | OneLake | As the client file (SCH-040) |
| Other silver tables | Typed, standardised records; no personal details | OFFICIAL | Business owners by subject | Data platform team | OneLake `silver_*` | Overwritten each load |
| Data-quality issues | One row per record that breaks a rule | OFFICIAL | Manager, Data and Analytics | Data platform team | `silver_dq_issue`, `fact_dq_issue` | 7 years after resolution (SCH-040) |
| Gold star schema | Facts and dimensions for reporting; no personal details | OFFICIAL | Manager, Data and Analytics | Data platform team | OneLake `dim_*`, `fact_*` | Overwritten each load |
| Trustee operations semantic model | Measures, relationships, descriptions, AI instructions | OFFICIAL | Manager, Data and Analytics | BI team | Fabric workspace | Versioned in Git |
| Trustee operations report | Five report pages | OFFICIAL | Manager, Data and Analytics | BI team | Fabric workspace | Versioned in Git |
| Document library (PDFs) | Policies, procedures, schedules, standards, guidelines | OFFICIAL; PRO-090 OFFICIAL:Sensitive | Each document's owner | Records team | Storage account `stqptaidocs`, container `policies` | As each document's record class |
| Quarantined documents | Documents failing ingest checks (COR-080: TFN) | OFFICIAL:Sensitive | Privacy Officer | Records team | Not uploaded; held at source pending review | As the client file |
| Search index `policy-chunks` | Document chunks, embeddings, metadata | Highest of its documents (OFFICIAL:Sensitive) | Manager, Data and Analytics | Data platform team | Azure AI Search `srch-qptai` | Rebuilt from the library |
| Fabric data agent | Instructions and source selection | OFFICIAL | Manager, Data and Analytics | BI team | Fabric workspace | Versioned in Git |
| Assistant audit log | Questions, plans, DAX, citations, outcomes; no result values | OFFICIAL:Sensitive (a question can name a person) | Manager, Data and Analytics | Data platform team | Log Analytics (live); `data/audit` (local) | 2 years (SCH-040) |
| Test sets and results | Questions, expected answers, every answer given | OFFICIAL | Manager, Data and Analytics | Data platform team | Git `evals/` | Versioned in Git |

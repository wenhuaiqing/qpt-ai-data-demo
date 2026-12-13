# Decision log

| # | Date | Decision | Options weighed | Why |
|---|---|---|---|---|
| D1 | 13/12/2026 | Synthetic data with planted defects and a truth file the pipeline never reads | Public data; anonymised extract | No real client data in a demo; planted defects make data-quality results checkable, not just plausible. |
| D2 | 13/12/2026 | Fabric F2 capacity on weekday business hours only | Always on; trial capacity | Trial capacity does not support Copilot or data agents; business hours cut the cost by about 70%. |
| D3 | 13/12/2026 | Personal details split into one restricted silver table; gold and the model carry none | Row-level security on one wide table | A field that is not in the model cannot be exposed by a report, Copilot or an agent. RLS protects rows, not columns. |
| D4 | 13/12/2026 | Semantic model reads OneLake through a fixed service identity | Each user's single sign-on | Needed for app-owns-data embedding and the query API; access is still controlled at the workspace and model. |
| D5 | 14/12/2026 | Custom assistants on Azure OpenAI regional Standard deployments in Australia East | Global deployments; Gemini | Prompts and documents are processed in Australia. |
| D6 | 14/12/2026 | Native Copilot in Power BI and a Fabric data agent alongside the custom assistant, with cross-geo processing turned on for the demo tenant | Custom only; native only | Native is what staff would use day to day. Fabric AI features need cross-geo processing outside the US and EU, so prompts leave Australia. Acceptable for synthetic data; for real data this is a decision for the Information Security and Privacy officers (see the privacy impact assessment). The custom path stays as the Australia-only option and as the test baseline. |
| D7 | 14/12/2026 | Ask-the-data: the model chooses a plan, code writes the DAX | Model writes DAX | Every column checked against an allowlist; no free text reaches a query; small cells suppressed in code. |
| D8 | 14/12/2026 | A document's classification is checked at ingest, not trusted | Trust the label | A letter labelled OFFICIAL held a tax file number; the TFN checksum check quarantined it. |
| D9 | 14/12/2026 | Grading by code against hand-written reference queries, not by a model | Model-as-judge | Deterministic and auditable; a model judge can agree with a confident wrong answer. |
| D10 | 14/12/2026 | Every test suite runs three times before a result is recorded | One run | One run passed a case that failed in two of the next three (dropped filter, CR-001 notes). |
| D11 | 14/12/2026 | Small-cell suppression in the semantic model's measures, not only in the assistant | Suppression in each consumer; AI instruction | The data agent broke the instruction in one run of two. A rule in the model holds for the report, Copilot, agents and queries alike. Complementary disclosure (a total minus the visible cells) is not prevented; totals by fine groupings stay with analysts. |

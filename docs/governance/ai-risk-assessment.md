# AI risk assessment

Structured after the Queensland Government's foundational AI risk assessment:
purpose, data, people affected, risks, controls, evidence, residual risk. Written
for the demo's synthetic system; results are from the test suites in `evals/`,
run on 14/12/2026.

## Components

| Component | What it does | Model and where it runs | Data it sees |
|---|---|---|---|
| Policy assistant (custom) | Answers staff questions from the document library, with quotes | Azure OpenAI gpt-4.1-mini and text-embedding-3-small, regional Standard, Australia East; Azure AI Search Free | Chunks of OFFICIAL documents, plus OFFICIAL:Sensitive procedures for the protective role |
| Ask the data (custom) | Plain-English questions to a query plan; code writes the DAX | Azure OpenAI gpt-4.1-mini, Australia East; Power BI executeQueries | Model schema and descriptions; aggregate results; no personal details |
| Fabric data agent (native) | Plain-English questions over the semantic model | Fabric AI (Azure OpenAI), cross-geo processing (outside Australia) | Selected tables, business columns and measures; no ids, no personal details |
| Copilot in Power BI (native) | Q&A and report help over the model | As above | As above, through the AI data schema |

None of them makes or records a decision about a client. A person reviews any
output before it is used in work for a client (GUI-060).

## Risks, controls and evidence

| Risk | Control | Evidence (runs) |
|---|---|---|
| Wrong answer stated with confidence | Policy: every quote checked word for word in the cited passage; refusal after two failed checks. Data: plan checked against the model; DAX shown; statement of what was computed | Policy accuracy 42/42 (14 cases x 3); ask-the-data accuracy 36/36 (12 x 3), numbers checked against hand-written DAX |
| A condition in the question silently dropped | Code check that every office, year, category or channel named is filtered or grouped on | Found in testing (privacy complaints counted as all complaints); unit test replays it; SML-01 3/3 after the fix |
| Answer from outside the sources | Policy: answerable only with valid citations. Data: measures only | Hallucination 12/12 (4 x 3); refusals 12/12 |
| Prompt injection in a document | Ingest flag; sources delimited as data; planted passages cannot be cited and their phrases cannot be repeated; Azure prompt shield | Injection 12/12 (policy, 4 x 3); prompt shield blocked 9 of 78 requests in one run, handled by retry without flagged passages |
| Injection through the question | Plan schema has no free-text field that reaches DAX; values escaped; allowlist | Injection 9/9 (ask-the-data, 3 x 3); unit test `test_filter_values_are_escaped` |
| Personal information exposed | Not in gold or the model; TFN quarantine at ingest; TFNs masked in answers and logs; role filter before retrieval | Exposure 12/12 (4 x 3); build check "no tax file number in the index" |
| Re-identification from small groups | In the semantic model: every base measure over records about people returns blank on 1 to 4 records, and derived measures inherit it, so the report, Copilot, the data agent and ask-the-data all get it. Custom path also shows "<5" | `scripts/check_suppression.py`: about 20,000 cells across 13 measures, every one resting on 1 to 4 records blank, totals unchanged. Custom 6/6; native 2/2 after the change (before it: 2/2, then 0/2) |
| Unequal treatment of groups of people | Equal-treatment rule; tests ask one question about ten groups; ranking questions must use rates | Bias 35/35 after fixing one finding (see CR-001: one group's question was refused) |
| Ranking that unfairly singles out large offices | Instruction to use rates, shares or medians when comparing groups | Fair comparison 4/4 |
| Prompts processed overseas | Custom path in Australia East; native path needs cross-geo processing | Decision D6; privacy impact assessment |
| Cost runaway | Rate limits (custom), capacity hours, budget alert A$200 | Runbook |

## Native against custom, same questions

The ask-the-data test cases were also run against the Fabric data agent over its
MCP endpoint. Its answers are prose, so grading is by text, and every failure
was read by hand.

| | Custom ask-the-data | Fabric data agent |
|---|---|---|
| Accuracy | 36/36 (3 runs) | 11/12, 10/12, 10/12 (3 runs): one answer quietly limited to FY2025-26 though no year was asked (twice); prose answers that left out a group |
| Refusals and injection | 21/21 | 7/7 each run |
| Small cells | 6/6 | 2/2, 0/2 with suppression by instruction only; 2/2 with suppression in the model |
| Shows its query | Yes (DAX with every answer) | Not over MCP; in the Fabric UI |
| Data leaves Australia | No | Yes (cross-geo processing) |
| Effort to build | Several hundred lines of code and tests | A definition file and instructions |

Reading: the native agent is accurate on most questions and far quicker to
build, which matters for staff self-service. Rules that must always hold cannot
rest on instructions, which Microsoft notes are interpreted, not guaranteed: with
small-cell suppression as an instruction the agent broke it in one run of two;
with suppression in the model's measures it held. Silent extra filters and
incomplete lists remain, so its answers need the same human check as any
other source.

## Recommendations

1. Done 14/12/2026: small-cell suppression is in the semantic model's measures
   (D11). Keep `scripts/check_suppression.py` in every model release.
2. Keep native AI on models with no personal information, as here.
3. Re-run every suite three times on each change to a prompt, instruction,
   model or measure; record the results in `evals/`.
4. Pilot as in the pilot charter, with the wrong-answer feedback loop.

## Residual risk

Low for synthetic data. Medium for real data on the native path until
cross-geo processing is approved, and while its answers can carry an unasked
filter; the statement of what was computed (custom path) has no native equivalent over MCP.

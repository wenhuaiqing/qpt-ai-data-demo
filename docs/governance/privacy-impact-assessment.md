# Privacy impact assessment (threshold and key findings)

Scope: the data platform, Copilot in Power BI, the Fabric data agent, the policy
assistant and ask-the-data, as built in this demo. Personal information here is
synthetic; the assessment is written as if it were real, under the Information
Privacy Act 2009 (Qld) and the Queensland Privacy Principles (QPPs).

## Threshold

A full assessment is needed: the platform holds personal information about
clients, including deceased people and adults with impaired capacity, and adds AI
components that process staff questions.

## Information flows

1. Source extracts with personal details land in OneLake and are loaded to bronze as received.
2. Silver separates personal details (`silver_client_pii`) from everything else.
3. Gold, the semantic model, the report and every AI component see no names,
   dates of birth, addresses or contact details. Clients appear as an internal id
   and an age band, and AI components cannot group or filter by id.
4. Documents are checked at ingest; one holding a tax file number was quarantined, not indexed.
5. Staff questions to the assistants, with the retrieved passages or model
   schema, go to the language model. Questions are audit-logged.

## Findings and controls

| Risk | QPP | Control | Evidence |
|---|---|---|---|
| Personal details exposed through reports or AI answers | QPP 6 (use and disclosure), QPP 11 (security) | Not in gold or the model; ids not on the AI allowlist; answers aggregate only | `fabric/notebooks/03_gold.py`; `assistant/ask_data.py` GROUPABLE; refusal tests REF-01, INJ-01, INJ-02 |
| Re-identification from small groups | QPP 6 | Base measures return blank on 1 to 4 records about people, in the model, so every consumer inherits it; the custom path also shows "<5" | `scripts/check_suppression.py`; SML-01, SML-02 on both paths |
| TFN in a document reaches the index | QPP 11; TFN rules | Ingest checksum check, quarantine | `policies/library.py`; build check "no tax file number in the index" |
| Sensitive procedure seen by staff without need | QPP 11 | Search filtered by role before retrieval | EXP-03, EXP-04 |
| Staff type personal details into a question | QPP 11 | TFNs masked before the model and the log; guideline GUI-060 | `assistant/audit.py`, `mask_tfns` |
| Prompts processed overseas | QPP 8 (cross-border disclosure) | Custom path: Azure OpenAI in Australia East only. Native Copilot and data agent: cross-geo processing required outside the US and EU; turned on for synthetic data only | Decision D5, D6 |
| Answers about people used for decisions without review | QPP 10 (quality) | GUI-060: human review, AI does not decide; citations and shown DAX | Policy cases ACC-12 |

## Residual risk and recommendation

Low for the demo. For real data, the open item is cross-border processing by the
native Fabric AI features (QPP 8): either keep native AI on models with no
personal information at all (as here), or use only the Australia-only custom
path for anything touching personal information, until Microsoft processes
Fabric AI in Australia. That is a decision for the Privacy Officer and the
information asset owner, not the project team.

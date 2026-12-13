# Pilot charter: AI assistants for operations staff

## Purpose

Find out whether staff answer policy and operations questions faster and as
accurately with the assistants than without, and whether the controls hold with
real questions.

## Scope

- In: Copilot in Power BI and the Fabric data agent on the Trustee operations
  model (no personal information); the policy assistant on the controlled
  document library (OFFICIAL, plus OFFICIAL:Sensitive procedures for the
  protective response team).
- Out: any AI access to client records or personal details; any AI involvement
  in decisions about a client's money or affairs (GUI-060).

## Participants and duration

Two offices of different size (for example one South East and one regional), 15
to 20 staff, 8 weeks. Team leaders and the Privacy Officer are named reviewers.

## Measures of success

| Measure | Baseline | Target |
|---|---|---|
| Accuracy on the test sets, re-run weekly | Current status files | No drop; every failure explained |
| Share of answers staff rate correct and useful (sample checked by reviewers) | n/a | 85% or more |
| Time to answer a set of 10 standard questions | Measured in week 0 without the assistants | 30% faster |
| Answers needing correction that reached a client | n/a | Zero |
| Equal treatment: answers about different groups of clients | Bias test set | No difference in facts or citations |

## Stop conditions

Any exposure of personal information through an assistant; any AI-written
content reaching a client unreviewed; a failed bias test not fixed within a week.

## Feedback loop

Staff report a wrong answer through the "report an answer" flow (Power Automate,
to a reviewer for approval). An approved report becomes a test case, so the same
mistake is tested for on every later change.

## Exit

At week 8: a report to the Data Governance Group with the measures above, the
audit log summary, and a recommendation to stop, extend or scale.

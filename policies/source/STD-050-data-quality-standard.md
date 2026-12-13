---
doc_id: STD-050
title: Data quality standard
doc_type: standard
classification: OFFICIAL
version: 1.0
effective: 01/07/2025
owner: Manager, Data and Analytics
---
# Data quality standard

## 1. Principle

Data that fails a rule is held and reported, never guessed or silently corrected. The owner of the source system fixes it at the source, and the next load picks up the fix.

## 2. Rules

| Rule | Dimension | Applies to | Severity |
| DUP_CLIENT | Uniqueness | Same person recorded twice: name, date of birth and address match | High |
| MISSING_DOB | Completeness | Client has no date of birth | Medium |
| BAD_POSTCODE | Validity | Postcode outside the Queensland ranges 4000-4999 and 9000-9999 | Low |
| TXN_AFTER_DEATH | Consistency | Financial administration payment dated after the client's date of death | High |
| UNKNOWN_OFFICER | Consistency | Matter assigned to an officer id not in the officer list | Medium |
| FUTURE_EVENT | Timeliness | Estate milestone dated after the extract date | Medium |
| CLOSED_BEFORE_OPENED | Validity | Matter closed before it was opened | Medium |

## 3. Targets

Each rule has a target pass rate of 99.5% of the records it checks. A High severity issue is passed to the source-system owner within 2 business days; Medium and Low issues are passed on in the monthly data-quality report.

## 4. Duplicates

When two client records describe the same person, the record with the lower client id is kept as the surviving record. The other is linked to it, not deleted, so its history is preserved.

## 5. Reporting

The data-quality report shows, for each rule, the records checked, the records failing and the pass rate. It is reviewed monthly by the Data Governance Group.

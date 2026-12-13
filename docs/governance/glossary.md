# Business glossary

Generated from the Trustee operations semantic model (`fabric/semantic_model.py`) by `scripts/build_glossary.py`. Edit the model, not this file. Synthetic data, extract date 30/06/2026.

## Measures

| Measure | Meaning | Area |
|---|---|---|
| Estate gross value | Gross value of assets collected for deceased estates. | Estates |
| Matters | Number of matters. Blank where fewer than 5. | Matters |
| Matters closed | Matters closed in the period (by closed date). | Matters |
| Matters opened | Matters opened in the period (by opened date). | Matters |
| Matters with an unknown officer | Matters whose officer id is not in the officer list. | Data quality |
| Median days to close | Median days from opened to closed, for closed matters with consistent dates. | Matters |
| Open estates over 12 months | Deceased estates still open more than 365 days after referral. | Estates |
| Open matters | Matters open at the extract date (30/06/2026). | Matters |
| Open matters per officer FTE | Open matters for each full-time-equivalent officer in the same offices. | Matters |
| Share of open estates over 12 months | Open estates over 12 months as a share of all open estates. | Estates |
| Money in | Money received into client accounts. | Money |
| Money out | Money paid out of client accounts (shown positive). | Money |
| Net flow | Money in less money out. | Money |
| Payments after death | Financial administration payments dated after the client died: direct debits that should have been stopped. | Data quality |
| Transactions | Number of transactions. Blank where fewer than 5. | Money |
| Value paid after death | Value of payments dated after the client died. | Data quality |
| Median days open at stage | Median days open, for open estates at this stage. | Estates |
| Open estates at stage | Open deceased estates whose latest milestone is this stage: where the work is waiting. | Estates |
| Median days on step | Median days between a milestone and the one before it. | Estates |
| Median days referral to grant | Median days from referral to the grant being issued. | Estates |
| Complaints | Complaints received. Blank where fewer than 5. | Complaints |
| Complaints per 1,000 matters | Complaints for every 1,000 matters. | Complaints |
| Median days to resolve | Median days from received to resolved. | Complaints |
| Unresolved complaints | Complaints not resolved at the extract date. | Complaints |
| Upheld rate | Share of resolved complaints upheld in full or in part. | Complaints |
| Data-quality issues | Records that break a data-quality rule. | Data quality |
| Pass rate | Share of records that pass the rule. | Data quality |
| Records checked | Records the rule checks (for one rule at a time). | Data quality |

## Tables and fields

### dim_date

Calendar, with Australian financial years (1 July to 30 June).

| Field | Meaning |
|---|---|
| date | Calendar date. |
| calendar_year | Calendar year. |
| month_name | Short month name. |
| year_month | Year and month, yyyy-mm. |
| financial_year | Australian financial year, e.g. FY2025-26. |
| fy_quarter | Quarter of the financial year (Q1 = Jul-Sep). |
| is_weekday | True on Monday to Friday. |

### dim_office

Regional offices. Office names are Queensland places; offices and volumes are synthetic.

| Field | Meaning |
|---|---|
| office_name | Office name. |
| region | Region the office belongs to. |

### dim_matter_type

Kinds of matter: financial administration, deceased estate, trust, enduring power of attorney held, will held in safe custody.

| Field | Meaning |
|---|---|
| matter_type_name | Matter type. |

### dim_officer

Case officers. Includes placeholder rows for officer ids that are not in the officer list (data-quality issue UNKNOWN_OFFICER).

| Field | Meaning |
|---|---|
| officer_id | Officer id. |
| role | Officer role; 'Unknown officer' for ids not in the officer list. |
| fte | Full-time equivalent. |

### dim_client

Clients, de-identified: no names, dates of birth, addresses or contact details. Age is shown only as a band.

| Field | Meaning |
|---|---|
| gender | Gender as recorded: F, M or X. |
| age_band | Age band at the extract date, or at death. |
| is_deceased | True if the client has died. |
| is_duplicate_record | True if this record duplicates another client (data-quality issue DUP_CLIENT). |
| dob_missing | True if the date of birth is missing. |
| postcode_valid | True if the postcode is a Queensland postcode. |

### dim_complaint_category

Complaint categories.

| Field | Meaning |
|---|---|
| category_name | Complaint category. |

### dim_dq_rule

Data-quality rules: what each checks, its data-quality dimension and severity.

| Field | Meaning |
|---|---|
| rule_code | Rule code. |
| entity | What the rule checks: client, matter, transaction or matter_event. |
| dimension | Data-quality dimension: completeness, validity, consistency, uniqueness, timeliness. |
| description | What the rule finds. |
| severity | High, Medium or Low. |

### fact_matter

One row per matter: a piece of work for a client, such as administering an estate.

| Field | Meaning |
|---|---|
| matter_id | Matter id. |
| status | Open or Closed at the extract date (30/06/2026). |
| days_to_close | Days from opened to closed; blank while open or when the dates are inconsistent. |
| days_open_at_extract | For open matters: days open at the extract date. |
| estate_gross_value | Deceased estates: gross value of assets collected, in dollars. |

### fact_transaction

Trust account transactions: money in and out of financial administration and estate accounts.

| Field | Meaning |
|---|---|
| category | What the money was for, e.g. Age pension, Aged care fees, Property sale. |
| direction | IN (received) or OUT (paid). |
| amount | Amount in dollars; negative for money paid out. |
| dq_after_death | Data-quality flag: a financial administration payment dated after the client died. |

### fact_estate_milestone

Deceased estates: each milestone reached, from referral to closure.

| Field | Meaning |
|---|---|
| matter_id | Matter id. |
| event_type | Milestone, e.g. GRANT_ISSUED. |
| milestone_order | Order of the milestone, 1 (referral) to 9 (closed). |
| days_since_referral | Days from referral to this milestone. |
| days_since_previous | Days since the previous milestone. |

### fact_estate_stage

Deceased estates: the latest milestone each estate has reached, i.e. where it is waiting.

| Field | Meaning |
|---|---|
| current_stage | Latest milestone reached, numbered in process order, e.g. 5. Grant issued. |
| current_stage_order | Order of the latest milestone. |
| status | Open or Closed. |
| days_open_at_extract | For open estates: days open at the extract date. |

### fact_complaint

Complaints received, with channel, category, outcome and time to resolve.

| Field | Meaning |
|---|---|
| channel | How the complaint arrived. |
| outcome | Upheld, Partly upheld, Not upheld or Withdrawn; blank while unresolved. |
| days_to_resolve | Days from received to resolved. |

### fact_dq_issue

Data-quality issues: one row per record that breaks a rule. Records are flagged, never dropped.

| Field | Meaning |
|---|---|
| entity | Entity checked. |
| record_key | Id of the record that broke the rule. |
| detail | What was found. |
| detected_date | Date the pipeline found it. |

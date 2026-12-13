"""The trustee operations semantic model, as code (Direct Lake over the gold tables).

Every table, column and measure carries a description: they are the business
glossary in the place people meet it, and they are what Copilot and the
"ask the data" assistant read to understand the model. Sensitive columns
never reach gold, so they cannot reach the model.

build_model_bim(sql_server, sql_endpoint_id) returns the TMSL model (model.bim).
"""

from __future__ import annotations

S, I, D, DEC, B, DT = "string", "int64", "double", "decimal", "boolean", "dateTime"

# table -> (description, [(column, type, description, hidden)])
TABLES: dict[str, tuple[str, list[tuple[str, str, str, bool]]]] = {
    "dim_date": ("Calendar, with Australian financial years (1 July to 30 June).", [
        ("date_key", I, "Date as yyyymmdd.", True),
        ("date", DT, "Calendar date.", False),
        ("calendar_year", I, "Calendar year.", False),
        ("month_number", I, "Calendar month number, 1-12.", True),
        ("month_name", S, "Short month name.", False),
        ("year_month", S, "Year and month, yyyy-mm.", False),
        ("financial_year", S, "Australian financial year, e.g. FY2025-26.", False),
        ("fy_end_year", I, "Year the financial year ends in.", True),
        ("fy_quarter", S, "Quarter of the financial year (Q1 = Jul-Sep).", False),
        ("fy_month_number", I, "Month of the financial year (1 = July).", True),
        ("is_weekday", B, "True on Monday to Friday.", False),
    ]),
    "dim_office": ("Regional offices. Office names are Queensland places; offices and volumes are synthetic.", [
        ("office_code", S, "Office code.", True),
        ("office_name", S, "Office name.", False),
        ("region", S, "Region the office belongs to.", False),
    ]),
    "dim_matter_type": ("Kinds of matter: financial administration, deceased estate, trust, enduring power of attorney held, will held in safe custody.", [
        ("matter_type", S, "Matter type code.", True),
        ("matter_type_name", S, "Matter type.", False),
    ]),
    "dim_officer": ("Case officers. Includes placeholder rows for officer ids that are not in the officer list (data-quality issue UNKNOWN_OFFICER).", [
        ("officer_id", S, "Officer id.", False),
        ("office_code", S, "Officer's office code.", True),
        ("role", S, "Officer role; 'Unknown officer' for ids not in the officer list.", False),
        ("fte", D, "Full-time equivalent.", False),
    ]),
    "dim_client": ("Clients, de-identified: no names, dates of birth, addresses or contact details. Age is shown only as a band.", [
        ("client_id", S, "Client id (internal reference, not a name).", True),
        ("office_code", S, "Client's office code.", True),
        ("gender", S, "Gender as recorded: F, M or X.", False),
        ("age_band", S, "Age band at the extract date, or at death.", False),
        ("is_deceased", B, "True if the client has died.", False),
        ("is_duplicate_record", B, "True if this record duplicates another client (data-quality issue DUP_CLIENT).", False),
        ("dob_missing", B, "True if the date of birth is missing.", False),
        ("postcode_valid", B, "True if the postcode is a Queensland postcode.", False),
    ]),
    "dim_complaint_category": ("Complaint categories.", [
        ("category_code", S, "Category code.", True),
        ("category_name", S, "Complaint category.", False),
    ]),
    "dim_dq_rule": ("Data-quality rules: what each checks, its data-quality dimension and severity.", [
        ("rule_code", S, "Rule code.", False),
        ("entity", S, "What the rule checks: client, matter, transaction or matter_event.", False),
        ("dimension", S, "Data-quality dimension: completeness, validity, consistency, uniqueness, timeliness.", False),
        ("description", S, "What the rule finds.", False),
        ("severity", S, "High, Medium or Low.", False),
    ]),
    "fact_matter": ("One row per matter: a piece of work for a client, such as administering an estate.", [
        ("matter_id", S, "Matter id.", False),
        ("client_id", S, "Client id.", True),
        ("matter_type", S, "Matter type code.", True),
        ("office_code", S, "Office code.", True),
        ("officer_id", S, "Officer id.", True),
        ("status", S, "Open or Closed at the extract date (30/06/2026).", False),
        ("opened_date_key", I, "Date opened, yyyymmdd.", True),
        ("closed_date_key", I, "Date closed, yyyymmdd; blank while open.", True),
        ("days_to_close", I, "Days from opened to closed; blank while open or when the dates are inconsistent.", False),
        ("days_open_at_extract", I, "For open matters: days open at the extract date.", False),
        ("estate_gross_value", DEC, "Deceased estates: gross value of assets collected, in dollars.", False),
        ("dq_closed_before_opened", B, "Data-quality flag: closed date earlier than opened date.", True),
        ("dq_unknown_officer", B, "Data-quality flag: officer id not in the officer list.", True),
    ]),
    "fact_transaction": ("Trust account transactions: money in and out of financial administration and estate accounts.", [
        ("txn_id", S, "Transaction id.", True),
        ("matter_id", S, "Matter id.", True),
        ("matter_type", S, "Matter type code.", True),
        ("office_code", S, "Office code.", True),
        ("date_key", I, "Transaction date, yyyymmdd.", True),
        ("category", S, "What the money was for, e.g. Age pension, Aged care fees, Property sale.", False),
        ("direction", S, "IN (received) or OUT (paid).", False),
        ("amount", DEC, "Amount in dollars; negative for money paid out.", False),
        ("dq_after_death", B, "Data-quality flag: a financial administration payment dated after the client died.", False),
    ]),
    "fact_estate_milestone": ("Deceased estates: each milestone reached, from referral to closure.", [
        ("matter_id", S, "Matter id.", False),
        ("office_code", S, "Office code.", True),
        ("event_type", S, "Milestone, e.g. GRANT_ISSUED.", False),
        ("milestone_order", I, "Order of the milestone, 1 (referral) to 9 (closed).", False),
        ("date_key", I, "Date reached, yyyymmdd.", True),
        ("days_since_referral", I, "Days from referral to this milestone.", False),
        ("days_since_previous", I, "Days since the previous milestone.", False),
        ("dq_future_dated", B, "Data-quality flag: dated after the extract date.", True),
    ]),
    "fact_estate_stage": ("Deceased estates: the latest milestone each estate has reached, i.e. where it is waiting.", [
        ("matter_id", S, "Matter id.", True),
        ("office_code", S, "Office code.", True),
        ("current_stage", S, "Latest milestone reached, numbered in process order, e.g. 5. Grant issued.", False),
        ("current_stage_order", I, "Order of the latest milestone.", False),
        ("stage_reached_date_key", I, "Date the latest milestone was reached.", True),
        ("status", S, "Open or Closed.", False),
        ("days_open_at_extract", I, "For open estates: days open at the extract date.", False),
    ]),
    "fact_complaint": ("Complaints received, with channel, category, outcome and time to resolve.", [
        ("complaint_id", S, "Complaint id.", True),
        ("matter_id", S, "Matter id.", True),
        ("office_code", S, "Office code.", True),
        ("matter_type", S, "Matter type code.", True),
        ("channel", S, "How the complaint arrived.", False),
        ("category_code", S, "Category code.", True),
        ("outcome", S, "Upheld, Partly upheld, Not upheld or Withdrawn; blank while unresolved.", False),
        ("received_date_key", I, "Date received, yyyymmdd.", True),
        ("resolved_date_key", I, "Date resolved, yyyymmdd.", True),
        ("days_to_resolve", I, "Days from received to resolved.", False),
    ]),
    "fact_dq_issue": ("Data-quality issues: one row per record that breaks a rule. Records are flagged, never dropped.", [
        ("rule_code", S, "Rule broken.", True),
        ("entity", S, "Entity checked.", False),
        ("record_key", S, "Id of the record that broke the rule.", False),
        ("detail", S, "What was found.", False),
        ("detected_date", DT, "Date the pipeline found it.", False),
    ]),
}

# (from table, from column, to table, to column, active)
RELATIONSHIPS = [
    ("fact_matter", "opened_date_key", "dim_date", "date_key", True),
    ("fact_matter", "closed_date_key", "dim_date", "date_key", False),
    ("fact_matter", "office_code", "dim_office", "office_code", True),
    ("fact_matter", "matter_type", "dim_matter_type", "matter_type", True),
    ("fact_matter", "officer_id", "dim_officer", "officer_id", True),
    ("fact_matter", "client_id", "dim_client", "client_id", True),
    ("fact_transaction", "date_key", "dim_date", "date_key", True),
    ("fact_transaction", "office_code", "dim_office", "office_code", True),
    ("fact_transaction", "matter_type", "dim_matter_type", "matter_type", True),
    ("fact_estate_milestone", "date_key", "dim_date", "date_key", True),
    ("fact_estate_milestone", "office_code", "dim_office", "office_code", True),
    ("fact_estate_stage", "office_code", "dim_office", "office_code", True),
    ("fact_complaint", "received_date_key", "dim_date", "date_key", True),
    ("fact_complaint", "resolved_date_key", "dim_date", "date_key", False),
    ("fact_complaint", "office_code", "dim_office", "office_code", True),
    ("fact_complaint", "matter_type", "dim_matter_type", "matter_type", True),
    ("fact_complaint", "category_code", "dim_complaint_category", "category_code", True),
    ("fact_dq_issue", "rule_code", "dim_dq_rule", "rule_code", True),
]

# Small-cell suppression, in the model so every consumer inherits it: the report,
# Copilot, the data agent and the query API. A base measure over records about
# people returns blank when it rests on 1 to 4 records. Derived measures (open
# matters, rates, shares) are built on these and inherit it in their own filter
# context. Data-quality issue counts describe records, not people, and are exempt.
MIN_CELL = 5


def suppress(expr: str, support: str) -> str:
    return f"VAR __n = {support} RETURN IF ( __n > 0 && __n < {MIN_CELL}, BLANK (), {expr} )"


# table -> [(measure, DAX, format, description, display folder)]
MEASURES: dict[str, list[tuple[str, str, str, str, str]]] = {
    "fact_matter": [
        ("Matters", suppress("__n", "COUNTROWS ( fact_matter )"), "#,0",
         "Number of matters. Blank where fewer than 5.", "Matters"),
        ("Open matters", 'CALCULATE ( [Matters], fact_matter[status] = "Open" )', "#,0",
         "Matters open at the extract date (30/06/2026).", "Matters"),
        ("Matters opened", "[Matters]", "#,0",
         "Matters opened in the period (by opened date).", "Matters"),
        ("Matters closed", "CALCULATE ( [Matters], USERELATIONSHIP ( fact_matter[closed_date_key], dim_date[date_key] ), NOT ISBLANK ( fact_matter[closed_date_key] ) )",
         "#,0", "Matters closed in the period (by closed date).", "Matters"),
        ("Median days to close", suppress("MEDIAN ( fact_matter[days_to_close] )", "COUNT ( fact_matter[days_to_close] )"), "#,0",
         "Median days from opened to closed, for closed matters with consistent dates.", "Matters"),
        ("Open estates over 12 months",
         'CALCULATE ( [Open matters], fact_matter[matter_type] = "EST", fact_matter[days_open_at_extract] > 365 )', "#,0",
         "Deceased estates still open more than 365 days after referral.", "Estates"),
        ("Share of open estates over 12 months",
         'DIVIDE ( [Open estates over 12 months], CALCULATE ( [Open matters], fact_matter[matter_type] = "EST" ) )', "0.0%",
         "Open estates over 12 months as a share of all open estates.", "Estates"),
        # Office filters reach fact_matter, not dim_officer, so the FTE is taken
        # from the officers of the offices in the current filter.
        ("Open matters per officer FTE",
         "DIVIDE ( [Open matters], CALCULATE ( SUM ( dim_officer[fte] ), TREATAS ( VALUES ( dim_office[office_code] ), dim_officer[office_code] ) ) )",
         "#,0.0", "Open matters for each full-time-equivalent officer in the same offices.", "Matters"),
        ("Estate gross value", suppress("SUM ( fact_matter[estate_gross_value] )", "COUNT ( fact_matter[estate_gross_value] )"), "$#,0",
         "Gross value of assets collected for deceased estates.", "Estates"),
        ("Matters with an unknown officer", "CALCULATE ( [Matters], fact_matter[dq_unknown_officer] )", "#,0",
         "Matters whose officer id is not in the officer list.", "Data quality"),
    ],
    "fact_transaction": [
        ("Money in", "CALCULATE ( " + suppress("SUM ( fact_transaction[amount] )", "COUNTROWS ( fact_transaction )") + ', fact_transaction[direction] = "IN" )', "$#,0",
         "Money received into client accounts.", "Money"),
        ("Money out", "CALCULATE ( " + suppress("- SUM ( fact_transaction[amount] )", "COUNTROWS ( fact_transaction )") + ', fact_transaction[direction] = "OUT" )', "$#,0",
         "Money paid out of client accounts (shown positive).", "Money"),
        ("Net flow", "[Money in] - [Money out]", "$#,0", "Money in less money out.", "Money"),
        ("Transactions", suppress("__n", "COUNTROWS ( fact_transaction )"), "#,0",
         "Number of transactions. Blank where fewer than 5.", "Money"),
        ("Payments after death", "CALCULATE ( [Transactions], fact_transaction[dq_after_death] )", "#,0",
         "Financial administration payments dated after the client died: direct debits that should have been stopped.", "Data quality"),
        ("Value paid after death", "CALCULATE ( [Money out], fact_transaction[dq_after_death] )", "$#,0",
         "Value of payments dated after the client died.", "Data quality"),
    ],
    "fact_estate_stage": [
        ("Open estates at stage", "CALCULATE ( " + suppress("__n", "COUNTROWS ( fact_estate_stage )") + ', fact_estate_stage[status] = "Open" )', "#,0",
         "Open deceased estates whose latest milestone is this stage: where the work is waiting.", "Estates"),
        ("Median days open at stage", "CALCULATE ( " + suppress("MEDIAN ( fact_estate_stage[days_open_at_extract] )", "COUNT ( fact_estate_stage[days_open_at_extract] )") + ', fact_estate_stage[status] = "Open" )',
         "#,0", "Median days open, for open estates at this stage.", "Estates"),
    ],
    "fact_estate_milestone": [
        ("Median days referral to grant",
         "CALCULATE ( " + suppress("MEDIAN ( fact_estate_milestone[days_since_referral] )", "COUNT ( fact_estate_milestone[days_since_referral] )") + ', fact_estate_milestone[event_type] = "GRANT_ISSUED", NOT fact_estate_milestone[dq_future_dated] )',
         "#,0", "Median days from referral to the grant being issued.", "Estates"),
        ("Median days on step",
         "CALCULATE ( " + suppress("MEDIAN ( fact_estate_milestone[days_since_previous] )", "COUNT ( fact_estate_milestone[days_since_previous] )") + ", NOT fact_estate_milestone[dq_future_dated] )",
         "#,0", "Median days between a milestone and the one before it.", "Estates"),
    ],
    "fact_complaint": [
        ("Complaints", suppress("__n", "COUNTROWS ( fact_complaint )"), "#,0",
         "Complaints received. Blank where fewer than 5.", "Complaints"),
        ("Complaints per 1,000 matters", "DIVIDE ( [Complaints], [Matters] ) * 1000", "#,0.0",
         "Complaints for every 1,000 matters.", "Complaints"),
        ("Median days to resolve", suppress("MEDIAN ( fact_complaint[days_to_resolve] )", "COUNT ( fact_complaint[days_to_resolve] )"), "#,0",
         "Median days from received to resolved.", "Complaints"),
        ("Unresolved complaints", "CALCULATE ( [Complaints], ISBLANK ( fact_complaint[resolved_date_key] ) )", "#,0",
         "Complaints not resolved at the extract date.", "Complaints"),
        ("Upheld rate",
         'DIVIDE ( CALCULATE ( [Complaints], fact_complaint[outcome] IN { "Upheld", "Partly upheld" } ), CALCULATE ( [Complaints], NOT ISBLANK ( fact_complaint[outcome] ) ) )',
         "0.0%", "Share of resolved complaints upheld in full or in part.", "Complaints"),
    ],
    "fact_dq_issue": [
        ("Data-quality issues", "COUNTROWS ( fact_dq_issue )", "#,0", "Records that break a data-quality rule.", "Data quality"),
        ("Records checked",
         'SWITCH ( SELECTEDVALUE ( dim_dq_rule[entity] ), "client", COUNTROWS ( ALLNOBLANKROW ( dim_client ) ), "matter", COUNTROWS ( ALLNOBLANKROW ( fact_matter ) ), "transaction", COUNTROWS ( ALLNOBLANKROW ( fact_transaction ) ), "matter_event", COUNTROWS ( ALLNOBLANKROW ( fact_estate_milestone ) ) )',
         "#,0", "Records the rule checks (for one rule at a time).", "Data quality"),
        ("Pass rate", "IF ( NOT ISBLANK ( [Records checked] ), 1 - DIVIDE ( [Data-quality issues], [Records checked] ) )", "0.000%",
         "Share of records that pass the rule.", "Data quality"),
    ],
}


def build_model_bim(sql_server: str, sql_endpoint_id: str) -> dict:
    tables = []
    for tname, (tdesc, cols) in TABLES.items():
        t = {
            "name": tname,
            "description": tdesc,
            "columns": [dict({"name": c, "dataType": typ, "sourceColumn": c, "description": desc,
                              "summarizeBy": "none"}, **({"isHidden": True} if hidden else {}))
                        for c, typ, desc, hidden in cols],
            "partitions": [{"name": tname, "mode": "directLake",
                            "source": {"type": "entity", "entityName": tname, "expressionSource": "DatabaseQuery",
                                       "schemaName": "dbo"}}],
        }
        if tname in MEASURES:
            t["measures"] = [{"name": n, "expression": e, "formatString": fmt, "description": d, "displayFolder": folder}
                             for n, e, fmt, d, folder in MEASURES[tname]]
        if tname == "dim_date":
            t["dataCategory"] = "Time"
            for c in t["columns"]:
                if c["name"] == "date":
                    c["isKey"] = True
                if c["name"] == "month_name":
                    c["sortByColumn"] = "month_number"
        tables.append(t)
    rels = [{"name": f"{ft}_{fc}_{tt}", "fromTable": ft, "fromColumn": fc, "toTable": tt, "toColumn": tc,
             **({} if active else {"isActive": False})}
            for ft, fc, tt, tc, active in RELATIONSHIPS]
    return {
        "compatibilityLevel": 1604,
        "model": {
            "culture": "en-AU",
            "defaultPowerBIDataSourceVersion": "powerBI_V3",
            "description": "Trustee operations (synthetic data): matters, estates, client money, complaints and data quality. "
                           "Extract date 30/06/2026. Built for a job-application portfolio demo; not affiliated with QPT.",
            "tables": tables,
            "relationships": rels,
            "expressions": [{
                "name": "DatabaseQuery", "kind": "m",
                "expression": f'let\n    database = Sql.Database("{sql_server}", "{sql_endpoint_id}")\nin\n    database',
            }],
            "annotations": [{"name": "PBI_QueryOrder", "value": "[\"DatabaseQuery\"]"}],
        },
    }

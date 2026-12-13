"""The trustee operations report, as code (PBIR: one JSON file per page and visual).

build_report_parts(model_id, workspace_name, model_name) returns the definition
parts for the Fabric Reports API. Every number on a page is a measure from
the semantic model, so the report, Copilot and "ask the data" agree.
"""

from __future__ import annotations

import base64
import json

SCHEMA = "https://developer.microsoft.com/json-schemas/fabric/item/report/definition"
INDIGO, TEAL, RED, ORANGE, SLATE = "#2E3A8C", "#0B7A75", "#B42318", "#C4590B", "#4A5A6B"


def measure(table: str, name: str) -> dict:
    return {"field": {"Measure": {"Expression": {"SourceRef": {"Entity": table}}, "Property": name}},
            "queryRef": f"{table}.{name}", "nativeQueryRef": name}


def column(table: str, name: str, label: str | None = None) -> dict:
    c = {"field": {"Column": {"Expression": {"SourceRef": {"Entity": table}}, "Property": name}},
         "queryRef": f"{table}.{name}", "nativeQueryRef": name}
    if label:
        c["displayName"] = label
    return c


def not_blank_filter(table: str, col: str) -> dict:
    """Visual filter: hide the blank member of table[col]."""
    return {"filters": [{"name": f"nb_{col}", "type": "Advanced",
                         "field": {"Column": {"Expression": {"SourceRef": {"Entity": table}}, "Property": col}},
                         "filter": {"Version": 2, "From": [{"Name": "t", "Entity": table, "Type": 0}],
                                    "Where": [{"Condition": {"Not": {"Expression": {"Comparison": {"ComparisonKind": 0,
                                        "Left": {"Column": {"Expression": {"SourceRef": {"Source": "t"}}, "Property": col}},
                                        "Right": {"Literal": {"Value": "null"}}}}}}}]}}]}


def min_value_filter(table: str, col: str, value: int) -> dict:
    """Visual filter: table[col] >= value."""
    return {"filters": [{"name": f"min_{col}", "type": "Advanced",
                         "field": {"Column": {"Expression": {"SourceRef": {"Entity": table}}, "Property": col}},
                         "filter": {"Version": 2, "From": [{"Name": "t", "Entity": table, "Type": 0}],
                                    "Where": [{"Condition": {"Comparison": {"ComparisonKind": 2,
                                        "Left": {"Column": {"Expression": {"SourceRef": {"Source": "t"}}, "Property": col}},
                                        "Right": {"Literal": {"Value": f"{value}L"}}}}}]}}]}


def lit(v: str) -> dict:
    return {"expr": {"Literal": {"Value": v}}}


def title(text: str) -> dict:
    return {"title": [{"properties": {"show": lit("true"), "text": lit(f"'{text}'")}}]}


def visual(name, vtype, x, y, w, h, roles: dict, heading: str | None = None, sort: dict | None = None, extra=None,
           filters: dict | None = None):
    v = {"visualType": vtype,
         "query": {"queryState": {role: {"projections": projs} for role, projs in roles.items()}},
         "drillFilterOtherVisuals": True}
    if sort:
        v["query"]["sortDefinition"] = sort
    if heading:
        v["visualContainerObjects"] = title(heading)
    if extra:
        v.update(extra)
    out = {"$schema": f"{SCHEMA}/visualContainer/1.3.0/schema.json", "name": name,
           "position": {"x": x, "y": y, "z": 0, "width": w, "height": h}, "visual": v}
    if filters:
        out["filterConfig"] = filters
    return out


def textbox(name, x, y, w, h, text, size="11pt", bold=False):
    return {"$schema": f"{SCHEMA}/visualContainer/1.3.0/schema.json", "name": name,
            "position": {"x": x, "y": y, "z": 0, "width": w, "height": h},
            "visual": {"visualType": "textbox", "objects": {"general": [{"properties": {"paragraphs": [{
                "textRuns": [{"value": text, "textStyle": {"fontSize": size, **({"fontWeight": "bold"} if bold else {})}}]}]}}]}}}


def card(name, x, y, table, m, heading):
    return visual(name, "card", x, y, 290, 110, {"Values": [measure(table, m)]}, heading,
                  extra={"objects": {"categoryLabels": [{"properties": {"show": lit("false")}}]}})


def sort_desc(table, m):
    return {"sort": [{"field": {"Measure": {"Expression": {"SourceRef": {"Entity": table}}, "Property": m}},
                      "direction": "Descending"}]}


def sort_col(table, c):
    return {"sort": [{"field": {"Column": {"Expression": {"SourceRef": {"Entity": table}}, "Property": c}},
                      "direction": "Ascending"}]}


FOOT = "Synthetic data, extract date 30/06/2026. A portfolio demo for a job application; not affiliated with QPT."


def page_header(prefix, heading, sub):
    return [textbox(f"{prefix}h", 20, 10, 1240, 40, heading, "18pt", True),
            textbox(f"{prefix}s", 20, 48, 1240, 28, sub, "10pt"),
            textbox(f"{prefix}f", 20, 690, 1240, 24, FOOT, "8pt")]


PAGES = [
    ("overview", "Overview", page_header("o", "Trustee operations overview",
        "Open work, estate backlog, complaints and data quality at the extract date. Filter by region.") + [
        visual("oslicer", "slicer", 1010, 86, 250, 110, {"Values": [column("dim_office", "region")]}, "Region",
               filters=not_blank_filter("dim_office", "region")),
        card("oc1", 20, 86, "fact_matter", "Open matters", "Open matters"),
        card("oc2", 320, 86, "fact_matter", "Share of open estates over 12 months", "Open estates over 12 months"),
        card("oc3", 620, 86, "fact_complaint", "Complaints per 1,000 matters", "Complaints per 1,000 matters"),
        visual("ob1", "clusteredBarChart", 20, 210, 610, 470,
               {"Category": [column("dim_matter_type", "matter_type_name")], "Y": [measure("fact_matter", "Open matters")]},
               "Open matters by type", sort_desc("fact_matter", "Open matters")),
        visual("ob2", "clusteredColumnChart", 650, 210, 610, 470,
               {"Category": [column("dim_date", "financial_year")], "Y": [measure("fact_matter", "Matters opened"),
                                                                         measure("fact_matter", "Matters closed")]},
               "Matters opened and closed by financial year (reporting years)", sort_col("dim_date", "financial_year"),
               filters=min_value_filter("dim_date", "fy_end_year", 2024)),
    ]),
    ("estates", "Estates", page_header("e", "Deceased estates: where the work waits",
        "Open estates by the latest milestone reached, and time from referral to grant by office.") + [
        card("ec1", 20, 86, "fact_estate_milestone", "Median days referral to grant", "Median days, referral to grant"),
        card("ec2", 320, 86, "fact_matter", "Open estates over 12 months", "Open estates over 12 months"),
        visual("eb1", "clusteredBarChart", 20, 210, 610, 470,
               {"Category": [column("fact_estate_stage", "current_stage")],
                "Y": [measure("fact_estate_stage", "Open estates at stage")]},
               "Open estates by current stage (in process order)", sort_col("fact_estate_stage", "current_stage")),
        visual("eb2", "clusteredBarChart", 650, 86, 610, 594,
               {"Category": [column("dim_office", "office_name")],
                "Y": [measure("fact_estate_milestone", "Median days referral to grant")]},
               "Median days from referral to grant, by office",
               sort_desc("fact_estate_milestone", "Median days referral to grant")),
    ]),
    ("money", "Client money", page_header("m", "Client money",
        "Money received and paid out of client accounts, and payments that should have stopped.") + [
        card("mc1", 20, 86, "fact_transaction", "Money in", "Money in"),
        card("mc2", 320, 86, "fact_transaction", "Money out", "Money out"),
        card("mc3", 620, 86, "fact_transaction", "Payments after death", "Payments after the client died"),
        card("mc4", 920, 86, "fact_transaction", "Value paid after death", "Value paid after death"),
        visual("mb1", "clusteredColumnChart", 20, 210, 610, 470,
               {"Category": [column("dim_date", "financial_year")],
                "Y": [measure("fact_transaction", "Money in"), measure("fact_transaction", "Money out")]},
               "Money in and out by financial year", sort_col("dim_date", "financial_year")),
        visual("mb2", "clusteredBarChart", 650, 210, 610, 470,
               {"Category": [column("fact_transaction", "category")], "Y": [measure("fact_transaction", "Money out")]},
               "Money out by purpose", sort_desc("fact_transaction", "Money out")),
    ]),
    ("complaints", "Complaints", page_header("c", "Complaints",
        "Complaint rate by office and category, outcomes and time to resolve.") + [
        card("cc1", 20, 86, "fact_complaint", "Complaints", "Complaints"),
        card("cc2", 320, 86, "fact_complaint", "Upheld rate", "Upheld in full or part"),
        card("cc3", 620, 86, "fact_complaint", "Median days to resolve", "Median days to resolve"),
        card("cc4", 920, 86, "fact_complaint", "Unresolved complaints", "Unresolved at extract date"),
        visual("cb1", "clusteredBarChart", 20, 210, 610, 470,
               {"Category": [column("dim_office", "office_name")],
                "Y": [measure("fact_complaint", "Complaints per 1,000 matters")]},
               "Complaints per 1,000 matters, by office", sort_desc("fact_complaint", "Complaints per 1,000 matters")),
        visual("cb2", "clusteredBarChart", 650, 210, 610, 470,
               {"Category": [column("dim_complaint_category", "category_name")],
                "Y": [measure("fact_complaint", "Complaints")]},
               "Complaints by category", sort_desc("fact_complaint", "Complaints")),
    ]),
    ("quality", "Data quality", page_header("q", "Data quality",
        "Every rule, how many records it checks and how many fail. Failing records are flagged, never dropped.") + [
        card("qc1", 20, 86, "fact_dq_issue", "Data-quality issues", "Records with an issue"),
        visual("qt1", "tableEx", 20, 210, 1240, 470, {"Values": [
            column("dim_dq_rule", "rule_code", "Rule"), column("dim_dq_rule", "description", "What it finds"),
            column("dim_dq_rule", "dimension", "Dimension"), column("dim_dq_rule", "severity", "Severity"),
            measure("fact_dq_issue", "Records checked"), measure("fact_dq_issue", "Data-quality issues"),
            measure("fact_dq_issue", "Pass rate")]}, "Rules and results"),
    ]),
]


def _part(path: str, obj) -> dict:
    return {"path": path, "payload": base64.b64encode(json.dumps(obj, indent=1).encode()).decode(),
            "payloadType": "InlineBase64"}


def build_report_parts(model_id: str) -> list[dict]:
    parts = [
        _part("definition.pbir", {"version": "4.0", "datasetReference": {"byConnection": {
            "connectionString": None, "pbiServiceModelId": None,
            "pbiModelVirtualServerName": "sobe_wowvirtualserver", "pbiModelDatabaseName": model_id,
            "name": "EntityDataSource", "connectionType": "pbiServiceXmlaStyleLive"}}}),
        _part("definition/version.json", {"$schema": f"{SCHEMA}/versionMetadata/1.0.0/schema.json", "version": "2.0.0"}),
        _part("definition/report.json", {"$schema": f"{SCHEMA}/report/1.2.0/schema.json",
                                         "themeCollection": {}, "layoutOptimization": "None"}),
        _part("definition/pages/pages.json", {"$schema": f"{SCHEMA}/pagesMetadata/1.0.0/schema.json",
                                              "pageOrder": [p[0] for p in PAGES], "activePageName": PAGES[0][0]}),
    ]
    for pid, pname, visuals in PAGES:
        parts.append(_part(f"definition/pages/{pid}/page.json", {
            "$schema": f"{SCHEMA}/page/2.0.0/schema.json", "name": pid, "displayName": pname,
            "displayOption": "FitToPage", "height": 720, "width": 1280}))
        for v in visuals:
            parts.append(_part(f"definition/pages/{pid}/visuals/{v['name']}/visual.json", v))
    return parts

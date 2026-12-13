"""Check small-cell suppression in the deployed semantic model.

    python3 scripts/check_suppression.py

For each suppressed measure, query it across a fine grouping next to the raw
number of records under each cell (computed here, not by the measure). Every
cell resting on 1 to 4 records must be blank; derived measures (open matters,
rates, shares) are checked the same way. Totals must equal the unsuppressed
totals. Exits 1 on any failure.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from assistant.ask_data import run_dax  # noqa: E402

OFFICE, FY = "dim_office[office_name]", "dim_date[financial_year]"
# (measure, group-by columns, raw support: records under the cell, computed without the measure)
CHECKS = [
    ("Complaints", [OFFICE, "dim_complaint_category[category_name]", "fact_complaint[channel]"], "COUNTROWS ( fact_complaint )"),
    ("Median days to resolve", [OFFICE, "dim_complaint_category[category_name]"], "COUNT ( fact_complaint[days_to_resolve] )"),
    ("Complaints per 1,000 matters", [OFFICE, "dim_complaint_category[category_name]", FY], "COUNTROWS ( fact_complaint )"),
    ("Upheld rate", [OFFICE, "dim_complaint_category[category_name]"],
     'CALCULATE ( COUNTROWS ( fact_complaint ), fact_complaint[outcome] IN { "Upheld", "Partly upheld" } )'),
    ("Matters", [OFFICE, "dim_matter_type[matter_type_name]", "dim_client[age_band]", "dim_client[gender]"], "COUNTROWS ( fact_matter )"),
    ("Open matters", [OFFICE, "dim_matter_type[matter_type_name]", "dim_client[age_band]"],
     'CALCULATE ( COUNTROWS ( fact_matter ), fact_matter[status] = "Open" )'),
    ("Median days to close", [OFFICE, "dim_matter_type[matter_type_name]", FY], "COUNT ( fact_matter[days_to_close] )"),
    ("Estate gross value", [OFFICE, "dim_date[year_month]", "dim_client[age_band]"], "COUNT ( fact_matter[estate_gross_value] )"),
    ("Transactions", [OFFICE, "fact_transaction[category]", "dim_date[year_month]"], "COUNTROWS ( fact_transaction )"),
    ("Money out", [OFFICE, "fact_transaction[category]", "dim_date[year_month]"],
     'CALCULATE ( COUNTROWS ( fact_transaction ), fact_transaction[direction] = "OUT" )'),
    ("Payments after death", [OFFICE], "CALCULATE ( COUNTROWS ( fact_transaction ), fact_transaction[dq_after_death] )"),
    ("Open estates at stage", [OFFICE, "fact_estate_stage[current_stage]"],
     'CALCULATE ( COUNTROWS ( fact_estate_stage ), fact_estate_stage[status] = "Open" )'),
    ("Median days referral to grant", [OFFICE, FY],
     'CALCULATE ( COUNT ( fact_estate_milestone[days_since_referral] ), fact_estate_milestone[event_type] = "GRANT_ISSUED", NOT fact_estate_milestone[dq_future_dated] )'),
]
TOTALS = [("Matters", "COUNTROWS ( fact_matter )"), ("Complaints", "COUNTROWS ( fact_complaint )"),
          ("Transactions", "COUNTROWS ( fact_transaction )")]


def main():
    failed = False
    for measure, cols, support in CHECKS:
        rows = run_dax(f'EVALUATE SUMMARIZECOLUMNS ( {", ".join(cols)}, "m", [{measure}], "n", {support} )')
        small = [r for r in rows if r["[n]"] is not None and 0 < r["[n]"] < 5]
        leaked = [r for r in small if r["[m]"] is not None]
        failed |= bool(leaked)
        print(f"{'FAIL' if leaked else 'PASS'} {measure:30} {len(rows):6} cells, {len(small):5} on 1-4 records, "
              f"{len(leaked)} shown")
        for r in leaked[:3]:
            print("      ", r)
    for measure, raw in TOTALS:
        r = run_dax(f'EVALUATE ROW ( "m", [{measure}], "raw", {raw} )')[0]
        ok = r["[m]"] == r["[raw]"]
        failed |= not ok
        print(f"{'PASS' if ok else 'FAIL'} total {measure:24} {r['[m]']} = {r['[raw]']}")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()

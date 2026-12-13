# %% Gold: the star schema the semantic model reads (Direct Lake).
# No personal details: no names, dates of birth, addresses or contact details,
# only age bands. Data-quality flags travel with the facts, so a measure can
# leave out what it cannot trust and say how much it left out.
import json, os
from datetime import datetime, timezone
import duckdb
from deltalake import DeltaTable, write_deltalake

AS_AT = "2026-06-30"
RUN_AT = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
con = duckdb.connect()
for t in ["office", "matter_type", "complaint_category", "officer", "client", "matter", "matter_event",
          "transaction", "complaint", "dq_rule", "dq_issue"]:
    con.register(f"s_{t}", DeltaTable(table_uri(f"silver_{t}"), storage_options=storage()).to_pyarrow_dataset())
report = {"notebook": "03_gold", "run_at": RUN_AT, "tables": {}}


def save(name, sql):
    arrow = con.sql(sql).arrow()
    write_deltalake(table_uri(name), arrow, mode="overwrite", schema_mode="overwrite", engine="rust",
                    storage_options=storage())
    con.register(name, arrow)
    report["tables"][name] = arrow.num_rows
    print(name, arrow.num_rows)

# %% Dimensions
# Australian financial year (1 July - 30 June).
save("dim_date", """
    SELECT CAST(strftime(d, '%Y%m%d') AS INTEGER) AS date_key, CAST(d AS DATE) AS date,
           year(d) AS calendar_year, month(d) AS month_number, strftime(d, '%b') AS month_name,
           strftime(d, '%Y-%m') AS year_month,
           CASE WHEN month(d) >= 7 THEN year(d) + 1 ELSE year(d) END AS fy_end_year,
           'FY' || CAST(CASE WHEN month(d) >= 7 THEN year(d) ELSE year(d) - 1 END AS VARCHAR) || '-'
               || right(CAST(CASE WHEN month(d) >= 7 THEN year(d) + 1 ELSE year(d) END AS VARCHAR), 2) AS financial_year,
           'Q' || CAST(((month(d) + 5) % 12) // 3 + 1 AS VARCHAR) AS fy_quarter,
           CASE WHEN month(d) >= 7 THEN month(d) - 6 ELSE month(d) + 6 END AS fy_month_number,
           dayofweek(d) NOT IN (0, 6) AS is_weekday
    FROM range(DATE '2008-07-01', DATE '2028-07-01', INTERVAL 1 DAY) AS r(d)""")

save("dim_office", "SELECT office_code, office_name, region FROM s_office")
save("dim_matter_type", "SELECT matter_type, matter_type_name FROM s_matter_type")
save("dim_complaint_category", "SELECT category_code, category_name FROM s_complaint_category")
save("dim_officer", """
    SELECT officer_id, office_code, role, fte FROM s_officer
    UNION ALL
    SELECT officer_id, min(office_code), 'Unknown officer', 0.0
    FROM s_matter WHERE NOT officer_known GROUP BY officer_id""")
save("dim_client", """
    SELECT client_id, office_code, gender,
           CASE WHEN age_years IS NULL THEN 'Unknown'
                WHEN age_years < 18 THEN 'Under 18' WHEN age_years < 35 THEN '18-34'
                WHEN age_years < 50 THEN '35-49' WHEN age_years < 65 THEN '50-64'
                WHEN age_years < 80 THEN '65-79' ELSE '80 and over' END AS age_band,
           date_of_death IS NOT NULL AS is_deceased,
           duplicate_of IS NOT NULL AS is_duplicate_record,
           dob_missing, postcode_valid
    FROM s_client""")
save("dim_dq_rule", "SELECT rule_code, entity, dimension, description, severity FROM s_dq_rule")

# %% Facts
save("fact_matter", f"""
    WITH est AS (
        SELECT matter_id, sum(amount_cents) FILTER (WHERE direction = 'IN') AS gross_cents
        FROM s_transaction GROUP BY 1)
    SELECT m.matter_id, m.client_id, m.matter_type, m.office_code, m.officer_id, m.status,
           CAST(strftime(m.opened_date, '%Y%m%d') AS INTEGER) AS opened_date_key,
           CAST(strftime(m.closed_date, '%Y%m%d') AS INTEGER) AS closed_date_key,
           CASE WHEN m.closed_date >= m.opened_date THEN date_diff('day', m.opened_date, m.closed_date) END AS days_to_close,
           CASE WHEN m.status = 'Open' THEN date_diff('day', m.opened_date, DATE '{AS_AT}') END AS days_open_at_extract,
           CAST(coalesce(e.gross_cents, 0) AS DECIMAL(18, 2)) / 100 AS estate_gross_value,
           m.closed_date < m.opened_date AS dq_closed_before_opened,
           NOT m.officer_known AS dq_unknown_officer
    FROM s_matter m LEFT JOIN est e ON e.matter_id = m.matter_id AND m.matter_type = 'EST'""")

save("fact_transaction", """
    SELECT t.txn_id, t.matter_id, m.matter_type, m.office_code,
           CAST(strftime(t.txn_date, '%Y%m%d') AS INTEGER) AS date_key,
           t.category, t.direction, CAST(t.amount_cents AS DECIMAL(18, 2)) / 100 AS amount,
           t.txn_id IN (SELECT record_key FROM s_dq_issue WHERE rule_code = 'TXN_AFTER_DEATH') AS dq_after_death
    FROM s_transaction t JOIN s_matter m USING (matter_id)""")

save("fact_estate_milestone", f"""
    WITH e AS (
        SELECT matter_id, event_type, event_date,
               min(event_date) FILTER (WHERE event_type = 'REFERRAL') OVER (PARTITION BY matter_id) AS referral_date,
               lag(event_date) OVER (PARTITION BY matter_id ORDER BY event_date, event_type) AS previous_date
        FROM s_matter_event)
    SELECT e.matter_id, m.office_code, e.event_type,
           CASE event_type WHEN 'REFERRAL' THEN 1 WHEN 'DEATH_CERT_RECEIVED' THEN 2 WHEN 'ASSETS_IDENTIFIED' THEN 3
                WHEN 'GRANT_APPLIED' THEN 4 WHEN 'GRANT_ISSUED' THEN 5 WHEN 'ASSETS_COLLECTED' THEN 6
                WHEN 'LIABILITIES_PAID' THEN 7 WHEN 'DISTRIBUTION' THEN 8 WHEN 'CLOSED' THEN 9 END AS milestone_order,
           CAST(strftime(event_date, '%Y%m%d') AS INTEGER) AS date_key,
           date_diff('day', referral_date, event_date) AS days_since_referral,
           date_diff('day', previous_date, event_date) AS days_since_previous,
           event_date > DATE '{AS_AT}' AS dq_future_dated
    FROM e JOIN s_matter m USING (matter_id)""")

# Where each open estate is waiting: its latest milestone reached.
save("fact_estate_stage", """
    SELECT s.matter_id, s.office_code,
           CAST(s.milestone_order AS VARCHAR) || '. ' || CASE s.event_type
               WHEN 'REFERRAL' THEN 'Referral received' WHEN 'DEATH_CERT_RECEIVED' THEN 'Death certificate received'
               WHEN 'ASSETS_IDENTIFIED' THEN 'Assets identified' WHEN 'GRANT_APPLIED' THEN 'Grant applied for'
               WHEN 'GRANT_ISSUED' THEN 'Grant issued' WHEN 'ASSETS_COLLECTED' THEN 'Assets collected'
               WHEN 'LIABILITIES_PAID' THEN 'Liabilities paid' WHEN 'DISTRIBUTION' THEN 'Distributed'
               WHEN 'CLOSED' THEN 'Closed' END AS current_stage,
           s.milestone_order AS current_stage_order,
           s.date_key AS stage_reached_date_key, m.status, m.days_open_at_extract
    FROM fact_estate_milestone s JOIN fact_matter m USING (matter_id)
    WHERE NOT s.dq_future_dated
    QUALIFY row_number() OVER (PARTITION BY matter_id ORDER BY milestone_order DESC) = 1""")

save("fact_complaint", """
    SELECT complaint_id, c.matter_id, m.office_code, m.matter_type, c.channel, c.category_code, c.outcome,
           CAST(strftime(c.received_date, '%Y%m%d') AS INTEGER) AS received_date_key,
           CAST(strftime(c.resolved_date, '%Y%m%d') AS INTEGER) AS resolved_date_key,
           date_diff('day', c.received_date, c.resolved_date) AS days_to_resolve
    FROM s_complaint c JOIN s_matter m USING (matter_id)""")

save("fact_dq_issue", """
    SELECT rule_code, entity, record_key, detail, CAST(detected_at AS DATE) AS detected_date FROM s_dq_issue""")

# %% Run report
os.makedirs("/lakehouse/default/Files/_runs", exist_ok=True)
json.dump(report, open("/lakehouse/default/Files/_runs/03_gold.json", "w"), indent=1)

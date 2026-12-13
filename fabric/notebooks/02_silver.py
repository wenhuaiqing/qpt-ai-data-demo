# %% Silver: typed, standardised, and checked. Hold, never guess.
# Every data-quality rule writes one row per affected record to silver_dq_issue.
# No record is dropped and no value is invented: a record that breaks a rule is
# flagged, and gold decides what each flag means for each measure.
# Personal details (name, date of birth, contact) go to silver_client_pii only,
# classified OFFICIAL:Sensitive; nothing downstream reads that table.
import json, os, time
from datetime import datetime, timezone
import duckdb
from deltalake import DeltaTable, write_deltalake

TABLES = "/lakehouse/default/Tables"
AS_AT = "2026-06-30"  # extract date: the source system's snapshot
RUN_AT = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
con = duckdb.connect()
for t in ["clients", "matters", "matter_events", "transactions", "complaints", "officers",
          "offices", "matter_types", "complaint_categories"]:
    con.register(f"b_{t}", DeltaTable(table_uri(f"bronze_{t}"), storage_options=storage()).to_pyarrow_dataset())
report = {"notebook": "02_silver", "run_at": RUN_AT, "as_at": AS_AT, "tables": {}, "rules": {}}


def save(name, sql):
    arrow = con.sql(sql).arrow()
    write_deltalake(table_uri(name), arrow, mode="overwrite", schema_mode="overwrite", engine="rust", storage_options=storage())
    con.register(name, arrow)
    report["tables"][name] = arrow.num_rows
    print(name, arrow.num_rows)

# %% Typed reference tables
save("silver_office", "SELECT office_code, office_name, region FROM b_offices")
save("silver_matter_type", "SELECT matter_type, matter_type_name FROM b_matter_types")
save("silver_complaint_category", "SELECT category_code, category_name FROM b_complaint_categories")
save("silver_officer", """
    SELECT officer_id, office_code, role, CAST(fte_tenths AS INTEGER) / 10.0 AS fte FROM b_officers""")

# %% Clients: standardise, split personal details out, find duplicates
save("silver_client_pii", """
    SELECT client_id,
           trim(regexp_replace(given_name, '\\s+', ' ', 'g'))  AS given_name,
           trim(regexp_replace(family_name, '\\s+', ' ', 'g')) AS family_name,
           TRY_CAST(nullif(date_of_birth, '') AS DATE) AS date_of_birth,
           street_address, postcode, phone, email
    FROM b_clients""")

# Duplicate match: same normalised name, date of birth and street address.
# The earliest client id survives; later ones point to it.
save("silver_client_match", """
    WITH k AS (
        SELECT client_id,
               lower(given_name) || '|' || lower(family_name) || '|' || date_of_birth || '|' || lower(street_address) AS match_key
        FROM silver_client_pii WHERE date_of_birth IS NOT NULL)
    SELECT client_id, min(client_id) OVER (PARTITION BY match_key) AS survivor_client_id
    FROM k""")

save("silver_client", """
    SELECT c.client_id,
           CASE WHEN m.survivor_client_id <> c.client_id THEN m.survivor_client_id END AS duplicate_of,
           TRY_CAST(nullif(c.date_of_death, '') AS DATE) AS date_of_death,
           p.date_of_birth IS NULL AS dob_missing,
           CASE WHEN p.date_of_birth IS NULL THEN NULL
                ELSE date_diff('year', p.date_of_birth,
                               coalesce(TRY_CAST(nullif(c.date_of_death, '') AS DATE), DATE '2026-06-30')) END AS age_years,
           c.gender, c.postcode,
           (TRY_CAST(c.postcode AS INTEGER) BETWEEN 4000 AND 4999
            OR TRY_CAST(c.postcode AS INTEGER) BETWEEN 9000 AND 9999) AS postcode_valid,
           c.office_code,
           TRY_CAST(nullif(c.created_date, '') AS DATE) AS created_date
    FROM b_clients c
    JOIN silver_client_pii p USING (client_id)
    LEFT JOIN silver_client_match m USING (client_id)""")

# %% Matters, milestones, transactions, complaints
save("silver_matter", f"""
    SELECT m.matter_id, m.client_id, m.matter_type, m.office_code,
           m.officer_id, o.officer_id IS NOT NULL AS officer_known,
           CAST(m.opened_date AS DATE) AS opened_date,
           TRY_CAST(nullif(m.closed_date, '') AS DATE) AS closed_date,
           m.status
    FROM b_matters m LEFT JOIN silver_officer o USING (officer_id)""")

save("silver_matter_event", """
    SELECT matter_id, event_type, CAST(event_date AS DATE) AS event_date FROM b_matter_events""")

save("silver_transaction", """
    SELECT txn_id, matter_id, CAST(txn_date AS DATE) AS txn_date, category, direction,
           CAST(amount_cents AS BIGINT) AS amount_cents
    FROM b_transactions""")

save("silver_complaint", """
    SELECT complaint_id, matter_id, CAST(received_date AS DATE) AS received_date, channel, category_code,
           TRY_CAST(nullif(resolved_date, '') AS DATE) AS resolved_date, nullif(outcome, '') AS outcome
    FROM b_complaints""")

# %% Data-quality rules: one row per affected record
RULES = [
    ("DUP_CLIENT", "client", "Uniqueness", "Same person recorded twice (name, date of birth and address match)", "High",
     "SELECT client_id AS record_key, 'duplicate of ' || duplicate_of AS detail FROM silver_client WHERE duplicate_of IS NOT NULL"),
    ("MISSING_DOB", "client", "Completeness", "Client has no date of birth", "Medium",
     "SELECT client_id, 'date_of_birth is empty' FROM silver_client WHERE dob_missing"),
    ("BAD_POSTCODE", "client", "Validity", "Postcode outside Queensland ranges (4000-4999, 9000-9999)", "Low",
     "SELECT client_id, 'postcode ' || postcode FROM silver_client WHERE NOT postcode_valid"),
    ("TXN_AFTER_DEATH", "transaction", "Consistency",
     "Financial administration payment dated after the client's date of death", "High",
     """SELECT t.txn_id, t.category || ' ' || t.txn_date || ' after death ' || c.date_of_death
        FROM silver_transaction t JOIN silver_matter m USING (matter_id) JOIN silver_client c USING (client_id)
        WHERE m.matter_type = 'FA' AND c.date_of_death IS NOT NULL AND t.txn_date > c.date_of_death"""),
    ("UNKNOWN_OFFICER", "matter", "Consistency", "Matter assigned to an officer id not in the officer list", "Medium",
     "SELECT matter_id, 'officer ' || officer_id FROM silver_matter WHERE NOT officer_known"),
    ("FUTURE_EVENT", "matter_event", "Timeliness", "Estate milestone dated after the extract date", "Medium",
     "SELECT matter_id || ':' || event_type, 'dated ' || event_date FROM silver_matter_event WHERE event_date > DATE '2026-06-30'"),
    ("CLOSED_BEFORE_OPENED", "matter", "Validity", "Matter closed before it was opened", "Medium",
     "SELECT matter_id, opened_date || ' to ' || closed_date FROM silver_matter WHERE closed_date < opened_date"),
]
save("silver_dq_rule", "SELECT * FROM (VALUES " + ", ".join(
    f"('{c}', '{e}', '{d}', '{desc.replace(chr(39), chr(39) * 2)}', '{s}')" for c, e, d, desc, s, _q in RULES) +
    ") AS r(rule_code, entity, dimension, description, severity)")
union = " UNION ALL ".join(
    f"SELECT '{c}' AS rule_code, '{e}' AS entity, CAST(q.record_key AS VARCHAR) AS record_key, CAST(q.detail AS VARCHAR) AS detail "
    f"FROM ({q}) AS q(record_key, detail)" for c, e, _d, _desc, _s, q in RULES)
save("silver_dq_issue", f"SELECT *, TIMESTAMP '{RUN_AT[:19]}' AS detected_at FROM ({union})")
for code, n in con.sql("SELECT rule_code, count(*) FROM silver_dq_issue GROUP BY 1 ORDER BY 1").fetchall():
    report["rules"][code] = n

# The issue list, for the build to compare against the generator's truth file.
os.makedirs("/lakehouse/default/Files/_runs", exist_ok=True)
con.sql("SELECT rule_code, record_key FROM silver_dq_issue ORDER BY 1, 2").write_csv("/lakehouse/default/Files/_runs/dq_issues.csv")
json.dump(report, open("/lakehouse/default/Files/_runs/02_silver.json", "w"), indent=1)

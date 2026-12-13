# %% Bronze: land the source extracts as Delta tables, unchanged.
# Every value stays text, exactly as the source system sent it. Nothing is
# fixed or dropped here; that is silver's job, and it records what it changed.
# Before loading, each file is checked against the extract manifest (SHA-256),
# so a truncated or altered file stops the load instead of entering the lakehouse.
import hashlib, json, os, time
from datetime import datetime, timezone
import duckdb
import pyarrow as pa
from deltalake import write_deltalake

LANDING = "/lakehouse/default/Files/landing"
TABLES = "/lakehouse/default/Tables"
RUN_AT = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
report = {"notebook": "01_bronze", "run_at": RUN_AT, "tables": {}, "integrity": {}}

# %% Integrity check against the manifest
manifest = json.load(open(f"{LANDING}/manifest.json"))
for name, expected in manifest.items():
    h = hashlib.sha256(open(f"{LANDING}/{name}", "rb").read()).hexdigest()
    report["integrity"][name] = "ok" if h == expected else f"MISMATCH {h}"
bad = {k: v for k, v in report["integrity"].items() if v != "ok"}
if bad:
    raise RuntimeError(f"landing files do not match the manifest: {bad}")

# %% Load every extract as text, with lineage columns
con = duckdb.connect()
for name in sorted(manifest):
    table = "bronze_" + name.removesuffix(".csv")
    t0 = time.time()
    rel = con.sql(f"""
        SELECT *, '{name}' AS _source_file, TIMESTAMP '{RUN_AT[:19]}' AS _ingested_at,
               row_number() OVER () AS _source_row
        FROM read_csv('{LANDING}/{name}', all_varchar = true, header = true)
    """)
    arrow = rel.arrow()
    write_deltalake(table_uri(table), arrow, mode="overwrite", schema_mode="overwrite", engine="rust", storage_options=storage())
    report["tables"][table] = {"rows": arrow.num_rows, "seconds": round(time.time() - t0, 1)}
    print(table, arrow.num_rows)

# %% Run report
os.makedirs("/lakehouse/default/Files/_runs", exist_ok=True)
json.dump(report, open("/lakehouse/default/Files/_runs/01_bronze.json", "w"), indent=1)

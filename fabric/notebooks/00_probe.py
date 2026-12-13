# %% Probe the Python notebook runtime: which libraries are there?
import json, sys, importlib, os
found = {}
for m in ["duckdb", "deltalake", "polars", "pandas", "pyarrow"]:
    try:
        found[m] = importlib.import_module(m).__version__
    except Exception as e:
        found[m] = f"missing: {e}"
found["python"] = sys.version.split()[0]
found["default_lakehouse"] = os.path.exists("/lakehouse/default/Files")
os.makedirs("/lakehouse/default/Files/_runs", exist_ok=True)
with open("/lakehouse/default/Files/_runs/00_probe.json", "w") as fh:
    json.dump(found, fh)
print(found)

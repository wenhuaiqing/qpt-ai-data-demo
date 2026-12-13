"""Compare the data-quality issues silver found with the generator's truth file.

Each rule must find exactly the records the generator planted: no misses,
no false alarms. Exit code 1 on any difference.
"""
import csv, io, json, sys
import fabric_api as f
from build_fabric import LAKEHOUSE

truth = json.loads((f.ROOT / "data" / "truth" / "defects.json").read_text())
expected = {code: {k.split("=")[0] for k in keys} for code, keys in truth.items()}
ws = f.workspace_id()
lh = f.find_item(ws, "Lakehouse", LAKEHOUSE)
found: dict[str, set] = {}
for row in csv.DictReader(io.StringIO(f.onelake_read(ws, lh["id"], "Files/_runs/dq_issues.csv").decode())):
    found.setdefault(row["rule_code"], set()).add(row["record_key"])
ok = True
for code in sorted(set(expected) | set(found)):
    e, g = expected.get(code, set()), found.get(code, set())
    miss, extra = e - g, g - e
    status = "PASS" if not miss and not extra else "FAIL"
    ok &= status == "PASS"
    print(f"{status}  {code:22s} planted {len(e):4d}  found {len(g):4d}  missed {len(miss)}  false alarms {len(extra)}"
          + (f"  e.g. {sorted(miss | extra)[:3]}" if miss or extra else ""))
sys.exit(0 if ok else 1)

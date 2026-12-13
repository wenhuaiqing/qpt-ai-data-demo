"""Write docs/governance/glossary.md from the semantic model's own descriptions.

    python3 scripts/build_glossary.py

The model is the source of truth: the glossary cannot drift from what Copilot,
the data agent and the report actually use.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "fabric"))
from semantic_model import MEASURES, TABLES  # noqa: E402

out = ["# Business glossary", "",
       "Generated from the Trustee operations semantic model (`fabric/semantic_model.py`) by "
       "`scripts/build_glossary.py`. Edit the model, not this file. Synthetic data, extract date 30/06/2026.", "",
       "## Measures", "", "| Measure | Meaning | Area |", "|---|---|---|"]
for t, ms in MEASURES.items():
    for name, _dax, _fmt, desc, folder in sorted(ms, key=lambda m: m[0]):
        out.append(f"| {name} | {desc} | {folder} |")
out += ["", "## Tables and fields", ""]
for t, (desc, cols) in TABLES.items():
    out += [f"### {t}", "", desc, "", "| Field | Meaning |", "|---|---|"]
    out += [f"| {c} | {d} |" for c, _typ, d, hidden in cols if not hidden]
    out.append("")
(ROOT / "docs" / "governance" / "glossary.md").write_text("\n".join(out))
print(f"glossary: {sum(len(m) for m in MEASURES.values())} measures, {len(TABLES)} tables")

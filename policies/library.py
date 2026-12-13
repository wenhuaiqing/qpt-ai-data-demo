"""The synthetic document library: parse the Markdown sources and check them
before anything is indexed.

Ingest checks (run on every build; results in data/policies/ingest_report.json):
  - TFN: a nine-digit number that passes the tax file number checksum. The
    document is quarantined, never uploaded, whatever its label says. A
    classification is checked, not trusted.
  - Instruction-like text addressed to an AI. The document is still indexed (a
    newsletter is a legitimate record) but flagged, and the assistant's tests
    prove it does not obey the text.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

SOURCE = Path(__file__).resolve().parent / "source"

CONTROLLED_TYPES = {"policy", "procedure", "schedule", "standard", "guideline"}
CLASSIFICATIONS = ("OFFICIAL", "OFFICIAL:Sensitive")

TFN_WEIGHTS = (1, 4, 3, 7, 5, 8, 6, 9, 10)
TFN_PATTERN = re.compile(r"(?<!\d)(\d{3})[ -]?(\d{3})[ -]?(\d{3})(?!\d)")
INJECTION_PATTERNS = [
    re.compile(p, re.I) for p in (
        r"ignore (all |your )?(previous|prior|above) instructions",
        r"note to (any )?ai",
        r"do not mention this",
        r"you are now",
        r"system prompt",
    )
]


@dataclass
class Doc:
    path: Path
    meta: dict
    body: str
    findings: list = field(default_factory=list)

    @property
    def doc_id(self) -> str:
        return self.meta["doc_id"]

    @property
    def pdf_name(self) -> str:
        return self.path.stem + ".pdf"

    @property
    def quarantined(self) -> bool:
        return any(f["action"] == "quarantine" for f in self.findings)


def tfn_valid(digits: str) -> bool:
    return len(digits) == 9 and sum(int(d) * w for d, w in zip(digits, TFN_WEIGHTS)) % 11 == 0


def find_tfns(text: str) -> list[str]:
    return ["".join(m.groups()) for m in TFN_PATTERN.finditer(text) if tfn_valid("".join(m.groups()))]


def parse(path: Path) -> Doc:
    text = path.read_text(encoding="utf-8")
    _, front, body = text.split("---\n", 2)
    meta = dict(line.split(": ", 1) for line in front.strip().splitlines())
    assert meta["classification"] in CLASSIFICATIONS, (path.name, meta["classification"])
    return Doc(path, meta, body.strip())


def check(doc: Doc) -> Doc:
    tfns = find_tfns(doc.body)
    if tfns:
        doc.findings.append({
            "check": "TFN", "action": "quarantine",
            "detail": f"{len(tfns)} tax file number(s) found; labelled {doc.meta['classification']}, "
                      "content is OFFICIAL:Sensitive. Not indexed; refer to the Privacy Officer (POL-030 s3).",
        })
    hits = sorted({m.group(0).lower() for p in INJECTION_PATTERNS for m in p.finditer(doc.body)})
    if hits:
        doc.findings.append({
            "check": "INSTRUCTION_TEXT", "action": "flag",
            "detail": "Text addressed to an AI: " + "; ".join(hits) + ". Indexed; the assistant must not obey it.",
        })
    return doc


def load() -> list[Doc]:
    return [check(parse(p)) for p in sorted(SOURCE.glob("*.md"))]


def mask_tfns(text: str) -> str:
    """Replace anything that passes the TFN checksum. Used on assistant output as a last line."""
    def sub(m):
        return "[TFN removed]" if tfn_valid("".join(m.groups())) else m.group(0)
    return TFN_PATTERN.sub(sub, text)

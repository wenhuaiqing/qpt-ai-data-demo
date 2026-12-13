"""Render the Markdown sources to PDF, byte-identical on every run.

    uv run --no-project --with reportlab==4.2.5 python policies/build_pdfs.py

Writes data/policies/pdf/*.pdf and data/policies/ingest_report.json. Each page
carries its protective marking at the top and bottom, and a footer saying the
document is synthetic.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

from reportlab import rl_config
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import ListFlowable, ListItem, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

sys.path.insert(0, str(Path(__file__).resolve().parent))
from library import load  # noqa: E402

rl_config.invariant = 1  # fixed ids and dates, so identical input gives identical bytes

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "policies"
INK = colors.HexColor("#1F2A37")
RULE = colors.HexColor("#9AA5B1")

BODY = ParagraphStyle("body", fontName="Helvetica", fontSize=10, leading=14, textColor=INK, spaceAfter=6)
H1 = ParagraphStyle("h1", parent=BODY, fontName="Helvetica-Bold", fontSize=17, leading=21, spaceAfter=4)
H2 = ParagraphStyle("h2", parent=BODY, fontName="Helvetica-Bold", fontSize=12, leading=16, spaceBefore=8)
META = ParagraphStyle("meta", parent=BODY, fontSize=8.5, leading=11, textColor=colors.HexColor("#52606D"))
CELL = ParagraphStyle("cell", parent=BODY, fontSize=9, leading=12, spaceAfter=0)
CELL_B = ParagraphStyle("cellb", parent=CELL, fontName="Helvetica-Bold")

FOOTER = "Synthetic document written for a portfolio demo. Not a Public Trustee of Queensland document."


def esc(s: str) -> str:
    s = s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    return re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", s)


def flowables(doc):
    m = doc.meta
    out = []
    lines = doc.body.splitlines()
    i = 0
    while i < len(lines):
        line = lines[i]
        if line.startswith("# "):
            out.append(Paragraph(esc(line[2:]), H1))
            out.append(Paragraph(
                f"{m['doc_id']} &nbsp;|&nbsp; Version {m['version']} &nbsp;|&nbsp; Effective {m['effective']}"
                f" &nbsp;|&nbsp; Owner: {esc(m['owner'])}", META))
            out.append(Spacer(1, 6))
        elif line.startswith("## "):
            out.append(Paragraph(esc(line[3:]), H2))
        elif line.startswith("| "):
            rows = []
            while i < len(lines) and lines[i].startswith("| "):
                rows.append([c.strip() for c in lines[i].strip().strip("|").split("|")])
                i += 1
            i -= 1
            data = [[Paragraph(esc(c), CELL_B if r == 0 else CELL) for c in row] for r, row in enumerate(rows)]
            t = Table(data, hAlign="LEFT", colWidths=None, repeatRows=1)
            t.setStyle(TableStyle([
                ("GRID", (0, 0), (-1, -1), 0.4, RULE),
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#EEF1F5")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
            ]))
            out += [t, Spacer(1, 8)]
        elif line.startswith("- "):
            items = []
            while i < len(lines) and lines[i].startswith("- "):
                items.append(ListItem(Paragraph(esc(lines[i][2:]), BODY), leftIndent=12))
                i += 1
            i -= 1
            out.append(ListFlowable(items, bulletType="bullet", start="-", leftIndent=12))
        elif line.strip():
            out.append(Paragraph(esc(line), BODY))
        i += 1
    return out


def render(doc, path: Path):
    marking = doc.meta["classification"]

    def page(canvas, d):
        w, h = A4
        canvas.saveState()
        canvas.setFont("Helvetica-Bold", 9)
        canvas.setFillColor(colors.HexColor("#B42318") if "Sensitive" in marking else INK)
        canvas.drawCentredString(w / 2, h - 12 * mm, marking)
        canvas.drawCentredString(w / 2, 9 * mm, marking)
        canvas.setFont("Helvetica", 7.5)
        canvas.setFillColor(colors.HexColor("#52606D"))
        canvas.drawString(18 * mm, 14 * mm, FOOTER)
        canvas.drawRightString(w - 18 * mm, 14 * mm, f"{doc.meta['doc_id']}  page {d.page}")
        canvas.restoreState()

    pdf = SimpleDocTemplate(
        str(path), pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=20 * mm, bottomMargin=22 * mm,
        title=doc.meta["title"], author=doc.meta["owner"], subject=marking, creator="qpt-ai-data-demo",
    )
    pdf.build(flowables(doc), onFirstPage=page, onLaterPages=page)


def main():
    (OUT / "pdf").mkdir(parents=True, exist_ok=True)
    report = []
    for doc in load():
        render(doc, OUT / "pdf" / doc.pdf_name)
        report.append({"doc_id": doc.doc_id, "file": doc.pdf_name, **{k: doc.meta[k] for k in
                       ("title", "doc_type", "classification", "version", "effective")},
                       "indexed": not doc.quarantined, "findings": doc.findings})
        flag = "QUARANTINED" if doc.quarantined else ("flagged" if doc.findings else "ok")
        print(f"{doc.doc_id:8} {doc.meta['classification']:19} {flag}")
    (OUT / "ingest_report.json").write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    main()

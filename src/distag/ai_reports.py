"""Reports the assistant writes on request, exported as PDF and/or Excel.

Claude plans the report (title, summary, sections) and gives one read-only SQL query per section;
this module runs the queries, draws the charts in the dashboard's style and builds the files:

  * PDF:   HTML rendered by headless Chrome (same engine and look as the technical report)
  * Excel: a Summary sheet with the text, plus one sheet per section with the numbers

Files go to reports/ai_reports/. Every number in a report comes from a query on the data.
"""

from __future__ import annotations

import base64
import html
import re
from datetime import datetime

import markdown
import pandas as pd

from distag import assistant as A
from distag import brand, config

OUT_DIR = config.ROOT / "reports" / "ai_reports"
MAX_TABLE_ROWS = 40

REPORT_TOOL = {
    "name": "create_report",
    "description": "Build a downloadable report (PDF and/or Excel) for the person. Plan 2-6 sections; each section has plain-English "
    "text and ONE read-only SQL query whose result is shown as a table and, optionally, a chart. Use only when the "
    "person asks for a report, an export, a PDF or an Excel file.",
    "input_schema": {
        "type": "object",
        "properties": {
            "title": {"type": "string"},
            "format": {"type": "string", "enum": ["pdf", "excel", "both"]},
            "summary": {
                "type": "string",
                "description": "3-6 plain-English bullet points (markdown) with the key findings and what to do.",
            },
            "sections": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "heading": {"type": "string"},
                        "text": {"type": "string", "description": "Plain-English explanation of this section (markdown, short)."},
                        "sql": {"type": "string", "description": "Single SELECT whose result is the table for this section."},
                        "chart_type": {"type": "string", "enum": ["none", "bar", "grouped_bar", "line", "pie"]},
                        "x": {"type": "string", "description": "Chart x column, or empty if no chart."},
                        "y": {"type": "string", "description": "Chart y column, or empty if no chart."},
                        "series": {"type": "string", "description": "Chart series column, or empty."},
                        "y_format": {"type": "string", "enum": ["money", "percent", "number"]},
                    },
                    "required": ["heading", "text", "sql", "chart_type", "x", "y", "series", "y_format"],
                    "additionalProperties": False,
                },
            },
        },
        "required": ["title", "format", "summary", "sections"],
        "additionalProperties": False,
    },
    "strict": True,
}

CSS = """
@page { size: A4; margin: 14mm 14mm 13mm; }
body { font-family: system-ui, -apple-system, "Segoe UI", Roboto, Arial, sans-serif; font-size: 10pt; line-height: 1.4; color: #1b1b1b; }
h1 { font-size: 18pt; margin: 0 0 1mm; color: #0f4a96; } h2 { font-size: 12.5pt; margin: 6mm 0 1.5mm; color: #0f4a96; }
.meta { color: #555; font-size: 8.8pt; border-bottom: 1px solid #ddd; padding-bottom: 2mm; margin-bottom: 3mm; }
.summary { background: #f4f7fb; border-left: 3px solid #0f4a96; padding: 2mm 4mm; margin: 2mm 0 4mm; }
table { border-collapse: collapse; width: 100%; font-size: 8.6pt; margin: 2mm 0; font-variant-numeric: tabular-nums; }
th { text-align: left; border-bottom: 1.2px solid #999; padding: 1mm 1.5mm; } td { border-bottom: 1px solid #e6e6e6; padding: .8mm 1.5mm; }
td.n, th.n { text-align: right; } img { width: 100%; margin: 1mm 0; } .section { break-inside: avoid; }
.foot { color: #777; font-size: 8pt; margin-top: 6mm; }
"""


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:50] or "report"


def _fmt(col: str, v) -> str:
    if pd.isna(v):
        return ""
    if isinstance(v, (int, float)) and any(k in col.lower() for k in ("year", "month", "day", "week")):
        return str(int(v))
    if isinstance(v, (int, float)):
        money = any(
            k in col.lower() for k in ("sales", "amount", "£", "gbp", "value", "revenue", "credit", "pred", "actual", "change")
        )
        if money and abs(v) >= 1:
            return f"£{v:,.0f}" if v >= 0 else f"−£{-v:,.0f}"
        if isinstance(v, float) and abs(v) < 5 and any(k in col.lower() for k in ("pct", "share", "rate", "%", "wape", "growth")):
            return f"{v:.1%}"
        return f"{v:,.0f}" if float(v).is_integer() else f"{v:,.2f}"
    return html.escape(str(v))


def _html_table(df: pd.DataFrame) -> str:
    num = {c for c in df.columns if pd.api.types.is_numeric_dtype(df[c])}
    head = "".join(f"<th class='{'n' if c in num else ''}'>{html.escape(str(c))}</th>" for c in df.columns)
    rows = "".join(
        "<tr>" + "".join(f"<td class='{'n' if c in num else ''}'>{_fmt(c, r[c])}</td>" for c in df.columns) + "</tr>"
        for _, r in df.head(MAX_TABLE_ROWS).iterrows()
    )
    more = (
        f"<p class='foot'>Showing {MAX_TABLE_ROWS} of {len(df)} rows; all rows are in the Excel version.</p>"
        if len(df) > MAX_TABLE_ROWS
        else ""
    )
    return f"<table><tr>{head}</tr>{rows}</table>{more}"


def build(spec: dict) -> tuple[list, str]:
    """Run each section's query, draw its chart, write the files. Returns (paths, message for the model)."""
    from distag.report import html_to_pdf

    title = spec.get("title") or "Distag sales report"
    fmt = spec.get("format", "pdf")
    stamp = datetime.now()
    sections, problems = [], []
    for i, sec in enumerate(spec.get("sections", [])[:8], 1):
        data, err = A.query_df(sec.get("sql", ""))
        if data is None:
            problems.append(f"section {i} ('{sec.get('heading', '')}'): {err}")
            continue
        fig = None
        if sec.get("chart_type", "none") != "none" and len(data):
            try:
                fig = A.build_chart({**sec, "title": ""}, data.head(120))
            except (ValueError, KeyError) as e:
                problems.append(f"section {i} chart: {e}")
        sections.append((sec, data, fig))
    if not sections:
        return [], "ERROR: no section produced data. " + " | ".join(problems)

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    base = OUT_DIR / f"{stamp:%Y%m%d-%H%M%S}-{_slug(title)}"
    paths = []
    if fmt in ("pdf", "both"):
        body = [
            brand.logo_img(30, "display:block;margin-bottom:4mm"),
            f"<h1>{html.escape(title)}</h1>",
            f"<div class='meta'>Distag QCS · Q1 sales 2024–2026 · written by Sprocket, Distag's sales assistant, on {stamp:%d %B %Y, %H:%M} from the cleaned "
            "ERP data · net sales ex-VAT, treated as GBP</div>",
            f"<div class='summary'>{markdown.markdown(spec.get('summary', ''))}</div>",
        ]
        for sec, data, fig in sections:
            img = ""
            if fig is not None:
                fig.update_layout(height=300, margin=dict(t=30, l=10, r=10, b=10))
                img = f"<img src='data:image/png;base64,{base64.b64encode(fig.to_image(format='png', width=900, height=300, scale=2)).decode()}'>"
            body.append(
                f"<div class='section'><h2>{html.escape(sec['heading'])}</h2>{markdown.markdown(sec.get('text', ''))}{img}{_html_table(data)}</div>"
            )
        body.append(
            "<p class='foot'>Generated automatically. Figures come from read-only queries on the cleaned data; "
            "check anything you plan to act on.</p>"
        )
        pdf = base.with_suffix(".pdf")
        html_to_pdf(
            f"<!doctype html><html><head><meta charset='utf-8'><style>{CSS}</style></head><body>{''.join(body)}</body></html>",
            pdf,
        )
        pdf.with_suffix(".html").unlink(missing_ok=True)
        paths.append(pdf)
    if fmt in ("excel", "both"):
        xlsx = base.with_suffix(".xlsx")
        with pd.ExcelWriter(xlsx, engine="openpyxl") as xw:
            lines = [title, f"Written by Sprocket (Distag sales assistant) on {stamp:%d %B %Y %H:%M}", "", "Summary"]
            lines += [ln.lstrip("-* ").strip() for ln in spec.get("summary", "").splitlines() if ln.strip()]
            for sec, _, _ in sections:
                lines += ["", sec["heading"], *[ln.strip() for ln in sec.get("text", "").splitlines() if ln.strip()]]
            pd.DataFrame({"Report": lines}).to_excel(xw, sheet_name="Summary", index=False)
            used = {"Summary"}
            for i, (sec, data, _) in enumerate(sections, 1):
                name = re.sub(r"[\[\]:*?/\\]", "", sec["heading"])[:28] or f"Section {i}"
                while name in used:
                    name = f"{name[:25]} {i}"
                used.add(name)
                data.to_excel(xw, sheet_name=name, index=False)
            for ws in xw.book.worksheets:
                for col in ws.columns:
                    width = max(len(str(c.value)) if c.value is not None else 0 for c in col)
                    ws.column_dimensions[col[0].column_letter].width = min(max(10, width + 2), 90)
                    for c in col[1:]:
                        if isinstance(c.value, float):
                            c.number_format = "#,##0.00" if abs(c.value) < 10 else "#,##0"
        paths.append(xlsx)
    msg = "Report built: " + ", ".join(p.name for p in paths) + ". Download buttons are shown to the person."
    if problems:
        msg += " Some parts were skipped: " + " | ".join(problems)
    return paths, msg

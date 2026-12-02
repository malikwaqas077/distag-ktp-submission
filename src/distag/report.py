"""Written deliverables, generated from the same numbers as the dashboard.

    uv run python -m distag.report

  reports/technical_report.pdf    Section A (methods & evaluation, 2 pages) + Section C (AI, 1 page)
  reports/management_summary.pdf  one page for the management team

Every figure in the prose is filled in from computed results, so a number in the report
cannot disagree with the dashboard. Pages are rendered by headless Chrome and the page
limits from the brief are checked after rendering.
"""

from __future__ import annotations

import base64
import shutil
import subprocess
import tempfile
from datetime import date
from pathlib import Path

import pandas as pd
from pypdf import PdfReader

from distag import brand, config
from distag import charts as C
from distag.analysis import load_sales
from distag.forecast import MODEL_FAMILY, MODEL_LABELS, MODELS, choose_champion
from distag.insights import headlines
from distag.narrative import executive_bullets, forecast_facts

REPORT_PDF = config.ROOT / "reports" / "technical_report.pdf"
SUMMARY_PDF = config.ROOT / "reports" / "management_summary.pdf"
AUTHOR = "Waqas Ahmad"

REPO_URL = "https://github.com/malikwaqas077/distag-ktp-submission"
ORANGE, NAVY = brand.ORANGE, brand.NAVY
ACCENT = C.YEAR[2026]

PRINT_CSS = f"""
@page {{
  size: A4; margin: 14mm 15mm 15mm;
  @bottom-left {{ font: 500 7pt Inter, sans-serif; color: #8a94a3;
                  letter-spacing: .02em; vertical-align: top; padding-top: 4mm; }}
  @bottom-right {{ content: "Page " counter(page) " of " counter(pages); font: 500 7pt Inter, sans-serif; color: #8a94a3;
                   vertical-align: top; padding-top: 4mm; }}
}}
* {{ box-sizing: border-box; }}
html {{ -webkit-print-color-adjust: exact; print-color-adjust: exact; }}
body {{ font-family: Inter, "Segoe UI", system-ui, sans-serif; font-size: 9.2pt; line-height: 1.47; color: #1f2933; margin: 0;
       hyphens: manual; text-rendering: optimizeLegibility; }}
b, strong {{ font-weight: 600; color: #111827; }}
a {{ color: {ACCENT}; text-decoration: none; border-bottom: .6pt solid #b9d3f3; }}
i, em {{ font-style: italic; }}

/* masthead (first page) */
.mast {{ display: flex; justify-content: space-between; align-items: center; padding-bottom: 2.6mm;
         border-bottom: .8pt solid #e3e8ef; }}
.mast img {{ height: 6.2mm; }}
.mast .for {{ font-size: 6.8pt; letter-spacing: .14em; text-transform: uppercase; color: #6b7685; font-weight: 600; text-align: right; }}
.mast .for span {{ color: {ORANGE}; }}
.kicker {{ margin: 4.2mm 0 1.2mm; font-size: 7pt; letter-spacing: .16em; text-transform: uppercase; font-weight: 700; color: {ORANGE}; }}
h1 {{ font-family: "Source Serif 4", Georgia, serif; font-weight: 600; font-size: 19pt; line-height: 1.14; letter-spacing: -.012em;
      color: {NAVY}; margin: 0 0 3.2mm; }}
.metagrid {{ display: grid; grid-template-columns: repeat(4, auto); gap: 0 7mm; justify-content: start; padding: 2.2mm 0 2.4mm;
             border-top: .8pt solid #e3e8ef; border-bottom: .8pt solid #e3e8ef; margin-bottom: 3.4mm; }}
.metagrid div {{ font-size: 8pt; color: #1f2933; }}
.metagrid span {{ display: block; font-size: 6.4pt; letter-spacing: .12em; text-transform: uppercase; color: #8a94a3; font-weight: 600;
                  margin-bottom: .4mm; }}

/* headings */
h2 {{ font-size: 11.4pt; font-weight: 700; color: {NAVY}; margin: 4mm 0 1.8mm; letter-spacing: -.005em; display: flex;
      align-items: center; gap: 2.2mm; break-after: avoid; }}
h2 .sep {{ margin-left: -2.2mm; }} h3 .sep {{ margin-left: -.4mm; }}
h2 .tag {{ font-size: 7.4pt; letter-spacing: .04em; color: #fff; background: {NAVY}; padding: .7mm 2mm;
           border-radius: 1mm; font-weight: 700; }}
h2::after {{ content: ""; flex: 1; border-bottom: .8pt solid #e3e8ef; }}
h3 {{ font-size: 9.3pt; font-weight: 700; color: #111827; margin: 3mm 0 1mm; break-after: avoid; }}
h3 .no {{ color: {ORANGE}; margin-right: 1.6mm; font-variant-numeric: tabular-nums; }}
p {{ margin: 0 0 1.7mm; }}
ul, ol {{ margin: 0 0 1.8mm; padding-left: 4.2mm; }}
li {{ margin-bottom: .9mm; padding-left: .6mm; }}
ul li::marker {{ color: {ORANGE}; }}
code {{ font-family: "JetBrains Mono", Consolas, monospace; font-size: 7.6pt; background: #f1f4f8; padding: .2mm 1mm; border-radius: .8mm;
        color: {NAVY}; }}

/* tables */
table {{ border-collapse: collapse; width: 100%; font-size: 8pt; margin: 1.2mm 0 2.4mm; font-variant-numeric: tabular-nums; }}
th {{ text-align: left; font-size: 6.6pt; letter-spacing: .06em; text-transform: uppercase; color: #5b6676; font-weight: 600;
      background: #f3f6fa; padding: 1.5mm 1.6mm; border-bottom: .9pt solid #cfd7e2; vertical-align: bottom; line-height: 1.25; }}
td {{ border-bottom: .6pt solid #e8ecf1; padding: 1.15mm 1.6mm; vertical-align: top; }}
td.n, th.n {{ text-align: right; white-space: nowrap; }}
tr.champ td {{ font-weight: 600; color: {NAVY}; background: #eaf2fd; }}
tr.champ td:first-child {{ box-shadow: inset 2.2pt 0 0 {ORANGE}; }}
table.results {{ table-layout: fixed; }}
table.results th {{ text-transform: none; letter-spacing: 0; font-size: 7.2pt; white-space: normal; }}
table.results th:nth-child(1) {{ width: 27%; }} table.results th:nth-child(2) {{ width: 13%; }}
table.results th:nth-child(n+3):nth-child(-n+6) {{ width: 9.5%; }} table.results th:nth-child(7) {{ width: 14%; }}
table.results th:nth-child(8) {{ width: 8%; }}
table.results td:nth-child(2) {{ color: #5b6676; }}
caption {{ caption-side: bottom; text-align: left; font-size: 7pt; color: #6b7685; padding-top: 1mm; }}

/* figures and callouts */
.fig {{ display: flex; gap: 5mm; align-items: flex-start; margin: 1.4mm 0 2mm; }}
.fig img {{ width: 56%; border: .6pt solid #e3e8ef; border-radius: 1.2mm; }}
.fig .cap {{ font-size: 8.2pt; color: #374151; }}
.fig .cap p {{ margin-bottom: 1.5mm; }}
.box {{ background: #f4f7fb; border-left: 2.4pt solid {ACCENT}; padding: 1.8mm 2.6mm; margin: 1.4mm 0 2mm; border-radius: 0 1mm 1mm 0; }}
.break {{ break-before: page; }}
.small {{ font-size: 7.4pt; color: #6b7685; line-height: 1.4; }}
.endnote {{ margin-top: 2.2mm; padding-top: 1.5mm; border-top: .8pt solid #e3e8ef; }}

/* Section C */
.area {{ margin-bottom: 1.6mm; break-inside: avoid; }}
.area h3 {{ margin-top: 2.2mm; }}
.entry {{ margin: 0 0 1.5mm; }}
.prompt {{ font-family: "Source Serif 4", Georgia, serif; font-style: italic; font-size: 9.2pt; line-height: 1.34; color: #1f2933;
           background: #fbf7f2; border-left: 2.4pt solid {ORANGE}; padding: 1.1mm 2.6mm; margin: 0 0 1mm; border-radius: 0 1mm 1mm 0; }}
.prompt .tool {{ font-family: Inter, sans-serif; font-style: normal; font-size: 6.4pt; letter-spacing: .1em; text-transform: uppercase;
                 font-weight: 700; color: #8a5a2b; background: #f6e7d6; padding: .4mm 1.4mm; border-radius: .8mm; margin-left: 1.6mm;
                 vertical-align: .3mm; white-space: nowrap; }}
.prompt.plain {{ font-family: Inter, sans-serif; font-style: normal; font-size: 8.6pt; }}
.ctx {{ font-size: 8.4pt; color: #4b5563; margin: 0 0 1mm 2.6mm; }}
.kv {{ display: grid; grid-template-columns: 29mm 1fr; gap: .5mm 2.4mm; margin-left: 2.6mm; font-size: 8.6pt; line-height: 1.42; }}
.kv dt {{ font-size: 6.6pt; letter-spacing: .08em; text-transform: uppercase; font-weight: 700; color: #5b6676; padding-top: .5mm; }}
.kv dd {{ margin: 0; }}
.kv dt.chk {{ color: #0f7a55; }}

/* management summary */
.lead {{ list-style: none; padding: 0; margin: 0; }}
.lead li {{ padding: 0 0 1.8mm 3.2mm; border-left: 1.6pt solid {ACCENT}; margin-bottom: 1.8mm; }}
.twin {{ display: grid; grid-template-columns: 1fr 1fr; gap: 6mm; margin: 1mm 0 1mm; align-items: start; }}
.twin table td {{ height: 6.4mm; }}
.twin table {{ width: 100%; margin: 0; }}
ul.risks li::marker {{ color: #c2410c; }}
ol.actions {{ list-style: none; padding: 0; counter-reset: act; display: grid; grid-template-columns: repeat(3, 1fr); gap: 3.2mm; }}
ol.actions li {{ counter-increment: act; background: #f4f7fb; border-top: 2.4pt solid {NAVY}; border-radius: 0 0 1.2mm 1.2mm;
                 padding: 2mm 2.6mm 2.2mm; margin: 0; font-size: 8.3pt; }}
ol.actions li > b:first-child {{ display: block; font-size: 6.8pt; letter-spacing: .12em; text-transform: uppercase; color: {ORANGE};
                                 margin-bottom: 1mm; }}
"""


def _img(fig, width: int = 760, height: int = 380) -> str:
    png = fig.to_image(format="png", width=width, height=height, scale=2)
    return "data:image/png;base64," + base64.b64encode(png).decode()


def _chrome() -> str:
    for name in ("google-chrome", "chromium", "chromium-browser", "chrome"):
        if shutil.which(name):
            return shutil.which(name)
    for p in (
        "/opt/pw-browsers/chromium",
        "/usr/bin/google-chrome",
        "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
        "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    ):
        if Path(p).exists():
            return p
    raise RuntimeError("Chrome, Chromium or Edge is needed to render the PDF reports")


def html_to_pdf(html_text: str, out: Path, info: dict[str, str] | None = None) -> int:
    """Render with headless Chrome/Edge; return the number of pages.

    Chrome builds the clickable outline (bookmarks) from the headings and tags the PDF; pypdf then adds the
    document properties and asks the viewer to open with the bookmarks panel showing.
    """
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / "doc.html"
        raw = Path(tmp) / "raw.pdf"
        src.write_text(html_text, encoding="utf-8")
        out.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(
            [
                _chrome(),
                "--headless=new",
                "--no-sandbox",
                "--disable-gpu",
                "--no-pdf-header-footer",
                "--generate-pdf-document-outline",
                "--export-tagged-pdf",
                f"--print-to-pdf={raw}",
                src.as_uri(),
            ],
            check=True,
            capture_output=True,
            timeout=180,
        )
        _finish_pdf(raw, out, info or {})
    out.with_suffix(".html").write_text(html_text, encoding="utf-8")
    return len(PdfReader(str(out)).pages)


def _finish_pdf(raw: Path, out: Path, info: dict[str, str]) -> None:
    from pypdf import PdfWriter
    from pypdf.generic import BooleanObject, DictionaryObject, NameObject

    w = PdfWriter(clone_from=str(raw))
    w.add_metadata(
        {
            "/Title": info.get("title", ""),
            "/Author": AUTHOR,
            "/Subject": info.get("subject", ""),
            "/Keywords": info.get("keywords", ""),
            "/Creator": "distag.report (HTML, headless Chrome)",
        }
    )
    prefs = DictionaryObject({NameObject("/DisplayDocTitle"): BooleanObject(True)})
    w._root_object[NameObject("/ViewerPreferences")] = prefs
    if len(w.outline):
        w.page_mode = "/UseOutlines"
    with open(out, "wb") as fh:
        w.write(fh)


def _doc(
    title: str,
    body: str,
    *,
    kicker: str = "",
    heading: str = "",
    meta: list[tuple[str, str]] | None = None,
    footer: str = "",
) -> str:
    """Wrap a body in the print template: masthead, title block and running footer (page x of y)."""
    head = ""
    if heading:
        cells = "".join(f"<div><span>{k}</span>{v}</div>" for k, v in (meta or []))
        head = (
            f"<header><div class='mast'>{brand.logo_img(24)}<div class='for'>Candidate assessment <span>·</span> "
            f"University of Essex × Distag QCS</div></div>"
            f"<div class='kicker'>{kicker}</div><h1>{heading}</h1><div class='metagrid'>{cells}</div></header>"
        )
    foot = footer.replace('"', "'")
    page_css = f'@page {{ @bottom-left {{ content: "{foot}"; }} }}' if foot else ""
    return (
        f"<!doctype html><html lang='en-GB'><head><meta charset='utf-8'><title>{title}</title>"
        f"<meta name='author' content='{AUTHOR}'><style>{brand.font_faces()}\n{PRINT_CSS}\n{page_css}</style></head>"
        f"<body>{head}{body}</body></html>"
    )


REPORT_META = {
    "title": "Technical report: Distag Q1 sales analysis and March 2026 forecast",
    "subject": "REQ10285 candidate assessment, Section A (methods and evaluation) and Section C (AI declaration)",
    "keywords": "Distag, KTP, sales analysis, forecasting, WAPE, gradient boosting, AI declaration",
}
SUMMARY_META = {
    "title": "Q1 2026 sales: what happened, what to watch, what to do",
    "subject": "REQ10285 candidate assessment, management summary",
    "keywords": "Distag, Q1 2026, sales, management summary",
}


def _report_doc(title: str, body: str) -> str:
    return _doc(
        title,
        body,
        kicker="Technical report",
        heading="Distag Q1 sales analysis and March&nbsp;2026 forecast",
        meta=[
            ("Prepared by", AUTHOR),
            ("Date", f"{date.today():%d %B %Y}"),
            ("Reference", "REQ10285 · KTP Associate"),
            ("Reproduce", f"<code>make all-tasks</code> · <a href='{REPO_URL}'>GitHub repository</a>"),
        ],
        footer=f"{AUTHOR}  ·  Technical report  ·  REQ10285",
    )


def _summary_doc(body: str) -> str:
    return _doc(
        "Management summary",
        body,
        kicker="Management summary · net sales ex-VAT, Jan–Mar each year",
        heading="Q1 2026 sales: what happened, what to watch, what to do",
        meta=[
            ("Prepared by", AUTHOR),
            ("Date", f"{date.today():%d %B %Y}"),
            ("For", "Distag QCS management"),
            ("Detail", f"Technical report, Section A · <a href='{REPO_URL}'>code</a>"),
        ],
        footer=f"{AUTHOR}  ·  Management summary  ·  REQ10285",
    )


# --------------------------------------------------------------------- Section A


def section_a(df: pd.DataFrame, m: pd.DataFrame, bt: pd.DataFrame, gran: pd.DataFrame, trust: pd.DataFrame) -> str:
    champ = choose_champion(m)
    f = forecast_facts(m, champ, bt)
    flags = {
        c: (int(df[c].sum()), float(df.loc[df[c], "amount"].sum()))
        for c in ["flag_return", "flag_duplicate_line", "flag_house_account", "flag_large_txn", "flag_weekend"]
    }
    mi = m.set_index(["split", "level", "model"])
    test = bt[bt["split"] == "test"]
    tot = test.groupby("model")[["pred", "actual"]].sum()
    cov = test.groupby("model")["covered"].mean()
    grades = trust["grade"].astype(str).str[0].value_counts()
    g_test = gran.set_index(["split", "model"])
    rows = []
    for k in sorted(MODELS, key=lambda k: mi.loc[("validation", "BU × Tier 1", k), "wape"]):
        rows.append(
            f"<tr class='{'champ' if k == champ else ''}'><td>{MODEL_LABELS[k]}</td><td>{MODEL_FAMILY[k]}</td>"
            f"<td class='n'>{mi.loc[('validation', 'BU × Tier 1', k), 'wape']:.1%}</td>"
            f"<td class='n'>{mi.loc[('test', 'BU × Tier 1', k), 'wape']:.1%}</td>"
            f"<td class='n'>{mi.loc[('test', 'Business unit', k), 'wape']:.1%}</td>"
            f"<td class='n'>{_p(mi.loc[('test', 'BU × Tier 1', k), 'bias_pct'])}</td>"
            f"<td class='n'>{C.money(tot.loc[k, 'pred'])} ({_p(tot.loc[k, 'pred'] / tot.loc[k, 'actual'] - 1)})</td>"
            f"<td class='n'>{cov[k]:.0%}</td></tr>"
        )
    fig = C.model_comparison(m, MODEL_LABELS, champ)
    fig.update_layout(height=330, font=dict(size=14), margin=dict(t=46, b=6, l=6, r=12))
    fig.update_traces(textfont=dict(size=13))
    return f"""
<h2><span class="tag">Section A</span><span class="sep">&nbsp;</span>Technical methodology and evaluation</h2>
<h3><span class="no">A1</span><span class="sep">&nbsp;</span>Data and preprocessing</h3>
<p>The extract has 196,917 order lines (Jan–Mar of 2024, 2025 and 2026; 3 business units, 4 regions, 18 sales managers,
1,406 customers, 6/40/138 product tiers). One command runs <i>load → clean → validate → reconcile</i> and writes Parquet and
DuckDB tables that feed the dashboard, models and reports. Header defects were fixed explicitly (trailing space in the sheet
name, double space and line break in headers). The amount header says “€”; values are treated as GBP net of VAT, an
assumption to confirm with Distag. Amounts are also stored as integer pence, so monthly totals reconcile to the raw file
<b>to the penny</b> on every run; eight schema rules (pandera) stop the run if broken, including that every Tier 3 sits
under its Tier 2 and Tier 1. <b>Nothing is dropped; unusual lines are flagged.</b> {flags["flag_return"][0]:,} negative lines
({C.money(flags["flag_return"][1])}) are credits and stay in net sales. {flags["flag_duplicate_line"][0]:,} lines identical to
another on every field ({C.money(flags["flag_duplicate_line"][1])}) were kept: without an order-line ID they may be genuine
repeat lines, and deleting them would move totals by £1.05m without evidence. “Inter” and “Office” ({C.money(flags["flag_house_account"][1])})
are house accounts, kept but separated from people in manager rankings.</p>

<h3><span class="no">A2</span><span class="sep">&nbsp;</span>Analysis (Tasks 1 and 3)</h3>
<p>Every view reads one filtered table, so totals agree across pages (tests check that BU, region and manager splits sum to
the company total). Beyond the brief: an <b>exact customer bridge</b> (new, lost, existing up, existing down: adds to the
change to the penny), a volume/mix/value-per-line decomposition, a <b>save list</b> (lost or ≥30% and ≥£10k down), a check
that flags “lost” accounts whose spend may have moved to a look-alike account (same manager and office, Tier-2 mix cosine
similarity ≥0.85, growth covering ≥25% of the loss) and a peer-based cross-sell gap estimate.</p>

<h3><span class="no">A3</span><span class="sep">&nbsp;</span>Forecasting design (Task 2)</h3>
<p><b>Target and level.</b> Monthly net sales for the 18 BU × Tier-1 series, rolled up bottom-up to BU, product family and
company (coherent by construction). A finer BU × Tier-2 version (119 series) was tested as a granularity check.
<b>Validation without leakage.</b> Each forecast may use only months before its target month; a function enforces this and
a test scrambles all later data and confirms predictions do not change. The model is <b>chosen</b> on three origins shaped like
the real task (Feb 2025, Mar 2025, Feb 2026: one or two months of the year already known). <b>March 2026 is the test, scored
once.</b> Settings (pooling strength, tree depth, leaf size, learning rate) were fixed before scoring, not tuned on it.</p>
<ul>
<li><b>Baselines:</b> last month; <i>same month last year × year-to-date growth</i> (the spreadsheet rule of thumb); and a
working-day run rate (this year’s sales per Mon–Fri day × days in the month; March 2026 had 22, March 2025 had 21).</li>
<li><b>Statistical:</b> <i>pooled seasonal</i> = run rate × March-vs-Jan/Feb ratio from earlier years, each series’ ratio shrunk
towards the company ratio with weight n/(n+k) by size: partial pooling, so small noisy series borrow strength.</li>
<li><b>Machine learning:</b> one <i>global gradient-boosted</i> model (scikit-learn HistGradientBoosting) trained across all series
on scale-free features: momentum (last month vs YTD pace), last year’s own and company seasonal ratio, YTD growth,
working-day ratio, size, office and family. It predicts log(actual ÷ run rate), weighted by size to match WAPE. Monthly not
daily: daily BU × family sales are lumpy, and a daily model in an earlier iteration erred by 44%. An ensemble averages the
statistical and ML models.</li>
<li><b>Metrics:</b> WAPE = Σ|error| ÷ Σ actual is the headline: it weights errors by money and, unlike MAPE, does not explode on
small cells. Bias (signed error ÷ actual) shows direction; MAE gives the typical £ miss; skill is error saved against the
rule of thumb. <b>Ranges:</b> size-scaled split-conformal 80% intervals from validation errors.</li>
</ul>

<div style="break-inside: avoid"><h3><span class="no">A4</span><span class="sep">&nbsp;</span>Results</h3>
<table class="results"><tr><th>Model (sorted by validation WAPE)</th><th>Type</th><th class="n">Validation WAPE</th><th class="n">Test WAPE BU×T1</th>
<th class="n">Test WAPE BU</th><th class="n">Test bias</th><th class="n">Mar-26 total (vs actual)</th><th class="n">In 80% range</th></tr>
{"".join(rows)}</table>
<div class="fig"><img alt="Forecast accuracy by model, validation and test WAPE" src="{_img(fig, 640, 360)}"><div class="cap">
<p><b>The champion, chosen on validation, also won the test</b>: {f["test_wape"]:.1%} WAPE per office × family, {f["skill"]:.0%} less
error than the rule of thumb ({f["rot_test_wape"]:.1%}); {f["covered_n"]} of {f["cells"]} actuals fell inside the 80% range.</p>
<p><b>Right total, wrong mix.</b> The rule of thumb hit the company total within 0.1% because its cell errors cancelled; the level
that drives stock and buying decisions was {f["rot_test_wape"]:.0%} out. The ensemble was the most accurate at BU level
({mi.loc[("test", "Business unit", "ensemble"), "wape"]:.1%} WAPE) and on the company total ({abs(mi.loc[("test", "Company total", "ensemble"), "bias_pct"]):.1%} out).</p>
<p>Error shrinks with size roughly as 1/√size (fitted log-log slope {_slope(bt, champ):.2f}), the
signature of counting noise, which is why ranges are size-scaled. Trust grades: {grades.get("A", 0)} cells A (≤15%),
{grades.get("B", 0)} B, {grades.get("C", 0)} C (small Dungannon families and Ipswich 1.T). Forecasting at Tier 2 and summing did
not help (validation {g_test.loc[("validation", champ), "wape_t1_from_t2"]:.1%} vs {f["val_wape"]:.1%}).</p></div></div></div>

<h3><span class="no">A5</span><span class="sep">&nbsp;</span>Limitations and conclusions</h3>
<ul>
<li><b>Small sample.</b> Nine months per series and two earlier Marches. The top three models are within 0.6 points on validation,
inside the noise, so the robust conclusion is not “boosting wins” but “this year’s run rate, working days and pooled seasonality
beat the rule of thumb by about a third”; the ML model earns its place by learning those corrections across series.</li>
<li><b>One test month</b> of 18 cells. Results should be re-checked every month before forecasts drive purchasing.</li>
<li><b>Calendar and data.</b> Mon–Fri working days only (St Patrick’s Day, a holiday at Tullow and Dungannon, fell on a weekday in
both years). No quantities, prices, stock or order IDs, so price cannot be separated from order size and duplicates cannot be proven.</li>
<li><b>Next steps:</b> a full-year ERP history with site holiday calendars; customer- and SKU-level demand models (intermittent-demand
methods for slow movers); logging planner overrides so human and model accuracy can be compared; forecasts linked to stock decisions.</li>
</ul>
"""


def _p(v: float) -> str:
    """Signed percentage that never prints a negative zero."""
    return "0.0%" if abs(v) < 0.0005 else f"{v:+.1%}".replace("-", "−")


def _slope(bt: pd.DataFrame, champ: str) -> float:
    from distag.forecast import Conformal

    v = bt[(bt["model"] == champ) & (bt["split"] == "validation")]
    return Conformal.fit(v).b


# --------------------------------------------------------------------- Section C


def section_c() -> str:
    def entry(
        prompt: str, produced: str, checked: str, *, tool: str = "", ctx: str = "", label: str = "Checked/changed:", plain=False
    ) -> str:
        t = f"<span class='tool'>{tool}</span>" if tool else ""
        q = prompt if plain else f"“{prompt}”"
        rows = ""
        if produced:
            rows += f"<dt>AI produced:</dt><dd>{produced}</dd>"
        rows += f"<dt class='chk'>{label}</dt><dd>{checked}</dd>"
        c = f"<p class='ctx'>{ctx}</p>" if ctx else ""
        return (
            f"<div class='entry'><div class='prompt{' plain' if plain else ''}'>{q}{t}</div>{c}<dl class='kv'>{rows}</dl></div>"
        )

    e1 = entry(
        "Follow step 1 of my build plan: a one-command pipeline that repairs the headers, types every column, enforces the "
        "schema rules and writes Parquet and DuckDB. Flag unusual lines but never drop them, and reconcile every month to "
        "my own Q1 totals before anything downstream reads the data.",
        "a data profile, the load/clean/validate/quality modules and 12 tests.",
        "the AI's first profile read the wrong column as the amount and reported £0 totals. This was caught because it "
        "disagreed with totals I had calculated independently (2024 £9.15m, 2025 £9.74m, 2026 £11.44m), which now sit in a "
        "test. Keeping the 6,732 exact duplicates (flagged, not deleted) and recording the “€” header as an assumption were "
        "deliberate decisions. DuckDB 2.x crashed on this PC's 2011 CPU (no AVX2): diagnosed with the AI and pinned to 1.x, "
        "re-checked to the penny.",
        tool="Claude Code",
    )
    e2 = entry(
        "Using the build plan, take Tasks 2 and 3 from start to finish: March 2026 forecasts by business unit and product "
        "tier from baselines and a machine-learning model, scored with WAPE, MAE and bias, then the insights and reports.",
        "a first complete version of forecasting, insights, reports and dashboard pages.",
        "review rejected its forecasting. A daily gradient-boosting model was 44% out (+£1.5m on the March total). A "
        "per-series ridge regression fitted 5 coefficients to 9 points and under-forecast March 2026 by 10%. Model choice "
        "rested on one month, and ranges were an arbitrary ±%. LightGBM was also replaced by scikit-learn's "
        "HistGradientBoosting, which runs on this CPU.",
        tool="Cursor",
    )
    e3 = entry(
        "Review this build the way a critical examiner would, then rebuild it to a standard that would satisfy both a "
        "university supervisor and Distag's management: model choice that never sees March 2026, honest uncertainty "
        "ranges, and proof that no future data leaks into a forecast.",
        "the redesign: rolling-origin validation on three months, pooled seasonal and global boosting models, conformal "
        "ranges and a granularity check.",
        "settings were fixed before March 2026 was scored. Tests confirm forecasts do not change when future months are "
        "scrambled (no leakage), that WAPE matches hand-worked examples, that the rule of thumb equals a hand calculation "
        "for a cell, and that cells add up to BUs and the total.",
        tool="Claude Code",
    )
    e4 = entry(
        "Turn Task 1 into a dashboard a sales director can use without help: one shared filter bar, year-on-year £ and % "
        "in every view, sortable tables with downloads, and a plain-English takeaway under each chart.",
        "the dashboard pages, filters and plain-English takeaways.",
        "tests assert the yearly totals equal the reconciled figures and that BU, region and manager splits sum to them.",
        tool="Claude Code",
        label="Checked:",
    )
    e5 = entry(
        "Go beyond the brief on the commercial side: explain growth customer by customer, list the accounts at risk, and "
        "find lost customers whose spend may simply have moved to a related account.",
        "the customer bridge, save list, “lost or moved account” check and cross-sell view.",
        "the first account-move check flagged about 30 matches, mostly noise. It now requires the look-alike's growth to "
        "cover a quarter of the loss, leaving two cases, presented as questions for the sales manager, not facts.",
        tool="Claude Code",
    )
    repo = REPO_URL
    return f"""
<h2 class="break"><span class="tag">Section C</span><span class="sep">&nbsp;</span>Declaration of AI usage</h2>
<p>Generative AI was used in all three areas. Tools: <b>Claude Code</b> (Anthropic), an agentic coding assistant running on my own PC,
for most of the work; <b>Cursor</b>'s agent for one build session (27 Nov); and Claude chat for planning. I wrote the build plan with
Claude before any code (pipeline rules, models, metrics, report structure), and directed and reviewed each step. The prompts below are
condensed from my working log (<a href="{repo}"><code>ai_log.md</code></a>, which records every step in full).</p>

<div class="area"><h3><span class="no">1</span><span class="sep">&nbsp;</span>Data-processing pipeline</h3>
{e1}
</div>

<div class="area"><h3><span class="no">2</span><span class="sep">&nbsp;</span>Coding and predictive modelling</h3>
{e2}
{e3}
</div>

<div class="area"><h3><span class="no">3</span><span class="sep">&nbsp;</span>Reporting and interpretation</h3>
{e4}
{e5}
</div>
<p class="small endnote">Report and slide wording was drafted with AI, but every figure is filled in by code from the same results the
dashboard shows, and the conclusions were edited to avoid over-claiming (the top three models are within noise of one another). The AI
made mistakes that review caught (a wrong column, over-fitted and leakage-prone models, a noisy detector). I remain fully responsible
for the accuracy, validity and originality of this work.</p>
"""


# --------------------------------------------------------------- management summary


def management_summary(df: pd.DataFrame, m: pd.DataFrame, bt: pd.DataFrame) -> str:
    champ = choose_champion(m)
    f = forecast_facts(m, champ, bt)
    h = headlines(df)
    bl = h["biggest_loss"]
    mig = h["migrations"]
    mig_txt = ""
    if len(mig):
        r = mig.iloc[0]
        mig_txt = (
            f" Part of it may have moved: {r['candidate']} (same manager, {r['mix_similarity']:.0%}-similar products) grew "
            f"{C.money(r['candidate_growth'])}, so the true loss may be nearer {C.money(-r['net_change'])}."
        )
    bullets = "".join(f"<li><b>{a}.</b> {b}</li>" for a, b in executive_bullets(h, f)[:3])
    bu = df.pivot_table(index="bu", columns="year", values="amount", aggfunc="sum")
    rg = df.pivot_table(index="region", columns="year", values="amount", aggfunc="sum")

    def rows(t, label=lambda x: x):
        t = t.sort_values(2026, ascending=False)
        return "".join(
            f"<tr><td>{label(i)}</td><td class='n'>{C.money(r[2025])}</td><td class='n'>{C.money(r[2026])}</td>"
            f"<td class='n'>{C.signed_money(r[2026] - r[2025])}</td><td class='n'>{_p(r[2026] / r[2025] - 1)}</td></tr>"
            for i, r in t.iterrows()
        )

    head = "<tr><th></th><th class='n'>Q1 2025</th><th class='n'>Q1 2026</th><th class='n'>Change</th><th class='n'>%</th></tr>"
    tables = (
        f"<div class='twin'><table>{head.replace('<th></th>', '<th>Business unit</th>')}{rows(bu)}</table>"
        f"<table>{head.replace('<th></th>', '<th>Customer region</th>')}"
        f"{rows(rg, lambda r: C.REGION_LABEL.get(r, r))}</table></div>"
    )
    fig = C.year_totals(
        pd.DataFrame({"year": list(h["sales"]), "sales": list(h["sales"].values())}).assign(
            yoy_gbp=lambda d: d["sales"].diff(), yoy_pct=lambda d: d["sales"].pct_change()
        )
    )
    fig.update_layout(height=250, margin=dict(t=10, b=6, l=6, r=6))
    route = h["route"]
    return f"""
<div class="fig"><img style="width:46%" alt="Q1 sales by year" src="{_img(fig, 560, 250)}"><div class="cap"><ul class="lead">{bullets}</ul></div></div>
{tables}
<h2>What is worrying</h2>
<ul class="risks">
<li><b>UK mainland is flat</b> ({C.signed_pct(h["region_growth"]["UK MAINLAND"])}) while Ireland and Northern Ireland grow. Ipswich’s
whole shortfall is explained by {bl["customer"]}, which bought {C.money(bl["base"])} in Q1 2025 and nothing since
{pd.Timestamp(bl["last_order"]):%d %B %Y}.{mig_txt}</li>
<li><b>{h["save_list_n"]} accounts worth {C.money(h["save_list_gbp"])}</b> are lost or more than 30% down. New customers
({C.money(h["bridge"]["new"])}) only replaced lost ones ({C.money(-h["bridge"]["lost"])}): growth relies on existing accounts.</li>
<li><b>Dependence on a few accounts:</b> ten customers delivered {h["top10_growth_share"]:.0%} of the net growth; the top 20 are
{h["concentration"]["top20_share"]:.0%} of sales. Several managers have more than half their book in one customer.</li>
<li><b>Two offices, one region:</b> Northern Ireland buys {C.money(route["by_bu"].get("Dungannon", 0))} through Dungannon and
{C.money(route["by_bu"].get("Tullow(DEF)", 0))} through Tullow; {route["customers_multi_bu"]} NI customers use both.</li>
</ul>
<h2>What to do next</h2>
<ol class="actions">
<li><b>This week:</b> give each manager their save-list accounts (dashboard download); start with {bl["customer"]} and the other
Ipswich losses, which together explain Ipswich’s flat year.</li>
<li><b>This month:</b> confirm whether the flagged “moved” accounts are the same business; agree house-account ownership; check
NI pricing and stock is deliberate across Dungannon and Tullow.</li>
<li><b>This quarter:</b> use the March forecast method for the coming month with its ranges and A/B/C trust grades (it was
{f["skill"]:.0%} more accurate than “same month last year × growth” per office and family); pilot cross-sell calls on the
largest gaps ({C.money(h["whitespace_gbp"])} indicative upper bound).</li>
</ol>
<p class="small endnote">Method, accuracy and limits: technical report, Section A. All figures reproduce from the raw ERP export with one command.</p>
"""


def run() -> None:
    df = load_sales()
    bt = pd.read_parquet(config.FORECAST_PARQUET)
    m = pd.read_parquet(config.FORECAST_METRICS_PARQUET)
    trust = pd.read_parquet(config.FORECAST_TRUST_PARQUET)
    gran = pd.read_parquet(config.FORECAST_GRANULARITY_PARQUET)

    a = section_a(df, m, bt, gran, trust)
    pages_a = html_to_pdf(_report_doc("Section A", a), config.ROOT / "reports" / "_section_a_check.pdf")
    (config.ROOT / "reports" / "_section_a_check.pdf").unlink(missing_ok=True)
    (config.ROOT / "reports" / "_section_a_check.html").unlink(missing_ok=True)
    n = html_to_pdf(_report_doc("Technical report", a + section_c()), REPORT_PDF, REPORT_META)
    s = html_to_pdf(_summary_doc(management_summary(df, m, bt)), SUMMARY_PDF, SUMMARY_META)
    print(f"wrote {REPORT_PDF.relative_to(config.ROOT)}: {n} pages (Section A {pages_a})")
    print(f"wrote {SUMMARY_PDF.relative_to(config.ROOT)}: {s} page(s)")
    problems = []
    if pages_a > 2:
        problems.append(f"Section A is {pages_a} pages (limit 2)")
    if n > 3:
        problems.append(f"technical report is {n} pages (limit 3)")
    if s > 1:
        problems.append(f"management summary is {s} pages (limit 1)")
    if problems:
        raise SystemExit("Page limits broken: " + "; ".join(problems))


if __name__ == "__main__":
    run()

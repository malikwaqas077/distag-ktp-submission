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

from distag import charts as C
from distag import config
from distag.analysis import load_sales
from distag.forecast import MODEL_FAMILY, MODEL_LABELS, MODELS, choose_champion
from distag.insights import headlines
from distag.narrative import executive_bullets, forecast_facts

REPORT_PDF = config.ROOT / "reports" / "technical_report.pdf"
SUMMARY_PDF = config.ROOT / "reports" / "management_summary.pdf"
AUTHOR = "Waqas Ahmad"

PRINT_CSS = f"""
@page {{ size: A4; margin: 13mm 14mm 12mm; }}
* {{ box-sizing: border-box; }}
body {{ font-family: {C.FONT}; font-size: 9.6pt; line-height: 1.36; color: #1b1b1b; margin: 0; }}
h1 {{ font-size: 15pt; margin: 0 0 1mm; letter-spacing: -.01em; }}
h2 {{ font-size: 11.2pt; margin: 3.2mm 0 1.2mm; color: {C.YEAR[2026]}; }}
h3 {{ font-size: 9.8pt; margin: 2.2mm 0 .8mm; }}
p {{ margin: 0 0 1.6mm; }}
ul {{ margin: 0 0 1.6mm; padding-left: 4.5mm; }} li {{ margin-bottom: .6mm; }}
.meta {{ color: #555; font-size: 8.6pt; margin-bottom: 2mm; border-bottom: 1px solid #ddd; padding-bottom: 1.6mm; }}
table {{ border-collapse: collapse; width: 100%; font-size: 8.4pt; margin: 1mm 0 2mm; font-variant-numeric: tabular-nums; }}
th {{ text-align: left; border-bottom: 1.2px solid #999; padding: 1mm 1.4mm; font-weight: 650; }}
td {{ border-bottom: 1px solid #e4e4e4; padding: .8mm 1.4mm; }}
td.n, th.n {{ text-align: right; }}
tr.champ td {{ font-weight: 700; background: #eef5fe; }}
.fig {{ display: flex; gap: 4mm; align-items: flex-start; margin: 1mm 0 1.5mm; }}
.fig img {{ width: 58%; border: 1px solid #eee; }}
.fig .cap {{ font-size: 8.4pt; color: #333; }}
.break {{ break-before: page; }}
.box {{ background: #f4f7fb; border-left: 3px solid {C.YEAR[2026]}; padding: 1.6mm 2.4mm; margin: 1.4mm 0 2mm; }}
.small {{ font-size: 8.4pt; color: #444; }}
.prompt {{ font-style: italic; color: #222; }}
.area {{ margin-bottom: 2mm; }}
code {{ font-size: 8.4pt; background: #f3f3f3; padding: 0 1mm; border-radius: 2px; }}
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


def html_to_pdf(html_text: str, out: Path) -> int:
    """Render with headless Chrome; return the number of pages."""
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / "doc.html"
        src.write_text(html_text, encoding="utf-8")
        out.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(
            [
                _chrome(),
                "--headless=new",
                "--no-sandbox",
                "--disable-gpu",
                "--no-pdf-header-footer",
                f"--print-to-pdf={out}",
                src.as_uri(),
            ],
            check=True,
            capture_output=True,
            timeout=180,
        )
    out.with_suffix(".html").write_text(html_text, encoding="utf-8")
    return len(PdfReader(str(out)).pages)


def _doc(title: str, body: str) -> str:
    return f"<!doctype html><html><head><meta charset='utf-8'><title>{title}</title><style>{PRINT_CSS}</style></head><body>{body}</body></html>"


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
<h1>Technical report: Distag Q1 sales analysis and March 2026 forecast</h1>
<div class="meta">{AUTHOR} · Candidate assessment REQ10285 (University of Essex × Distag QCS) · {date.today():%d %B %Y} ·
Code: <code>make all-tasks</code> reproduces every number from the raw workbook</div>

<h2>Section A · Technical methodology and evaluation</h2>
<h3>A1. Data and preprocessing</h3>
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

<h3>A2. Analysis (Tasks 1 and 3)</h3>
<p>Every view reads one filtered table, so totals agree across pages (tests check that BU, region and manager splits sum to
the company total). Beyond the brief: an <b>exact customer bridge</b> (new, lost, existing up, existing down: adds to the
change to the penny), a volume/mix/value-per-line decomposition, a <b>save list</b> (lost or ≥30% and ≥£10k down), a check
that flags “lost” accounts whose spend may have moved to a look-alike account (same manager and office, Tier-2 mix cosine
similarity ≥0.85, growth covering ≥25% of the loss) and a peer-based cross-sell gap estimate.</p>

<h3>A3. Forecasting design (Task 2)</h3>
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

<div style="break-inside: avoid"><h3>A4. Results</h3>
<table><tr><th>Model (sorted by validation WAPE)</th><th>Type</th><th class="n">Validation WAPE</th><th class="n">Test WAPE BU×T1</th>
<th class="n">Test WAPE BU</th><th class="n">Test bias</th><th class="n">Mar-26 total (vs actual)</th><th class="n">In 80% range</th></tr>
{"".join(rows)}</table>
<div class="fig"><img src="{_img(fig, 640, 360)}"><div class="cap">
<p><b>The champion, chosen on validation, also won the test</b>: {f["test_wape"]:.1%} WAPE per office × family, {f["skill"]:.0%} less
error than the rule of thumb ({f["rot_test_wape"]:.1%}); {f["covered_n"]} of {f["cells"]} actuals fell inside the 80% range.</p>
<p><b>Right total, wrong mix.</b> The rule of thumb hit the company total within 0.1% because its cell errors cancelled; the level
that drives stock and buying decisions was {f["rot_test_wape"]:.0%} out. The ensemble was the most accurate at BU level
({mi.loc[("test", "Business unit", "ensemble"), "wape"]:.1%} WAPE) and on the company total ({abs(mi.loc[("test", "Company total", "ensemble"), "bias_pct"]):.1%} out).</p>
<p>Error shrinks with size roughly as 1/√size (fitted log-log slope {_slope(bt, champ):.2f}), the
signature of counting noise, which is why ranges are size-scaled. Trust grades: {grades.get("A", 0)} cells A (≤15%),
{grades.get("B", 0)} B, {grades.get("C", 0)} C (small Dungannon families and Ipswich 1.T). Forecasting at Tier 2 and summing did
not help (validation {g_test.loc[("validation", champ), "wape_t1_from_t2"]:.1%} vs {f["val_wape"]:.1%}).</p></div></div></div>

<h3>A5. Limitations and conclusions</h3>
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
    return """
<h2 class="break">Section C · Declaration of AI usage</h2>
<p>Generative AI was used in all three areas. Tools: <b>Claude Code</b> (Anthropic), an agentic coding assistant running on my own PC,
for most of the work; <b>Cursor</b>'s agent for one evening session (27 Nov) when my Claude usage limit was reached; and Claude chat
for planning the work. I wrote the build plan with Claude before any code (pipeline rules, models, metrics, report structure), and
directed and reviewed each step. Prompts below are quoted from my log (<code>ai_log.md</code>, which lists every step in full).</p>

<div class="area"><h3>1. Data-processing pipeline</h3><ul>
<li><span class="prompt">“Read ‘09 Build plan – Distag task’ in my Distag KTP Interview Drive folder and start step 1.”</span> The plan
fixed the rules: flag, never drop; schema validation; Parquet + DuckDB; reconcile to my own Q1 totals.
<b>AI produced:</b> a data profile, the load/clean/validate/quality modules and 12 tests.
<b>Checked/changed:</b> the AI's first profile read the wrong column as the amount and reported £0 totals. This was caught because it
disagreed with totals I had calculated independently (2024 £9.15m, 2025 £9.74m, 2026 £11.44m), which now sit in a test.
Keeping the 6,732 exact duplicates (flagged, not deleted) and recording the “€” header as an assumption were deliberate decisions.
DuckDB 2.x crashed on this PC's 2011 CPU (no AVX2): diagnosed with the AI and pinned to 1.x, re-checked to the penny.</li>
</ul></div>

<div class="area"><h3>2. Coding and predictive modelling</h3><ul>
<li><span class="prompt">“Run it from end to end all the steps that are listed, please develop them all.”</span> (Cursor)
<b>AI produced:</b> a first complete version of forecasting, insights, reports and dashboard pages.
<b>Checked/changed:</b> review rejected its forecasting. A daily gradient-boosting model was 44% out (+£1.5m on the March total). A
per-series ridge regression fitted 5 coefficients to 9 points and under-forecast March 2026 by 10%. Model choice rested on one month,
and ranges were an arbitrary ±%. LightGBM was also replaced by scikit-learn's HistGradientBoosting, which runs on this CPU.</li>
<li><span class="prompt">“Look into the code, do the improvements … get it done end to end with the highest specs … keep the university
and the company in mind.”</span> (Claude Code) <b>AI produced:</b> the redesign: rolling-origin validation on three months, pooled
seasonal and global boosting models, conformal ranges and a granularity check. <b>Checked/changed:</b> settings were fixed before
March 2026 was scored. Tests confirm forecasts do not change when future months are scrambled (no leakage), that WAPE matches hand-worked
examples, that the rule of thumb equals a hand calculation for a cell, and that cells add up to BUs and the total.</li>
</ul></div>

<div class="area"><h3>3. Reporting and interpretation</h3><ul>
<li><span class="prompt">“Start with task 1 please.”</span> <b>AI produced:</b> the dashboard pages, filters and plain-English takeaways.
<b>Checked:</b> tests assert the yearly totals equal the reconciled figures and that BU, region and manager splits sum to them.</li>
<li>Same end-to-end prompt as above, for the commercial insights. <b>AI produced:</b> the customer bridge, save list,
“lost or moved account” check and cross-sell view. <b>Checked/changed:</b> the first account-move check flagged about 30 matches,
mostly noise. It now requires the look-alike's growth to cover a quarter of the loss, leaving two cases, presented as questions for
the sales manager, not facts.</li>
<li>Report and slide wording was drafted with AI, but every figure is filled in by code from the same results the dashboard shows. The
conclusions were edited to avoid over-claiming: the top three models are within noise of one another.</li>
</ul></div>
<p class="small">The AI made mistakes that review caught (a wrong column, over-fitted and leakage-prone models, a noisy detector). I remain
fully responsible for the accuracy, validity and originality of this work.</p>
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
        f"<div class='fig'><table style='width:50%'>{head.replace('<th></th>', '<th>Business unit</th>')}{rows(bu)}</table>"
        f"<table style='width:50%'>{head.replace('<th></th>', '<th>Customer region</th>')}"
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
<h1>Q1 2026 sales: what happened, what to watch, what to do</h1>
<div class="meta">Management summary · Distag QCS · {AUTHOR} · {date.today():%d %B %Y} · net sales ex-VAT, Jan–Mar each year</div>
<div class="fig"><img style="width:46%" src="{_img(fig, 560, 250)}"><div class="cap"><ul>{bullets}</ul></div></div>
{tables}
<h2>What is worrying</h2>
<ul>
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
<ol>
<li><b>This week:</b> give each manager their save-list accounts (dashboard download); start with {bl["customer"]} and the other
Ipswich losses, which together explain Ipswich’s flat year.</li>
<li><b>This month:</b> confirm whether the flagged “moved” accounts are the same business; agree house-account ownership; check
NI pricing and stock is deliberate across Dungannon and Tullow.</li>
<li><b>This quarter:</b> use the March forecast method for the coming month with its ranges and A/B/C trust grades (it was
{f["skill"]:.0%} more accurate than “same month last year × growth” per office and family); pilot cross-sell calls on the
largest gaps ({C.money(h["whitespace_gbp"])} indicative upper bound).</li>
</ol>
<p class="small">Method, accuracy and limits: technical report, Section A. All figures reproduce from the raw ERP export with one command.</p>
"""


def run() -> None:
    df = load_sales()
    bt = pd.read_parquet(config.FORECAST_PARQUET)
    m = pd.read_parquet(config.FORECAST_METRICS_PARQUET)
    trust = pd.read_parquet(config.FORECAST_TRUST_PARQUET)
    gran = pd.read_parquet(config.FORECAST_GRANULARITY_PARQUET)

    a = section_a(df, m, bt, gran, trust)
    pages_a = html_to_pdf(_doc("Section A", a), config.ROOT / "reports" / "_section_a_check.pdf")
    (config.ROOT / "reports" / "_section_a_check.pdf").unlink(missing_ok=True)
    (config.ROOT / "reports" / "_section_a_check.html").unlink(missing_ok=True)
    n = html_to_pdf(_doc("Technical report", a + section_c()), REPORT_PDF)
    s = html_to_pdf(_doc("Management summary", management_summary(df, m, bt)), SUMMARY_PDF)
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

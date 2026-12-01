# AI usage log

Kept as the work happens. Feeds Section C (Declaration of AI Usage) of the report.
Tool: Claude Code (Anthropic), running on my own PC. Areas follow the brief:
**(A) data pipeline, (B) coding and modelling, (C) reporting and interpretation.**

Format: date · area · prompt (verbatim or close) · what the AI produced · how I checked or changed it.

---

## 2026-11-27 · Step 1: data pipeline

**1. Area A · Prompt:** "Read '09 Build plan - Distag task' in my Distag KTP Interview Drive
folder and start step 1." (The plan specifies: one-command pipeline, rename columns, fix
header encoding, pandera validation, flag-don't-drop, Parquet + DuckDB, auto quality report,
reconcile to agreed Q1 totals.)

- **AI produced:** a profile of the raw sheet (row counts, unique values, date range,
  negatives, duplicates), then the modules `config`, `load`, `clean`, `validate`, `quality`,
  `pipeline`, 12 tests and a Makefile.
- **Checked / changed:**
  - The AI's first profiling script read the wrong column as the amount (index 8 =
    Business Unit) and reported £0 totals. Caught immediately because it disagreed with the
    totals I had already calculated; corrected to the amount column.
  - Totals reconciled against my independently calculated Q1 figures (2024 £9.15m,
    2025 £9.74m, 2026 £11.44m, Mar 2026 £4.05m) and the 2,190 negative rows (-£282k).
  - Decided with the AI that 6,732 exact-duplicate rows are **flagged, not removed**:
    the export has no order-line ID, so they may be genuine repeat lines. Removing them
    would change totals by £1.05m without evidence.
  - The amount header reads "(€)". Treated as GBP per the brief context; recorded as an
    assumption to confirm, not silently "fixed".
  - Environment: DuckDB 2.x crashed (illegal instruction) on this PC's 2011 CPU (no AVX2);
    pinned DuckDB 1.5.x after testing older versions.

## 2026-11-27 · Task 1: management dashboard

**2. Area B · Prompt:** "start with task 1 please" (after clarifying Task 1 not Task 2;
build plan specifies Streamlit + Plotly, filters for year/BU/region/manager/Tier 1-2-3,
pages 1-5 for Overview, BUs, Regions, Managers, Products, sortable tables, CSV download,
plain-English takeaway per chart, standalone HTML fallback.)

- **AI produced:** `src/distag/analysis.py` (aggregations + YoY helpers),
  `app/dashboard.py` (Streamlit pages 1-5 with shared filters),
  `src/distag/export_html.py` (offline HTML), tests in `tests/test_analysis.py`,
  Makefile targets `dashboard` / `html`, README update.
- **Checked / changed:**
  - Overview YoY totals must match Step 1 reconciled Q1 figures
    (2024 £9.15m, 2025 £9.74m, 2026 £11.44m) — covered by `test_overall_matches_known_q1_totals`.
  - BU and region breakdowns must sum back to the overall year total
    (`test_bu_years_sum_to_overall`, `test_region_years_sum_to_overall`).
  - House accounts (Inter/Office) kept visible but separated on the managers page so they
    do not distort people rankings — matches the pipeline flag decision from Step 1.
  - Year colour palette chosen for consistency/accessibility (slate / teal / sand), not a
    default purple theme.

## 2026-11-27 · Tasks 2–3 + reports (end-to-end)

**3. Area B · Prompt:** "run it from end to end all the steps that are listed please
develop them all" — implement forecasting, insights, dashboard pages 6–8, Section A/C
and management summary per the Distag build plan.

- **AI produced:** `forecast.py` (5 models, March 2025 backtest + March 2026 hold-out,
  WAPE/MAE/bias, ranges), `insights.py` (growth bridge, concentration, won/lost,
  returns, manager book, working days), `report.py`, `run_all.py`, dashboard Forecast /
  Insights / Data quality tabs, tests.
- **Checked / changed:**
  - Used HistGradientBoosting instead of LightGBM so the ThinkCentre (no AVX2) can run it.
  - Primary model chosen from March-2025 bu_t1 WAPE only — March 2026 used only for final scoring.
  - March 2026 actual total still £4.05m; hierarchy totals = sum of BU×Tier-1 cells.
  - Reports generated from the same parquet/metric tables the dashboard reads.

## 2026-11-27 (evening) · Cursor agent session

The entry above ("Tasks 2–3 + reports") was produced by **Cursor's agent**, not Claude Code: my Claude usage limit
had been reached. Recorded here so Section C names both tools.

## 2026-11-28 · Review of the Cursor build, and the end-to-end rebuild (Claude Code)

**4. Areas B and C · Prompt (close paraphrase):** "Cursor tried to build everything we discussed. Look into the code,
do the improvements, and get it done end to end with the highest specs. Use your imagination. Keep the university and
the company in mind and do some digging about the company."

- **Review of the Cursor version found:**
  - `hgb_daily` (daily gradient boosting) was 44% WAPE and over-forecast the March 2026 total by £1.29m. The model
    used raw year/day-of-year features that trees cannot extrapolate.
  - The chosen "primary" model (per-series ridge, 5 coefficients on 9 points) under-forecast March 2026 by 9.8%.
  - Model choice rested on one month (March 2025). Ranges were ± a median % with no calibration.
  - The "mix" bar in the growth bridge was really the volume × price interaction, mislabelled.
  - Dashboard panels rendered empty (Streamlit HTML wrapping) and there were no Task 1 YoY tables with £ and %.
  - Author name in `pyproject.toml` did not match the application (must be "Waqas Ahmad").
- **AI produced (Claude Code):**
  - `forecast.py` rewritten: a `history()` information set, 3 validation origins + 1 test, six models (three
    baselines, pooled seasonal, global GBM on scale-free features, ensemble), size-scaled split-conformal 80% ranges,
    metrics at four levels, trust grades and a BU × Tier-2 granularity check.
  - `insights.py` rewritten: an exact customer bridge, an exact volume/mix/value decomposition, a save list, a
    "possible account move" detector, cross-sell whitespace, a manager scorecard and the NI route overlap.
  - New `charts.py` (shared, palette run through a colour-blind validator) and `narrative.py` (headlines from numbers).
  - New dashboard (8 pages), offline board pack, PDF report and summary with page-limit checks, PowerPoint deck.
  - 42 tests, including a leakage test that scrambles the future and synthetic data so CI runs without company data.
- **Checked / changed during the session:**
  - Prototyped models in scratch scripts first. Settings (pooling k = 3, GBM depth 3 / 20-row leaves / rate 0.05)
    were fixed *before* looking at the March 2026 score and not tuned afterwards.
  - Validation origins restricted to months shaped like the task (Feb/Mar with year-to-date known). January
    origins have no current-year information and would test a different problem.
  - Finer granularity (Tier 2/3, region) was tested and rejected: noisier and no better.
  - The account-move detector's first version flagged about 30 pairs, mostly noise. It now requires the
    look-alike's growth to cover ≥25% of the loss and keeps the best match: 2 cases (775→777, 457→479).
  - "Right total, wrong mix": the rule of thumb's company total was within 0.1% only because cell errors cancelled
    (20.7% at cell level). Reported both, so nobody concludes it is accurate.
  - Customer 775 (−£205k, Ipswich) checked by hand: last order 24 Mar 2025, same Tier-2 mix as Customer 777.
  - Public information on Distag (sites, divisions) used only for context. Product codes stay as given; the 2.H ↔
    Dungannon hydraulics link is stated as an inference.

## 2026-11-30 / 12-01 · Plain-English mode and "Ask Distag AI" (Claude Code)

**5. Area C · Prompt (close paraphrase):** "The dashboard is too complicated for a non-data-scientist team. Add a
chatbot that can explain any chart or table in simple words, and have it ask questions about the company so it learns
from people. Use the AI to make this stand out."

- **AI produced:** `assistant.py` (Claude API: cached data brief built from the dashboard's own functions, a read-only
  DuckDB SQL tool, a company-knowledge store the assistant writes to when people answer its questions), an assistant
  page, per-page suggested questions, a Plain-English switch with "In plain words" boxes on the forecast page.
- **Checked / changed:** the SQL tool rejects anything but a single SELECT (tested with DROP, DELETE, COPY, two
  statements); the credential check was initially too loose (the SDK only fails at request time), fixed so the page
  asks for a key instead of failing mid-demo; API keys stay in a git-ignored secrets file. Separately, another Claude
  session added light/dark theme support to the dashboard in the same period.

## 2026-12-01 · Interactive "Data & method" page and submission packaging (Claude Code)

**6. Area C · Prompt:** "make this flow more interactive please: raw Excel ─ load ─ clean (rename, type, flag) ─
validate (8 rules) ─ reconcile to the penny └─ sales.parquet ─ DuckDB ─ dashboard · forecasts · insights · reports"

- **AI produced:** the pipeline on the Data & method page as eight clickable steps, each showing figures recomputed
  live from the clean table (the eight rules re-checked, monthly reconciliation, flags with the lines behind them, a
  read-only SQL box), plus a "plant a bad row" demonstration that runs the real validator. `validate.rule_breaks()`
  shares the rule logic with the pipeline.
- **Checked / changed:** every planted bad row stops the validator and a clean sample passes; the live figures match
  the data-quality report (9/9 months, £0.00 difference); tests render every step.

**7. Area B · Prompt (handoff):** package the submission so the panel can look, run one command, or read the code.

- **AI produced:** `run.sh` / `run.bat`, pinned `requirements.txt` exported from `uv.lock`, workbook found under any
  `.xlsx` name in `data/raw/`, PDF steps skipped (not fatal) when no Chrome/Edge is installed.
- **Checked / changed:** run from an empty folder with a fresh virtual environment: everything rebuilt and all tests
  passed in 2 min 38 s; rebuilt quality, forecast and insight reports identical to the originals.

<!-- Add new entries below. Up to three key prompts per area go into the final declaration. -->

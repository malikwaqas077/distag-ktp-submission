# Distag QCS · Q1 sales intelligence

Candidate assessment REQ10285 · Machine Learning Software Engineer (KTP Associate) · University of Essex × Distag QCS
· Waqas Ahmad

Three years of January–March ERP sales (196,917 lines) turned into numbers management can trust, a March 2026
forecast that is 45% more accurate than the spreadsheet rule of thumb, and a short list of things to do on Monday.

## Three ways in

**A. Just look (nothing to install)**

- **Live demo:** https://waqas-thinkcentre-m91p.tail92ae0.ts.net:8443 runs on my own machine with everything set up,
  including the Ask Sprocket assistant. It will be taken down after the recruitment process.
- Offline copies are in the Google Drive folder linked in the submission email: the whole dashboard in one HTML file (opens in any browser),
  screenshots of every page, the technical report (Section A methods and evaluation, Section C AI declaration) and a
  one-page management summary.

**B. Run it yourself: one click** (needs Python 3.11 or newer)

1. Get the code: **Code → Download ZIP** on GitHub and unzip it (or `git clone` the repository).
   The task workbook is already included in `data/raw/`, so there is nothing to copy.
2. **Windows:** double-click `run.bat`. **macOS / Linux:** run `./run.sh` in a terminal.

It creates `.venv`, installs the pinned `requirements.txt`, rebuilds everything from the workbook (clean data, forecasts,
insights, board pack, PDFs, slides), runs the tests and opens the live dashboard on http://localhost:8501.
Takes about 3 minutes the first time, including installing the packages (2 min 38 s from an empty folder on a 2011 desktop PC); later runs skip the install. `./run.sh --no-dashboard` stops after the tests.
The PDF and slide steps need Google Chrome or Microsoft Edge; without one they are skipped and the ready-made copies are used.
With [uv](https://docs.astral.sh/uv/) and `make` instead: `make all-tasks` then `make dashboard`.

**C. Read the code**: see *Where things are* and *What to read first* below.

### Ask Sprocket (the AI assistant page) needs an API key; nothing else does

Every page, table, chart and forecast works without a key. Only **Ask Sprocket** and the two "let Sprocket look"
buttons call Claude (Anthropic). To switch it on, either

- set an environment variable before starting: `export ANTHROPIC_API_KEY=sk-ant-...` (Windows: `set ANTHROPIC_API_KEY=sk-ant-...`), or
- create `.streamlit/secrets.toml` containing `ANTHROPIC_API_KEY = "sk-ant-..."`, or paste a key on the page itself.

No key is included in this repository. The live demo above already has one.

## What the dashboard has

| Deliverable | Where | What it is |
|---|---|---|
| Management dashboard (live) | `./run.sh` → http://localhost:8501 | Pages for Task 1 (summary, business units, regions, managers, products), Task 2 (March forecast) and Task 3 (customers & actions, AI recommendations, data & method); filters for year, office, region, manager, Tier 1/2/3; sortable tables, CSV downloads; plain-English mode with a 'what this means' box per chart |
| Ask Sprocket, the AI sales assistant | first page of the dashboard | Answers questions about any chart or figure, looks things up with read-only SQL, draws charts in the chat, writes PDF / Excel reports on request, and saves what the team tells it as company knowledge. Needs a key (above) |
| Management dashboard (offline) | `reports/distag_board_pack.html` | The same content in one file |
| Technical report (≤3 pages) | `reports/technical_report.pdf` | Section A methods & evaluation · Section C AI declaration |
| Management summary | `reports/management_summary.pdf` | One page: what happened, what is worrying, what to do |
| Presentation | `reports/distag_presentation.pptx` and `.html` | The 10-minute talk. HTML version: ← → to move, N for notes |

## What to read first

1. `src/distag/pipeline.py`: the entry point for Step 1, raw Excel to trusted data in five lines of calls.
2. `src/distag/validate.py`: the eight rules that stop the run rather than let a wrong number through.
3. `src/distag/forecast.py`: Task 2; `history()` is what keeps every forecast blind to its own future.
4. `tests/test_forecast.py`: `test_no_leakage_scrambling_the_future_changes_nothing` and the hand-checked baselines.

## How it works

```
raw Excel ─ load ─ clean (rename, type, flag; never drop) ─ validate (8 rules) ─ reconcile to the penny
          └─ sales.parquet + DuckDB ─┬─ analysis.py   Task 1 views (YoY £ and %, both steps)
                                     ├─ forecast.py   Task 2 backtest, champion, conformal ranges
                                     ├─ insights.py   Task 3 bridges, save list, account moves, cross-sell
                                     └─ charts.py + narrative.py  ─→ dashboard · board pack · PDFs · slides
```

One chart module and one narrative module feed every output, so a number in the slides is the number in the
dashboard is the number in the report.

## Where things are

| Module | Job |
|---|---|
| `config.py` | Paths, column map, known values, business rules: every data decision in one place |
| `load.py` · `clean.py` · `validate.py` · `quality.py` · `pipeline.py` | Step 1: trusted data, flags, reconciliation, quality report |
| `analysis.py` | Filters and Task 1 aggregations |
| `forecast.py` | Panels, leakage-proof history, 6 models, rolling-origin backtest, conformal intervals, metrics |
| `metrics.py` | WAPE, MAE, bias |
| `insights.py` | Customer bridge, volume/mix/value, save list, possible account moves, whitespace, scorecards |
| `charts.py` | Every chart (colour-blind-checked palette, years = ordinal blues, offices = fixed colours) |
| `narrative.py` | Plain-English headlines generated from the numbers |
| `boardpack.py` · `report.py` · `deck.py` | Offline HTML, PDF reports (page limits checked), PowerPoint |
| `app/dashboard.py` | Streamlit dashboard |
| `run_all.py` | Every step above, in order (what `run.sh` / `run.bat` call) |
| `tests/` | 125 tests, listed below |

## Task 2 in one table (March 2026, BU × Tier 1)

| Model | Type | Validation WAPE | Test WAPE |
|---|---|---:|---:|
| **Global gradient boosting** (champion, chosen on validation) | ML | 14.9% | **11.4%** |
| Ensemble (statistical + ML) | combination | 15.1% | 11.6% |
| Pooled seasonal (partial pooling) | statistical | 15.5% | 13.1% |
| Working-day run rate | baseline | 15.8% | 15.4% |
| Last month | baseline | 17.4% | 22.4% |
| Same month last year × YTD growth (rule of thumb) | baseline | 23.0% | 20.7% |

Validation = Feb 2025, Mar 2025, Feb 2026; March 2026 scored once. Settings fixed before scoring. 16 of 18 March
actuals fell inside the 80% ranges. Full detail: `reports/forecast_metrics.md`, dashboard → March forecast.

## Tests

125 tests (`./run.sh` runs them; or `make test`): reconciliation to the penny; agreed Q1 totals; validation catches bad rows; Task 1 splits sum
to totals; **no leakage** (future months scrambled at every origin, forecasts unchanged); rule of thumb and run rate
equal hand calculations; champion choice ignores the test month; hierarchy is coherent; bridges add up exactly;
every dashboard page renders under six awkward filter combinations (one office, one year, one manager, no matches…).
Tests that need the confidential workbook skip themselves; the rest run in CI on a synthetic look-alike dataset.

## Assumptions (to confirm with Distag)

- Amounts are GBP net of VAT; the raw header shows "€".
- Negative lines are credits/returns and stay in net sales.
- "Inter" and "Office" are house accounts, not people.
- 6,732 exact-duplicate lines are kept and flagged: there is no order-line ID to prove they are errors.
- Working days are Mon–Fri; no site holiday calendar was available.

## Data protection

The analysis is of Distag QCS's commercial sales data. The workbook is included in `data/raw/` so the package runs
as delivered; please do not publish it or the outputs without Distag's permission. The dashboard listens on localhost only.

AI usage is logged in [`ai_log.md`](ai_log.md) and declared in Section C of the technical report.

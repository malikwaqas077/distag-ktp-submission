"""Central settings: file paths, column names and the business rules the pipeline checks.

Everything that is a "decision" about the data lives here, so it can be read and
questioned in one place rather than being scattered through the code.
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RAW_DIR = ROOT / "data" / "raw"


def _find_raw() -> Path:
    """The task workbook: data/raw/distag_raw.xlsx, or else the one .xlsx dropped into data/raw/ under any name
    (e.g. Distag_KTP_Candidate_Assessment.xlsx as it was emailed)."""
    default = RAW_DIR / "distag_raw.xlsx"
    if default.exists():
        return default
    found = sorted(p for p in RAW_DIR.glob("*.xlsx") if not p.name.startswith("~$"))
    return found[0] if found else default


RAW_XLSX = _find_raw()
RAW_SHEET = "Master Data "  # note: the sheet name in the file has a trailing space
PARQUET = ROOT / "data" / "processed" / "sales.parquet"
DUCKDB = ROOT / "data" / "distag.duckdb"
QUALITY_REPORT = ROOT / "reports" / "data_quality.md"

# Task 2 / Task 3 outputs
FORECAST_DIR = ROOT / "data" / "processed"
FORECAST_PARQUET = FORECAST_DIR / "forecasts.parquet"
FORECAST_METRICS_PARQUET = FORECAST_DIR / "forecast_metrics.parquet"
FORECAST_TRUST_PARQUET = FORECAST_DIR / "forecast_trust.parquet"
FORECAST_GRANULARITY_PARQUET = FORECAST_DIR / "forecast_granularity.parquet"
INSIGHTS_DIR = FORECAST_DIR / "insights"
FORECAST_METRICS = ROOT / "reports" / "forecast_metrics.md"
INSIGHTS_REPORT = ROOT / "reports" / "insights.md"
METHODS_REPORT = ROOT / "reports" / "section_a_methods.md"
AI_DECLARATION = ROOT / "reports" / "section_c_ai_declaration.md"
MGMT_SUMMARY = ROOT / "reports" / "management_summary.md"
TASK1_HTML = ROOT / "reports" / "task1_dashboard.html"

# Raw header -> short name. The amount header says "(€)" but the business reports in
# pounds (see README: currency assumption), so the column is simply called `amount`.
COLUMN_MAP = {
    "Post Date": "date",
    "Product  Tier 1": "t1",  # two spaces in the raw header
    "Product Tier 2": "t2",
    "Product Tier 3": "t3",
    "Customer: Name": "customer",
    "Customer: Sales Manager": "manager",
    "Customer: \nRegion ": "region",  # line break + trailing space in the raw header
    "Customer Sales: Amt (VAT Exc) (€)": "amount",
    "Business Unit": "bu",
}

# Values we expect to see. Anything else fails validation and stops the run.
KNOWN_BUS = {"Ipswich", "Tullow(DEF)", "Dungannon"}
KNOWN_REGIONS = {"UK MAINLAND", "IRELAND", "N.IRELAND", "WORLD REST OF"}
KNOWN_T1 = {"1.T", "2.H", "3.B", "4.P", "5.A", "6.O"}
YEARS = {2024, 2025, 2026}
MONTHS = {1, 2, 3}  # the extract covers January to March only

# "Sales managers" that are really internal/house accounts, not people.
HOUSE_ACCOUNTS = {"Inter", "Office"}

# A transaction is flagged "large" if its absolute value is in the top 0.1% of all lines.
LARGE_TXN_QUANTILE = 0.999

# Forecasting
FORECAST_SEED = 42
TARGET_MONTH = 3  # March held out for scoring

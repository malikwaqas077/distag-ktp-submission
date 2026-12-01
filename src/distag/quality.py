"""Step 1d: reconcile clean data back to the raw file and write the data-quality report."""

from datetime import datetime

import pandas as pd

from distag import config
from distag.validate import RULES


class ReconciliationError(AssertionError):
    pass


def reconcile(raw: pd.DataFrame, clean: pd.DataFrame) -> pd.DataFrame:
    """Compare row counts and pence totals per year-month, raw vs clean. Must match exactly."""
    raw_dates = pd.to_datetime(raw["Post Date"])
    raw_pence = (raw["Customer Sales: Amt (VAT Exc) (€)"] * 100).round().astype("int64")
    r = (
        pd.DataFrame({"year": raw_dates.dt.year, "month": raw_dates.dt.month, "p": raw_pence})
        .groupby(["year", "month"])["p"]
        .agg(raw_rows="size", raw_pence="sum")
    )
    c = clean.groupby(["year", "month"])["amount_pence"].agg(clean_rows="size", clean_pence="sum")
    rec = r.join(c, how="outer").fillna(0).astype("int64")
    rec["match"] = (rec.raw_rows == rec.clean_rows) & (rec.raw_pence == rec.clean_pence)
    if not rec["match"].all():
        raise ReconciliationError(f"Clean data does not reconcile to raw:\n{rec[~rec.match]}")
    return rec


def _gbp(pence: int | float) -> str:
    return f"£{pence / 100:,.2f}" if pence >= 0 else f"-£{-pence / 100:,.2f}"


def _flag_table(df: pd.DataFrame) -> str:
    rows = [
        ("flag_return", "Negative amount (return/credit)", "Kept: included in net sales"),
        ("flag_zero", "Zero amount", "Kept: no effect on totals, counts in line volumes"),
        (
            "flag_house_account",
            "Manager is a house account (Inter/Office)",
            "Kept: shown separately from named managers",
        ),
        (
            "flag_duplicate_line",
            "Identical to an earlier row on every column",
            "Kept: no order/line ID to prove a true duplicate",
        ),
        ("flag_weekend", "Posted on a Saturday or Sunday", "Kept: plausible ERP posting"),
        (
            "flag_large_txn",
            f"abs(amount) >= {_gbp(df.attrs['large_txn_threshold'] * 100)} (top 0.1%)",
            "Kept: reviewed, used for robustness checks",
        ),
    ]
    out = ["| Flag | Meaning | Rows | Value | Treatment |", "|---|---|---:|---:|---|"]
    for col, meaning, treatment in rows:
        m = df[col]
        out.append(f"| `{col}` | {meaning} | {int(m.sum()):,} | {_gbp(int(df.loc[m, 'amount_pence'].sum()))} | {treatment} |")
    return "\n".join(out)


def _consistency(df: pd.DataFrame) -> str:
    """Customers that appear under more than one manager / region / BU."""
    lines = []
    for col, label in [("manager", "sales manager"), ("region", "region"), ("bu", "business unit")]:
        n = df.groupby("customer")[col].nunique()
        multi = n[n > 1]
        lines.append(f"- {len(multi):,} of {len(n):,} customers appear under more than one {label}.")
    return "\n".join(lines)


def write_report(raw: pd.DataFrame, df: pd.DataFrame, rec: pd.DataFrame, path=config.QUALITY_REPORT):
    yearly = rec.groupby(level="year")[["raw_rows", "raw_pence", "clean_pence"]].sum()
    total_pence = int(df["amount_pence"].sum())

    rec_md = [
        "| Year | Month | Rows | Raw total | Clean total | Match |",
        "|---|---|---:|---:|---:|---|",
    ]
    for (y, m), r in rec.iterrows():
        rec_md.append(
            f"| {y} | {m} | {r.raw_rows:,} | {_gbp(r.raw_pence)} | {_gbp(r.clean_pence)} | {'yes' if r.match else '**NO**'} |"
        )
    yr_md = ["| Year | Rows | Net sales (Q1) |", "|---|---:|---:|"]
    for y, r in yearly.iterrows():
        yr_md.append(f"| {y} | {r.raw_rows:,} | {_gbp(r.clean_pence)} |")

    text = f"""# Data-quality report

_Generated automatically by `python -m distag.pipeline` on {datetime.now():%Y-%m-%d %H:%M}._

## Summary

- Source: `{config.RAW_XLSX.name}`, sheet `{config.RAW_SHEET!r}`.
- Rows in: **{len(raw):,}**. Rows out: **{len(df):,}**. Rows dropped: **{len(raw) - len(df)}**.
- Net sales, all periods: **{_gbp(total_pence)}**.
- Validation rules passed: **{len(RULES)} / {len(RULES)}** (the run stops if any fail).
- Reconciliation to the raw file: **{"exact to the penny" if rec.match.all() else "FAILED"}**
  for all {len(rec)} year-months.

## Q1 totals by year

{chr(10).join(yr_md)}

## Validation rules (all passed)

{chr(10).join(f"{i}. {r}" for i, r in enumerate(RULES, 1))}

## Flags raised (nothing is dropped)

{_flag_table(df)}

## Reconciliation, raw vs clean, by month

{chr(10).join(rec_md)}

## Consistency notes

{_consistency(df)}

## Fixes applied to the raw export

- Sheet name has a trailing space (`'Master Data '`); read explicitly.
- Header `Customer Sales: Amt (VAT Exc) (€)` relabelled to `amount`. The header symbol
  reads "€"; amounts are treated as GBP net of VAT (assumption to confirm with Distag).
- Header `Product  Tier 1` (double space) and `Customer: \\nRegion ` (line break, trailing
  space) renamed to `t1` and `region`.
- Text values trimmed; dates normalised to midnight; amounts also stored as integer pence.
"""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return text

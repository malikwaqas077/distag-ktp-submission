"""Step 1b: rename, type and flag. Rows are never dropped here.

Principle: every row in the raw file is still in the clean file, so totals always
reconcile. Anything unusual gets a boolean `flag_*` column instead of being deleted,
and the dashboard/forecast decide what to do with each flag explicitly.
"""

import pandas as pd

from distag import config


def clean(raw: pd.DataFrame) -> pd.DataFrame:
    df = raw.rename(columns=config.COLUMN_MAP)[list(config.COLUMN_MAP.values())].copy()

    # Types: dates as dates, text trimmed, amount as float pounds plus exact integer pence.
    df["date"] = pd.to_datetime(df["date"]).dt.normalize()
    for col in ["t1", "t2", "t3", "customer", "manager", "region", "bu"]:
        df[col] = df[col].astype("string").str.strip()
    df["amount"] = pd.to_numeric(df["amount"])
    # Integer pence lets us reconcile "to the penny" without floating-point drift.
    df["amount_pence"] = (df["amount"] * 100).round().astype("int64")

    # Calendar helpers used everywhere downstream.
    df["year"] = df["date"].dt.year.astype("int16")
    df["month"] = df["date"].dt.month.astype("int8")
    df["weekday"] = df["date"].dt.day_of_week.astype("int8")  # Mon=0 .. Sun=6

    # Flags (never filters).
    df["flag_return"] = df["amount"] < 0  # credits/returns: kept in net sales
    df["flag_zero"] = df["amount"] == 0
    df["flag_house_account"] = df["manager"].isin(config.HOUSE_ACCOUNTS)
    df["flag_weekend"] = df["weekday"] >= 5
    # Identical on every column to an earlier row. Could be genuine repeat order lines
    # (the export has no order/line ID), so kept and flagged, not de-duplicated.
    df["flag_duplicate_line"] = raw.duplicated(keep="first").to_numpy()
    threshold = df["amount"].abs().quantile(config.LARGE_TXN_QUANTILE)
    df["flag_large_txn"] = df["amount"].abs() >= threshold
    df.attrs["large_txn_threshold"] = float(threshold)

    return df

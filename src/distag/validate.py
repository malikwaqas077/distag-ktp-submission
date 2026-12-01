"""Step 1c: hard rules. If any fail, the pipeline stops rather than produce wrong numbers."""

import pandas as pd
import pandera.pandas as pa

from distag import config

text = dict(nullable=False)

SCHEMA = pa.DataFrameSchema(
    {
        "date": pa.Column("datetime64[ns]", nullable=False, coerce=True),
        "t1": pa.Column("string", pa.Check.isin(config.KNOWN_T1), **text),
        "t2": pa.Column("string", **text),
        "t3": pa.Column("string", **text),
        "customer": pa.Column("string", pa.Check.str_startswith("Customer "), **text),
        "manager": pa.Column("string", **text),
        "region": pa.Column("string", pa.Check.isin(config.KNOWN_REGIONS), **text),
        "amount": pa.Column(float, nullable=False),
        "bu": pa.Column("string", pa.Check.isin(config.KNOWN_BUS), **text),
        "year": pa.Column(checks=pa.Check.isin(config.YEARS)),
        "month": pa.Column(checks=pa.Check.isin(config.MONTHS)),
    },
    checks=[
        # Amounts have at most 2 decimal places, so pence conversion is exact.
        pa.Check(
            lambda d: (d["amount"] * 100 - d["amount_pence"]).abs() < 1e-6,
            name="amount_has_at_most_2dp",
        ),
        # Product hierarchy is consistent: "3.1.2 Wr" sits under "3.1. In" under "3.B".
        pa.Check(
            lambda d: d["t2"].str.split(".").str[0] == d["t1"].str.split(".").str[0],
            name="t2_belongs_to_t1",
        ),
        pa.Check(
            lambda d: d["t3"].str.split(" ").str[0].str.rsplit(".", n=1).str[0] == d["t2"].str.split(" ").str[0].str.rstrip("."),
            name="t3_belongs_to_t2",
        ),
    ],
    strict=False,
)

RULES = [
    "No missing values in any column",
    "Dates parse and fall in Jan-Mar of 2024, 2025 or 2026",
    "Product Tier 1 is one of the 6 known categories",
    "Region is one of the 4 known regions",
    "Business unit is one of the 3 known BUs",
    "Customer IDs follow the 'Customer N' pattern",
    "Amount is numeric with at most 2 decimal places",
    "Tier 2 belongs to its Tier 1, and Tier 3 belongs to its Tier 2",
]


def validate(df: pd.DataFrame) -> pd.DataFrame:
    """Raise pandera.errors.SchemaErrors listing every failure, or return df unchanged."""
    return SCHEMA.validate(df, lazy=True)


CORE = ["date", "t1", "t2", "t3", "customer", "manager", "region", "amount", "bu"]


def rule_breaks(df: pd.DataFrame) -> list[int]:
    """Rows breaking each of RULES, in the same order: what the dashboard re-checks live on the clean table.

    validate() stops the pipeline on any failure, so on a finished run every count is 0.
    """
    t2_code = df["t2"].str.split(" ").str[0].str.rstrip(".")
    return [
        int(df[CORE].isna().any(axis=1).sum()),
        int((~(df["year"].isin(config.YEARS) & df["month"].isin(config.MONTHS))).sum()),
        int((~df["t1"].isin(config.KNOWN_T1)).sum()),
        int((~df["region"].isin(config.KNOWN_REGIONS)).sum()),
        int((~df["bu"].isin(config.KNOWN_BUS)).sum()),
        int((~df["customer"].str.startswith("Customer ")).sum()),
        int(((df["amount"] * 100 - df["amount_pence"]).abs() >= 1e-6).sum()),
        int(
            (
                (df["t2"].str.split(".").str[0] != df["t1"].str.split(".").str[0])
                | (df["t3"].str.split(" ").str[0].str.rsplit(".", n=1).str[0] != t2_code)
            ).sum()
        ),
    ]

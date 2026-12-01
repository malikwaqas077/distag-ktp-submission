"""Pipeline tests: real-file reconciliation plus small hand-made cases for each rule."""

import pandas as pd
import pandera.errors
import pytest

from distag import config
from distag.clean import clean
from distag.quality import ReconciliationError, reconcile
from distag.validate import validate

# Q1 totals agreed before the build started, checked independently in Excel.
EXPECTED_Q1_M = {2024: 9.15, 2025: 9.74, 2026: 11.44}
EXPECTED_MAR_2026_M = 4.05


@pytest.fixture(scope="session")
def raw(real_raw):
    return real_raw


@pytest.fixture(scope="session")
def df(raw):
    return validate(clean(raw))


def test_no_rows_dropped(raw, df):
    assert len(df) == len(raw) == 196_917


def test_reconciles_to_the_penny(raw, df):
    rec = reconcile(raw, df)
    assert rec["match"].all()
    assert int(df["amount_pence"].sum()) == 3_032_763_295


def test_q1_totals_match_expected(df):
    q1 = df.groupby("year")["amount"].sum() / 1e6
    for year, expected in EXPECTED_Q1_M.items():
        assert round(q1[year], 2) == expected
    mar26 = df.loc[(df.year == 2026) & (df.month == 3), "amount"].sum() / 1e6
    assert round(mar26, 2) == EXPECTED_MAR_2026_M


def test_returns_kept_and_flagged(df):
    assert df["flag_return"].sum() == 2_190
    assert round(df.loc[df.flag_return, "amount"].sum(), 2) == -282_142.03


def test_house_accounts_flagged(df):
    assert set(df.loc[df.flag_house_account, "manager"].unique()) == config.HOUSE_ACCOUNTS


# ---- small synthetic cases -------------------------------------------------


def _raw_row(**over):
    row = {
        "Post Date": pd.Timestamp("2025-03-03"),
        "Product  Tier 1": "3.B",
        "Product Tier 2": "3.1. In",
        "Product Tier 3": "3.1.2 Wr",
        "Customer: Name": "Customer 1",
        "Customer: Sales Manager": "Rich",
        "Customer: \nRegion ": "UK MAINLAND",
        "Customer Sales: Amt (VAT Exc) (€)": 10.0,
        "Business Unit": "Ipswich",
    }
    row.update(over)
    return row


def test_flags_on_synthetic_rows():
    raw = pd.DataFrame(
        [
            _raw_row(),
            _raw_row(),  # exact duplicate of row 0
            _raw_row(**{"Customer Sales: Amt (VAT Exc) (€)": -5.0}),
            _raw_row(**{"Customer: Sales Manager": "Office", "Post Date": pd.Timestamp("2025-03-01")}),
        ]
    )
    out = clean(raw)
    assert out["flag_duplicate_line"].tolist() == [False, True, False, False]
    assert out["flag_return"].tolist() == [False, False, True, False]
    assert out["flag_house_account"].tolist() == [False, False, False, True]
    assert out["flag_weekend"].tolist() == [False, False, False, True]  # 1 Mar 2025 = Saturday


@pytest.mark.parametrize(
    "override",
    [
        {"Business Unit": "London"},
        {"Customer: \nRegion ": "FRANCE"},
        {"Post Date": pd.Timestamp("2025-04-01")},  # outside Jan-Mar
        {"Product Tier 3": "2.1.1 Sw"},  # Tier 3 not under its Tier 2
        {"Customer Sales: Amt (VAT Exc) (€)": 1.005},  # more than 2 decimal places
    ],
)
def test_validation_rejects_bad_rows(override):
    with pytest.raises(pandera.errors.SchemaErrors):
        validate(clean(pd.DataFrame([_raw_row(), _raw_row(**override)])))


def test_reconcile_detects_a_changed_amount():
    raw = pd.DataFrame([_raw_row(), _raw_row()])
    out = clean(raw)
    out.loc[1, "amount_pence"] += 1  # one penny off
    with pytest.raises(ReconciliationError):
        reconcile(raw, out)

"""Shared fixtures.

`real_sales` needs the confidential workbook (never committed), so tests that use it are
skipped when it is absent, e.g. in CI. `synthetic_sales` builds a small fake dataset with
the same schema and structure, so the model and insight logic is tested everywhere.
"""

import numpy as np
import pandas as pd
import pytest

from distag import config


def _need(path):
    if not path.exists():
        pytest.skip(f"needs {path.relative_to(config.ROOT)} (company data, not committed)")


@pytest.fixture(scope="session")
def real_raw():
    _need(config.RAW_XLSX)
    from distag.load import read_raw

    return read_raw()


@pytest.fixture(scope="session")
def real_sales():
    _need(config.PARQUET)
    from distag.analysis import load_sales

    return load_sales()


@pytest.fixture(scope="session")
def synthetic_sales() -> pd.DataFrame:
    """~9k lines: 3 BUs x 6 families x 2 sub-families, growth and a March lift, noise."""
    rng = np.random.default_rng(7)
    rows = []
    bus = sorted(config.KNOWN_BUS)
    t1s = sorted(config.KNOWN_T1)
    customers = [f"Customer {i}" for i in range(1, 121)]
    managers = ["Ann", "Ben", "Cal", "Inter"]
    regions = sorted(config.KNOWN_REGIONS)
    for year, growth in [(2024, 1.0), (2025, 1.06), (2026, 1.18)]:
        for month, season in [(1, 1.0), (2, 0.98), (3, 1.08)]:
            days = pd.date_range(f"{year}-{month:02d}-01", periods=28, freq="D")
            for _ in range(1000):
                bu = bus[rng.integers(3)]
                t1 = t1s[rng.integers(6)]
                c = customers[rng.integers(len(customers))]
                if year == 2026 and c == "Customer 1":
                    continue  # a lost key account
                base = 400 * (1 + t1s.index(t1)) * (1 + bus.index(bu) * 0.5)
                amt = round(float(base * growth * season * rng.lognormal(0, 0.6)), 2)
                if c == "Customer 1":
                    amt *= 20
                if rng.random() < 0.01:
                    amt = -amt / 4
                t2 = f"{t1[0]}.{rng.integers(1, 3)}. Xx"
                rows.append(
                    {
                        "date": days[rng.integers(len(days))],
                        "t1": t1,
                        "t2": t2,
                        "t3": f"{t2.split(' ')[0]}1 Yy",
                        "customer": c,
                        "manager": managers[hash(c) % 4],
                        "region": regions[hash(c) % 4],
                        "amount": amt,
                        "bu": bu,
                    }
                )
    df = pd.DataFrame(rows)
    df["year"] = df["date"].dt.year
    df["month"] = df["date"].dt.month
    df["flag_return"] = df["amount"] < 0
    df["flag_house_account"] = df["manager"].isin(config.HOUSE_ACCOUNTS)
    return df

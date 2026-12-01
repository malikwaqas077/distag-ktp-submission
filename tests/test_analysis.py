"""Task 1 analysis helpers — numbers must match the reconciled pipeline totals."""

import pytest

from distag.analysis import (
    breakdown_by_year,
    overall_by_year,
    pivot_year_sales,
    product_mix,
)


@pytest.fixture(scope="session")
def sales(real_sales):
    return real_sales


def test_overall_matches_known_q1_totals(sales):
    by_year = overall_by_year(sales)
    got = {int(r.year): round(r.sales / 1e6, 2) for r in by_year.itertuples()}
    assert got == {2024: 9.15, 2025: 9.74, 2026: 11.44}


def test_yoy_2026_vs_2025(sales):
    by_year = overall_by_year(sales).set_index("year")
    assert round(by_year.loc[2026, "yoy_gbp"], 2) == round(by_year.loc[2026, "sales"] - by_year.loc[2025, "sales"], 2)
    assert by_year.loc[2026, "yoy_pct"] == pytest.approx(by_year.loc[2026, "sales"] / by_year.loc[2025, "sales"] - 1)


def test_bu_years_sum_to_overall(sales):
    bu = breakdown_by_year(sales, "bu")
    for year, total in overall_by_year(sales).set_index("year")["sales"].items():
        assert bu.loc[bu.year == year, "sales"].sum() == pytest.approx(total)


def test_region_years_sum_to_overall(sales):
    region = breakdown_by_year(sales, "region")
    for year, total in overall_by_year(sales).set_index("year")["sales"].items():
        assert region.loc[region.year == year, "sales"].sum() == pytest.approx(total)


def test_manager_pivot_includes_house_accounts(sales):
    wide = pivot_year_sales(sales, "manager")
    assert {"Inter", "Office"} <= set(wide["manager"])


def test_product_mix_shares_sum_to_one(sales):
    mix = product_mix(sales, "t1")
    for year, share in mix.groupby("year")["share"].sum().items():
        assert share == pytest.approx(1.0), year


def test_yoy_table_both_steps(sales):
    from distag.analysis import yoy_table

    t = yoy_table(sales, "bu").set_index("bu")
    assert t["2026"].sum() == pytest.approx(sales[sales.year == 2026]["amount"].sum())
    assert t.loc["Ipswich", "Δ£ 25→26"] == pytest.approx(t.loc["Ipswich", "2026"] - t.loc["Ipswich", "2025"])
    assert t["Share 26"].sum() == pytest.approx(1.0)

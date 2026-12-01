"""Aggregations for the Task 1 management dashboard.

All numbers here come from the cleaned Parquet/DuckDB sales table. Filters are
applied once, then every view (totals, YoY, monthly) reads the same slice so the
dashboard cannot disagree with itself.
"""

from __future__ import annotations

import pandas as pd

from distag import config

# Consistent, colour-blind-friendly year palette used by every chart.
YEAR_COLOURS = {
    2024: "#4C6A7A",  # slate blue-grey
    2025: "#2A9D8F",  # teal
    2026: "#E9C46A",  # sand/gold
}


def load_sales(path=config.PARQUET) -> pd.DataFrame:
    """Load the cleaned sales table produced by the pipeline."""
    df = pd.read_parquet(path)
    # Ensure categorical-friendly string columns are plain object/string.
    for col in ("t1", "t2", "t3", "customer", "manager", "region", "bu"):
        df[col] = df[col].astype(str)
    return df


def apply_filters(
    df: pd.DataFrame,
    *,
    years: list[int] | None = None,
    bus: list[str] | None = None,
    regions: list[str] | None = None,
    managers: list[str] | None = None,
    t1: list[str] | None = None,
    t2: list[str] | None = None,
    t3: list[str] | None = None,
    exclude_house: bool = False,
) -> pd.DataFrame:
    """Return a filtered copy. Empty filter lists mean 'all'."""
    out = df
    if years:
        out = out[out["year"].isin(years)]
    if bus:
        out = out[out["bu"].isin(bus)]
    if regions:
        out = out[out["region"].isin(regions)]
    if managers:
        out = out[out["manager"].isin(managers)]
    if t1:
        out = out[out["t1"].isin(t1)]
    if t2:
        out = out[out["t2"].isin(t2)]
    if t3:
        out = out[out["t3"].isin(t3)]
    if exclude_house:
        out = out[~out["flag_house_account"]]
    return out


def gbp(value: float) -> str:
    """Format a number as pounds for takeaways and KPI tiles."""
    sign = "-" if value < 0 else ""
    return f"{sign}£{abs(value):,.0f}"


def pct(value: float | None) -> str:
    if value is None or pd.isna(value):
        return "n/a"
    return f"{value:+.1%}"


def overall_by_year(df: pd.DataFrame) -> pd.DataFrame:
    """One row per year: net sales, line count, YoY £ and %."""
    g = (
        df.groupby("year", as_index=False)
        .agg(sales=("amount", "sum"), lines=("amount", "size"), customers=("customer", "nunique"))
        .sort_values("year")
    )
    g["yoy_gbp"] = g["sales"].diff()
    g["yoy_pct"] = g["sales"].pct_change()
    return g


def monthly_trend(df: pd.DataFrame) -> pd.DataFrame:
    """Sales by year and calendar month (1-3 in this extract)."""
    return (
        df.groupby(["year", "month"], as_index=False)
        .agg(sales=("amount", "sum"), lines=("amount", "size"))
        .sort_values(["year", "month"])
    )


def breakdown_by_year(df: pd.DataFrame, dim: str) -> pd.DataFrame:
    """Sales for a dimension crossed with year, plus YoY £/% per member."""
    g = (
        df.groupby([dim, "year"], as_index=False)
        .agg(sales=("amount", "sum"), lines=("amount", "size"), customers=("customer", "nunique"))
        .sort_values([dim, "year"])
    )
    g["yoy_gbp"] = g.groupby(dim)["sales"].diff()
    g["yoy_pct"] = g.groupby(dim)["sales"].pct_change()
    return g


def pivot_year_sales(df: pd.DataFrame, dim: str) -> pd.DataFrame:
    """Wide table: one row per dim member, columns = years + YoY helpers."""
    long = breakdown_by_year(df, dim)
    wide = long.pivot(index=dim, columns="year", values="sales").fillna(0.0)
    wide = wide.reindex(columns=sorted(wide.columns))
    years = list(wide.columns)
    if len(years) >= 2:
        latest, prev = years[-1], years[-2]
        wide["yoy_gbp"] = wide[latest] - wide[prev]
        wide["yoy_pct"] = wide["yoy_gbp"] / wide[prev].replace(0, pd.NA)
    wide = wide.reset_index()
    wide.columns.name = None
    return wide.sort_values(years[-1] if years else dim, ascending=False)


def bu_region_matrix(df: pd.DataFrame) -> pd.DataFrame:
    """BU × region sales for the filtered years (summed)."""
    return (
        df.groupby(["bu", "region"], as_index=False)
        .agg(sales=("amount", "sum"), lines=("amount", "size"))
        .sort_values("sales", ascending=False)
    )


def manager_book(df: pd.DataFrame) -> pd.DataFrame:
    """Per-manager YoY with book size (prior-year sales) for the growth scatter.

    House accounts stay in the table but are marked so the dashboard can split them.
    """
    wide = pivot_year_sales(df, "manager")
    years = [c for c in wide.columns if isinstance(c, int)]
    if len(years) >= 2:
        prev = years[-2]
        wide["book_size"] = wide[prev]
    else:
        wide["book_size"] = pd.NA
    # Attach house-account flag from config, not from a filtered slice.
    wide["is_house"] = wide["manager"].isin(config.HOUSE_ACCOUNTS)
    return wide


def product_mix(df: pd.DataFrame, tier: str = "t1") -> pd.DataFrame:
    """Share of total sales by product tier and year (mix-shift view)."""
    g = breakdown_by_year(df, tier)
    totals = g.groupby("year")["sales"].transform("sum")
    g["share"] = g["sales"] / totals
    return g


def takeaway_overall(by_year: pd.DataFrame) -> str:
    """One plain-English sentence for the overview KPI strip."""
    if by_year.empty:
        return "No sales in the current filter."
    latest = by_year.iloc[-1]
    if len(by_year) < 2 or pd.isna(latest["yoy_pct"]):
        return f"Q1 {int(latest['year'])} net sales are {gbp(latest['sales'])}."
    prev_year = int(by_year.iloc[-2]["year"])
    return (
        f"Q1 {int(latest['year'])} net sales are {gbp(latest['sales'])}, "
        f"{pct(latest['yoy_pct'])} ({gbp(latest['yoy_gbp'])}) vs Q1 {prev_year}."
    )


def takeaway_dim(wide: pd.DataFrame, dim: str, label: str) -> str:
    """Call out the biggest £ grower and faller on a dimension."""
    if wide.empty or "yoy_gbp" not in wide.columns:
        return f"No {label} data in the current filter."
    ranked = wide.dropna(subset=["yoy_gbp"])
    if ranked.empty:
        return f"Need at least two years to compare {label}."
    top = ranked.sort_values("yoy_gbp", ascending=False).iloc[0]
    bottom = ranked.sort_values("yoy_gbp", ascending=True).iloc[0]
    years = [c for c in wide.columns if isinstance(c, int)]
    latest = years[-1] if years else None
    return (
        f"Biggest £ lift: {top[dim]} ({gbp(top['yoy_gbp'])}"
        + (f", {pct(top['yoy_pct'])}" if pd.notna(top.get("yoy_pct")) else "")
        + f"). Softest: {bottom[dim]} ({gbp(bottom['yoy_gbp'])})."
        + (f" Ranked on {latest} sales." if latest else "")
    )


def yoy_table(df: pd.DataFrame, dim: str) -> pd.DataFrame:
    """Task 1 table: sales per year for each member, both YoY steps in £ and %, and share.

    Columns: dim, <each year>, "Δ£ 24→25", "Δ% 24→25", "Δ£ 25→26", "Δ% 25→26", "Share 26".
    """
    wide = df.pivot_table(index=dim, columns="year", values="amount", aggfunc="sum", fill_value=0.0)
    years = sorted(wide.columns)
    out = wide.copy()
    for a, b in zip(years, years[1:], strict=False):
        tag = f"{str(a)[2:]}→{str(b)[2:]}"
        out[f"Δ£ {tag}"] = wide[b] - wide[a]
        out[f"Δ% {tag}"] = (wide[b] - wide[a]) / wide[a].where(wide[a] > 0)
    if years:
        out[f"Share {str(years[-1])[2:]}"] = wide[years[-1]] / wide[years[-1]].sum()
        out = out.sort_values(years[-1], ascending=False)
    out = out.reset_index()
    out.columns = [str(c) for c in out.columns]
    return out


def sales_per_working_day(df: pd.DataFrame) -> pd.DataFrame:
    """Q1 sales per Mon-Fri working day for each year in the slice."""
    from distag.forecast import working_days

    g = df.groupby(["year", "month"])["amount"].sum().reset_index()
    g["wd"] = [working_days(int(y), int(m)) for y, m in zip(g["year"], g["month"], strict=True)]
    q = g.groupby("year").agg(sales=("amount", "sum"), wd=("wd", "sum"))
    q["per_wd"] = q["sales"] / q["wd"]
    return q.reset_index()

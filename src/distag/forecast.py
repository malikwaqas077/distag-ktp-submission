"""Task 2: forecast March 2026 sales by Business Unit x Product Tier, and prove how good it is.

Design in one paragraph
-----------------------
Each forecast "origin" is a month we pretend not to have seen. A model may only use the
months *before* it (``history()`` enforces this; a test scrambles the future and checks
nothing changes). Model choice is made on three validation origins that look like the real
task (Feb 2025, Mar 2025, Feb 2026: forecast month M with at least one month of the same
year already known). March 2026 is the test: it is scored once, at the end, and never used
to choose or tune anything. Prediction ranges come from split-conformal calibration on the
validation errors, so their width is learnt from data rather than guessed.

Models (simplest first)
-----------------------
=================  ==========================================================  =========
name               idea                                                        family
=================  ==========================================================  =========
last_month         copy the previous month                                     baseline
same_month_ly      same month last year x year-to-date growth ("rule of        baseline
                   thumb" most sales teams use)
run_rate           this year's sales per working day x working days in month  baseline
pooled_seasonal    run rate x seasonal ratio learnt from earlier years, with   statistical
                   small series borrowing strength from the company pattern
                   (partial pooling / empirical-Bayes style shrinkage)
gbm_global         one gradient-boosted model trained across all series on     machine
                   scale-free features; it learns a correction to the run      learning
                   rate (seasonality, momentum, growth, BU and product effects)
ensemble           mean of pooled_seasonal and gbm_global                      combination
=================  ==========================================================  =========

HistGradientBoosting (scikit-learn) is used rather than LightGBM: same algorithm family,
no extra native dependency, and it runs on CPUs without AVX2.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor

from distag import config
from distag.analysis import load_sales
from distag.metrics import score

# ---------------------------------------------------------------------------- calendar

YEARS = (2024, 2025, 2026)
MONTHS = (1, 2, 3)
PERIODS: list[tuple[int, int]] = [(y, m) for y in YEARS for m in MONTHS]

VALIDATION_ORIGINS: list[tuple[int, int]] = [(2025, 2), (2025, 3), (2026, 2)]
TEST_ORIGIN: tuple[int, int] = (2026, 3)

MODELS = (
    "last_month",
    "same_month_ly",
    "run_rate",
    "pooled_seasonal",
    "gbm_global",
    "ensemble",
)
MODEL_LABELS = {
    "last_month": "Last month (naive)",
    "same_month_ly": "Same month last year × YTD growth",
    "run_rate": "Working-day run rate",
    "pooled_seasonal": "Pooled seasonal (statistical)",
    "gbm_global": "Global gradient boosting (ML)",
    "ensemble": "Ensemble (statistical + ML)",
}
MODEL_FAMILY = {
    "last_month": "baseline",
    "same_month_ly": "baseline",
    "run_rate": "baseline",
    "pooled_seasonal": "statistical",
    "gbm_global": "machine learning",
    "ensemble": "combination",
}
BASELINE_FOR_SKILL = "same_month_ly"

# Fixed a priori (not tuned on any scored month): pooling strength and GBM settings.
POOLING_K = 3.0
GBM_PARAMS = dict(
    max_depth=3,
    learning_rate=0.05,
    max_iter=150,
    min_samples_leaf=20,
    l2_regularization=1.0,
    random_state=config.FORECAST_SEED,
)
LOG_OFFSET = 50.0  # £ added before taking logs, so tiny/zero months don't explode
INTERVAL_COVERAGE = 0.80


def working_days(year: int, month: int) -> int:
    """Mon-Fri days in the month. A proxy for trading days (no company holiday list)."""
    days = pd.date_range(f"{year}-{month:02d}-01", periods=31, freq="D")
    days = days[days.month == month]
    return int((days.day_of_week < 5).sum())


# ------------------------------------------------------------------------------ panels


def build_panel(df: pd.DataFrame, keys: list[str]) -> pd.DataFrame:
    """Wide table: one row per series (e.g. BU x Tier 1), one column per (year, month)."""
    wide = df.groupby([*keys, "year", "month"], observed=True)["amount"].sum().unstack(["year", "month"])
    wide = wide.reindex(columns=pd.MultiIndex.from_tuples(PERIODS)).fillna(0.0)
    wide.columns.names = ["year", "month"]
    return wide.sort_index()


def history(panel: pd.DataFrame, origin: tuple[int, int]) -> pd.DataFrame:
    """The information set at `origin`: only months strictly before it.

    Every model receives this, never the full panel, so it cannot see the month it is
    forecasting or anything after it.
    """
    keep = [p for p in panel.columns if tuple(p) < origin]
    return panel[keep]


def _months(h: pd.DataFrame, year: int, months) -> pd.DataFrame:
    return h[[(year, m) for m in months]]


def _ytd(h: pd.DataFrame, year: int, month: int) -> tuple[pd.Series, int]:
    """Sales in Jan..month-1 of `year`, and the working days they span."""
    prior = range(1, month)
    sales = _months(h, year, prior).sum(axis=1)
    wd = sum(working_days(year, m) for m in prior)
    return sales, wd


# ------------------------------------------------------------------------------ models


def f_last_month(h: pd.DataFrame, year: int, month: int) -> pd.Series:
    return h[(year, month - 1)].copy()


def f_same_month_ly(h: pd.DataFrame, year: int, month: int) -> pd.Series:
    ytd_now, _ = _ytd(h, year, month)
    ytd_ly, _ = _ytd(h, year - 1, month)
    growth = (ytd_now / ytd_ly.where(ytd_ly > 0)).fillna(1.0).clip(0.2, 5.0)
    return h[(year - 1, month)] * growth


def f_run_rate(h: pd.DataFrame, year: int, month: int) -> pd.Series:
    ytd_now, wd = _ytd(h, year, month)
    return ytd_now / wd * working_days(year, month)


def seasonal_ratio(h: pd.DataFrame, year: int, month: int, k: float = POOLING_K) -> pd.Series:
    """How much faster (per working day) month M sells than Jan..M-1, from earlier years.

    Each series' own ratio is shrunk towards the company-wide ratio. The weight on the own
    ratio grows with the series' size: w = n / (n + k), with n = size relative to the
    average series. Big, stable series keep their own pattern; small noisy ones borrow
    the company pattern. Done on the log scale so ratios stay positive.
    """
    num = pd.Series(0.0, index=h.index)
    den = pd.Series(0.0, index=h.index)
    for y in range(YEARS[0], year):
        num += h[(y, month)] / working_days(y, month)
        ytd, wd = _ytd(h, y, month)
        den += ytd / wd
    company = num.sum() / den.sum()
    own = (num / den.where(den > 0)).clip(0.05, 20.0)
    rel_size = (den.clip(lower=0) / den.clip(lower=0).mean()).fillna(0.0)
    w = rel_size / (rel_size + k)
    log_r = w * np.log(own.fillna(company)) + (1 - w) * np.log(company)
    return np.exp(log_r)


def f_pooled_seasonal(h: pd.DataFrame, year: int, month: int) -> pd.Series:
    return f_run_rate(h, year, month) * seasonal_ratio(h, year, month)


def _features(h: pd.DataFrame, year: int, month: int) -> tuple[pd.DataFrame, pd.Series]:
    """Scale-free features for target month (year, month), using only `h` before it.

    Returns (features, run_rate). The GBM learns log(actual / run_rate), so one model can
    serve a £2m series and a £20k series alike.
    """
    ytd_now, wd_now = _ytd(h, year, month)
    rate = ytd_now / wd_now
    rr = rate * working_days(year, month)
    last_rate = h[(year, month - 1)] / working_days(year, month - 1)

    def logratio(a: pd.Series, b: pd.Series) -> pd.Series:
        return np.log((a.clip(lower=0) + 1.0) / (b.clip(lower=0) + 1.0))

    f = pd.DataFrame(index=h.index)
    f["month"] = month
    f["wd_ratio"] = working_days(year, month) / (wd_now / (month - 1))
    f["log_size"] = np.log1p(rr.clip(lower=0))
    f["momentum"] = logratio(last_rate, rate)  # last month vs YTD pace
    if (year - 1, month) in h.columns:
        ly_rate_m = h[(year - 1, month)] / working_days(year - 1, month)
        ly_ytd, ly_wd = _ytd(h, year - 1, month)
        f["season_own"] = logratio(ly_rate_m, ly_ytd / ly_wd)
        f["season_company"] = float(np.log(ly_rate_m.sum() / (ly_ytd.sum() / ly_wd)))
        f["yoy_growth"] = logratio(ytd_now, ly_ytd)
    else:  # first year: no history for these, the tree handles missing values
        f["season_own"] = np.nan
        f["season_company"] = np.nan
        f["yoy_growth"] = np.nan
    idx = h.index.to_frame(index=False)
    f["bu_code"] = pd.Categorical(idx.iloc[:, 0], categories=sorted(config.KNOWN_BUS)).codes
    f["t1_code"] = pd.Categorical(idx.iloc[:, 1].str[0], categories=sorted(t[0] for t in config.KNOWN_T1)).codes
    return f, rr


def f_gbm_global(h: pd.DataFrame, year: int, month: int) -> pd.Series:
    """Global gradient boosting: one model, every series, every earlier month as a row."""
    xs, ys, ws = [], [], []
    for y, m in h.columns:
        if m == 1:  # need at least one earlier month in the same year for features
            continue
        sub = history(h, (y, m))
        f, rr = _features(sub, y, m)
        keep = rr > 0
        xs.append(f[keep])
        ys.append(np.log((h.loc[keep, (y, m)].clip(lower=0) + LOG_OFFSET) / (rr[keep] + LOG_OFFSET)))
        ws.append(rr[keep])  # weight by size: matches WAPE, where big series matter more
    x_train = pd.concat(xs)
    y_train = pd.concat(ys)
    w_train = pd.concat(ws)
    cols = [c for c in x_train.columns if x_train[c].notna().any()]
    model = HistGradientBoostingRegressor(**GBM_PARAMS)
    model.fit(x_train[cols], y_train, sample_weight=w_train)

    f, rr = _features(h, year, month)
    pred = (rr + LOG_OFFSET) * np.exp(model.predict(f[cols])) - LOG_OFFSET
    return pred.where(rr > 0, 0.0).clip(lower=0.0)


MODEL_FUNCS = {
    "last_month": f_last_month,
    "same_month_ly": f_same_month_ly,
    "run_rate": f_run_rate,
    "pooled_seasonal": f_pooled_seasonal,
    "gbm_global": f_gbm_global,
}


def forecast_all(h: pd.DataFrame, year: int, month: int) -> dict[str, pd.Series]:
    out = {name: fn(h, year, month) for name, fn in MODEL_FUNCS.items()}
    out["ensemble"] = (out["pooled_seasonal"] + out["gbm_global"]) / 2
    return out


# ------------------------------------------------------------------------- backtesting


def backtest(panel: pd.DataFrame, origins: list[tuple[int, int]]) -> pd.DataFrame:
    """Forecast every origin with every model. Long frame, one row per cell x model."""
    key_names = list(panel.index.names)
    frames = []
    for year, month in origins:
        h = history(panel, (year, month))
        actual = panel[(year, month)]
        split = "test" if (year, month) == TEST_ORIGIN else "validation"
        for model, pred in forecast_all(h, year, month).items():
            f = panel.index.to_frame(index=False)
            f["year"], f["month"], f["split"], f["model"] = year, month, split, model
            f["pred"] = pred.to_numpy(dtype=float)
            f["actual"] = actual.to_numpy(dtype=float)
            frames.append(f)
    out = pd.concat(frames, ignore_index=True)
    return out[["year", "month", "split", "model", *key_names, "pred", "actual"]]


# --------------------------------------------------------------------------- intervals


@dataclass
class Conformal:
    """Size-aware split-conformal interval on the log scale.

    Forecast errors shrink with series size (roughly 1/sqrt(size), like counting noise),
    so a single +/-% band would be too wide for big cells and too narrow for small ones.
    We fit sigma(size) = exp(a + b * log size) on validation errors, then take the
    conformal quantile q of |log error| / sigma. Interval: pred * exp(+/- q * sigma).
    """

    a: float
    b: float
    q: float

    @classmethod
    def fit(cls, val: pd.DataFrame, coverage: float = INTERVAL_COVERAGE) -> Conformal:
        v = val[val["pred"] > 0]
        log_err = np.log((v["actual"].clip(lower=0) + 1) / (v["pred"] + 1))
        log_size = np.log(v["pred"] + 1)
        b, a = np.polyfit(log_size, np.log(np.abs(log_err) + 1e-3), 1)
        scores = np.abs(log_err) / np.exp(a + b * log_size)
        n = len(scores)
        level = min(1.0, coverage * (n + 1) / n)  # finite-sample conformal correction
        return cls(a=float(a), b=float(b), q=float(np.quantile(scores, level)))

    def band(self, pred: pd.Series) -> tuple[pd.Series, pd.Series]:
        sigma = np.exp(self.a + self.b * np.log(pred.clip(lower=0) + 1))
        return pred * np.exp(-self.q * sigma), pred * np.exp(self.q * sigma)


def add_intervals(bt: pd.DataFrame) -> tuple[pd.DataFrame, dict[str, Conformal]]:
    """Calibrate each model's interval on validation rows, then apply to all rows."""
    out = bt.copy()
    out["low"] = np.nan
    out["high"] = np.nan
    calib = {}
    for model, g in out.groupby("model"):
        c = Conformal.fit(g[g["split"] == "validation"])
        calib[model] = c
        lo, hi = c.band(g["pred"])
        out.loc[g.index, "low"] = lo
        out.loc[g.index, "high"] = hi
    out["covered"] = (out["actual"] >= out["low"]) & (out["actual"] <= out["high"])
    return out, calib


# ----------------------------------------------------------------------------- scoring

LEVELS = {
    "BU × Tier 1": ["bu", "t1"],
    "Business unit": ["bu"],
    "Product Tier 1": ["t1"],
    "Company total": [],
}


def metrics_table(bt: pd.DataFrame) -> pd.DataFrame:
    """WAPE / MAE / bias per model, split and hierarchy level (sums are bottom-up)."""
    rows = []
    for (split, model), g in bt.groupby(["split", "model"]):
        for level, keys in LEVELS.items():
            agg = (
                g.groupby(["year", "month", *keys], as_index=False)[["pred", "actual"]].sum()
                if keys
                else g.groupby(["year", "month"], as_index=False)[["pred", "actual"]].sum()
            )
            rows.append({"split": split, "model": model, "level": level, **score(agg)})
    m = pd.DataFrame(rows)
    base = m[m["model"] == BASELINE_FOR_SKILL].set_index(["split", "level"])["wape"]
    m["skill_vs_rule_of_thumb"] = 1 - m["wape"] / m.set_index(["split", "level"]).index.map(base)
    return m


def choose_champion(metrics: pd.DataFrame) -> str:
    """Lowest validation WAPE at BU x Tier 1. The test month plays no part."""
    v = metrics[(metrics["split"] == "validation") & (metrics["level"] == "BU × Tier 1")]
    return str(v.sort_values("wape").iloc[0]["model"])


def cell_trust(bt: pd.DataFrame, champion: str) -> pd.DataFrame:
    """Per BU x Tier-1 cell: how well the champion did on validation, as a trust grade."""
    g = bt[(bt["model"] == champion) & (bt["split"] == "validation")]
    t = g.groupby(["bu", "t1"]).apply(
        lambda d: pd.Series(
            {
                "val_wape": np.abs(d["pred"] - d["actual"]).sum() / d["actual"].abs().sum(),
                "avg_month": d["actual"].mean(),
            }
        ),
        include_groups=False,
    )
    t["grade"] = pd.cut(
        t["val_wape"], [-np.inf, 0.15, 0.30, np.inf], labels=["A: plan on it", "B: use with range", "C: judgement first"]
    )
    return t.reset_index()


# ------------------------------------------------------------------------------ outputs


@dataclass
class ForecastResult:
    backtest: pd.DataFrame  # every origin, model, cell; with low/high
    metrics: pd.DataFrame
    champion: str
    calibration: dict[str, Conformal]
    trust: pd.DataFrame
    granularity: pd.DataFrame  # BU x Tier 2 bottom-up check


def granularity_check(df: pd.DataFrame) -> pd.DataFrame:
    """Does forecasting finer (BU x Tier 2) and summing up beat forecasting BU x Tier 1?"""
    p2 = build_panel(df, ["bu", "t2"])
    origins = [*VALIDATION_ORIGINS, TEST_ORIGIN]
    bt2 = backtest(p2, origins)
    bt2["t1"] = bt2["t2"].str.split(".").str[0] + "."
    # map "3." -> the Tier-1 code ("3.B") used elsewhere
    t1_lookup = {t.split(".")[0] + ".": t for t in config.KNOWN_T1}
    bt2["t1"] = bt2["t1"].map(t1_lookup)
    rows = []
    for (split, model), g in bt2.groupby(["split", "model"]):
        up = g.groupby(["year", "month", "bu", "t1"], as_index=False)[["pred", "actual"]].sum()
        rows.append(
            {
                "split": split,
                "model": model,
                "wape_t2_cells": score(g)["wape"],
                "wape_t1_from_t2": score(up)["wape"],
                "n_t2_series": int(p2.shape[0]),
            }
        )
    return pd.DataFrame(rows)


def run_forecast(df: pd.DataFrame) -> ForecastResult:
    panel = build_panel(df, ["bu", "t1"])
    bt = backtest(panel, [*VALIDATION_ORIGINS, TEST_ORIGIN])
    bt, calib = add_intervals(bt)
    metrics = metrics_table(bt)
    champion = choose_champion(metrics)
    return ForecastResult(
        backtest=bt,
        metrics=metrics,
        champion=champion,
        calibration=calib,
        trust=cell_trust(bt, champion),
        granularity=granularity_check(df),
    )


def _pct(x: float) -> str:
    return "n/a" if pd.isna(x) else f"{x:.1%}"


def write_forecast_report(res: ForecastResult, path=config.FORECAST_METRICS) -> None:
    m = res.metrics
    champ = res.champion
    bt = res.backtest
    test = bt[(bt["split"] == "test")]

    def table(split: str, level: str) -> list[str]:
        sub = m[(m["split"] == split) & (m["level"] == level)].sort_values("wape")
        out = [
            "| Model | Family | WAPE | MAE | Bias | Skill vs rule of thumb |",
            "|---|---|---:|---:|---:|---:|",
        ]
        for r in sub.itertuples():
            star = " **(champion)**" if r.model == champ else ""
            out.append(
                f"| {MODEL_LABELS[r.model]}{star} | {MODEL_FAMILY[r.model]} | {_pct(r.wape)} | "
                f"£{r.mae:,.0f} | {r.bias_pct:+.1%} | {r.skill_vs_rule_of_thumb:+.0%} |"
            )
        return out

    tot = test.groupby("model")[["pred", "actual", "low", "high"]].sum()
    cov = test.groupby("model")["covered"].mean()
    lines = [
        "# Forecast evaluation: March sales by Business Unit × Product Tier 1",
        "",
        f"Champion (lowest **validation** WAPE at BU × Tier 1): **{MODEL_LABELS[champ]}**.",
        "Validation origins: Feb 2025, Mar 2025, Feb 2026. Test: Mar 2026, scored once.",
        "",
        "## Validation (used to choose the model)",
        "",
        *table("validation", "BU × Tier 1"),
        "",
        "## Test: March 2026, BU × Tier 1 (18 cells)",
        "",
        *table("test", "BU × Tier 1"),
        "",
        "## Test: March 2026 at other levels (bottom-up sums)",
        "",
    ]
    for level in ["Business unit", "Product Tier 1", "Company total"]:
        lines += [f"### {level}", "", *table("test", level), ""]
    lines += [
        "## March 2026 company total by model",
        "",
        "| Model | Forecast | 80% range (sum of cell bounds) | Actual | Error | Cells inside 80% range |",
        "|---|---:|---|---:|---:|---:|",
    ]
    for model in MODELS:
        r = tot.loc[model]
        lines.append(
            f"| {MODEL_LABELS[model]} | £{r.pred:,.0f} | £{r.low:,.0f} – £{r.high:,.0f} | "
            f"£{r.actual:,.0f} | {(r.pred - r.actual) / r.actual:+.1%} | {cov[model]:.0%} |"
        )
    g = res.granularity
    lines += [
        "",
        "## Granularity check: forecast at BU × Tier 2, then sum to BU × Tier 1",
        "",
        "| Model | Split | WAPE at Tier-2 cells | WAPE rolled up to Tier 1 |",
        "|---|---|---:|---:|",
    ]
    for r in g.sort_values(["split", "model"]).itertuples():
        lines.append(f"| {MODEL_LABELS[r.model]} | {r.split} | {_pct(r.wape_t2_cells)} | {_pct(r.wape_t1_from_t2)} |")
    lines += [
        "",
        "## Trust grade per cell (champion, validation error)",
        "",
        "| BU | Tier 1 | Avg month | Validation WAPE | Grade |",
        "|---|---|---:|---:|---|",
    ]
    for r in res.trust.sort_values("val_wape").itertuples():
        lines.append(f"| {r.bu} | {r.t1} | £{r.avg_month:,.0f} | {_pct(r.val_wape)} | {r.grade} |")
    c = res.calibration[champ]
    lines += [
        "",
        "## Notes",
        "",
        f"- Interval model (champion): sigma(size) = exp({c.a:.2f} {c.b:+.2f}·log size), "
        f"conformal q = {c.q:.2f}. The negative slope means % error falls as series grow.",
        "- Working days are Mon–Fri; no Distag holiday calendar was available.",
        "- Hyper-parameters (pooling k, GBM depth/leaves/rate) were fixed before scoring and not tuned on March 2026.",
        "",
    ]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines), encoding="utf-8")


def run(df: pd.DataFrame | None = None) -> ForecastResult:
    if df is None:
        df = load_sales()
    res = run_forecast(df)
    config.FORECAST_DIR.mkdir(parents=True, exist_ok=True)
    res.backtest.to_parquet(config.FORECAST_PARQUET, index=False)
    res.metrics.to_parquet(config.FORECAST_METRICS_PARQUET, index=False)
    res.trust.to_parquet(config.FORECAST_TRUST_PARQUET, index=False)
    res.granularity.to_parquet(config.FORECAST_GRANULARITY_PARQUET, index=False)
    write_forecast_report(res)
    m = res.metrics
    t = m[(m.split == "test") & (m.level == "BU × Tier 1")].set_index("model")["wape"]
    print(f"champion (validation): {res.champion}")
    print("March 2026 BU×T1 WAPE: " + ", ".join(f"{k} {v:.1%}" for k, v in t.sort_values().items()))
    print(f"wrote {config.FORECAST_METRICS.relative_to(config.ROOT)}")
    return res


if __name__ == "__main__":
    run()

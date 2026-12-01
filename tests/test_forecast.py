"""Task 2: no leakage, honest model selection, correct metrics, coherent hierarchy."""

import numpy as np
import pandas as pd
import pytest

from distag import forecast as F
from distag.metrics import bias_pct, mae, score, wape

# ------------------------------------------------------------------ pure helpers


def test_working_days():
    assert F.working_days(2026, 3) == 22  # Sun 1 .. Tue 31
    assert F.working_days(2025, 3) == 21
    assert F.working_days(2025, 2) == 20


def test_metrics_hand_checked():
    a = np.array([100.0, 200.0, 300.0])
    p = np.array([110.0, 180.0, 330.0])
    assert mae(a, p) == pytest.approx(20.0)
    assert wape(a, p) == pytest.approx(60 / 600)
    assert bias_pct(a, p) == pytest.approx(20 / 600)
    assert score(pd.DataFrame({"actual": a, "pred": p}))["n"] == 3


def test_wape_ignores_scale_unlike_mape():
    # a 100% miss on a £10 cell barely moves WAPE when a £10,000 cell is right
    assert wape(np.array([10.0, 10_000.0]), np.array([20.0, 10_000.0])) == pytest.approx(10 / 10_010)


# --------------------------------------------------------------- synthetic data


@pytest.fixture(scope="module")
def panel(synthetic_sales):
    return F.build_panel(synthetic_sales, ["bu", "t1"])


def test_history_only_contains_the_past(panel):
    h = F.history(panel, (2026, 3))
    assert all(tuple(c) < (2026, 3) for c in h.columns)
    assert (2026, 3) not in h.columns


@pytest.mark.parametrize("origin", [*F.VALIDATION_ORIGINS, F.TEST_ORIGIN])
def test_no_leakage_scrambling_the_future_changes_nothing(panel, origin):
    """Replace the target month and everything after it with garbage: forecasts must not move."""
    before = F.forecast_all(F.history(panel, origin), *origin)
    scrambled = panel.copy()
    future = [c for c in scrambled.columns if tuple(c) >= origin]
    scrambled[future] = np.random.default_rng(0).uniform(0, 1e7, size=(len(scrambled), len(future)))
    after = F.forecast_all(F.history(scrambled, origin), *origin)
    for model in F.MODELS:
        pd.testing.assert_series_equal(before[model], after[model], check_names=False)


def test_rule_of_thumb_matches_hand_formula(panel):
    k = panel.index[0]
    hand = panel.loc[k, (2025, 3)] * (panel.loc[k, [(2026, 1), (2026, 2)]].sum() / panel.loc[k, [(2025, 1), (2025, 2)]].sum())
    got = F.f_same_month_ly(F.history(panel, (2026, 3)), 2026, 3)[k]
    assert got == pytest.approx(hand)


def test_run_rate_uses_working_days(panel):
    k = panel.index[0]
    ytd = panel.loc[k, [(2026, 1), (2026, 2)]].sum()
    hand = ytd / (F.working_days(2026, 1) + F.working_days(2026, 2)) * F.working_days(2026, 3)
    assert F.f_run_rate(F.history(panel, (2026, 3)), 2026, 3)[k] == pytest.approx(hand)


def test_seasonal_ratio_is_pooled_between_own_and_company(panel):
    h = F.history(panel, (2026, 3))
    r0 = F.seasonal_ratio(h, 2026, 3, k=1e-9)  # no pooling: own ratio
    r_inf = F.seasonal_ratio(h, 2026, 3, k=1e9)  # full pooling: company ratio
    r = F.seasonal_ratio(h, 2026, 3)
    assert np.ptp(r_inf.to_numpy()) < 1e-6
    lo, hi = np.minimum(r0, r_inf), np.maximum(r0, r_inf)
    assert ((r >= lo - 1e-9) & (r <= hi + 1e-9)).all()


@pytest.fixture(scope="module")
def result(synthetic_sales):
    return F.run_forecast(synthetic_sales)


def test_every_model_every_origin(result):
    bt = result.backtest
    assert set(bt["model"]) == set(F.MODELS)
    assert set(zip(bt["year"], bt["month"], strict=True)) == {*F.VALIDATION_ORIGINS, F.TEST_ORIGIN}
    assert (bt["pred"] >= 0).all() or bt["model"].isin(["last_month", "same_month_ly", "run_rate"]).any()


def test_hierarchy_is_coherent(result):
    m = result.metrics
    bt = result.backtest
    for model in F.MODELS:
        g = bt[(bt["model"] == model) & (bt["split"] == "test")]
        total = m[(m.model == model) & (m.split == "test") & (m.level == "Company total")].iloc[0]
        assert total["pred_sum"] == pytest.approx(g["pred"].sum())
        assert g.groupby("bu")["pred"].sum().sum() == pytest.approx(g["pred"].sum())


def test_champion_ignores_the_test_month(result):
    m = result.metrics.copy()
    m.loc[m["split"] == "test", "wape"] = np.random.default_rng(1).uniform(0, 1, (m["split"] == "test").sum())
    assert F.choose_champion(m) == result.champion


def test_intervals_contain_the_forecast_and_widen_for_small_series(result):
    bt = result.backtest
    assert ((bt["low"] <= bt["pred"]) & (bt["pred"] <= bt["high"])).all()
    c = result.calibration["pooled_seasonal"]
    lo_s, hi_s = c.band(pd.Series([1_000.0]))
    lo_b, hi_b = c.band(pd.Series([1_000_000.0]))
    if c.b < 0:  # error falls with size, so relative width should too
        assert (hi_s / lo_s).iloc[0] > (hi_b / lo_b).iloc[0]


# ------------------------------------------------------------------- real data


def test_real_march_2026_actual_is_the_agreed_total(real_sales):
    panel = F.build_panel(real_sales, ["bu", "t1"])
    assert round(panel[(2026, 3)].sum() / 1e6, 2) == 4.05
    assert len(panel) == 18


def test_real_champion_beats_the_rule_of_thumb(real_sales):
    res = F.run_forecast(real_sales)
    m = res.metrics.set_index(["split", "level", "model"])["wape"]
    for split in ("validation", "test"):
        assert m[(split, "BU × Tier 1", res.champion)] < m[(split, "BU × Tier 1", F.BASELINE_FOR_SKILL)]

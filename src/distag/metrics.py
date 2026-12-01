"""Forecast accuracy metrics used in Task 2.

WAPE is the headline: sum|error| / sum|actual|. Unlike MAPE it does not explode on small
cells, and it weights errors by money, which is what management cares about. Bias (signed
error as a % of actual) is reported next to it, because a model that is always 10% low
is a different problem from one that is randomly 10% off.
"""

from __future__ import annotations

import numpy as np
import pandas as pd


def mae(actual: np.ndarray, pred: np.ndarray) -> float:
    return float(np.mean(np.abs(actual - pred)))


def bias(actual: np.ndarray, pred: np.ndarray) -> float:
    """Mean error (pred - actual) in £. Positive = over-forecast."""
    return float(np.mean(pred - actual))


def bias_pct(actual: np.ndarray, pred: np.ndarray) -> float:
    """Total error as a share of total actual. Positive = over-forecast."""
    denom = np.sum(np.abs(actual))
    return float(np.sum(pred - actual) / denom) if denom else float("nan")


def wape(actual: np.ndarray, pred: np.ndarray) -> float:
    """Weighted Absolute Percentage Error: sum|actual - pred| / sum|actual|."""
    denom = np.sum(np.abs(actual))
    if denom == 0:
        return float("nan")
    return float(np.sum(np.abs(actual - pred)) / denom)


def score(df: pd.DataFrame, actual_col: str = "actual", pred_col: str = "pred") -> dict:
    a = df[actual_col].to_numpy(dtype=float)
    p = df[pred_col].to_numpy(dtype=float)
    return {
        "wape": wape(a, p),
        "mae": mae(a, p),
        "bias": bias(a, p),
        "bias_pct": bias_pct(a, p),
        "n": int(len(df)),
        "actual_sum": float(a.sum()),
        "pred_sum": float(p.sum()),
    }


# Backwards-compatible name used by older code/tests.
score_frame = score

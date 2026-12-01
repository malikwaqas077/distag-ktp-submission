"""Plain-English headlines, generated from the numbers.

The dashboard, the offline board pack, the PDF summary and the slides all print these
sentences, so a figure quoted in the presentation is the figure in the code.
"""

from __future__ import annotations

import pandas as pd

from distag.charts import REGION_LABEL, money, signed_pct
from distag.forecast import BASELINE_FOR_SKILL, MODEL_LABELS


def forecast_facts(metrics: pd.DataFrame, champion: str, backtest: pd.DataFrame) -> dict:
    m = metrics.set_index(["split", "level", "model"])
    cell = "BU × Tier 1"
    test = backtest[(backtest["split"] == "test") & (backtest["model"] == champion)]
    rot = backtest[(backtest["split"] == "test") & (backtest["model"] == BASELINE_FOR_SKILL)]
    return {
        "champion": champion,
        "champion_label": MODEL_LABELS[champion],
        "val_wape": float(m.loc[("validation", cell, champion), "wape"]),
        "test_wape": float(m.loc[("test", cell, champion), "wape"]),
        "rot_test_wape": float(m.loc[("test", cell, BASELINE_FOR_SKILL), "wape"]),
        "rot_total_err": float(rot["pred"].sum() / rot["actual"].sum() - 1),
        "skill": float(m.loc[("test", cell, champion), "skill_vs_rule_of_thumb"]),
        "test_total_pred": float(test["pred"].sum()),
        "test_total_actual": float(test["actual"].sum()),
        "test_total_err": float(test["pred"].sum() / test["actual"].sum() - 1),
        "coverage": float(test["covered"].mean()),
        "cells": int(len(test)),
        "covered_n": int(test["covered"].sum()),
        "bu_wape": float(m.loc[("test", "Business unit", champion), "wape"]),
    }


def executive_bullets(h: dict, f: dict | None = None) -> list[tuple[str, str]]:
    """(headline, detail) pairs for the 'what management should know' panel."""
    rg = h["region_growth"]
    bu_chg = h["bu_change"]
    top_bu = max(bu_chg, key=bu_chg.get)
    br = h["bridge"]
    bl = h["biggest_loss"]
    ex = h["biggest_loss_bu_ex"]
    out = [
        (
            f"Q1 2026 sales {money(h['sales'][2026])}, {signed_pct(h['growth_pct'])}",
            f"Up {money(h['growth_gbp'])} on Q1 2025, and growth accelerated from "
            f"{signed_pct(h['growth_prev_pct'])} the year before. Sales per working day rose "
            f"{signed_pct(h['per_wd_growth'])}, so this is not a calendar effect.",
        ),
        (
            "Ireland and Northern Ireland grew; UK mainland stood still",
            f"{REGION_LABEL['IRELAND']} {signed_pct(rg['IRELAND'])}, Northern Ireland "
            f"{signed_pct(rg['N.IRELAND'])}, UK mainland {signed_pct(rg['UK MAINLAND'])}. "
            f"{top_bu} alone added {money(bu_chg[top_bu])} "
            f"({bu_chg[top_bu] / h['growth_gbp']:.0%} of the increase).",
        ),
        (
            "Growth came from existing customers buying more",
            f"Existing accounts buying more added {money(br['expansion'])}; those buying less "
            f"took off {money(-br['contraction'])}. New customers "
            f"({money(br['new'])}) only just replaced lost ones ({money(-br['lost'])}). "
            f"Ten accounts delivered {h['top10_growth_share']:.0%} of the net growth.",
        ),
        (
            f"{ex['bu']}'s flat year is mostly one account",
            f"{bl['customer']} ({bl['manager']}) bought {money(bl['base'])} in Q1 2025 and "
            f"nothing in Q1 2026. {ex['bu']} is {signed_pct(ex['with_pct'])} with it and "
            f"{signed_pct(ex['without_pct'])} without. {h['save_list_n']} accounts worth "
            f"{money(h['save_list_gbp'])} are on the save list.",
        ),
    ]
    if f:
        out.append(
            (
                f"March forecast {f['skill']:.0%} more accurate than the rule of thumb",
                f"{f['champion_label']}: {f['test_wape']:.1%} error per office × product family "
                f"against {f['rot_test_wape']:.1%} for 'same month last year × growth'. "
                f"{f['covered_n']} of {f['cells']} actuals fell inside the 80% range.",
            )
        )
    return out

"""Task 3: bridges add up exactly; lists follow their stated rules."""

import pytest

from distag import insights as I


def test_customer_bridge_is_exact(synthetic_sales):
    b = I.customer_bridge(synthetic_sales).set_index("component")["gbp"]
    parts = b[["new", "expansion", "contraction", "lost"]].sum()
    assert b["start"] + parts == pytest.approx(b["end"], abs=0.01)
    assert b["lost"] < 0  # Customer 1 disappears in 2026 in the fixture


def test_pvm_bridge_is_exact(synthetic_sales):
    p = I.pvm_bridge(synthetic_sales).set_index("component")["gbp"]
    assert p[["volume", "mix", "value"]].sum() == pytest.approx(p["total"], rel=1e-9)


def test_save_list_rules(synthetic_sales):
    s = I.save_list(synthetic_sales)
    assert (s["change"] <= -10_000).all()
    assert (s["change_pct"] <= -0.30).all()
    assert "Customer 1" in set(s["customer"])


def test_migrations_require_same_manager_and_bu(synthetic_sales):
    m = I.possible_migrations(synthetic_sales, min_lost=1)
    info = I._customer_info(synthetic_sales)
    for r in m.itertuples():
        assert info.loc[r.candidate, "manager"] == r.manager
        assert info.loc[r.candidate, "bu"] == r.bu


def test_concentration_shares(synthetic_sales):
    c = I.concentration(synthetic_sales)
    assert 0 < c["top20_share"] <= 1
    assert c["pareto"]["cum_share"].iloc[-1] == pytest.approx(1.0)


def test_real_headlines(real_sales):
    h = I.headlines(real_sales)
    assert round(h["growth_pct"], 3) == 0.176
    b = h["bridge"]
    assert b["start"] + b["new"] + b["expansion"] + b["contraction"] + b["lost"] == pytest.approx(b["end"], abs=0.01)
    assert h["biggest_loss"]["customer"] == "Customer 775"

"""Every dashboard page renders, unfiltered and under awkward filters, without raising.

Runs the page functions in Streamlit's bare mode (no browser). Needs the real data.
"""

import importlib.util
import warnings

import pytest

from distag import config

SCENARIOS = {
    "everything": ((), (), (), (), (), (), (), False),
    "ipswich only": ((), ("Ipswich",), (), (), (), (), (), False),
    "2026 only": ((2026,), (), (), (), (), (), (), False),
    "one manager": ((), (), (), ("Tanya",), (), (), (), False),
    "family x region, no house": ((), (), ("N.IRELAND",), (), ("2.H",), (), (), True),
    "nothing matches": ((2024,), (), (), ("Diarmaid",), (), (), (), False),
}
PAGES = [
    "page_assistant",
    "page_findings",
    "page_summary",
    "page_bus",
    "page_regions",
    "page_managers",
    "page_products",
    "page_forecast",
    "page_customers",
    "page_recommendations",
    "page_quality",
]


@pytest.fixture(scope="module")
def app():
    if not config.PARQUET.exists() or not config.FORECAST_PARQUET.exists():
        pytest.skip("needs the generated data (run make all-tasks)")
    warnings.filterwarnings("ignore")
    spec = importlib.util.spec_from_file_location("dashboard", config.ROOT / "app" / "dashboard.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.mark.parametrize("scenario", list(SCENARIOS))
@pytest.mark.parametrize("page", PAGES)
def test_page_renders(app, page, scenario):
    app.FILTER_KEY = SCENARIOS[scenario]
    getattr(app, page)()


def test_assistant_page_renders_a_conversation(app, monkeypatch):
    """Chat bubbles (avatars, markdown) render; no API call is made because no question is pending."""
    import streamlit as st

    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key-not-used")
    app.FILTER_KEY = SCENARIOS["everything"]
    import plotly.graph_objects as go

    fig = go.Figure(go.Bar(x=["a", "b"], y=[1, 2])).to_json()
    st.session_state["shown"] = [("user", "Why is Ipswich flat?"), ("assistant", "Mostly **one account**: Customer 775.", [fig])]
    st.session_state["chat"] = []
    app.page_assistant()
    # every avatar string used anywhere in the dashboard must be a valid emoji or icon
    import re

    src = (config.ROOT / "app" / "dashboard.py").read_text(encoding="utf-8")
    chat_lines = [ln for ln in src.splitlines() if "chat_message(" in ln]
    avatars = {a for ln in chat_lines for a in re.findall(r'"([^"]+)"', ln.split("avatar=", 1)[-1])} if chat_lines else set()
    assert avatars
    for avatar in avatars:
        with st.chat_message("assistant", avatar=avatar):
            st.markdown("ok")


@pytest.mark.parametrize("step", ["raw", "load", "clean", "validate", "reconcile", "parquet", "duckdb", "outputs"])
def test_data_page_every_pipeline_step_renders(app, step):
    import streamlit as st

    app.FILTER_KEY = SCENARIOS["everything"]
    st.session_state["pipe_step"] = step
    app.page_quality()


def test_live_pipeline_checks_are_clean(app):
    chk = app.pipeline_checks()
    assert all(n == 0 for _, n in chk["rules"]), chk["rules"]
    assert len(chk["rules"]) == 8
    assert chk["rec"]["match"].all() and chk["rec"]["diff_pence"].sum() == 0
    assert chk["raw_rows"] == chk["rows"]

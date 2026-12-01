"""Distag QCS: Q1 sales intelligence (management dashboard).

    uv run streamlit run app/dashboard.py        # or: make dashboard

Pages
  1. Executive summary    Task 1.1 + the five things management should know
  2. Business units       Task 1.2
  3. Regions              Task 1.3
  4. Sales managers       Task 1.4
  5. Products             Tier 1 → 2 → 3 drill-down and mix shift
  6. March forecast       Task 2
  7. Customers & actions  Task 3: save list, account moves, cross-sell, concentration
  8. Data & method        Data quality, reconciliation and how the numbers were made

Every number comes from the cleaned table built by `python -m distag.pipeline`; every
chart comes from `distag.charts`, shared with the offline board pack and the report.
"""

from __future__ import annotations

import html
import io
import os
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import plotly.io as pio
import streamlit as st
import streamlit.components.v1  # noqa: F401 - st.components.v1.html for the theme switch

from distag import assistant as AI
from distag import charts as C
from distag import config
from distag import findings as FIND
from distag import recommendations as RECS
from distag.analysis import (
    apply_filters,
    breakdown_by_year,
    load_sales,
    monthly_trend,
    overall_by_year,
    product_mix,
    sales_per_working_day,
    yoy_table,
)
from distag.forecast import MODEL_FAMILY, MODEL_LABELS, choose_champion
from distag.insights import (
    concentration,
    customer_bridge,
    headlines,
    manager_scorecard,
    possible_migrations,
    pvm_bridge,
    returns_by_bu_product,
    route_overlap,
    save_list,
    whitespace,
    working_day_effect,
)
from distag.narrative import executive_bullets, forecast_facts

ASSETS = Path(__file__).parent / "assets"
st.set_page_config(page_title="Distag QCS · Q1 sales intelligence", page_icon=str(ASSETS / "distag_icon.png"), layout="wide")

# Colours use CSS light-dark(): Streamlit sets `color-scheme` on the app from the active theme,
# so these follow the viewer's Light/Dark choice (⋮ menu → Settings) instantly, without a rerun.
ACCENT = f"light-dark({C.YEAR[2026]}, #7db6f7)"
INK = f"light-dark({C.INK}, #e6e8eb)"
INK_2 = f"light-dark({C.INK_2}, #a3a9b1)"
CARD = "light-dark(#ffffff, #1a1f26)"
LINE = "light-dark(rgba(11,11,11,.09), rgba(255,255,255,.10))"

CSS = f"""
<style>
  .block-container {{ padding-top: 1.6rem; padding-bottom: 3rem; max-width: 1320px; }}
  footer, .stDeployButton {{ display: none !important; }}
  /* let button labels wrap instead of being cut off with "…" (suggested questions) */
  div[data-testid="stButton"] button p {{ white-space: normal !important; overflow: visible !important;
                                         text-overflow: clip !important; line-height: 1.3; }}
  div[data-testid="stButton"] button {{ height: auto !important; min-height: 2.6rem; padding-top: .45rem; padding-bottom: .45rem; }}
  h1, h2, h3 {{ letter-spacing: -0.01em; }}
  .eyebrow {{ font-size: 12px; font-weight: 600; letter-spacing: .12em; text-transform: uppercase;
              color: {ACCENT}; margin: 0 0 4px; }}
  .page-title {{ font-size: 30px !important; font-weight: 700; line-height: 1.15; margin: 0 0 6px; color: {INK}; }}
  .page-sub {{ color: {INK_2}; font-size: 15px; margin: 0 0 18px; max-width: 900px; }}
  .kpis {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(170px, 1fr)); gap: 12px; margin: 4px 0 18px; }}
  .kpi {{ background: {CARD}; border: 1px solid {LINE}; border-radius: 12px; padding: 14px 16px; }}
  .kpi .l {{ font-size: 12px; color: {INK_2}; font-weight: 600; letter-spacing: .04em; text-transform: uppercase; }}
  .kpi .v {{ font-size: 26px; font-weight: 700; color: {INK}; margin-top: 4px; line-height: 1.1; }}
  .kpi .d {{ font-size: 13px; color: {INK_2}; margin-top: 4px; }}
  .up {{ color: light-dark(#006c10, #4cc35e) !important; font-weight: 600; }}
  .down {{ color: light-dark(#b3282a, #f06a6b) !important; font-weight: 600; }}
  .takeaway {{ border-left: 4px solid {ACCENT}; background: {CARD}; padding: 10px 14px; border-radius: 0 10px 10px 0;
               margin: 2px 0 12px; font-size: 15px; color: {INK}; }}
  .bullet {{ padding: 10px 0 12px; border-bottom: 1px solid {LINE}; }}
  .bullet:last-child {{ border-bottom: none; }}
  .bullet b {{ display: block; font-size: 16px; margin-bottom: 3px; color: {INK}; }}
  .bullet span {{ color: light-dark(#444, #c4c9cf); font-size: 14.5px; line-height: 1.45; }}
  .bullet .n {{ display: inline-block; width: 24px; height: 24px; border-radius: 50%; background: {C.YEAR[2026]}; color: #fff;
                text-align: center; font-size: 13px; line-height: 24px; margin-right: 8px; font-weight: 700; }}
  .chip {{ display: inline-block; padding: 2px 10px; border-radius: 99px; background: light-dark(#eef5fe, #1d2d44);
           color: {ACCENT}; font-size: 12.5px; font-weight: 600; margin-right: 6px; }}
  .note {{ color: {INK_2}; font-size: 13px; }}
  .rec-head {{ display: flex; gap: 14px; align-items: flex-start; margin: 2px 0 6px; }}
  .rec-rank {{ flex: none; width: 36px; height: 36px; border-radius: 50%; background: {C.YEAR[2026]}; color: #fff;
               text-align: center; line-height: 36px; font-weight: 800; font-size: 17px; margin-top: 2px; }}
  .rec-title {{ font-size: 23px; font-weight: 750; line-height: 1.25; color: {INK}; letter-spacing: -.01em; }}
  .rec-meta {{ margin-top: 6px; }}
  .rec-value {{ display: inline-block; padding: 2px 10px; border-radius: 99px; font-size: 12.5px; font-weight: 700;
                background: light-dark(#e8f5ea, #15301b); color: light-dark(#006c10, #4cc35e); }}
  .rec-conf {{ display: inline-block; padding: 2px 10px; border-radius: 99px; font-size: 12.5px; font-weight: 700;
               margin-left: 6px; }}
  .rec-conf-high {{ background: light-dark(#e8f5ea, #15301b); color: light-dark(#006c10, #4cc35e); }}
  .rec-conf-medium {{ background: light-dark(#fff4e0, #3a2b10); color: light-dark(#8a5200, #f0b04a); }}
  .rec-conf-low {{ background: light-dark(#fdecec, #3a1718); color: light-dark(#b3282a, #f06a6b); }}
  .rec-do {{ font-size: 15.5px; color: {INK}; margin: 4px 0 8px 50px; }}
  .rec-calc {{ border-left: 4px solid {ACCENT}; background: light-dark(#f4f8fe, #18222f); padding: 8px 12px;
               border-radius: 0 8px 8px 0; margin-top: 6px; font-size: 14.5px; color: {INK}; }}
  .rec-team {{ color: {INK_2}; font-size: 13px; }}
  .flow {{ display: flex; flex-wrap: wrap; align-items: stretch; gap: 4px; margin: 4px 0 14px; }}
  .fnode {{ flex: 1 1 88px; min-width: 88px; background: {CARD}; border: 1px solid {LINE}; border-radius: 12px;
            padding: 8px 10px; transition: all .15s; }}
  .fnode.on {{ border: 2px solid {ACCENT}; box-shadow: 0 0 0 3px light-dark(#e3eefc, #1d2d44); }}
  .fnode .fn {{ font-size: 11px; font-weight: 700; color: {INK_2}; }}
  .fnode .ft {{ font-size: 14.5px; font-weight: 750; color: {INK}; }}
  .fnode.on .ft {{ color: {ACCENT}; }}
  .fnode .fm {{ font-size: 12px; color: {INK_2}; margin-top: 2px; line-height: 1.3; }}
  .farrow, .fbranch {{ align-self: center; color: {INK_2}; font-weight: 700; }}
  .fbranch {{ font-size: 12px; font-family: ui-monospace, monospace; }}
  .fok {{ color: light-dark(#006c10, #4cc35e); }} .fbad {{ color: light-dark(#b3282a, #f06a6b); }}
  .brand {{ font-size: 20px; font-weight: 800; color: {ACCENT}; letter-spacing: -.02em; }}
  .brand small {{ display: block; font-size: 12px; color: {INK_2}; font-weight: 500; letter-spacing: 0; }}
</style>
"""


# ------------------------------------------------------------------------- data


def SIGNED_GBP(v) -> str:  # noqa: N802 - used like a format string
    return "–" if pd.isna(v) else ("+" if v > 0 else "−" if v < 0 else "") + f"£{abs(v):,.0f}"


@st.cache_data(show_spinner="Loading the cleaned sales table …")
def sales() -> pd.DataFrame:
    return load_sales()


@st.cache_data(show_spinner=False)
def forecasts():
    if not config.FORECAST_PARQUET.exists():
        return None
    bt = pd.read_parquet(config.FORECAST_PARQUET)
    m = pd.read_parquet(config.FORECAST_METRICS_PARQUET)
    trust = pd.read_parquet(config.FORECAST_TRUST_PARQUET)
    gran = pd.read_parquet(config.FORECAST_GRANULARITY_PARQUET)
    champ = choose_champion(m)
    return bt, m, trust, gran, champ


@st.cache_data(show_spinner="Working out the headlines …")
def full_headlines() -> dict:
    return headlines(sales())


@st.cache_data(show_spinner=False)
def filtered(key: tuple) -> pd.DataFrame:
    years, bus, regions, managers, t1, t2, t3, house = key
    return apply_filters(
        sales(),
        years=list(years),
        bus=list(bus),
        regions=list(regions),
        managers=list(managers),
        t1=list(t1),
        t2=list(t2),
        t3=list(t3),
        exclude_house=house,
    )


# --------------------------------------------------------------------- widgets


def header(eyebrow: str, title: str, sub: str = "") -> None:
    st.markdown(
        f"<div class='eyebrow'>{eyebrow}</div><div class='page-title'>{title}</div>"
        + (f"<div class='page-sub'>{sub}</div>" if sub else ""),
        unsafe_allow_html=True,
    )
    ask_bar()


def simple() -> bool:
    """Plain-English mode (sidebar switch). On by default: written for people who are not data specialists."""
    return st.session_state.get("simple", True)


def plain(text: str) -> None:
    """A 'what this means' box, shown in plain-English mode."""
    if simple():
        st.markdown(f"<div class='takeaway'>💡 <b>In plain words:</b> {text}</div>", unsafe_allow_html=True)


def ask_bar() -> None:
    """Suggested questions for the page you're on; a click opens the assistant with the question asked."""
    page = CURRENT_PAGE
    if not page or page not in AI.SUGGESTIONS or ASSISTANT_PAGE is None:
        return
    cols = st.columns([1.1, 2, 2, 2])
    cols[0].markdown("<div style='padding-top:6px;font-weight:600'>⚙️ Ask Sprocket:</div>", unsafe_allow_html=True)
    for i, q in enumerate(AI.SUGGESTIONS[page]):
        if cols[i + 1].button(q, key=f"ask-{page}-{i}", use_container_width=True):
            st.session_state["pending_q"] = q
            st.session_state["pending_page"] = page
            st.switch_page(ASSISTANT_PAGE)


def kpis(items: list[tuple[str, str, str, str]]) -> None:
    """items: (label, value, delta text, 'up'|'down'|'')"""
    html = "".join(
        f"<div class='kpi'><div class='l'>{lab}</div><div class='v'>{v}</div><div class='d {c}'>{d}</div></div>"
        for lab, v, d, c in items
    )
    st.markdown(f"<div class='kpis'>{html}</div>", unsafe_allow_html=True)


def takeaway(text: str) -> None:
    st.markdown(f"<div class='takeaway'>{text}</div>", unsafe_allow_html=True)


# Light-only colours baked into distag.charts (shared with the board pack and PDFs) → colours that work on
# both themes. Text colours are dropped so Streamlit's Plotly theme supplies them for Light or Dark.
_CLEAR = "rgba(0,0,0,0)"
_NEUTRAL = {
    C.SURFACE: _CLEAR,
    C.PLANE: _CLEAR,
    "#ffffff": "rgba(128,128,128,.08)",
    C.GRID: "rgba(128,128,128,.22)",
    C.AXIS: "rgba(128,128,128,.5)",
    "#c9ced6": "rgba(128,128,128,.45)",
    "#d9dde3": "rgba(128,128,128,.35)",
    "#006c10": "#2e9e44",
    "#b3282a": "#e0484a",
    C.INK: "#8b95a1",
    C.INK_2: "#8b95a1",
}
_TEXT_KEYS = {"font", "textfont", "tickfont", "title_font", "insidetextfont", "outsidetextfont"}


def _neutral(node, parent: str = ""):
    """Recursively swap light-only colours; drop ink colours on text so the theme decides."""
    if isinstance(node, dict):
        out = {}
        for k, v in node.items():
            if parent in _TEXT_KEYS and k == "color" and v in (C.INK, C.INK_2):
                continue
            out[k] = _neutral(v, k)
        return out
    if isinstance(node, list):
        return [_neutral(v, parent) for v in node]
    return _NEUTRAL.get(node, node) if isinstance(node, str) else node


def theme_neutral(fig: go.Figure) -> go.Figure:
    d = fig.to_dict()
    for tr in d.get("data", []):
        if tr.get("type") == "heatmap":  # pastel cells: keep dark text in both themes
            tr.setdefault("textfont", {}).setdefault("color", C.INK)
            tr["_keep"] = True
    d["data"] = [t if t.pop("_keep", False) else _neutral(t) for t in d["data"]]
    d["layout"] = _neutral(d.get("layout", {}))
    d["layout"].pop("template", None)
    # Hover labels must be opaque with explicit text, or the swapped background leaves light text on white.
    try:
        dark = st.context.theme.type == "dark"
    except Exception:  # noqa: BLE001 - no browser context (tests)
        dark = False
    d["layout"]["hoverlabel"] = dict(
        bgcolor="#1a1f26" if dark else "#ffffff",
        bordercolor="#5b6470" if dark else C.AXIS,
        font=dict(family=C.FONT, size=13, color="#e6e8eb" if dark else C.INK),
    )
    for tr in d["data"]:
        tr.pop("hoverlabel", None)
    return go.Figure(d)


def chart(fig, key: str) -> None:
    st.plotly_chart(
        theme_neutral(fig),
        use_container_width=True,
        key=key,
        theme="streamlit",
        config={"displaylogo": False, "displayModeBar": False},
    )


def csv_button(df: pd.DataFrame, name: str, label: str = "Download CSV") -> None:
    buf = io.StringIO()
    df.to_csv(buf, index=False)
    st.download_button(label, buf.getvalue(), file_name=name, mime="text/csv", key=f"dl-{name}")


def styled_yoy(t: pd.DataFrame, first_col: str, label=lambda s: s):
    """Conditional formatting: £ columns, Δ% coloured on a diverging scale."""
    names = {"bu": "Business unit", "region": "Region", "manager": "Manager", "t1": "Tier 1", "t2": "Tier 2", "t3": "Tier 3"}
    t = t.copy()
    t[first_col] = t[first_col].map(label)
    t = t.rename(columns=names)
    money_cols = [c for c in t.columns if c.isdigit()]
    delta_cols = [c for c in t.columns if c.startswith("Δ£")]
    pct_cols = [c for c in t.columns if c.startswith("Δ%")]
    share_cols = [c for c in t.columns if c.startswith("Share")]

    def colour(v):
        if pd.isna(v):
            return ""
        a = min(abs(v) / 0.4, 1.0)
        rgb = (37, 125, 224) if v >= 0 else (236, 70, 71)
        return f"background-color: rgba({rgb[0]},{rgb[1]},{rgb[2]},{0.08 + 0.5 * a:.2f})"

    fmt = {c: "£{:,.0f}" for c in money_cols}
    fmt |= {c: SIGNED_GBP for c in delta_cols}
    fmt |= {c: "{:+.1%}" for c in pct_cols}
    fmt |= {c: "{:.1%}" for c in share_cols}
    sty = (
        t.style.format(fmt, na_rep="–").map(colour, subset=pct_cols).bar(subset=share_cols, color="rgba(51,140,237,.35)", vmin=0)
    )
    return sty


def yoy_block(df: pd.DataFrame, dim: str, name: str, label=lambda s: s) -> None:
    t = yoy_table(df, dim)
    st.dataframe(styled_yoy(t, dim, label), hide_index=True, use_container_width=True)
    csv_button(t, f"distag_{dim}_by_year.csv")


def no_data() -> bool:
    if filtered(FILTER_KEY).empty:
        st.warning("No sales match the current filters. Clear a filter in the sidebar.")
        return True
    return False


# ---------------------------------------------------------------------- sidebar


def sidebar() -> tuple:
    df = sales()
    with st.sidebar:
        st.caption("Q1 sales intelligence · 2024–2026")
        st.divider()
        st.caption("FILTERS · leave empty to include everything")
        years = st.multiselect("Year", sorted(df["year"].unique()), placeholder="All years")
        bus = st.multiselect("Business unit", sorted(df["bu"].unique()), placeholder="All offices")
        regions = st.multiselect(
            "Customer region",
            sorted(df["region"].unique()),
            format_func=lambda r: C.REGION_LABEL.get(r, r),
            placeholder="All regions",
        )
        managers = st.multiselect("Sales manager", sorted(df["manager"].unique()), placeholder="All managers")
        t1 = st.multiselect("Product Tier 1", sorted(df["t1"].unique()), placeholder="All families")
        t2_opts = sorted(df[df["t1"].isin(t1)]["t2"].unique()) if t1 else sorted(df["t2"].unique())
        t2 = st.multiselect("Product Tier 2", t2_opts, placeholder="All")
        t3_opts = sorted(df[df["t2"].isin(t2)]["t3"].unique()) if t2 else []
        t3 = st.multiselect("Product Tier 3", t3_opts, placeholder="Pick Tier 2 first" if not t2 else "All", disabled=not t2)
        house = st.toggle("Exclude house accounts (Inter, Office)", value=False)
        st.toggle(
            "Plain-English mode",
            value=True,
            key="simple",
            help="On: simple words and a 'what this means' box on every chart. Off: the technical detail for analysts.",
        )
        st.divider()
        st.caption("Net sales, ex-VAT, treated as GBP. Jan–Mar of each year. Returns and credits are included as negatives.")
        st.divider()
        theme_toggle()
    return (tuple(years), tuple(bus), tuple(regions), tuple(managers), tuple(t1), tuple(t2), tuple(t3), house)


PAGE_PATHS = ["", "ask", "findings", "business-units", "regions", "managers", "products", "forecast", "customers", "data"]


def theme_toggle() -> None:
    """Light / dark switch at the foot of the sidebar.

    Streamlit has no API to change the theme from Python, but its own Settings → Theme choice is kept in the
    browser's localStorage (key `stActiveTheme-<page path>-v2`, value "Light" / "Dark"). The switch writes that
    choice for every page of the dashboard and reloads once, so the whole app follows it.
    """
    try:
        dark_now = st.context.theme.type == "dark"
    except Exception:  # noqa: BLE001 - bare mode / older clients
        dark_now = False
    dark = st.toggle("🌙 Dark mode", value=dark_now, key="dark_mode", help="Switch the whole dashboard between light and dark.")
    if dark != dark_now:
        choice = "Dark" if dark else "Light"
        keys = [f"/{p}" for p in PAGE_PATHS]
        st.components.v1.html(
            "<script>"
            f"const v = JSON.stringify('{choice}');"
            f"for (const p of {keys!r}) {{ window.parent.localStorage.setItem('stActiveTheme-' + p + '-v2', v); }}"
            "window.parent.localStorage.setItem('stActiveTheme-' + window.parent.location.pathname + '-v2', v);"
            "window.parent.location.reload();"
            "</script>",
            height=0,
        )


def filter_chips(key: tuple) -> None:
    names = ["Year", "BU", "Region", "Manager", "Tier 1", "Tier 2", "Tier 3"]
    chips = [f"<span class='chip'>{n}: {', '.join(map(str, v))}</span>" for n, v in zip(names, key[:7], strict=True) if v]
    if key[7]:
        chips.append("<span class='chip'>House accounts excluded</span>")
    if chips:
        st.markdown("Filtered view &nbsp;" + "".join(chips), unsafe_allow_html=True)


# ------------------------------------------------------------------------ pages


def page_summary() -> None:
    df = filtered(FILTER_KEY)
    h = full_headlines()
    fc = forecasts()
    f = forecast_facts(fc[1], fc[4], fc[0]) if fc else None
    header(
        "Executive summary",
        f"Q1 2026: {C.money(h['sales'][2026])}, {C.signed_pct(h['growth_pct'])} on last year",
        "Three years of January–March sales, cleaned from the ERP export and reconciled to the penny. "
        "Filters in the sidebar apply to every chart and table except the five headlines, which always describe the whole business.",
    )
    filter_chips(FILTER_KEY)
    if no_data():
        return
    by_year = overall_by_year(df)
    latest = by_year.iloc[-1]
    pw = sales_per_working_day(df).set_index("year")
    up = (latest["yoy_gbp"] or 0) >= 0
    items = [
        (
            f"Q1 {int(latest['year'])} sales",
            C.money(latest["sales"]),
            f"{C.signed_pct(latest['yoy_pct'])} · {C.signed_money(latest['yoy_gbp'])}"
            if pd.notna(latest["yoy_pct"])
            else "first year in view",
            "up" if up else "down",
        ),
        (
            "Active customers",
            f"{int(latest['customers']):,}",
            f"{int(latest['customers'] - by_year.iloc[-2]['customers']):+,} vs prior Q1" if len(by_year) > 1 else "",
            "",
        ),
        (
            "Sales per working day",
            C.money(pw.iloc[-1]["per_wd"]),
            f"{C.signed_pct(pw.iloc[-1]['per_wd'] / pw.iloc[-2]['per_wd'] - 1)} vs prior Q1" if len(pw) > 1 else "",
            "",
        ),
        ("Order lines", f"{int(latest['lines']):,}", f"avg {C.money(latest['sales'] / latest['lines'])} per line", ""),
    ]
    if f:
        items.append(("March forecast error", f"{f['test_wape']:.1%}", f"vs {f['rot_test_wape']:.1%} rule of thumb", "up"))
    kpis(items)

    left, right = st.columns([1.15, 1])
    with left, st.container(border=True):
        st.markdown("**What management should know**")
        html = "".join(
            f"<div class='bullet'><b><span class='n'>{i}</span>{a}</b><span>{b}</span></div>"
            for i, (a, b) in enumerate(executive_bullets(h, f), 1)
        )
        st.markdown(html, unsafe_allow_html=True)
    with right:
        with st.container(border=True):
            st.markdown("**Q1 sales by year** · Task 1.1")
            chart(C.year_totals(by_year), "years")
        with st.container(border=True):
            st.markdown("**Month by month**")
            chart(C.monthly_paths(monthly_trend(df)), "months")

    c1, c2 = st.columns(2)
    if {2025, 2026} <= set(df["year"].unique()):
        with c1, st.container(border=True):
            st.markdown("**Where the change came from: customers** · Q1 2025 → Q1 2026")
            chart(C.small_waterfall(customer_bridge(df)), "bridge")
            st.caption("Every customer is in exactly one bucket, so the bars add up to the change to the penny.")
        with c2, st.container(border=True):
            st.markdown("**Where the change came from: order lines, mix, value per line**")
            chart(C.small_waterfall(pvm_bridge(df)), "pvm")
            st.caption(
                "No quantities or prices in the extract: 'value per line' mixes price with order size. "
                "More, smaller lines plus a shift to higher-value families is the pattern."
            )
    with st.container(border=True):
        st.markdown("**Year-on-year table** · Task 1.1 (value and %)")
        t = by_year.rename(
            columns={
                "sales": "Net sales",
                "lines": "Order lines",
                "customers": "Customers",
                "yoy_gbp": "YoY £",
                "yoy_pct": "YoY %",
            }
        )
        t["Avg £ per line"] = t["Net sales"] / t["Order lines"]
        t[["YoY £", "YoY %"]] = t[["YoY £", "YoY %"]].astype(float)
        st.dataframe(
            t.style.format(
                {
                    "Net sales": "£{:,.0f}",
                    "YoY £": SIGNED_GBP,
                    "YoY %": "{:+.1%}",
                    "Avg £ per line": "£{:,.2f}",
                    "Order lines": "{:,}",
                    "Customers": "{:,}",
                    "year": "{}",
                },
                na_rep="–",
            ),
            hide_index=True,
            use_container_width=True,
        )
        csv_button(t, "distag_q1_by_year.csv")


def page_dimension(dim: str, title: str, task: str, label=lambda s: s) -> None:
    df = filtered(FILTER_KEY)
    header(task, title)
    filter_chips(FILTER_KEY)
    if no_data():
        return
    t = yoy_table(df, dim)
    if "Δ£ 25→26" in t.columns:
        top = t.sort_values("Δ£ 25→26", ascending=False).iloc[0]
        low = t.sort_values("Δ£ 25→26").iloc[0]
        takeaway(
            f"Biggest gain into 2026: <b>{label(top[dim])}</b> {C.signed_money(top['Δ£ 25→26'])} "
            f"({C.signed_pct(top['Δ% 25→26'])}). Weakest: <b>{label(low[dim])}</b> "
            f"{C.signed_money(low['Δ£ 25→26'])} ({C.signed_pct(low['Δ% 25→26'])})."
        )
    c1, c2 = st.columns([1.1, 1])
    with c1, st.container(border=True):
        st.markdown(f"**Q1 sales by {title.lower().rstrip('s')} and year**")
        chart(C.by_year_bars(breakdown_by_year(df, dim), dim, label), f"{dim}-bars")
    with c2, st.container(border=True):
        st.markdown("**Change into 2026** (£, with %)")
        wide = t.rename(columns={"Δ£ 25→26": "yoy_gbp", "Δ% 25→26": "yoy_pct"})
        if "yoy_gbp" in wide:
            chart(C.yoy_bars(wide, dim, label), f"{dim}-yoy")
        else:
            st.info("Pick at least 2025 and 2026 to compare.")
    with st.container(border=True):
        st.markdown(f"**{title}: all three years, both year-on-year steps** · sortable, click a column header")
        yoy_block(df, dim, title, label)


def page_bus() -> None:
    page_dimension("bu", "Business units", "Task 1.2 · Business unit performance")
    df = filtered(FILTER_KEY)
    if df.empty:
        return
    c1, c2 = st.columns(2)
    with c1, st.container(border=True):
        st.markdown("**Which customers each office serves** (all years in view)")
        m = df.pivot_table(index="bu", columns="region", values="amount", aggfunc="sum", fill_value=0.0)
        chart(C.heatmap(m, xlabel=lambda r: C.REGION_LABEL.get(r, r)), "bu-region")
    with c2, st.container(border=True):
        st.markdown("**Growth by office × product family**, Q1 2025 → Q1 2026")
        if {2025, 2026} <= set(df["year"].unique()):
            p = df[df["year"].isin([2025, 2026])].pivot_table(
                index="bu", columns=["t1", "year"], values="amount", aggfunc="sum", fill_value=0.0
            )
            g = p.xs(2026, axis=1, level=1) / p.xs(2025, axis=1, level=1).where(p.xs(2025, axis=1, level=1) > 0) - 1
            chart(C.heatmap(g, fmt=lambda v: C.signed_pct(v, 0), diverging=True), "bu-t1-growth")
        else:
            st.info("Needs 2025 and 2026 in the filter.")


def page_regions() -> None:
    page_dimension("region", "Regions", "Task 1.3 · Regional performance", lambda r: C.REGION_LABEL.get(r, r))
    df = filtered(FILTER_KEY)
    if df.empty or 2026 not in set(df["year"].unique()):
        return
    route = route_overlap(df)
    if len(route["by_bu"]):
        with st.container(border=True):
            st.markdown("**Northern Ireland is served by two offices**, Q1 2026 by product family")
            parts = ", ".join(f"{C.money(v)} via {k}" for k, v in route["by_bu"].items())
            takeaway(
                f"{parts}. {route['customers_multi_bu']} of {route['customers']} NI customers order through more than one office "
                f"({C.money(route['multi_bu_gbp'])}). Worth checking that pricing, stock and account ownership are deliberate."
            )
            chart(C.route_bars(route), "route")


def page_managers() -> None:
    df = filtered(FILTER_KEY)
    header(
        "Task 1.4 · Sales manager performance",
        "Sales managers",
        "Inter and Office are house accounts, not people: they are shown but kept apart so they do not distort rankings.",
    )
    filter_chips(FILTER_KEY)
    if no_data():
        return
    t = yoy_table(df, "manager")
    people = t[~t["manager"].isin(config.HOUSE_ACCOUNTS)]
    if "Δ£ 25→26" in t.columns and len(people):
        top = people.sort_values("Δ£ 25→26", ascending=False).iloc[0]
        low = people.sort_values("Δ£ 25→26").iloc[0]
        takeaway(
            f"Biggest gain: <b>{top['manager']}</b> {C.signed_money(top['Δ£ 25→26'])} ({C.signed_pct(top['Δ% 25→26'])}). "
            f"Biggest fall: <b>{low['manager']}</b> {C.signed_money(low['Δ£ 25→26'])} ({C.signed_pct(low['Δ% 25→26'])}). "
            "Read falls alongside the save list: one lost account can explain a whole book."
        )
    c1, c2 = st.columns([1, 1.1])
    with c1, st.container(border=True):
        st.markdown("**Change into 2026 by manager**")
        wide = t.rename(columns={"Δ£ 25→26": "yoy_gbp", "Δ% 25→26": "yoy_pct"})
        if "yoy_gbp" in wide:
            chart(
                C.yoy_bars(
                    wide.assign(manager=wide["manager"].map(lambda m: f"{m} (house)" if m in config.HOUSE_ACCOUNTS else m)),
                    "manager",
                ),
                "mgr-yoy",
            )
    with c2, st.container(border=True):
        st.markdown("**Growth against book size** · colour = main office, hollow = house account")
        if {2025, 2026} <= set(df["year"].unique()):
            chart(C.manager_scatter(manager_scorecard(df)), "mgr-scatter")
    with st.container(border=True):
        st.markdown("**Named managers: all years, both year-on-year steps**")
        st.dataframe(styled_yoy(people, "manager"), hide_index=True, use_container_width=True)
        csv_button(people, "distag_managers_by_year.csv")
    with st.container(border=True):
        st.markdown("**House accounts**")
        st.dataframe(
            styled_yoy(t[t["manager"].isin(config.HOUSE_ACCOUNTS)], "manager"), hide_index=True, use_container_width=True
        )
    if {2025, 2026} <= set(df["year"].unique()):
        with st.container(border=True):
            st.markdown(
                "**Scorecard** · retention = share of last year's customers who bought again; top account = share of the book in one customer"
            )
            sc = manager_scorecard(df)
            sc = sc[sc["sales_base"] > 0]
            st.dataframe(
                sc.rename(
                    columns={
                        "sales_base": "Q1 2025",
                        "sales_new": "Q1 2026",
                        "change": "Change £",
                        "change_pct": "Change %",
                        "customers_new": "Customers 2026",
                        "retention": "Retention",
                        "won_gbp": "Won £",
                        "lost_gbp": "Lost £",
                        "top_account_share": "Top account",
                        "main_bu": "Main office",
                        "house_account": "House",
                    }
                ).style.format(
                    {
                        "Q1 2025": "£{:,.0f}",
                        "Q1 2026": "£{:,.0f}",
                        "Change £": SIGNED_GBP,
                        "Change %": "{:+.1%}",
                        "Retention": "{:.0%}",
                        "Won £": "£{:,.0f}",
                        "Lost £": "£{:,.0f}",
                        "Top account": "{:.0%}",
                    },
                    na_rep="–",
                ),
                hide_index=True,
                use_container_width=True,
            )


def page_products() -> None:
    df = filtered(FILTER_KEY)
    header(
        "Products",
        "Product families: Tier 1 → 2 → 3",
        "Box size is Q1 2026 sales; colour is growth on Q1 2025 (blue up, red down). Click a box to drill in, click the bar at the top to go back.",
    )
    filter_chips(FILTER_KEY)
    if no_data():
        return
    if {2025, 2026} <= set(df["year"].unique()):
        with st.container(border=True):
            chart(C.product_treemap(df), "treemap")
    with st.container(border=True):
        st.markdown("**Mix: each family's share of sales**")
        chart(C.mix_shift(product_mix(df, "t1")), "mix")
    with st.container(border=True):
        st.markdown("**Tier 1 by year**")
        yoy_block(df, "t1", "Tier 1")
    with st.container(border=True):
        level = st.segmented_control(
            "Detail level", ["t2", "t3"], format_func=lambda x: {"t2": "Tier 2", "t3": "Tier 3"}[x], default="t2"
        )
        yoy_block(df, level or "t2", "Tier")


def page_forecast() -> None:
    fc = forecasts()
    header(
        "Task 2 · Sales forecasting",
        "March 2026 forecast by business unit and product family",
        "We tried six ways of predicting a month's sales on months we already knew, picked the best one, then checked it "
        "once against what really happened in March 2026."
        if simple()
        else "Each model saw only the months before the one it forecast. The model was chosen on three earlier months; "
        "March 2026 was scored once, at the end.",
    )
    if fc is None:
        st.error("Run `make forecast` first.")
        return
    bt, m, trust, gran, champ = fc
    f = forecast_facts(m, champ, bt)
    if simple():
        kpis(
            [
                ("Best method", "Machine learning", "picked fairly, before seeing March 2026", ""),
                ("How far off, on average", f"{f['test_wape']:.0%}", f"usual spreadsheet method: {f['rot_test_wape']:.0%}", "up"),
                ("Improvement", f"{f['skill']:.0%} better", "than the usual spreadsheet method", "up"),
                (
                    "March total predicted",
                    C.money(f["test_total_pred"]),
                    f"actual {C.money(f['test_total_actual'])} ({abs(f['test_total_err']):.0%} {'low' if f['test_total_err'] < 0 else 'high'})",
                    "",
                ),
                ("Ranges that held", f"{f['covered_n']} of {f['cells']}", "real results inside the 'likely' range", "up"),
            ]
        )
    else:
        kpis(
            [
                (
                    "Champion model",
                    "GBM (ML)" if f["champion"] == "gbm_global" else f["champion_label"].split(" (")[0],
                    "global gradient boosting · picked on validation, not on March 2026",
                    "",
                ),
                ("Error per office × family", f"{f['test_wape']:.1%}", f"rule of thumb {f['rot_test_wape']:.1%}", "up"),
                ("Accuracy gain", f"{f['skill']:.0%}", "less error than the rule of thumb", "up"),
                (
                    "Company total",
                    C.money(f["test_total_pred"]),
                    f"actual {C.money(f['test_total_actual'])} ({C.signed_pct(f['test_total_err'])})",
                    "",
                ),
                ("80% ranges", f"{f['covered_n']} of {f['cells']}", "actuals landed inside", "up"),
            ]
        )
    takeaway(
        f"<b>Right total, wrong mix.</b> 'Same month last year × growth' got the company total almost exactly "
        f"({'within 0.1%' if abs(f['rot_total_err']) < 0.001 else C.signed_pct(f['rot_total_err'])}) because its errors cancelled out, yet it was {f['rot_test_wape']:.0%} out per office and family. "
        "Stock and buying decisions are made per office and family, so that is where accuracy matters."
    )
    with st.container(border=True):
        st.markdown("**How the models were tested** · each row is one forecast; a model may only learn from the grey months")
        chart(C.validation_timeline(), "timeline")
        plain(
            "Like a mock exam. Each method practised on three months where we already knew the answer (blue), using only "
            "the months before (grey). The best one was chosen on those, and only then sat the real exam: March 2026 (dark blue)."
        )
    c1, c2 = st.columns([1, 1])
    with c1, st.container(border=True):
        st.markdown("**Model comparison** · WAPE at business unit × Tier 1")
        chart(C.model_comparison(m, MODEL_LABELS, champ), "models")
        plain(
            f"Shorter bars = smaller mistakes. The machine-learning method was about {f['test_wape']:.0%} off on March; "
            f"the usual 'same month last year × growth' spreadsheet method was about {f['rot_test_wape']:.0%} off."
        )
    with c2, st.container(border=True):
        st.markdown("**How far to trust each forecast** · grade from validation error")
        chart(C.trust_grid(trust), "trust")
        plain(
            "Green A: safe to plan stock on. Amber B: use it, but look at the range. Red C: too small and lumpy to "
            "predict, so a person should decide."
        )
        cs = trust[trust["grade"].astype(str).str.startswith("C")]
        st.caption(
            "A ≤15%: plan on it · B 15–30%: use with the range · C >30%: judgement first. "
            f"C cells ({', '.join(cs['bu'] + ' ' + cs['t1'])}) average {C.money(cs['avg_month'].mean())} a month, "
            "small enough that one large order swings them."
        )
    with st.container(border=True):
        model = st.selectbox(
            "Model shown",
            list(MODEL_LABELS),
            index=list(MODEL_LABELS).index(champ),
            format_func=lambda k: MODEL_LABELS[k] + (" ★ champion" if k == champ else ""),
        )
        cells = bt[(bt["split"] == "test") & (bt["model"] == model)]
        st.markdown(
            "**March 2026, every office × family**: diamond = forecast with 80% range, dot = actual (red if outside the range)"
        )
        chart(C.forecast_cells(cells, MODEL_LABELS[model].split(" (")[0]), "cells")
        plain(
            "Each row is one office and product family. The blue diamond is what we predicted, the blue bar is the likely "
            "range, the dot is what really sold. A black dot inside the bar means the forecast held; red means it didn't."
        )
        t = cells[["bu", "t1", "pred", "low", "high", "actual"]].assign(
            error=lambda d: d["pred"] - d["actual"], error_pct=lambda d: (d["pred"] - d["actual"]) / d["actual"]
        )
        st.dataframe(
            t.rename(
                columns={
                    "bu": "BU",
                    "t1": "Tier 1",
                    "pred": "Forecast",
                    "low": "Low (80%)",
                    "high": "High (80%)",
                    "actual": "Actual",
                    "error": "Error £",
                    "error_pct": "Error %",
                }
            ).style.format(
                {
                    "Forecast": "£{:,.0f}",
                    "Low (80%)": "£{:,.0f}",
                    "High (80%)": "£{:,.0f}",
                    "Actual": "£{:,.0f}",
                    "Error £": SIGNED_GBP,
                    "Error %": "{:+.1%}",
                }
            ),
            hide_index=True,
            use_container_width=True,
        )
        csv_button(t, f"distag_march2026_{model}.csv")
    with st.expander("Technical detail for analysts: every metric", expanded=not simple()), st.container(border=True):
        st.markdown("**Full metrics** · WAPE, MAE and bias at every level, validation and test")
        level = st.segmented_control("Level", list(m["level"].unique()), default="BU × Tier 1")
        mm = m[m["level"] == (level or "BU × Tier 1")].copy()
        mm["Model"] = mm["model"].map(MODEL_LABELS)
        mm["Family"] = mm["model"].map(MODEL_FAMILY)
        st.dataframe(
            mm[["split", "Model", "Family", "wape", "mae", "bias_pct", "skill_vs_rule_of_thumb"]]
            .rename(
                columns={
                    "split": "Split",
                    "wape": "WAPE",
                    "mae": "MAE",
                    "bias_pct": "Bias",
                    "skill_vs_rule_of_thumb": "Skill vs rule of thumb",
                }
            )
            .sort_values(["Split", "WAPE"])
            .style.format({"WAPE": "{:.1%}", "MAE": "£{:,.0f}", "Bias": "{:+.1%}", "Skill vs rule of thumb": "{:+.0%}"}),
            hide_index=True,
            use_container_width=True,
        )
        st.caption(
            "Skill is 1 − WAPE ÷ rule-of-thumb WAPE. At company-total level the rule of thumb was almost exactly right by luck, so skill there is not meaningful."
        )
    with st.expander("How the models work, and why these metrics"):
        st.markdown(METHOD_MD)


METHOD_MD = """
**Set-up.** Monthly sales for 18 series (3 offices × 6 Tier-1 families). A forecast for month *M* may use only
months before *M*. Three validation months that look like the real task (Feb 2025, Mar 2025, Feb 2026: one or
two months of the year already known) choose the model. March 2026 is the test, scored once.

**Models.**
* *Last month*: copy February.
* *Same month last year × growth*: March 2025 × (Jan–Feb 2026 ÷ Jan–Feb 2025). The spreadsheet rule of thumb.
* *Working-day run rate*: this year's sales per working day × March working days (22 in 2026, 21 in 2025).
* *Pooled seasonal (statistical)*: run rate × how much faster March sells than Jan–Feb in earlier years. Small
  series borrow the company pattern, large series keep their own (partial pooling).
* *Global gradient boosting (ML)*: one model trained across all series on scale-free features (momentum,
  seasonal ratio, year-to-date growth, working days, office, family), learning a correction to the run rate.
* *Ensemble*: average of the statistical and ML models.

**Metrics.** WAPE (Σ|error| ÷ Σ actual) is the headline: it weights mistakes by money and does not blow up on
small cells like MAPE. Bias shows whether a model leans high or low. MAE gives the typical £ miss.

**Ranges.** Split-conformal: the spread of validation errors, scaled by series size (small series are noisier,
roughly 1/√size), sets an 80% range. On March 2026 the actual fell inside for 16 of 18 cells.

**Limits.** Two earlier Marches only; Mon–Fri working days without the company holiday calendar; no quantities,
prices or stock. Settings were fixed before scoring and not tuned on March 2026.
"""


def page_customers() -> None:
    df = filtered(FILTER_KEY)
    header(
        "Task 3 · Insights and actions",
        "Customers: who to call, what to offer",
        "Built for Monday morning: each list can be filtered to one manager or office and downloaded.",
    )
    filter_chips(FILTER_KEY)
    if no_data():
        return
    if not {2025, 2026} <= set(df["year"].unique()):
        st.info("These views compare Q1 2025 with Q1 2026: include both years in the filter.")
        return
    sl = save_list(df)
    mig = possible_migrations(df)
    ws = whitespace(df)
    conc = concentration(df)
    kpis(
        [
            ("Save list", f"{len(sl)} accounts", f"{C.money(-sl['change'].sum())} lower than last Q1", "down"),
            ("Possible account moves", f"{len(mig)}", "lost accounts with a look-alike that grew", ""),
            (
                "Cross-sell gaps",
                f"{ws['customer'].nunique() if len(ws) else 0} customers",
                f"indicative {C.money(ws['indicative_gbp'].sum() if len(ws) else 0)} a quarter",
                "up",
            ),
            ("Top 20 customers", f"{conc['top20_share']:.0%}", f"{conc['customers_for_80pct']} customers make 80% of sales", ""),
        ]
    )
    with st.container(border=True):
        st.markdown("**1 · Save list**: lost, or down at least 30% and £10k on Q1 2025")
        show = sl[
            ["customer", "bu", "manager", "t1", "base", "new", "change", "change_pct", "last_order", "status", "possible_move_to"]
        ].copy()
        show["possible_move_to"] = show["possible_move_to"].fillna("")
        st.dataframe(
            show.rename(
                columns={
                    "customer": "Customer",
                    "bu": "BU",
                    "manager": "Manager",
                    "t1": "Main family",
                    "base": "Q1 2025",
                    "new": "Q1 2026",
                    "change": "Change £",
                    "change_pct": "Change %",
                    "last_order": "Last order",
                    "status": "Status",
                    "possible_move_to": "Possible move to",
                }
            ).style.format(
                {
                    "Q1 2025": "£{:,.0f}",
                    "Q1 2026": "£{:,.0f}",
                    "Change £": SIGNED_GBP,
                    "Change %": "{:+.0%}",
                    "Last order": lambda d: f"{d:%d %b %Y}",
                },
                na_rep="",
            ),
            hide_index=True,
            use_container_width=True,
        )
        csv_button(show, "distag_save_list.csv")
    if len(mig):
        with st.container(border=True):
            st.markdown("**2 · Lost, or moved?** Accounts that stopped while a look-alike under the same manager grew")
            r = mig.iloc[0]
            takeaway(
                f"{r['lost_customer']} stopped ({C.money(r['lost_gbp'])}) while {r['candidate']} grew {C.money(r['candidate_growth'])} "
                f"with a {r['mix_similarity']:.0%}-similar product mix, same manager ({r['manager']}). If it is the same business, "
                f"the real loss is {C.money(-r['net_change'])}, not {C.money(r['lost_gbp'])}. A question to ask before acting."
            )
            st.dataframe(
                mig.rename(
                    columns={
                        "lost_customer": "Lost account",
                        "lost_gbp": "Lost £",
                        "candidate": "Look-alike",
                        "candidate_growth": "Look-alike growth £",
                        "mix_similarity": "Mix similarity",
                        "manager": "Manager",
                        "bu": "BU",
                        "net_change": "Net £",
                    }
                ).style.format(
                    {"Lost £": "£{:,.0f}", "Look-alike growth £": "£{:,.0f}", "Mix similarity": "{:.2f}", "Net £": SIGNED_GBP}
                ),
                hide_index=True,
                use_container_width=True,
            )
    c1, c2 = st.columns(2)
    with c1, st.container(border=True):
        st.markdown("**3 · Cross-sell whitespace** by product family (indicative)")
        if len(ws):
            chart(C.whitespace_bars(ws), "ws")
        st.caption(
            "A gap: a customer spending £5k+ who buys nothing in a family that 60%+ of similar-sized customers "
            "in the same office buy. Value = their spend × the family's typical share. An upper bound to rank calls, not a forecast."
        )
    with c2, st.container(border=True):
        st.markdown("**4 · Concentration** · cumulative share of Q1 2026 sales")
        chart(C.pareto(conc), "pareto")
    if len(ws):
        with st.container(border=True):
            st.markdown("**Cross-sell list**")
            st.dataframe(
                ws.rename(
                    columns={
                        "customer": "Customer",
                        "bu": "BU",
                        "manager": "Manager",
                        "t1": "Missing family",
                        "customer_spend": "Q1 2026 spend",
                        "peer_buy_rate": "Peers buying it",
                        "indicative_gbp": "Indicative £",
                    }
                ).style.format({"Q1 2026 spend": "£{:,.0f}", "Peers buying it": "{:.0%}", "Indicative £": "£{:,.0f}"}),
                hide_index=True,
                use_container_width=True,
                height=320,
            )
            csv_button(ws, "distag_cross_sell.csv")
    c1, c2 = st.columns(2)
    with c1, st.container(border=True):
        st.markdown("**5 · Returns and credits** · credits as a share of gross sales, all years")
        chart(C.returns_bars(returns_by_bu_product(df)), "returns")
    with c2, st.container(border=True):
        st.markdown("**6 · The calendar** · sales per Mon–Fri working day")
        chart(C.per_wd(working_day_effect(df)), "wd")
        st.caption("March 2026 had 22 working days against 21 in March 2025: about +4.8% before anyone sold anything.")


# ------------------------------------------------------------ data & method: the interactive pipeline

PIPE_STEPS = [
    ("raw", "Raw Excel"),
    ("load", "Load"),
    ("clean", "Clean"),
    ("validate", "Validate"),
    ("reconcile", "Reconcile"),
    ("parquet", "sales.parquet"),
    ("duckdb", "DuckDB"),
    ("outputs", "Outputs"),
]
PIPE_KEYS = [k for k, _ in PIPE_STEPS]
PIPE_LABEL = dict(PIPE_STEPS)

FLAGS = [
    ("flag_return", "Returns & credits", "Negative amount", "Kept: included in net sales"),
    ("flag_zero", "Zero lines", "Amount is exactly £0", "Kept: no effect on totals"),
    ("flag_house_account", "House accounts", "Manager is Inter/Office, not a person", "Kept: shown apart from named managers"),
    ("flag_duplicate_line", "Repeat lines", "Identical to an earlier row on every column", "Kept: no order ID to prove a true duplicate"),
    ("flag_weekend", "Weekend postings", "Posted on a Saturday or Sunday", "Kept: plausible ERP posting"),
    ("flag_large_txn", "Large lines", "Top 0.1% by absolute amount", "Kept: used for robustness checks"),
]

SQL_EXAMPLES = {
    "Q1 total by year": "SELECT year, count(*) AS lines, round(sum(amount), 2) AS net_sales\nFROM sales GROUP BY year ORDER BY year",
    "Top 5 customers, 2026": "SELECT customer, round(sum(amount), 2) AS net_sales\nFROM sales WHERE year = 2026\nGROUP BY customer ORDER BY net_sales DESC LIMIT 5",
    "Returns by business unit": "SELECT bu, count(*) AS credit_lines, round(sum(amount), 2) AS value\nFROM sales WHERE flag_return GROUP BY bu ORDER BY value",
    "Lines per weekday": "SELECT weekday, count(*) AS lines FROM sales GROUP BY weekday ORDER BY weekday",
}


def _pence(s: str) -> int:
    neg = s.startswith("-")
    v = int(round(float(s.lstrip("-").lstrip("£").replace(",", "")) * 100))
    return -v if neg else v


def _mb(path: Path) -> str:
    return f"{path.stat().st_size / 1e6:,.1f} MB" if path.exists() else "n/a"


@st.cache_data(show_spinner="Re-checking the clean table …")
def pipeline_checks() -> dict:
    """Live checks on the clean table, compared with what the pipeline recorded about the raw file."""
    import re as _re

    from distag.validate import RULES, rule_breaks

    df = sales()
    clean = df.groupby(["year", "month"])["amount_pence"].agg(clean_rows="size", clean_pence="sum").reset_index()
    raw = pd.DataFrame(columns=["year", "month", "raw_rows", "raw_pence"])
    if config.QUALITY_REPORT.exists():
        pat = _re.compile(r"^\| (\d{4}) \| (\d{1,2}) \| ([\d,]+) \| (-?£[\d,.]+) \| (-?£[\d,.]+) \| \w+ \|$")
        rows = [m.groups() for ln in config.QUALITY_REPORT.read_text(encoding="utf-8").splitlines() if (m := pat.match(ln))]
        raw = pd.DataFrame(
            [(int(y), int(mo), int(n.replace(",", "")), _pence(r)) for y, mo, n, r, _ in rows],
            columns=["year", "month", "raw_rows", "raw_pence"],
        )
    rec = clean.merge(raw, on=["year", "month"], how="left")
    rec["diff_pence"] = rec["clean_pence"] - rec["raw_pence"]
    rec["match"] = (rec["clean_rows"] == rec["raw_rows"]) & (rec["diff_pence"] == 0)
    flags = pd.DataFrame(
        [(name, meaning, int(df[c].sum()), df.loc[df[c], "amount"].sum(), treat) for c, name, meaning, treat in FLAGS],
        columns=["Flag", "Meaning", "Rows", "Value", "Treatment"],
    )
    return {
        "rules": list(zip(RULES, rule_breaks(df), strict=True)),
        "rec": rec,
        "flags": flags,
        "flagged_rows": int(df[[c for c, *_ in FLAGS]].any(axis=1).sum()),
        "rows": len(df),
        "raw_rows": int(raw["raw_rows"].sum()) if len(raw) else None,
    }


def _flow(step: str, chk: dict) -> None:
    """The pipeline as a row of nodes, each with a live headline figure; the selected step is highlighted."""
    rec = chk["rec"]
    passed = sum(1 for _, n in chk["rules"] if n == 0)
    diff = rec["diff_pence"].abs().sum()
    metric = {
        "raw": f"{_mb(config.RAW_XLSX)} · 9 columns",
        "load": f"{(chk['raw_rows'] or chk['rows']):,} rows read",
        "clean": f"9 renamed · {chk['flagged_rows']:,} flagged",
        "validate": f"{passed} / {len(chk['rules'])} rules pass",
        "reconcile": f"{int(rec['match'].sum())} / {len(rec)} months · £{diff / 100:,.2f} off"
        if rec["raw_rows"].notna().all()
        else "report missing",
        "parquet": f"{_mb(config.PARQUET)} · {chk['rows']:,} rows",
        "duckdb": "table sales · SQL in ms",
        "outputs": "dashboard · forecasts · insights · reports",
    }
    ok = {"validate": passed == len(chk["rules"]), "reconcile": bool(rec["match"].all())}
    nodes = []
    for i, (k, label) in enumerate(PIPE_STEPS):
        cls = "fnode on" if k == step else "fnode"
        tick = "" if k not in ok else (" <span class='fok'>✓</span>" if ok[k] else " <span class='fbad'>✗</span>")
        if i == 5:
            nodes.append("<div class='fbranch'>└─</div>")
        elif i:
            nodes.append("<div class='farrow'>→</div>")
        nodes.append(f"<div class='{cls}'><div class='fn'>{i + 1}</div><div class='ft'>{label.replace('.', '.<wbr>')}{tick}</div><div class='fm'>{metric[k]}</div></div>")
    st.markdown(f"<div class='flow'>{''.join(nodes)}</div>", unsafe_allow_html=True)


def _move(delta: int) -> None:
    i = PIPE_KEYS.index(st.session_state.get("pipe_step") or "raw")
    st.session_state["pipe_step"] = PIPE_KEYS[max(0, min(len(PIPE_KEYS) - 1, i + delta))]


def _step_raw(chk: dict) -> None:
    c1, c2, c3 = st.columns(3)
    c1.metric("File", config.RAW_XLSX.name)
    c2.metric("Size on disk", _mb(config.RAW_XLSX))
    c3.metric("Rows in the export", f"{(chk['raw_rows'] or chk['rows']):,}")
    st.markdown("**The headers exactly as the ERP wrote them.** Invisible characters are shown, because they matter:")
    odd = []
    for h in config.COLUMN_MAP:
        notes = []
        if "  " in h:
            notes.append("double space")
        if "\n" in h:
            notes.append("line break")
        if h != h.rstrip():
            notes.append("trailing space")
        if "€" in h:
            notes.append("says € but the business reports in £")
        odd.append((repr(h), ", ".join(notes) or "fine"))
    st.dataframe(pd.DataFrame(odd, columns=["Raw header", "Quirk"]), hide_index=True, use_container_width=True)
    plain("This is the spreadsheet straight out of the sales system. It's never edited by hand: every fix below is done in code, so it can be repeated and checked.")


def _step_load(chk: dict) -> None:
    st.markdown(
        f"- The sheet is called `{config.RAW_SHEET!r}`, with a **trailing space**, so it's read by its exact name rather than by position.\n"
        f"- All **{(chk['raw_rows'] or chk['rows']):,}** rows and the 9 columns are read as they are; nothing is filtered at this stage.\n"
        "- The raw frame is kept in memory so the reconcile step can compare against it at the end."
    )
    st.code("raw = pd.read_excel(RAW_XLSX, sheet_name='Master Data ')", language="python")
    plain("Loading just copies the spreadsheet into memory exactly as it is, ready to be tidied.")


def _step_clean(chk: dict) -> None:
    df = sales()
    t1, t2, t3 = st.tabs(["Rename", "Type", "Flag"])
    with t1:
        st.dataframe(
            pd.DataFrame([(repr(k), v) for k, v in config.COLUMN_MAP.items()], columns=["Raw header", "Clean name"]),
            hide_index=True,
            use_container_width=True,
        )
    with t2:
        typ = [
            ("date", "datetime, normalised to midnight", df["date"].iloc[0].strftime("%d %b %Y")),
            ("t1 … bu", "text, leading and trailing spaces trimmed", df["customer"].iloc[0]),
            ("amount", "float pounds", f"{df['amount'].iloc[0]:,.2f}"),
            ("amount_pence", "integer pence, so totals never drift", f"{df['amount_pence'].iloc[0]:,}"),
            ("year · month · weekday", "small integers derived from the date", f"{df['year'].iloc[0]} · {df['month'].iloc[0]} · {df['weekday'].iloc[0]}"),
        ]
        st.dataframe(pd.DataFrame(typ, columns=["Column", "Type", "Example"]), hide_index=True, use_container_width=True)
    with t3:
        f = chk["flags"]
        st.dataframe(
            f.style.format({"Rows": "{:,}", "Value": SIGNED_GBP}), hide_index=True, use_container_width=True
        )
        pick = st.pills("See the lines behind a flag", [n for _, n, *_ in FLAGS], default=FLAGS[0][1], key="pipe_flag")
        if pick:
            col = next(c for c, n, *_ in FLAGS if n == pick)
            hit = df[df[col]]
            st.caption(f"{len(hit):,} lines · {len(hit) / len(df):.1%} of all lines · showing the 25 largest by amount")
            show = hit.reindex(hit["amount"].abs().sort_values(ascending=False).index).head(25)
            st.dataframe(
                show[["date", "customer", "manager", "bu", "region", "t1", "amount"]].style.format(
                    {"amount": "£{:,.2f}", "date": "{:%d %b %Y}"}
                ),
                hide_index=True,
                use_container_width=True,
            )
            csv_button(hit[["date", "customer", "manager", "bu", "region", "t1", "t2", "t3", "amount"]], f"distag_{col}.csv", f"Download all {len(hit):,} lines")
    plain("Columns get short names and proper types. Odd lines (returns, repeats, house accounts…) are <b>labelled, never deleted</b>, so every page can decide what to do with them and the totals still add up.")


def _step_validate(chk: dict) -> None:
    from distag.validate import CORE

    for i, (rule, n) in enumerate(chk["rules"], 1):
        icon = "✅" if n == 0 else "❌"
        st.markdown(f"{icon} **{i}. {rule}** · <span class='note'>{n:,} rows break it</span>", unsafe_allow_html=True)
    st.caption("Re-checked just now on the clean table this dashboard uses, not copied from the report.")

    with st.expander("🧪 Try to sneak a bad row past the validator", expanded=False):
        st.markdown("Pick a rule, plant one bad row in a sample, and watch the real pipeline validator stop the run.")
        rule = st.selectbox("Rule to break", [r for r, _ in chk["rules"]], key="pipe_break")
        if st.button("Plant the bad row and validate", key="pipe_break_go"):
            import pandera.errors as pe

            from distag.validate import validate

            s = sales().head(500).copy()
            for c in ["t1", "t2", "t3", "customer", "manager", "region", "bu"]:
                s[c] = s[c].astype("string")
            j = s.index[0]
            k = [r for r, _ in chk["rules"]].index(rule)
            if k == 0:
                s.loc[j, "customer"] = pd.NA
            elif k == 1:
                s.loc[j, ["year", "month"]] = [2023, 7]
            elif k == 2:
                s.loc[j, "t1"] = "9.X"
            elif k == 3:
                s.loc[j, "region"] = "ATLANTIS"
            elif k == 4:
                s.loc[j, "bu"] = "Leeds"
            elif k == 5:
                s.loc[j, "customer"] = "Cust 12"
            elif k == 6:
                s.loc[j, "amount"] = 12.345
                s.loc[j, "amount_pence"] = 1234
            else:
                s.loc[j, "t2"] = "9.9. Nowhere"
            try:
                validate(s[CORE + ["amount_pence", "year", "month"]])
                st.warning("The validator let it through.")
            except pe.SchemaErrors as e:
                fc = e.failure_cases[["column", "check", "failure_case"]].astype(str).drop_duplicates().head(5)
                st.error(f"🛑 Pipeline stopped: {len(e.failure_cases)} failure(s). Nothing would be written.")
                st.dataframe(fc, hide_index=True, use_container_width=True)
    plain("Eight hard rules. If even one row breaks one, the whole run stops, so a wrong number can never quietly reach a chart.")


def _step_reconcile(chk: dict) -> None:
    rec = chk["rec"]
    if rec["raw_rows"].isna().any():
        st.info("The data-quality report with the raw totals is missing. Run `python -m distag.pipeline` to recreate it.")
        return
    c1, c2, c3 = st.columns(3)
    c1.metric("Months matched", f"{int(rec['match'].sum())} / {len(rec)}")
    c2.metric("Rows raw → clean", f"{int(rec['raw_rows'].sum()):,} → {int(rec['clean_rows'].sum()):,}")
    c3.metric("Total difference", f"£{rec['diff_pence'].abs().sum() / 100:,.2f}")
    fig = go.Figure()
    for y in sorted(rec["year"].unique()):
        r = rec[rec["year"] == y]
        fig.add_bar(
            x=[C.MONTHS[m] for m in r["month"]],
            y=r["clean_pence"] / 100,
            name=str(y),
            marker_color=C.YEAR[y],
            customdata=list(zip(r["raw_pence"] / 100, r["diff_pence"] / 100, strict=True)),
            hovertemplate=f"{y} %{{x}}<br>Clean £%{{y:,.2f}}<br>Raw £%{{customdata[0]:,.2f}}<br>Difference £%{{customdata[1]:,.2f}}<extra></extra>",
        )
    fig.update_layout(barmode="group", height=300, margin=dict(l=10, r=10, t=10, b=10), yaxis_tickprefix="£", legend_orientation="h")
    chart(fig, "pipe_rec")
    st.dataframe(
        rec.assign(
            Month=rec["month"].map(C.MONTHS),
            Raw=rec["raw_pence"] / 100,
            Clean=rec["clean_pence"] / 100,
            Difference=rec["diff_pence"] / 100,
            Match=rec["match"].map({True: "✓ exact", False: "✗ NO"}),
        )[["year", "Month", "clean_rows", "Raw", "Clean", "Difference", "Match"]]
        .rename(columns={"year": "Year", "clean_rows": "Rows"})
        .style.format({"Rows": "{:,}", "Raw": "£{:,.2f}", "Clean": "£{:,.2f}", "Difference": "£{:,.2f}"}),
        hide_index=True,
        use_container_width=True,
    )
    plain("Month by month, the cleaned data adds up to exactly the same pounds and pence as the original spreadsheet. Amounts are summed as whole pence, so there's no rounding drift.")


def _step_parquet(chk: dict) -> None:
    df = sales()
    c1, c2, c3 = st.columns(3)
    c1.metric("Raw Excel", _mb(config.RAW_XLSX))
    c2.metric("sales.parquet", _mb(config.PARQUET))
    if config.RAW_XLSX.exists() and config.PARQUET.exists():
        c3.metric("Smaller by", f"{config.RAW_XLSX.stat().st_size / config.PARQUET.stat().st_size:,.1f}×")
    n = st.slider("Peek at rows", 5, 100, 10, key="pipe_peek")
    st.dataframe(df.head(n), hide_index=True, use_container_width=True, height=min(400, 38 + 35 * n))
    with st.expander(f"Schema · {df.shape[1]} columns"):
        st.dataframe(
            pd.DataFrame({"Column": df.columns, "Type": [str(t) for t in df.dtypes]}), hide_index=True, use_container_width=True
        )
    plain("The tidy table is saved in a compact, typed file that loads in a fraction of a second. Every page, forecast and report reads this one file.")


def _step_duckdb(chk: dict) -> None:
    import time

    st.markdown(f"`{config.DUCKDB.name}` ({_mb(config.DUCKDB)}) holds the table `sales`. Try a query: read-only, the same tool Sprocket uses.")
    ex = st.pills("Examples", list(SQL_EXAMPLES), default=list(SQL_EXAMPLES)[0], key="pipe_sql_ex")
    sql = st.text_area("SQL", SQL_EXAMPLES.get(ex or "", ""), height=110, key=f"pipe_sql_{ex}")
    if st.button("Run query", type="primary", key="pipe_sql_go"):
        t = time.perf_counter()
        out, err = AI.query_df(sql)
        ms = (time.perf_counter() - t) * 1000
        if err:
            st.error(err)
        else:
            st.caption(f"{len(out):,} rows in {ms:,.0f} ms")
            st.dataframe(out, hide_index=True, use_container_width=True)
    plain("A small, fast database sits on top of the file, so questions like 'top customers in 2026' are answered in milliseconds.")


def _step_outputs(chk: dict) -> None:
    dest = [
        ("Dashboard", "Every page of this app", "summary"),
        ("Forecasts", "March forecast and how far to trust it", "forecast"),
        ("Insights", "Customers, actions and AI recommendations", "customers"),
    ]
    cols = st.columns(4)
    for col, (name, what, key) in zip(cols, dest, strict=False):
        with col, st.container(border=True):
            st.markdown(f"**{name}**<br><span class='note'>{what}</span>", unsafe_allow_html=True)
            if key in PAGE_LINKS:
                st.page_link(PAGE_LINKS[key], label="Open", icon=":material/arrow_forward:")
    with cols[3], st.container(border=True):
        st.markdown("**Reports**<br><span class='note'>Board pack, slides and PDFs</span>", unsafe_allow_html=True)
    files = [
        p
        for p in [
            config.ROOT / "reports" / "distag_board_pack.html",
            config.ROOT / "reports" / "distag_presentation.pdf",
            config.ROOT / "reports" / "management_summary.pdf",
            config.ROOT / "reports" / "technical_report.pdf",
            config.QUALITY_REPORT,
        ]
        if p.exists()
    ]
    for p in files:
        a, b = st.columns([4, 1])
        a.markdown(f"📄 `{p.name}` · <span class='note'>{_mb(p)}</span>", unsafe_allow_html=True)
        b.download_button("Download", p.read_bytes(), file_name=p.name, key=f"pipe_dl_{p.name}", use_container_width=True)
    plain("Everything you see, on screen or on paper, comes from the same checked table, so the numbers agree everywhere.")


def page_quality() -> None:
    header(
        "Data & method",
        "How the numbers were made trustworthy",
        "One command turns the raw ERP export into every table here. Nothing is dropped silently; every unusual line is flagged and counted. Click a step to look inside.",
    )
    chk = pipeline_checks()
    if not st.session_state.get("pipe_step"):
        st.session_state["pipe_step"] = "raw"
    st.segmented_control(
        "Pipeline step", PIPE_KEYS, format_func=lambda k: PIPE_LABEL[k], key="pipe_step", label_visibility="collapsed"
    )
    step = st.session_state.get("pipe_step") or "raw"
    _flow(step, chk)
    i = PIPE_KEYS.index(step)
    with st.container(border=True):
        st.markdown(f"<div class='eyebrow'>Step {i + 1} of {len(PIPE_KEYS)}</div><h3 style='margin-top:0'>{PIPE_LABEL[step]}</h3>", unsafe_allow_html=True)
        globals()[f"_step_{step}"](chk)
        a, _, b = st.columns([1, 4, 1])
        a.button("← Previous", on_click=_move, args=(-1,), disabled=i == 0, key="pipe_prev", use_container_width=True)
        b.button("Next →", on_click=_move, args=(1,), disabled=i == len(PIPE_KEYS) - 1, key="pipe_next", use_container_width=True)
    if config.QUALITY_REPORT.exists():
        with st.expander("Full data-quality report"):
            st.markdown(config.QUALITY_REPORT.read_text(encoding="utf-8").split("\n", 2)[2])


# ------------------------------------------------------------------------- main

FILTER_KEY: tuple = ((), (), (), (), (), (), (), False)  # set by main(); tests set it directly
CURRENT_PAGE = ""  # title of the page being shown, for the assistant's suggestions
ASSISTANT_PAGE = None  # the st.Page object for the assistant, set in main()
PAGE_LINKS: dict = {}  # st.Page objects the Data & method page links to, set in main()


@st.cache_data(show_spinner="Briefing Sprocket on the data …")
def ai_brief() -> str:
    return AI.build_brief(sales())


@st.cache_data(show_spinner="Looking through the data for things to check …")
def detected_findings() -> list[dict]:
    return FIND.detect(sales())


def download_file(path, key: str) -> None:
    """A download button for a report the assistant produced (PDF or Excel)."""
    from pathlib import Path

    p = Path(path)
    if not p.exists():
        st.caption(f"(file no longer available: {p.name})")
        return
    mime = "application/pdf" if p.suffix == ".pdf" else "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    icon = "📄" if p.suffix == ".pdf" else "📊"
    st.download_button(
        f"{icon} Download {p.suffix[1:].upper()}: {p.stem[16:].replace('-', ' ')}",
        p.read_bytes(),
        file_name=p.name,
        mime=mime,
        key=key,
        type="primary",
    )


KIND_BADGE = {"business": "💼 Business", "data": "🧹 Data quality", "ai": "✨ Found by AI"}


def page_findings() -> None:
    header(
        "Findings to review",
        "The system looked through the data. You know the business: confirm, correct or explain.",
        "Each finding below is based on real numbers. Your answer is saved with your name, and the assistant uses it from "
        "then on, so the system gets a little smarter about Distag every time someone answers.",
    )
    ss = st.session_state
    found = detected_findings() + FIND.load_ai_findings()
    reviews = FIND.load_reviews()
    todo = [f for f in found if f["id"] not in reviews]
    done = [f for f in found if f["id"] in reviews]
    kpis(
        [
            ("To review", f"{len(todo)}", "waiting for someone who knows", ""),
            ("Answered", f"{len(done)}", "saved to company knowledge", "up" if done else ""),
            ("Business questions", f"{sum(f['kind'] == 'business' for f in found)}", "accounts, growth, offices", ""),
            ("Data-quality questions", f"{sum(f['kind'] == 'data' for f in found)}", "the messy ERP export", ""),
        ]
    )
    c1, c2 = st.columns([1.3, 1])
    ss.setdefault("reviewer", "")
    c1.text_input("Your name (so your answers are credited)", key="reviewer", placeholder="e.g. Tanya, Ipswich sales")
    with c2:
        st.markdown("<div style='height:28px'></div>", unsafe_allow_html=True)
        can_ai = bool(os.environ.get("ANTHROPIC_API_KEY")) or AI.has_credentials()
        if st.button(
            "⚙️ Let Sprocket look for more findings",
            use_container_width=True,
            disabled=not can_ai,
            help="Sprocket explores the data itself (read-only) and proposes 3 new things to check.",
        ):
            with st.status("Sprocket is exploring the data …", expanded=True) as status:
                try:
                    new = FIND.ai_suggest(ai_brief(), [f["title"] for f in found], 3, on_step=lambda m: status.write(m))
                    status.update(label=f"Found {len(new)} new things to check", state="complete")
                except Exception as e:  # noqa: BLE001
                    status.update(label=f"Couldn't reach the AI ({type(e).__name__})", state="error")
            st.rerun()

    tab_todo, tab_done = st.tabs([f"To review ({len(todo)})", f"Answered ({len(done)})"])
    with tab_todo:
        if not todo:
            st.success("Everything has been answered. Ask Sprocket to look for more.")
        for f in todo:
            with st.container(border=True):
                kind = "ai" if f.get("source") == "ai" else f["kind"]
                st.markdown(f"<span class='chip'>{KIND_BADGE[kind]}</span>", unsafe_allow_html=True)
                st.markdown(f"#### {f['title']}")
                st.markdown(f["evidence"])
                st.markdown(f"**❓ {f['question']}**")
                with st.form(key=f"form-{f['id']}", border=False):
                    options = [*f["choices"], "Not right / something else"] if f["choices"] else []
                    verdict = st.radio("Your answer", options, index=None, horizontal=True, key=f"v-{f['id']}") if options else ""
                    note = st.text_input(
                        "Explain (optional, but it helps the most)",
                        key=f"n-{f['id']}",
                        placeholder="e.g. 777 is their new trading name since April 2025",
                    )
                    if st.form_submit_button("Save answer", type="primary"):
                        if not (verdict or note.strip()):
                            st.warning("Pick an answer or write a short explanation.")
                        else:
                            FIND.review(f, verdict or "", note, ss.get("reviewer", "") or "a team member")
                            st.toast("Saved. Thank you: the assistant will use this from now on.")
                            st.rerun()
    with tab_done:
        if not done:
            st.caption("No answers yet.")
        for f in done:
            r = reviews[f["id"]]
            with st.container(border=True):
                a, b = st.columns([5, 1])
                a.markdown(
                    f"**{f['title']}**  \n✅ **{r['verdict'] or 'Explained'}**"
                    + (f": {r['note']}" if r["note"] else "")
                    + f"  \n_Answered by {r['by'] or 'a team member'}, {r['time']}_"
                )
                if b.button("Change", key=f"undo-{f['id']}"):
                    FIND.undo_review(f["id"])
                    st.rerun()


def _md(s) -> str:
    """Model text for st.markdown: stop '$' being read as LaTeX."""
    return str(s or "").replace("$", "\\$")


def _rec_card(r: dict) -> None:
    """One recommendation: a big headline and the action up front; the explanation and the numbers / £ sum
    behind it in expanders; then stars plus optional reasons, which the next run learns from."""
    with st.container(border=True):
        value = (
            f"<span class='rec-value'>≈ {C.money(r['impact_gbp'])} a quarter</span>"
            if r.get("impact_gbp") else "<span class='rec-value'>Not sized</span>"
        )
        conf = r.get("confidence")
        if conf in RECS.CONFIDENCE:
            value += f"<span class='rec-conf rec-conf-{conf.lower()}'>{conf} confidence</span>"
        st.markdown(
            f"<div class='rec-head'><div class='rec-rank'>{r['rank']}</div><div>"
            f"<div class='rec-title'>{html.escape(r['title'])}</div>"
            f"<div class='rec-meta'><span class='chip'>{html.escape(r.get('theme', ''))}</span>{value}</div>"
            f"</div></div>"
            f"<div class='rec-do'><b>What to do:</b> {html.escape(r['action'])}</div>",
            unsafe_allow_html=True,
        )

        with st.expander("💡 Why this matters"):
            st.markdown(_md(r.get("explanation") or r.get("finding", "")))
            if r.get("explanation") and r.get("finding"):
                st.markdown(f"**What the data shows:** {_md(r['finding'])}")

        with st.expander("🧮 The numbers behind it"):
            ev = r.get("evidence")
            if isinstance(ev, list) and ev:
                st.markdown("\n".join(f"- {_md(e)}" for e in ev))
            else:
                st.markdown(_md(r.get("finding", "")))
                st.caption("Detailed figures weren't recorded for this older idea. Press **New ideas** for the full working.")
            calc = r.get("impact_calc") or (
                f"≈ {C.money(r['impact_gbp'])} a quarter (sum not recorded for this older idea)." if r.get("impact_gbp") else ""
            )
            if calc:
                st.markdown(
                    f"<div class='rec-calc'><b>How the £ value was worked out:</b> {html.escape(calc)}</div>",
                    unsafe_allow_html=True,
                )
            if r.get("confidence_why"):
                st.markdown(f"**Why {r.get('confidence', '').lower()} confidence:** {_md(r['confidence_why'])}")

        _rec_feedback(r)


def _rec_feedback(r: dict) -> None:
    """Stars (saved straight away), then optional reason tags and a comment that tell the AI *why*."""
    ss = st.session_state
    rid = r["id"]
    sk = f"recstars-{rid}"
    left, right = st.columns([2, 3])
    with left:
        st.markdown("**Was this useful?**")
        st.feedback(
            "stars",
            key=sk,
            on_change=lambda rid=rid, k=sk: (
                RECS.rate(rid, ss[k] + 1, ss["rater"]) if ss.get(k) is not None else None
            ),
        )
    with right:
        avg, n = RECS.avg_stars(r), len(r.get("ratings") or [])
        if avg is not None:
            st.markdown(
                f"<div class='rec-team' style='padding-top:6px'>Team rating: <b>{avg:.1f} ★</b> from {n} "
                f"{'person' if n == 1 else 'people'}</div>",
                unsafe_allow_html=True,
            )
    chosen = ss.get(sk)
    if chosen is None:
        return
    stars = chosen + 1
    mine = RECS.my_rating(r, ss["rater"]) or {}
    low = stars <= 3
    with st.form(f"recfb-{rid}", border=False):
        tags = st.pills(
            ("What was wrong with it?" if low else "What made it useful?") + " (optional)",
            (RECS.BAD_TAGS + RECS.GOOD_TAGS) if low else (RECS.GOOD_TAGS + RECS.BAD_TAGS),
            selection_mode="multi",
            default=[t for t in mine.get("tags", []) if t in RECS.TAGS],
            key=f"rectags-{rid}",
        )
        note = st.text_input(
            "Anything else the AI should know? (optional)",
            value=mine.get("note", ""),
            placeholder="e.g. we already run this report; the £ looks too high because …",
            key=f"recnote-{rid}",
        )
        if st.form_submit_button("Send feedback"):
            RECS.rate(rid, stars, ss["rater"], list(tags or []), note)
            st.toast("Thanks: the next set of ideas will take this into account.")


def page_recommendations() -> None:
    header(
        "AI recommendations",
        "Ideas from digging deeper into the data",
        "Things the other pages don't show. Rate each one: the next set leans towards what you find useful.",
    )
    ss = st.session_state
    ss.setdefault("rater", f"viewer-{os.urandom(3).hex()}")
    data = RECS.load()
    current = [r for r in data["items"] if r["id"].startswith(f"rec-{_run_stamp(data)}")]
    can_ai = bool(os.environ.get("ANTHROPIC_API_KEY")) or AI.has_credentials()
    if st.button(
        "✨ New ideas" if current else "✨ Find ideas",
        type="primary",
        disabled=not can_ai,
        help="Sprocket digs through the data (read-only) for fresh ideas. Takes a minute or two.",
    ):
        with st.status("Sprocket is digging through the data …", expanded=True) as status:
            try:
                new = RECS.generate(ai_brief(), 6, on_step=lambda m: status.write(m))
                status.update(label=f"{len(new)} ideas ready", state="complete")
            except Exception as e:  # noqa: BLE001
                status.update(label=f"Couldn't reach the AI ({type(e).__name__})", state="error")
        st.rerun()

    if not current:
        st.info("No ideas yet. Press **Find ideas** (needs the AI switched on).")
        return
    for r in current:
        _rec_card(r)
    if data.get("queries"):
        with st.expander(f"🔍 The {len(data['queries'])} queries the AI ran (read-only) to find these"):
            for i, q in enumerate(data["queries"], 1):
                st.markdown(f"**Query {i}**")
                st.code(q, language="sql")
    st.caption(
        f"Generated {data['generated']}. AI suggestions from sales data only (no prices, margins or stock), "
        "so check them with someone who knows the accounts."
    )


def _run_stamp(data: dict) -> str:
    """The id stamp of the latest run: the newest stamp among the stored items."""
    stamps = sorted({r["id"].split("-")[1] for r in data["items"]})
    return stamps[-1] if stamps else "none"


def page_assistant() -> None:
    header(
        "Ask Sprocket · Distag's sales assistant",
        "Ask anything about the sales, in plain English",
        "It knows every chart and table in this dashboard, can look up any detail in the data itself, and learns from "
        "what your team tells it.",
    )
    if not os.environ.get("ANTHROPIC_API_KEY") and not AI.has_credentials():
        st.info(
            "**Switch the assistant on:** paste an Anthropic API key below (kept on this computer only), "
            'or put `ANTHROPIC_API_KEY = "sk-ant-…"` in `.streamlit/secrets.toml`.'
        )
        key = st.text_input("Anthropic API key", type="password")
        remember = st.checkbox("Remember on this computer (saved to .streamlit/secrets.toml, never uploaded)", value=True)
        if key and st.button("Switch on"):
            os.environ["ANTHROPIC_API_KEY"] = key.strip()
            if remember:
                sec = config.ROOT / ".streamlit" / "secrets.toml"
                sec.write_text(f'ANTHROPIC_API_KEY = "{key.strip()}"\n', encoding="utf-8")
            st.rerun()
        return

    ss = st.session_state
    ss.setdefault("chat", [])  # API-format history
    ss.setdefault("shown", [])  # (role, text) for display

    st.markdown("**Try asking** · click a question, or type your own below")
    picks = [
        "Explain the whole dashboard to me in two minutes",
        "What are the three things I should do this week?",
        "Chart: 1.T vs 2.H sales, 2025 vs 2026",
        "Make a PDF report on Ipswich: what changed and why",
        "Export the save list to Excel, by manager",
        "Which office grew most in hydraulics (2.H)?",
        "How much did Customer 64 buy, by product family?",
        "What is WAPE, in normal words?",
    ]
    for row in (picks[:4], picks[4:]):
        cols = st.columns(len(row))
        for col, q in zip(cols, row, strict=True):
            if col.button(q, key=f"pick-{q}", use_container_width=True):
                ss["pending_q"] = q
                st.rerun()
    st.markdown("<div style='height:8px'></div>", unsafe_allow_html=True)

    left, right = st.columns([2.2, 1])
    with right:
        with st.container(border=True):
            st.markdown("**🧠 Teach Sprocket about Distag**")
            st.caption(
                "Sprocket asks one question only your team can answer (an account that moved, what a product code "
                "means, why a customer stopped). Your answer is saved and used in every future conversation."
            )
            teach = st.button("Ask me a question", type="primary", use_container_width=True)
        with st.container(border=True):
            notes = AI.load_knowledge()
            st.markdown(f"**What the team has taught Sprocket** ({len(notes)})")
            if not notes:
                st.caption("Nothing yet.")
            for i, n in enumerate(notes):
                c1, c2 = st.columns([5, 1])
                c1.markdown(
                    f"**{n['topic']}**: {n['fact']}"
                    + (f"  \n_from {n['given_by']}, {n['time']}_" if n.get("given_by") else f"  \n_{n['time']}_")
                )
                if c2.button("✕", key=f"del-{i}", help="Forget this"):
                    AI.delete_knowledge(i)
                    st.rerun()
        if ss["shown"] and st.button("Start a new conversation", use_container_width=True):
            ss["chat"], ss["shown"] = [], []
            st.rerun()

    with left:
        for k, item in enumerate(ss["shown"]):
            role, text = item[0], item[1]
            figs_k = item[2] if len(item) > 2 else []
            files_k = item[3] if len(item) > 3 else []
            with st.chat_message(role, avatar="🧑" if role == "user" else ":material/settings:"):
                for j, fp in enumerate(files_k):
                    download_file(fp, f"chatfile-{k}-{j}")
                for j, fj in enumerate(figs_k):
                    st.plotly_chart(
                        pio.from_json(fj),
                        use_container_width=True,
                        key=f"chatfig-{k}-{j}",
                        config={"displaylogo": False, "displayModeBar": False},
                    )
                st.markdown(text)
        question = st.chat_input("Ask about sales, customers, forecasts, or any word on the dashboard …")
        page = ss.pop("pending_page", "")
        if teach:
            question = (
                "Help the system learn: ask me ONE short question about Distag that the data cannot answer and "
                "that would change how these numbers should be read. Say briefly why it matters."
            )
        question = question or ss.pop("pending_q", None)
        if question:
            shown_q = "🧠 Teach me something about Distag" if teach else question
            ss["shown"].append(("user", shown_q))
            with st.chat_message("user", avatar="🧑"):
                st.markdown(shown_q)
            n0 = len(ss["chat"])
            ss["chat"].append({"role": "user", "content": (f"(I was looking at the '{page}' page.) " if page else "") + question})
            figs: list[str] = []
            files: list[str] = []
            with st.chat_message("assistant", avatar=":material/settings:"):
                status = st.empty()
                chart_area = st.container()

                def on_file(path):
                    files.append(str(path))
                    with chart_area:
                        download_file(path, f"newfile-{len(files)}")

                def on_chart(fig):
                    figs.append(fig.to_json())
                    with chart_area:
                        st.plotly_chart(
                            fig,
                            use_container_width=True,
                            key=f"newfig-{len(figs)}",
                            config={"displaylogo": False, "displayModeBar": False},
                        )

                def on_tool(name, args):
                    status.caption(
                        {
                            "query_sales_data": "🔎 Looking it up in the data …",
                            "make_chart": "📊 Drawing a chart …",
                            "create_report": "📄 Writing the report (PDF / Excel) …",
                        }.get(name, "🧠 Saving that to company knowledge …")
                    )

                try:
                    answer = st.write_stream(AI.chat_stream(ss["chat"], ai_brief(), page, on_tool, on_chart, on_file))
                except Exception as e:  # noqa: BLE001 - show the problem instead of crashing the page
                    answer = (
                        f"Sorry, I couldn't reach the AI service ({type(e).__name__}). Check the API key and internet connection."
                    )
                    st.error(answer)
                    del ss["chat"][n0:]  # drop the half-finished turn so the next question starts clean
                status.empty()
            ss["shown"].append(("assistant", answer if isinstance(answer, str) else "".join(answer), figs, files))
            st.rerun()


def main() -> None:
    global FILTER_KEY
    global CURRENT_PAGE, ASSISTANT_PAGE
    st.markdown(CSS, unsafe_allow_html=True)
    if not os.environ.get("ANTHROPIC_API_KEY"):
        try:
            if "ANTHROPIC_API_KEY" in st.secrets:
                os.environ["ANTHROPIC_API_KEY"] = st.secrets["ANTHROPIC_API_KEY"]
        except Exception:  # noqa: BLE001 - no secrets file is fine
            pass
    try:
        dark = st.context.theme.type == "dark"
    except Exception:  # noqa: BLE001
        dark = False
    logo = ASSETS / ("distag_logo_dark.svg" if dark else "distag_logo.svg")  # light lettering on the dark theme
    st.logo(str(logo), size="large", icon_image=str(ASSETS / "distag_icon.png"))
    FILTER_KEY = sidebar()
    ASSISTANT_PAGE = st.Page(page_assistant, title="Ask Sprocket", icon=":material/settings:", url_path="ask")
    summary = st.Page(page_summary, title="Executive summary", icon=":material/dashboard:", default=True)
    forecast = st.Page(page_forecast, title="March forecast", icon=":material/insights:", url_path="forecast")
    customers = st.Page(page_customers, title="Customers & actions", icon=":material/target:", url_path="customers")
    PAGE_LINKS.update(summary=summary, forecast=forecast, customers=customers)

    nav = st.navigation(
        {
            "Assistant": [
                ASSISTANT_PAGE,
                st.Page(page_findings, title="Findings to review", icon=":material/fact_check:", url_path="findings"),
            ],
            "Performance (Task 1)": [
                summary,
                st.Page(page_bus, title="Business units", icon=":material/domain:", url_path="business-units"),
                st.Page(page_regions, title="Regions", icon=":material/public:", url_path="regions"),
                st.Page(page_managers, title="Sales managers", icon=":material/badge:", url_path="managers"),
                st.Page(page_products, title="Products", icon=":material/category:", url_path="products"),
            ],
            "Forecast (Task 2)": [
                forecast,
            ],
            "Insights (Task 3)": [
                customers,
                st.Page(page_recommendations, title="AI recommendations", icon=":material/lightbulb:", url_path="recommendations"),
                st.Page(page_quality, title="Data & method", icon=":material/verified:", url_path="data"),
            ],
        }
    )
    CURRENT_PAGE = nav.title
    nav.run()


if __name__ == "__main__":  # streamlit runs the script as __main__; tests import it
    main()

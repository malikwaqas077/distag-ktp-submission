"""Every chart in the project, built once.

The Streamlit dashboard, the offline HTML board pack and the PDF report all call these
functions, so a number or a colour can never differ between them.

Colour rules (validated for colour-blind separation and contrast):
  * Years are an ordinal blue ramp; the most recent year is the darkest.
  * Business units have fixed identity colours that never change with filters.
  * Growth vs decline uses a diverging blue / red pair with a grey midpoint.
  * Trust grades use the status palette, always with a text label as well.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import plotly.graph_objects as go

# ----------------------------------------------------------------------------- tokens

INK = "#191919"
INK_2 = "#666666"
GRID = "#e7e7e7"
AXIS = "#c2c2c2"
SURFACE = "#ffffff"
PLANE = "#f6f7f9"
FONT = 'system-ui, -apple-system, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif'

YEAR = {2024: "#84b9f3", 2025: "#338ced", 2026: "#0f4a96"}
BU = {"Tullow(DEF)": "#f47230", "Ipswich": "#00b894", "Dungannon": "#6a4ce2"}
POS = "#257de0"
NEG = "#ec4647"
MID = "#efefef"
GOOD, WARN, CRIT = "#0aac23", "#fbb315", "#dc3c3d"
ACTUAL = INK
MONTHS = {1: "Jan", 2: "Feb", 3: "Mar"}
DIVERGING = [[0.0, "#b3282a"], [0.25, NEG], [0.5, MID], [0.75, POS], [1.0, "#0e3d7e"]]
SEQUENTIAL = [[0.0, "#eef5fe"], [0.35, "#9dc8f7"], [0.7, "#2370cd"], [1.0, "#0e3d7e"]]

REGION_LABEL = {
    "IRELAND": "Ireland",
    "N.IRELAND": "Northern Ireland",
    "UK MAINLAND": "UK mainland",
    "WORLD REST OF": "Rest of world",
}


def money(v: float, dp: int | None = None) -> str:
    """£ with sensible units: £11.44m, £205k, £950."""
    if v is None or (isinstance(v, float) and np.isnan(v)):
        return "–"
    sign = "−" if v < 0 else ""
    a = abs(v)
    if a >= 1e6:
        return f"{sign}£{a / 1e6:.{2 if dp is None else dp}f}m"
    if a >= 1e3:
        return f"{sign}£{a / 1e3:.{0 if dp is None else dp}f}k"
    return f"{sign}£{a:.0f}"


def signed_money(v: float) -> str:
    return ("+" if v > 0 else "") + money(v)


def signed_pct(v: float, dp: int = 1) -> str:
    if v is None or pd.isna(v):
        return "–"
    return f"{v:+.{dp}%}".replace("-", "−")


def style(fig: go.Figure, height: int = 340, legend: bool = True) -> go.Figure:
    fig.update_layout(
        height=height,
        margin=dict(t=36 if legend else 12, b=8, l=8, r=12),
        paper_bgcolor=SURFACE,
        plot_bgcolor=SURFACE,
        font=dict(family=FONT, color=INK, size=13),
        hoverlabel=dict(bgcolor=SURFACE, bordercolor=AXIS, font=dict(family=FONT, color=INK, size=13)),
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=1.02,
            xanchor="left",
            x=0,
            font=dict(color=INK_2, size=12),
            title_text="",
        ),
        showlegend=legend,
        bargap=0.28,
        bargroupgap=0.08,
    )
    fig.update_xaxes(showgrid=False, linecolor=AXIS, tickfont=dict(color=INK_2), title_font=dict(color=INK_2), zeroline=False)
    fig.update_yaxes(gridcolor=GRID, linecolor=AXIS, tickfont=dict(color=INK_2), title_font=dict(color=INK_2), zeroline=False)
    return fig


def _money_axis(fig: go.Figure, axis: str = "y") -> None:
    upd = dict(tickprefix="£", tickformat="~s")
    (fig.update_yaxes if axis == "y" else fig.update_xaxes)(**upd)


# --------------------------------------------------------------------- overview


def year_totals(by_year: pd.DataFrame) -> go.Figure:
    """Q1 sales per year with the YoY change written above each bar."""
    fig = go.Figure()
    top = by_year["sales"].max()
    for r in by_year.itertuples():
        x = f"Q1 {r.year}"
        fig.add_bar(
            x=[x],
            y=[r.sales],
            marker=dict(color=YEAR.get(int(r.year), POS), cornerradius=4),
            name=str(r.year),
            hovertemplate=f"Q1 {r.year}<br>£%{{y:,.0f}}<extra></extra>",
        )
        fig.add_annotation(
            x=x, y=r.sales, yshift=30, text=f"<b>{money(r.sales)}</b>", showarrow=False, font=dict(size=16, color=INK)
        )
        if not pd.isna(r.yoy_pct):
            fig.add_annotation(
                x=x,
                y=r.sales,
                yshift=11,
                showarrow=False,
                font=dict(size=13, color="#006c10" if r.yoy_gbp >= 0 else "#b3282a"),
                text=f"{signed_pct(r.yoy_pct)} · {signed_money(r.yoy_gbp)}",
            )
    style(fig, 330, legend=False)
    _money_axis(fig)
    fig.update_yaxes(range=[0, top * 1.22])
    return fig


def monthly_paths(monthly: pd.DataFrame) -> go.Figure:
    fig = go.Figure()
    for y, g in monthly.groupby("year"):
        fig.add_scatter(
            x=g["month"].map(MONTHS),
            y=g["sales"],
            name=str(y),
            mode="lines+markers",
            line=dict(color=YEAR.get(int(y)), width=2.5),
            marker=dict(size=9, line=dict(color=SURFACE, width=2)),
            hovertemplate=f"{y} %{{x}}<br>£%{{y:,.0f}}<extra></extra>",
        )
        last = g.iloc[-1]
        fig.add_annotation(
            x=MONTHS[int(last.month)],
            y=last.sales,
            text=str(y),
            showarrow=False,
            xanchor="left",
            xshift=10,
            font=dict(color=INK_2, size=12),
        )
    style(fig, 330)
    _money_axis(fig)
    fig.update_yaxes(rangemode="tozero")
    return fig


def waterfall(bridge: pd.DataFrame, height: int = 360) -> go.Figure:
    """Start -> components -> end. `bridge` needs label, gbp; first and last rows are totals."""
    n = len(bridge)
    measure = ["absolute"] + ["relative"] * (n - 2) + ["total"]
    fig = go.Figure(
        go.Waterfall(
            x=bridge["label"],
            y=[*bridge["gbp"].iloc[:-1], 0],
            measure=measure,
            text=[money(v) if i in (0, n - 1) else signed_money(v) for i, v in enumerate(bridge["gbp"])],
            textposition="outside",
            cliponaxis=False,
            increasing=dict(marker=dict(color=POS)),
            decreasing=dict(marker=dict(color=NEG)),
            totals=dict(marker=dict(color=YEAR[2026])),
            connector=dict(line=dict(color=AXIS, width=1)),
            hovertemplate="%{x}<br>%{text}<extra></extra>",
        )
    )
    # first bar is the base year: colour it like that year
    style(fig, height, legend=False)
    _money_axis(fig)
    lo = bridge["gbp"].iloc[0] * 0.7
    fig.update_yaxes(range=[lo, bridge["gbp"].cumsum().max() * 1.08])
    return fig


SHORT = {
    "new": "New<br>customers",
    "expansion": "Existing,<br>buying more",
    "contraction": "Existing,<br>buying less",
    "lost": "Customers<br>lost",
    "volume": "More<br>order lines",
    "mix": "Richer<br>product mix",
    "value": "Value<br>per line",
}


def small_waterfall(bridge: pd.DataFrame, height: int = 330) -> go.Figure:
    """Change-only bridge: each component, then the total change. No truncated axis.

    Accepts either bridge shape: customer_bridge (has start/end rows) or pvm_bridge (has total).
    """
    b = bridge[~bridge["component"].isin(["start", "end", "total"])]
    if "total" in set(bridge["component"]):
        total = float(bridge.loc[bridge["component"] == "total", "gbp"].iloc[0])
    else:
        total = float(b["gbp"].sum())
    labels = [SHORT.get(c, lbl) for c, lbl in zip(b["component"], b["label"], strict=True)]
    fig = go.Figure(
        go.Waterfall(
            x=[*labels, "Total<br>change"],
            y=[*b["gbp"], 0],
            measure=["relative"] * len(b) + ["total"],
            text=[*[signed_money(v) for v in b["gbp"]], signed_money(total)],
            textposition="outside",
            cliponaxis=False,
            textfont=dict(size=14, color=INK),
            increasing=dict(marker=dict(color=POS)),
            decreasing=dict(marker=dict(color=NEG)),
            totals=dict(marker=dict(color=YEAR[2026])),
            connector=dict(line=dict(color=AXIS, width=1)),
            hovertemplate="%{x}<br>%{text}<extra></extra>",
        )
    )
    style(fig, height, legend=False)
    _money_axis(fig)
    peak = float(np.maximum.accumulate(np.cumsum([0, *b["gbp"]])).max())
    low = float(min(0, np.cumsum([0, *b["gbp"]]).min()))
    fig.update_yaxes(range=[low, peak * 1.18])
    fig.update_xaxes(tickangle=0)
    return fig


# ------------------------------------------------------------- dimension views


def by_year_bars(long: pd.DataFrame, dim: str, label=lambda s: s, height: int | None = None) -> go.Figure:
    """Horizontal grouped bars: one group per member, one bar per year, biggest first."""
    years = sorted(long["year"].unique())
    order = long[long["year"] == years[-1]].sort_values("sales")[dim].tolist() if len(years) else []
    order = [m for m in order] + [m for m in long[dim].unique() if m not in order]
    fig = go.Figure()
    for y in years:
        g = long[long["year"] == y].set_index(dim).reindex(order)
        fig.add_bar(
            y=[label(m) for m in order],
            x=g["sales"],
            name=str(y),
            orientation="h",
            marker=dict(color=YEAR.get(int(y)), cornerradius=3),
            hovertemplate="%{y} · " + str(y) + "<br>£%{x:,.0f}<extra></extra>",
        )
    style(fig, height or max(260, 70 + 34 * len(order) * max(1, len(years)) / 1.6))
    _money_axis(fig, "x")
    fig.update_layout(barmode="group")
    fig.update_xaxes(showgrid=True, gridcolor=GRID)
    fig.update_yaxes(showgrid=False)
    return fig


def yoy_bars(wide: pd.DataFrame, dim: str, label=lambda s: s, height: int | None = None) -> go.Figure:
    """Diverging bars of the latest YoY £ change. Labels sit right of zero so they never hit names."""
    w = wide.dropna(subset=["yoy_gbp"]).sort_values("yoy_gbp")
    names = [label(m) for m in w[dim]]
    fig = go.Figure(
        go.Bar(
            y=names,
            x=w["yoy_gbp"],
            orientation="h",
            marker=dict(color=[POS if v >= 0 else NEG for v in w["yoy_gbp"]], cornerradius=3),
            customdata=w["yoy_pct"],
            hovertemplate="%{y}<br>£%{x:+,.0f} (%{customdata:+.1%})<extra></extra>",
        )
    )
    for n, g, p in zip(names, w["yoy_gbp"], w["yoy_pct"], strict=True):
        fig.add_annotation(
            x=max(g, 0),
            y=n,
            text=f"{signed_money(g)}  {signed_pct(p)}",
            showarrow=False,
            xanchor="left",
            xshift=6,
            font=dict(size=12, color=INK if g >= 0 else "#b3282a"),
        )
    style(fig, height or max(240, 60 + 30 * len(w)), legend=False)
    _money_axis(fig, "x")
    span = w["yoy_gbp"].abs().max() if len(w) else 1
    lo = min(0.0, w["yoy_gbp"].min())
    fig.update_xaxes(
        range=[lo - 0.05 * span, max(0.0, w["yoy_gbp"].max()) + 0.75 * span],
        showgrid=True,
        gridcolor=GRID,
        zeroline=True,
        zerolinecolor=AXIS,
    )
    return fig


def heatmap(
    matrix: pd.DataFrame,
    fmt=money,
    diverging: bool = False,
    height: int = 300,
    zmid: float | None = None,
    text: pd.DataFrame | None = None,
    xlabel=lambda s: s,
    ylabel=lambda s: s,
) -> go.Figure:
    z = matrix.to_numpy(dtype=float)
    txt = text.to_numpy() if text is not None else np.vectorize(lambda v: "" if np.isnan(v) else fmt(v))(z)
    kw = dict(colorscale=DIVERGING, zmid=0 if zmid is None else zmid) if diverging else dict(colorscale=SEQUENTIAL)
    if diverging:
        lim = np.nanmax(np.abs(z)) if np.isfinite(z).any() else 1
        kw.update(zmin=-lim, zmax=lim)
    fig = go.Figure(
        go.Heatmap(
            z=z,
            x=[xlabel(c) for c in matrix.columns],
            y=[ylabel(i) for i in matrix.index],
            text=txt,
            texttemplate="%{text}",
            textfont=dict(size=13),
            xgap=2,
            ygap=2,
            hovertemplate="%{y} · %{x}<br>%{text}<extra></extra>",
            showscale=False,
            **kw,
        )
    )
    style(fig, height, legend=False)
    fig.update_yaxes(autorange="reversed", showgrid=False)
    fig.update_xaxes(side="top", tickangle=0)
    return fig


def manager_scatter(sc: pd.DataFrame) -> go.Figure:
    """Book size (last year) vs growth %, bubble = this year's sales; house accounts hollow.

    Only the big books and the big movers are labelled; the rest are on hover.
    """
    s = sc[sc["sales_base"] > 0].copy()
    s["show"] = (s["sales_base"] > 700_000) | (s["change_pct"].abs() > 0.3)
    fig = go.Figure()
    for house, g in s.groupby("house_account"):
        fig.add_scatter(
            x=g["sales_base"],
            y=g["change_pct"],
            mode="markers+text",
            text=[m if sh else "" for m, sh in zip(g["manager"], g["show"], strict=True)],
            textposition="top center",
            textfont=dict(color=INK, size=12),
            showlegend=bool(house),
            name="House account (hollow)" if house else "Manager",
            marker=dict(
                size=np.sqrt(g["sales_new"].clip(lower=1)) / 30 + 8,
                color=SURFACE if house else [BU.get(b, POS) for b in g["main_bu"]],
                line=dict(color=INK_2 if house else SURFACE, width=2),
                opacity=0.9,
            ),
            customdata=np.stack([g["manager"], g["sales_new"], g["main_bu"]], axis=1),
            hovertemplate="<b>%{customdata[0]}</b> (%{customdata[2]})<br>Q1 2025 book £%{x:,.0f}"
            "<br>Q1 2026 £%{customdata[1]:,.0f}<br>Growth %{y:+.1%}<extra></extra>",
        )
    fig.add_hline(y=0, line=dict(color=AXIS, width=1))
    for bu, c in BU.items():
        fig.add_scatter(x=[None], y=[None], mode="markers", marker=dict(color=c, size=10), name=bu)
    style(fig, 440)
    _money_axis(fig, "x")
    fig.update_yaxes(tickformat="+.0%", title="Growth, Q1 2025 → Q1 2026")
    fig.update_xaxes(title="Q1 2025 book", showgrid=True, gridcolor=GRID)
    return fig


def product_treemap(df: pd.DataFrame, base: int = 2025, new: int = 2026) -> go.Figure:
    """Tier 1 → 2 → 3, area = latest sales, colour = YoY growth."""
    g = df[df["year"].isin([base, new])].groupby(["t1", "t2", "t3", "year"])["amount"].sum().unstack(fill_value=0.0)
    for y in (base, new):
        if y not in g.columns:
            g[y] = 0.0
    g = g.reset_index()
    g["size"] = g[new].clip(lower=0)
    ids, labels, parents, values, colors, hover, short = [], [], [], [], [], [], []

    def add(id_, label, parent, b, n, size):
        ids.append(id_)
        labels.append(label)
        parents.append(parent)
        values.append(size)
        gr = (n / b - 1) if b > 0 else np.nan
        colors.append(float(np.clip(gr, -0.5, 0.5)) if not np.isnan(gr) else 0.0)
        hover.append(f"Q1 {new}: £{n:,.0f}<br>Q1 {base}: £{b:,.0f}<br>Change: {signed_pct(gr)}")
        short.append(f"{money(n)} · {signed_pct(gr, 0)}")

    for _, r in g.iterrows():
        add(f"{r['t1']}/{r['t2']}/{r['t3']}", r["t3"], f"{r['t1']}/{r['t2']}", r[base], r[new], r["size"])
    for (t1, t2), r in g.groupby(["t1", "t2"])[[base, new, "size"]].sum().iterrows():
        add(f"{t1}/{t2}", t2, t1, r[base], r[new], r["size"])
    for t1, r in g.groupby("t1")[[base, new, "size"]].sum().iterrows():
        add(t1, t1, "", r[base], r[new], r["size"])
    fig = go.Figure(
        go.Treemap(
            ids=ids,
            labels=labels,
            parents=parents,
            values=values,
            branchvalues="total",
            marker=dict(colors=colors, colorscale=DIVERGING, cmid=0, cmin=-0.5, cmax=0.5, line=dict(color=SURFACE, width=2)),
            customdata=np.stack([hover, short], axis=1),
            hovertemplate="<b>%{label}</b><br>%{customdata[0]}<extra></extra>",
            texttemplate="<b>%{label}</b><br>%{customdata[1]}",
            maxdepth=2,
            pathbar=dict(visible=True, thickness=22),
            root=dict(color=PLANE),
            tiling=dict(pad=3),
        )
    )
    style(fig, 600, legend=False)
    fig.update_layout(margin=dict(t=8, b=4, l=4, r=4), uniformtext=dict(minsize=11, mode="hide"))
    return fig


def mix_shift(mix: pd.DataFrame, dim: str = "t1") -> go.Figure:
    """Share of sales per family per year (grouped bars); shows mix shift at a glance."""
    fig = go.Figure()
    for y in sorted(mix["year"].unique()):
        g = mix[mix["year"] == y].sort_values(dim)
        fig.add_bar(
            x=g[dim],
            y=g["share"],
            name=str(y),
            marker=dict(color=YEAR.get(int(y)), cornerradius=3),
            hovertemplate="%{x} · " + str(y) + "<br>%{y:.1%} of sales<extra></extra>",
        )
    style(fig, 320)
    fig.update_layout(barmode="group")
    fig.update_yaxes(tickformat=".0%")
    return fig


# ------------------------------------------------------------------ customers


def pareto(conc: dict) -> go.Figure:
    p = conc["pareto"]
    fig = go.Figure(
        go.Scatter(
            x=p["rank"],
            y=p["cum_share"],
            mode="lines",
            line=dict(color=POS, width=2.5),
            fill="tozeroy",
            fillcolor="rgba(37,125,224,0.10)",
            hovertemplate="Top %{x} customers<br>%{y:.1%} of sales<extra></extra>",
        )
    )
    marks = {min(20, len(p)), min(conc["customers_for_80pct"], len(p))}
    for k in sorted(marks):
        y = float(p["cum_share"].iloc[k - 1])
        fig.add_scatter(
            x=[k],
            y=[y],
            mode="markers",
            marker=dict(size=10, color=YEAR[2026], line=dict(color=SURFACE, width=2)),
            hoverinfo="skip",
            showlegend=False,
        )
        fig.add_annotation(
            x=k,
            y=y,
            text=f"Top {k} customers: {y:.0%} of sales",
            showarrow=True,
            arrowcolor=AXIS,
            ax=90,
            ay=40 if k <= 20 else 20,
            xanchor="left",
            font=dict(color=INK, size=12),
        )
    style(fig, 330, legend=False)
    fig.update_yaxes(tickformat=".0%", range=[0, 1.02])
    fig.update_xaxes(title="Customers ranked by Q1 2026 sales (biggest first)", range=[0, len(p) * 1.02])
    return fig


def whitespace_bars(ws: pd.DataFrame) -> go.Figure:
    g = ws.groupby("t1").agg(gaps=("customer", "size"), gbp=("indicative_gbp", "sum")).sort_values("gbp")
    fig = go.Figure(
        go.Bar(
            y=g.index,
            x=g["gbp"],
            orientation="h",
            marker=dict(color=POS, cornerradius=3),
            text=[f"{money(v)} · {n} customers" for v, n in zip(g["gbp"], g["gaps"], strict=True)],
            textposition="outside",
            cliponaxis=False,
            hovertemplate="%{y}<br>%{text}<extra></extra>",
        )
    )
    style(fig, 300, legend=False)
    _money_axis(fig, "x")
    fig.update_xaxes(range=[0, g["gbp"].max() * 1.5])
    return fig


def route_bars(route: dict) -> go.Figure:
    mix = route["mix"]
    fig = go.Figure()
    for bu in [b for b in BU if b in mix.columns]:
        fig.add_bar(
            x=mix.index,
            y=mix[bu],
            name=bu,
            marker=dict(color=BU[bu], cornerradius=3),
            hovertemplate="%{x} via " + bu + "<br>£%{y:,.0f}<extra></extra>",
        )
    style(fig, 320)
    fig.update_layout(barmode="group")
    _money_axis(fig)
    return fig


# ------------------------------------------------------------------- forecast


def forecast_cells(cells: pd.DataFrame, label: str) -> go.Figure:
    """One row per BU x Tier-1 cell: forecast with 80% range, and the actual."""
    c = cells.copy()
    c["name"] = c["bu"] + " · " + c["t1"]
    c = c.sort_values(["bu", "actual"], ascending=[True, True])
    fig = go.Figure()
    fig.add_scatter(
        x=c["pred"],
        y=c["name"],
        mode="markers",
        name=f"{label} forecast, 80% range",
        marker=dict(color=POS, size=11, symbol="diamond", line=dict(color=SURFACE, width=1.5)),
        error_x=dict(
            type="data",
            symmetric=False,
            array=c["high"] - c["pred"],
            arrayminus=c["pred"] - c["low"],
            color="rgba(37,125,224,0.45)",
            thickness=6,
            width=0,
        ),
        customdata=np.stack([c["low"], c["high"]], axis=1),
        hovertemplate="%{y}<br>Forecast £%{x:,.0f}<br>80% range £%{customdata[0]:,.0f} – £%{customdata[1]:,.0f}<extra></extra>",
    )
    inside = (c["actual"] >= c["low"]) & (c["actual"] <= c["high"])
    fig.add_scatter(
        x=c["actual"],
        y=c["name"],
        mode="markers",
        name="Actual March 2026",
        marker=dict(color=[ACTUAL if i else NEG for i in inside], size=9, symbol="circle", line=dict(color=SURFACE, width=1.5)),
        hovertemplate="%{y}<br>Actual £%{x:,.0f}<extra></extra>",
    )
    style(fig, 40 + 30 * len(c))
    fig.update_xaxes(
        type="log",
        tickprefix="£",
        tickformat="~s",
        showgrid=True,
        gridcolor=GRID,
        title="March 2026 sales (log scale, so small and large cells are both readable)",
    )
    return fig


def model_comparison(metrics: pd.DataFrame, labels: dict, champion: str, level: str = "BU × Tier 1") -> go.Figure:
    m = metrics[metrics["level"] == level]
    order = m[m["split"] == "validation"].sort_values("wape", ascending=False)["model"].tolist()
    fig = go.Figure()
    for split, color, name in [
        ("test", YEAR[2026], "Test: March 2026 (scored once)"),
        ("validation", YEAR[2025], "Validation (3 earlier months, used to choose)"),
    ]:
        g = m[m["split"] == split].set_index("model").reindex(order)
        fig.add_bar(
            y=[labels[k] + (" ★" if k == champion else "") for k in order],
            x=g["wape"],
            name=name,
            orientation="h",
            marker=dict(color=color, cornerradius=3),
            text=[f"{v:.1%}" for v in g["wape"]],
            textposition="outside",
            cliponaxis=False,
            hovertemplate="%{y}<br>WAPE %{x:.1%}<extra></extra>",
        )
    style(fig, 380)
    fig.update_layout(barmode="group", legend=dict(traceorder="reversed"))
    fig.update_xaxes(
        tickformat=".0%", title="WAPE (lower is better)", showgrid=True, gridcolor=GRID, range=[0, m["wape"].max() * 1.22]
    )
    return fig


def trust_grid(trust: pd.DataFrame) -> go.Figure:
    grade_val = {"A": 0, "B": 1, "C": 2}
    t = trust.copy()
    t["g"] = t["grade"].astype(str).str[0].map(grade_val)
    z = t.pivot(index="bu", columns="t1", values="g")
    txt = t.assign(lbl=t["grade"].astype(str).str[0] + "  " + (t["val_wape"] * 100).round(0).astype(int).astype(str) + "%").pivot(
        index="bu", columns="t1", values="lbl"
    )
    fig = go.Figure(
        go.Heatmap(
            z=z.to_numpy(),
            x=z.columns,
            y=z.index,
            text=txt.to_numpy(),
            texttemplate="%{text}",
            colorscale=[[0, "#d7f2db"], [0.5, "#fdebc0"], [1, "#f8cfcf"]],
            zmin=0,
            zmax=2,
            xgap=3,
            ygap=3,
            showscale=False,
            textfont=dict(size=12, color=INK),
            hovertemplate="%{y} · %{x}<br>Grade %{text} validation WAPE<extra></extra>",
        )
    )
    style(fig, 230, legend=False)
    fig.update_yaxes(autorange="reversed")
    fig.update_xaxes(side="top")
    return fig


def returns_bars(rt: pd.DataFrame) -> go.Figure:
    r = rt.copy()
    r["name"] = r["bu"] + " · " + r["t1"]
    r = r.sort_values("return_rate")
    fig = go.Figure(
        go.Bar(
            y=r["name"],
            x=r["return_rate"],
            orientation="h",
            marker=dict(color=[BU.get(b, POS) for b in r["bu"]], cornerradius=3),
            text=[f"{v:.1%} · {money(g)}" for v, g in zip(r["return_rate"], r["return_gbp"], strict=True)],
            textposition="outside",
            cliponaxis=False,
            hovertemplate="%{y}<br>%{text} credited<extra></extra>",
        )
    )
    style(fig, 40 + 24 * len(r), legend=False)
    fig.update_xaxes(tickformat=".1%", range=[0, r["return_rate"].max() * 1.6])
    return fig


def per_wd(wd: pd.DataFrame) -> go.Figure:
    fig = go.Figure()
    for y, g in wd.groupby("year"):
        fig.add_bar(
            x=g["month"].map(MONTHS),
            y=g["sales_per_wd"],
            name=str(y),
            marker=dict(color=YEAR.get(int(y)), cornerradius=3),
            customdata=g["working_days"],
            hovertemplate=f"{y} %{{x}}<br>£%{{y:,.0f}} per working day<br>%{{customdata}} working days<extra></extra>",
        )
    style(fig, 300)
    fig.update_layout(barmode="group")
    _money_axis(fig)
    return fig


def validation_timeline() -> go.Figure:
    """Which months each forecast could see (grey), was scored on (blue) and the test (navy)."""
    from distag.forecast import PERIODS, TEST_ORIGIN, VALIDATION_ORIGINS

    origins = [*VALIDATION_ORIGINS, TEST_ORIGIN]
    labels = [f"{MONTHS[m]} {str(y)[2:]}" for y, m in PERIODS]
    fig = go.Figure()
    for row, o in enumerate(origins):
        for col, p in enumerate(PERIODS):
            if p < o:
                color, txt = "#d9dde3", ""
            elif p == o:
                color = YEAR[2026] if o == TEST_ORIGIN else YEAR[2025]
                txt = "test" if o == TEST_ORIGIN else "score"
            else:
                color, txt = "#ffffff", ""
            fig.add_shape(
                type="rect",
                x0=col + 0.06,
                x1=col + 0.94,
                y0=row + 0.1,
                y1=row + 0.9,
                fillcolor=color,
                line=dict(color="#c9ced6" if color == "#ffffff" else color, width=1),
            )
            if txt:
                fig.add_annotation(
                    x=col + 0.5, y=row + 0.5, text=f"<b>{txt}</b>", showarrow=False, font=dict(color="#fff", size=13)
                )
    names = ["Validation 1", "Validation 2", "Validation 3", "Test (once)"]
    style(fig, 260, legend=False)
    fig.update_xaxes(
        range=[0, len(PERIODS)],
        tickvals=[i + 0.5 for i in range(len(PERIODS))],
        ticktext=labels,
        showgrid=False,
        side="top",
        showline=False,
    )
    fig.update_yaxes(
        range=[len(origins), 0], tickvals=[i + 0.5 for i in range(len(origins))], ticktext=names, showgrid=False, showline=False
    )
    fig.add_annotation(
        x=len(PERIODS) / 2,
        y=len(origins) + 0.35,
        showarrow=False,
        font=dict(color=INK_2, size=12),
        text="grey = months the model may learn from · blue = month it is scored on · white = hidden",
    )
    fig.update_layout(margin=dict(t=30, b=30, l=8, r=8))
    return fig

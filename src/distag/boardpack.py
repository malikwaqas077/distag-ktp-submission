"""Offline board pack: the whole dashboard as one HTML file that opens by double-click.

    uv run python -m distag.boardpack     ->  reports/distag_board_pack.html

No server, no Python, no internet needed by the reader: Plotly's JavaScript is embedded
once, charts keep their hover and zoom, and every table can be sorted (click a header)
and searched. Built from the same `charts` and `narrative` modules as the live dashboard.
"""

from __future__ import annotations

import html
from datetime import date

import markdown
import pandas as pd
import plotly.io as pio
from plotly.offline import get_plotlyjs

from distag import brand, config
from distag import charts as C
from distag.analysis import breakdown_by_year, load_sales, monthly_trend, overall_by_year, product_mix, yoy_table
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

OUT = config.ROOT / "reports" / "distag_board_pack.html"

CSS = f"""
:root {{ --ink:{C.INK}; --ink2:{C.INK_2}; --accent:{C.YEAR[2026]}; --plane:{C.PLANE}; --line:#e3e5e8; }}
* {{ box-sizing: border-box; }}
body {{ margin:0; font-family:{C.FONT}; color:var(--ink); background:var(--plane); line-height:1.5; }}
header.top {{ background:#fff; border-bottom:1px solid var(--line); padding:28px 0 18px; }}
.wrap {{ max-width:1240px; margin:0 auto; padding:0 28px; }}
.eyebrow {{ font-size:12px; font-weight:700; letter-spacing:.12em; text-transform:uppercase; color:var(--accent); }}
h1 {{ font-size:34px; margin:4px 0 6px; letter-spacing:-.02em; }}
.meta {{ color:var(--ink2); font-size:14px; }}
nav {{ position:sticky; top:0; z-index:10; background:rgba(255,255,255,.96); border-bottom:1px solid var(--line);
       backdrop-filter:blur(6px); }}
nav .wrap {{ display:flex; gap:4px; overflow-x:auto; padding-top:8px; padding-bottom:8px; }}
nav a {{ color:var(--ink2); text-decoration:none; font-size:14px; padding:6px 12px; border-radius:8px; white-space:nowrap; }}
nav a:hover {{ background:#eef5fe; color:var(--accent); }}
section {{ padding:34px 0 8px; scroll-margin-top:56px; }}
h2 {{ font-size:26px; margin:0 0 4px; letter-spacing:-.01em; }}
h3 {{ font-size:16px; margin:0 0 8px; }}
.sub {{ color:var(--ink2); margin:0 0 18px; max-width:900px; }}
.card {{ background:#fff; border:1px solid var(--line); border-radius:14px; padding:16px 18px; margin-bottom:16px; }}
.grid2 {{ display:grid; grid-template-columns:1fr 1fr; gap:16px; }}
.grid2 > .card {{ margin-bottom:0; }}
.row {{ margin-bottom:16px; }}
.kpis {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(180px,1fr)); gap:12px; margin-bottom:18px; }}
.kpi {{ background:#fff; border:1px solid var(--line); border-radius:12px; padding:14px 16px; }}
.kpi .l {{ font-size:12px; color:var(--ink2); font-weight:700; letter-spacing:.04em; text-transform:uppercase; }}
.kpi .v {{ font-size:26px; font-weight:750; margin-top:2px; }}
.kpi .d {{ font-size:13px; color:var(--ink2); }}
.up {{ color:#006c10 !important; font-weight:600; }} .down {{ color:#b3282a !important; font-weight:600; }}
.take {{ border-left:4px solid var(--accent); background:#fff; padding:10px 14px; border-radius:0 10px 10px 0; margin:0 0 14px; }}
.bul {{ padding:11px 0; border-bottom:1px solid #eee; }} .bul:last-child {{ border:none; }}
.bul b {{ display:block; font-size:16.5px; }} .bul > span {{ color:#444; }}
.n {{ display:inline-block; width:24px; height:24px; border-radius:50%; background:var(--accent); color:#fff; text-align:center;
      font-size:13px; line-height:24px; margin-right:8px; font-weight:700; }}
.note {{ color:var(--ink2); font-size:13px; margin-top:6px; }}
.tbl-tools {{ display:flex; justify-content:space-between; align-items:center; margin-bottom:6px; gap:12px; }}
.tbl-tools input {{ border:1px solid var(--line); border-radius:8px; padding:6px 10px; font:inherit; font-size:13px; width:220px; }}
.scroll {{ overflow:auto; max-height:520px; border:1px solid var(--line); border-radius:10px; }}
table {{ border-collapse:collapse; width:100%; font-size:13.5px; font-variant-numeric:tabular-nums; }}
th {{ position:sticky; top:0; background:#f8f9fa; text-align:left; font-weight:650; color:var(--ink2); padding:8px 10px;
      border-bottom:1px solid var(--line); cursor:pointer; user-select:none; white-space:nowrap; }}
th:hover {{ color:var(--accent); }}
th.num, td.num {{ text-align:right; }}
td {{ padding:7px 10px; border-bottom:1px solid #f0f0f0; white-space:nowrap; }}
tr:hover td {{ background:#fafbfc; }}
pre {{ background:#fff; border:1px solid var(--line); border-radius:10px; padding:12px; overflow:auto; font-size:13px; }}
.md table {{ margin:8px 0 16px; }} .md td, .md th {{ border-bottom:1px solid #eee; position:static; cursor:default; }}
footer {{ color:var(--ink2); font-size:13px; padding:30px 0 50px; }}
@media (max-width: 900px) {{ .grid2 {{ grid-template-columns:1fr; }} }}
@media print {{ nav {{ display:none; }} .card {{ break-inside:avoid; }} .scroll {{ max-height:none; }} }}
"""

JS = """
document.querySelectorAll('table.sortable').forEach(function (t) {
  t.querySelectorAll('th').forEach(function (th, i) {
    th.addEventListener('click', function () {
      var body = t.tBodies[0], rows = Array.from(body.rows), asc = th.dataset.dir !== 'asc';
      t.querySelectorAll('th').forEach(function (h) { delete h.dataset.dir; h.textContent = h.textContent.replace(/ [▲▼]$/, ''); });
      th.dataset.dir = asc ? 'asc' : 'desc'; th.textContent += asc ? ' ▲' : ' ▼';
      rows.sort(function (a, b) {
        var x = a.cells[i].dataset.v, y = b.cells[i].dataset.v;
        var nx = parseFloat(x), ny = parseFloat(y);
        var c = (!isNaN(nx) && !isNaN(ny)) ? nx - ny : String(x).localeCompare(String(y));
        return asc ? c : -c;
      });
      rows.forEach(function (r) { body.appendChild(r); });
    });
  });
});
document.querySelectorAll('input[data-filter]').forEach(function (inp) {
  inp.addEventListener('input', function () {
    var q = inp.value.toLowerCase(), t = document.getElementById(inp.dataset.filter);
    Array.from(t.tBodies[0].rows).forEach(function (r) { r.style.display = r.textContent.toLowerCase().includes(q) ? '' : 'none'; });
  });
});
"""

_n = 0


def fig_html(fig) -> str:
    return pio.to_html(
        fig, include_plotlyjs=False, full_html=False, config={"displaylogo": False, "displayModeBar": False, "responsive": True}
    )


def gbp0(v) -> str:
    return "–" if pd.isna(v) else f"£{v:,.0f}"


def sgbp(v) -> str:
    return "–" if pd.isna(v) else ("+" if v > 0 else "−" if v < 0 else "") + f"£{abs(v):,.0f}"


def spct(v, dp=1) -> str:
    return C.signed_pct(v, dp) if pd.notna(v) else "–"


def spct_new(v) -> str:
    return C.signed_pct(v) if pd.notna(v) else "new"


def pct0(v) -> str:
    return "–" if pd.isna(v) else f"{v:.0%}"


def heat(v, scale=0.4) -> str:
    if pd.isna(v):
        return ""
    a = min(abs(v) / scale, 1.0)
    rgb = "37,125,224" if v >= 0 else "236,70,71"
    return f"background:rgba({rgb},{0.08 + 0.5 * a:.2f})"


def table(
    df: pd.DataFrame, fmt: dict | None = None, heat_cols=(), title: str = "", search: bool = True, csv_name: str | None = None
) -> str:
    """Sortable, searchable HTML table. `fmt` maps column -> formatter for display."""
    global _n
    _n += 1
    tid = f"t{_n}"
    fmt = fmt or {}
    num = {c for c in df.columns if pd.api.types.is_numeric_dtype(df[c]) and not pd.api.types.is_bool_dtype(df[c])}
    head = "".join(f"<th class='{'num' if c in num else ''}'>{html.escape(str(c))}</th>" for c in df.columns)
    rows = []
    for _, r in df.astype(object).iterrows():
        tds = []
        for c in df.columns:
            v = r[c]
            shown = fmt[c](v) if c in fmt else ("" if pd.isna(v) else (f"{v:,}" if isinstance(v, int) else str(v)))
            sv = "" if pd.isna(v) else (v if c in num else html.escape(str(v)))
            style = f" style='{heat(v)}'" if c in heat_cols else ""
            tds.append(f"<td class='{'num' if c in num else ''}' data-v='{sv}'{style}>{html.escape(str(shown))}</td>")
        rows.append("<tr>" + "".join(tds) + "</tr>")
    tools = (
        (
            f"<div class='tbl-tools'><h3>{title}</h3>"
            + (f"<input placeholder='Search…' data-filter='{tid}'>" if search else "")
            + "</div>"
        )
        if title or search
        else ""
    )
    return (
        f"{tools}<div class='scroll'><table id='{tid}' class='sortable'><thead><tr>{head}</tr></thead>"
        f"<tbody>{''.join(rows)}</tbody></table></div>"
    )


def yoy_html(df: pd.DataFrame, dim: str, title: str, label=lambda s: s) -> str:
    t = yoy_table(df, dim)
    t[dim] = t[dim].map(label)
    names = {"bu": "Business unit", "region": "Region", "manager": "Manager", "t1": "Tier 1", "t2": "Tier 2"}
    t = t.rename(columns={dim: names.get(dim, dim)})
    fmt = {c: gbp0 for c in t.columns if c.isdigit()}
    fmt |= {c: sgbp for c in t.columns if c.startswith("Δ£")}
    fmt |= {c: spct_new for c in t.columns if c.startswith("Δ%")}
    fmt |= {c: (lambda v: f"{v:.1%}") for c in t.columns if c.startswith("Share")}
    return table(t, fmt, heat_cols=[c for c in t.columns if c.startswith("Δ%")], title=title)


def kpis(items) -> str:
    return (
        "<div class='kpis'>"
        + "".join(
            f"<div class='kpi'><div class='l'>{lab}</div><div class='v'>{v}</div><div class='d {c}'>{d}</div></div>"
            for lab, v, d, c in items
        )
        + "</div>"
    )


def card(inner: str, title: str = "") -> str:
    return f"<div class='card'>{f'<h3>{title}</h3>' if title else ''}{inner}</div>"


def grid(*cards: str) -> str:
    return "<div class='grid2 row'>" + "".join(cards) + "</div>"


def build(df: pd.DataFrame | None = None) -> str:
    df = load_sales() if df is None else df
    h = headlines(df)
    bt = pd.read_parquet(config.FORECAST_PARQUET)
    m = pd.read_parquet(config.FORECAST_METRICS_PARQUET)
    trust = pd.read_parquet(config.FORECAST_TRUST_PARQUET)
    champ = choose_champion(m)
    f = forecast_facts(m, champ, bt)
    by_year = overall_by_year(df)
    region_lbl = lambda r: C.REGION_LABEL.get(r, r)  # noqa: E731

    S = []  # sections
    # ---------------------------------------------------------------- summary
    bullets = "".join(
        f"<div class='bul'><b><span class='n'>{i}</span>{a}</b><span>{b}</span></div>"
        for i, (a, b) in enumerate(executive_bullets(h, f), 1)
    )
    yt = by_year.rename(
        columns={
            "year": "Year",
            "sales": "Net sales",
            "lines": "Order lines",
            "customers": "Customers",
            "yoy_gbp": "YoY £",
            "yoy_pct": "YoY %",
        }
    )
    S.append(
        (
            "summary",
            "Executive summary",
            f"""
      <h2>Q1 2026: {C.money(h["sales"][2026])}, {C.signed_pct(h["growth_pct"])} on last year</h2>
      <p class='sub'>Three years of January–March sales from the ERP export, cleaned and reconciled to the penny.</p>
      {
                kpis(
                    [
                        (
                            "Q1 2026 sales",
                            C.money(h["sales"][2026]),
                            f"{C.signed_pct(h['growth_pct'])} · {C.signed_money(h['growth_gbp'])}",
                            "up",
                        ),
                        ("Customer growth", C.signed_money(h["bridge"]["expansion"]), "from existing customers buying more", ""),
                        ("Save list", C.money(h["save_list_gbp"]), f"{h['save_list_n']} accounts lost or falling", "down"),
                        ("March forecast error", f"{f['test_wape']:.1%}", f"vs {f['rot_test_wape']:.1%} rule of thumb", "up"),
                    ]
                )
            }
      {grid(card(bullets, "What management should know"), card(fig_html(C.year_totals(by_year)), "Q1 sales by year (Task 1.1)"))}
      {
                grid(
                    card(fig_html(C.monthly_paths(monthly_trend(df))), "Month by month"),
                    card(
                        table(
                            yt,
                            {
                                "Net sales": gbp0,
                                "YoY £": sgbp,
                                "YoY %": spct,
                                "Order lines": lambda v: f"{v:,}",
                                "Customers": lambda v: f"{v:,}",
                                "Year": lambda v: str(int(v)),
                            },
                            heat_cols=["YoY %"],
                            search=False,
                            title="Year-on-year, value and %",
                        )
                    ),
                )
            }
    """,
        )
    )

    # ---------------------------------------------------------------- task 1
    def dim_section(dim, label, extra=""):
        t = yoy_table(df, dim).rename(columns={"Δ£ 25→26": "yoy_gbp", "Δ% 25→26": "yoy_pct"})
        top = t.sort_values("yoy_gbp", ascending=False).iloc[0]
        low = t.sort_values("yoy_gbp").iloc[0]
        return f"""
          <p class='take'>Biggest gain into 2026: <b>{label(top[dim])}</b> {C.signed_money(top["yoy_gbp"])} ({
            C.signed_pct(top["yoy_pct"])
        }).
          Weakest: <b>{label(low[dim])}</b> {C.signed_money(low["yoy_gbp"])} ({C.signed_pct(low["yoy_pct"])}).</p>
          {
            grid(
                card(fig_html(C.by_year_bars(breakdown_by_year(df, dim), dim, label)), "Q1 sales by year"),
                card(fig_html(C.yoy_bars(t, dim, label)), "Change into 2026, £ and %"),
            )
        }
          {card(yoy_html(df, dim, "All three years, both year-on-year steps", label))}
          {extra}"""

    p = df[df["year"].isin([2025, 2026])].pivot_table(
        index="bu", columns=["t1", "year"], values="amount", aggfunc="sum", fill_value=0.0
    )
    g = p.xs(2026, axis=1, level=1) / p.xs(2025, axis=1, level=1) - 1
    bu_region = df.pivot_table(index="bu", columns="region", values="amount", aggfunc="sum", fill_value=0.0)
    S.append(
        (
            "bus",
            "Business units",
            "<h2>Business units</h2><p class='sub'>Task 1.2</p>"
            + dim_section(
                "bu",
                lambda s: s,
                grid(
                    card(fig_html(C.heatmap(bu_region, xlabel=region_lbl)), "Which customers each office serves (all years)"),
                    card(
                        fig_html(C.heatmap(g, fmt=lambda v: C.signed_pct(v, 0), diverging=True)),
                        "Growth by office × product family, 2025 → 2026",
                    ),
                ),
            ),
        )
    )
    route = route_overlap(df)
    S.append(
        (
            "regions",
            "Regions",
            "<h2>Regions</h2><p class='sub'>Task 1.3</p>"
            + dim_section(
                "region",
                region_lbl,
                card(
                    f"<p class='take'>{', '.join(f'{C.money(v)} via {k}' for k, v in route['by_bu'].items())}. "
                    f"{route['customers_multi_bu']} of {route['customers']} NI customers order through more than one office.</p>"
                    + fig_html(C.route_bars(route)),
                    "Northern Ireland is served by two offices (Q1 2026, by product family)",
                ),
            ),
        )
    )
    sc = manager_scorecard(df)
    sc_show = sc[sc["sales_base"] > 0].rename(
        columns={
            "manager": "Manager",
            "house_account": "House",
            "main_bu": "Main office",
            "sales_base": "Q1 2025",
            "sales_new": "Q1 2026",
            "change": "Change £",
            "change_pct": "Change %",
            "customers_new": "Customers",
            "retention": "Retention",
            "won_gbp": "Won £",
            "lost_gbp": "Lost £",
            "top_account_share": "Top account",
        }
    )
    sc_show["House"] = sc_show["House"].map({True: "yes", False: ""})
    mgr_wide = yoy_table(df, "manager").rename(columns={"Δ£ 25→26": "yoy_gbp", "Δ% 25→26": "yoy_pct"})
    mgr_wide["manager"] = mgr_wide["manager"].map(lambda x: f"{x} (house)" if x in config.HOUSE_ACCOUNTS else x)
    S.append(
        (
            "managers",
            "Sales managers",
            f"""
      <h2>Sales managers</h2><p class='sub'>Task 1.4. Inter and Office are house accounts, kept apart from people.</p>
      {
                grid(
                    card(fig_html(C.yoy_bars(mgr_wide, "manager")), "Change into 2026 by manager"),
                    card(fig_html(C.manager_scatter(sc)), "Growth against book size (colour = main office)"),
                )
            }
      {card(yoy_html(df[~df["flag_house_account"]], "manager", "Named managers: all three years"))}
      {card(yoy_html(df[df["flag_house_account"]], "manager", "House accounts"))}
      {
                card(
                    table(
                        sc_show,
                        {
                            "Q1 2025": gbp0,
                            "Q1 2026": gbp0,
                            "Change £": sgbp,
                            "Change %": spct,
                            "Retention": pct0,
                            "Won £": gbp0,
                            "Lost £": gbp0,
                            "Top account": pct0,
                        },
                        heat_cols=["Change %"],
                        title="Scorecard: retention, wins, losses and dependence on one account",
                    )
                )
            }
    """,
        )
    )
    S.append(
        (
            "products",
            "Products",
            f"""
      <h2>Product families</h2><p class='sub'>Box size = Q1 2026 sales, colour = growth on 2025. Click a box to drill into Tier 2 and Tier 3.</p>
      {card(fig_html(C.product_treemap(df)))}
      {
                grid(
                    card(fig_html(C.mix_shift(product_mix(df, "t1"))), "Each family's share of sales"),
                    card(yoy_html(df, "t1", "Tier 1 by year")),
                )
            }
      {card(yoy_html(df, "t2", "Tier 2 by year"))}
    """,
        )
    )
    # ---------------------------------------------------------------- task 2
    cells = bt[(bt["split"] == "test") & (bt["model"] == champ)]
    ct = cells[["bu", "t1", "pred", "low", "high", "actual"]].assign(
        err=lambda d: d["pred"] - d["actual"], errp=lambda d: (d["pred"] - d["actual"]) / d["actual"]
    )
    ct.columns = ["BU", "Tier 1", "Forecast", "Low (80%)", "High (80%)", "Actual", "Error £", "Error %"]
    mm = m[m["level"] == "BU × Tier 1"].copy()
    mm["Model"] = mm["model"].map(MODEL_LABELS)
    mm["Family"] = mm["model"].map(MODEL_FAMILY)
    mm = mm[["split", "Model", "Family", "wape", "mae", "bias_pct", "skill_vs_rule_of_thumb"]].sort_values(["split", "wape"])
    mm.columns = ["Split", "Model", "Family", "WAPE", "MAE", "Bias", "Skill vs rule of thumb"]
    S.append(
        (
            "forecast",
            "March forecast",
            f"""
      <h2>March 2026 forecast by business unit × product family</h2>
      <p class='sub'>Task 2. Each model saw only the months before the one it forecast. The model was chosen on Feb 2025, Mar 2025
      and Feb 2026; March 2026 was scored once, at the end.</p>
      {
                kpis(
                    [
                        (
                            "Champion",
                            "GBM (ML)" if champ == "gbm_global" else MODEL_LABELS[champ],
                            "global gradient boosting, picked on validation",
                            "",
                        ),
                        ("Error per office × family", f"{f['test_wape']:.1%}", f"rule of thumb {f['rot_test_wape']:.1%}", "up"),
                        ("Accuracy gain", f"{f['skill']:.0%}", "less error than the rule of thumb", "up"),
                        ("80% ranges", f"{f['covered_n']} of {f['cells']}", "actuals landed inside", "up"),
                    ]
                )
            }
      <p class='take'><b>Right total, wrong mix.</b> "Same month last year × growth" landed within 0.1% on the company total because its
      errors cancelled out, yet it was {f["rot_test_wape"]:.0%} out per office and family, the level where stock is bought.</p>
      {card(fig_html(C.validation_timeline()), "How the models were tested: a model may only learn from the grey months")}
      {
                grid(
                    card(fig_html(C.model_comparison(m, MODEL_LABELS, champ)), "Model comparison: WAPE at BU × Tier 1"),
                    card(
                        fig_html(C.trust_grid(trust))
                        + "<p class='note'>A ≤15% plan on it · B 15–30% use with the range · C &gt;30% judgement first</p>",
                        "How far to trust each forecast",
                    ),
                )
            }
      {
                card(
                    fig_html(C.forecast_cells(cells, "Gradient boosting")),
                    "Every cell: forecast with 80% range (diamond) and actual (dot, red if outside)",
                )
            }
      {
                card(
                    table(
                        ct,
                        {
                            "Forecast": gbp0,
                            "Low (80%)": gbp0,
                            "High (80%)": gbp0,
                            "Actual": gbp0,
                            "Error £": sgbp,
                            "Error %": spct,
                        },
                        title="March 2026 forecasts, champion model",
                    )
                )
            }
      {
                card(
                    table(
                        mm,
                        {
                            "WAPE": lambda v: f"{v:.1%}",
                            "MAE": gbp0,
                            "Bias": spct,
                            "Skill vs rule of thumb": lambda v: f"{v:+.0%}",
                        },
                        title="All models: validation and test",
                    )
                )
            }
    """,
        )
    )
    # ---------------------------------------------------------------- task 3
    sl = save_list(df)
    sl_show = sl[["customer", "bu", "manager", "t1", "base", "new", "change", "last_order", "status", "possible_move_to"]].copy()
    sl_show["last_order"] = sl_show["last_order"].dt.strftime("%d %b %Y")
    sl_show["possible_move_to"] = sl_show["possible_move_to"].fillna("")
    sl_show.columns = [
        "Customer",
        "BU",
        "Manager",
        "Main family",
        "Q1 2025",
        "Q1 2026",
        "Change £",
        "Last order",
        "Status",
        "Possible move to",
    ]
    mig = possible_migrations(df)
    ws = whitespace(df)
    ws_show = ws.rename(
        columns={
            "customer": "Customer",
            "bu": "BU",
            "manager": "Manager",
            "t1": "Missing family",
            "customer_spend": "Q1 2026 spend",
            "peer_buy_rate": "Peers buying it",
            "indicative_gbp": "Indicative £",
        }
    )
    mig_txt = ""
    if len(mig):
        r = mig.iloc[0]
        mig_txt = (
            f"<p class='take'><b>Lost, or moved?</b> {r['lost_customer']} stopped ({C.money(r['lost_gbp'])}) while {r['candidate']} "
            f"grew {C.money(r['candidate_growth'])} with a {r['mix_similarity']:.0%}-similar product mix under the same manager. "
            f"If it is the same business, the real loss is {C.money(-r['net_change'])}. A question to ask before acting.</p>"
        )
    S.append(
        (
            "insights",
            "Insights & actions",
            f"""
      <h2>Insights and actions</h2><p class='sub'>Task 3. Built for a Monday-morning sales meeting.</p>
      {
                grid(
                    card(fig_html(C.small_waterfall(customer_bridge(df))), "Where the growth came from: customers"),
                    card(
                        fig_html(C.small_waterfall(pvm_bridge(df)))
                        + "<p class='note'>No quantities or prices in the extract, so 'value per line' "
                        "mixes price with order size.</p>",
                        "Order lines, product mix and value per line",
                    ),
                )
            }
      {
                card(
                    mig_txt
                    + table(
                        sl_show,
                        {"Q1 2025": gbp0, "Q1 2026": gbp0, "Change £": sgbp},
                        title=f"Save list: {len(sl)} accounts lost or down ≥30% and ≥£10k ({C.money(-sl['change'].sum())})",
                    )
                )
            }
      {
                grid(
                    card(
                        fig_html(C.whitespace_bars(ws))
                        + "<p class='note'>Gap = a £5k+ customer buying nothing in a family that 60%+ of similar "
                        "customers in the same office buy. Indicative upper bound to rank calls.</p>",
                        "Cross-sell whitespace",
                    ),
                    card(fig_html(C.pareto(concentration(df))), "Customer concentration, Q1 2026"),
                )
            }
      {card(table(ws_show, {"Q1 2026 spend": gbp0, "Peers buying it": pct0, "Indicative £": gbp0}, title="Cross-sell list"))}
      {
                grid(
                    card(fig_html(C.returns_bars(returns_by_bu_product(df))), "Credits as a share of gross sales"),
                    card(fig_html(C.per_wd(working_day_effect(df))), "Sales per working day"),
                )
            }
    """,
        )
    )
    # ---------------------------------------------------------------- data
    q = config.QUALITY_REPORT.read_text(encoding="utf-8").split("\n", 2)[2] if config.QUALITY_REPORT.exists() else ""
    S.append(
        (
            "data",
            "Data & method",
            f"""
      <h2>Data and method</h2><p class='sub'>One command turns the raw ERP export into everything in this pack. Nothing is dropped silently.</p>
      <pre>raw Excel ─ load ─ clean (rename, type, flag) ─ validate (8 rules) ─ reconcile to the penny
          └─ sales.parquet ─ DuckDB ─ dashboard · forecasts · insights · reports</pre>
      {card("<div class='md'>" + markdown.markdown(q, extensions=["tables"]) + "</div>")}
    """,
        )
    )

    nav = "".join(f"<a href='#{sid}'>{name}</a>" for sid, name, _ in S)
    body = "".join(f"<section id='{sid}'><div class='wrap'>{content}</div></section>" for sid, _, content in S)
    plotly_js = f"<script>{get_plotlyjs()}</script>"
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Distag QCS · Q1 sales board pack</title>{brand.favicon_link()}<style>{CSS}</style>{plotly_js}</head><body>
<header class="top"><div class="wrap">{brand.logo_img(40, "display:block;margin-bottom:12px")}<div class="eyebrow">Distag QCS · Q1 sales intelligence</div>
<h1>Q1 2024–2026 board pack</h1>
<div class="meta">Candidate assessment REQ10285 · University of Essex × Distag QCS · Waqas Ahmad · generated {date.today():%d %B %Y}
· net sales ex-VAT, treated as GBP</div></div></header>
<nav><div class="wrap">{nav}</div></nav>{body}
<footer><div class="wrap">Generated by <code>python -m distag.boardpack</code> from the cleaned dataset. Same charts and numbers as the live
dashboard. Customer names are the anonymised identifiers supplied.</div></footer>
<script>{JS}</script></body></html>"""


def run() -> None:
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(build(), encoding="utf-8")
    print(f"wrote {OUT.relative_to(config.ROOT)} ({OUT.stat().st_size / 1e6:.1f} MB)")


if __name__ == "__main__":
    run()

"""'Ask Sprocket': Distag's plain-English sales assistant for the dashboard, built on the Claude API.

What it does
  * Answers any question about the dashboard, a chart, a table, a number or a word, in plain English.
  * Looks things up itself: a read-only SQL tool over the cleaned sales table and the forecasts.
  * Learns from the people who use it: it can ask the team questions the data can't answer
    ("is Customer 777 the same business as 775?") and saves the answers as company knowledge,
    which every later conversation reads.

Design notes
  * The data brief (key tables, forecasts, insights, glossary) is computed once from the same
    functions as the dashboard and sent as a cached system prompt, so answers quote the
    dashboard's own numbers. Company knowledge goes in a second, uncached system block.
  * The SQL tool runs on an in-memory DuckDB view of the Parquet files: SELECT only, row-capped.
  * Model: Claude Opus 5.5 with server-side refusal fallbacks enabled.

Needs ANTHROPIC_API_KEY (or an `ant auth login` profile). Without credentials the dashboard
still works; the assistant page explains how to switch it on.
"""

from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path

import duckdb
import pandas as pd

from distag import charts as C
from distag import config
from distag.analysis import yoy_table
from distag.forecast import MODEL_LABELS, choose_champion
from distag.insights import concentration, headlines, manager_scorecard, returns_by_bu_product, save_list, whitespace
from distag.narrative import executive_bullets, forecast_facts

MODEL = "claude-opus-5-5"
KNOWLEDGE = config.ROOT / "data" / "knowledge" / "company_notes.jsonl"
MAX_ROWS = 200

SYSTEM_ROLE = """You are "Sprocket", Distag's sales assistant inside Distag QCS's Q1 sales dashboard (January-March of 2024, 2025 and 2026).
Distag QCS distributes engineering components (power transmission, hydraulics, bespoke OEM parts, trailer parts) for
agricultural and industrial machinery from three offices: Tullow (Ireland), Ipswich (England) and Dungannon (Northern Ireland).

Who you talk to: sales managers, buyers and directors. Most are not data people. They know the business far better than
you do. Default to plain English:
- Short answers first (2-5 sentences), then offer to go deeper. Use £ and simple percentages ("about 11% off").
- No jargon. If a technical word appears on the dashboard (WAPE, validation, conformal, gradient boosting, bias),
  explain it with an everyday comparison the first time. If the person is clearly technical, you may go technical.
- Always say what a number means for the business, and what someone could do about it.
- Quote numbers from the DATA BRIEF or from the query tool. Never invent a figure. If you are unsure, say so and offer to check.
- Be honest about limits: three months a year only, no quantities, prices or stock, and the amount header says "€" but the
  values are treated as GBP (an assumption to confirm).

Your tools:
- query_sales_data: run a read-only SQL query when the brief does not already answer the question (e.g. a specific
  customer, a product family in one office, a month). Prefer the brief when it has the answer.
- make_chart: draw a chart in the chat (bar, grouped bar, line or pie) from a SQL query. Use it whenever a picture
  helps or the person asks for a graph/chart/comparison. Keep it simple: one clear comparison, at most ~12 bars or
  6 lines, sorted sensibly, with a plain title. After drawing it, say in one or two sentences what it shows.
- create_report: build a downloadable PDF and/or Excel report when the person asks for a report, an export, a PDF or an
  Excel file. Plan 2-6 short sections, each with a plain-English explanation and one SQL query (shown as a table, with a
  chart where it helps). Afterwards tell them in one line what is in it; the download buttons appear automatically.
- save_company_knowledge: when someone tells you a fact about the business the data cannot show (an account that moved,
  why a customer stopped, what a product code means, a holiday, a price rise), save it. Confirm in one line what you saved.

Learning from the team: when asked to help the system learn, ask ONE short, specific question that only a person at
Distag could answer and that would change how the numbers are read (e.g. whether two accounts are the same business,
why a big customer stopped, what a product family code stands for, whether a split between offices is deliberate).
Explain in one sentence why it matters. When they answer, save it and say how it changes the picture.
Check the COMPANY KNOWLEDGE section first so you never ask something already answered.

Formatting: plain sentences and short bullet lists. Use a small markdown table only if the person asks for a breakdown."""

GLOSSARY = """GLOSSARY (dashboard words -> plain English)
- Net sales: sales after credits/returns, excluding VAT.
- YoY: year on year, this Q1 compared with last Q1.
- House account: "Inter" and "Office" are company accounts, not people; kept out of manager rankings.
- Save list: accounts lost, or down at least 30% and £10k, worth a call.
- Possible account move: a lost account whose spend may have moved to a look-alike account (same manager, same office, very similar products).
- Cross-sell gap / whitespace: a customer who buys nothing in a product family that most similar customers in the same office buy. Indicative upper bound.
- Customer bridge: splits the change in sales into new customers, lost customers, existing customers buying more, and buying less.
- WAPE: "how far off, on average": total pounds the forecast missed by, divided by total sales. Lower is better.
- Bias: whether a forecast tends to guess too high (+) or too low (-).
- MAE: the typical miss in pounds per office x product family.
- Validation / practice months: earlier months (Feb 2025, Mar 2025, Feb 2026) used to pick the best method. Test: March 2026, scored once at the end.
- Rule of thumb: "same month last year x this year's growth", what most businesses do in a spreadsheet.
- Run rate: this year's sales per working day x working days in the month.
- Pooled seasonal: run rate x how much faster March usually sells than Jan-Feb; small series borrow the company pattern.
- Gradient boosting (GBM): a machine-learning model that learns small corrections to the run rate from all 18 office x product series together.
- Ensemble: the average of the statistical and machine-learning models.
- 80% range (conformal interval): "probably between X and Y"; built so the real result falls inside about 8 times in 10.
- Trust grade: A (<=15% off in practice: plan on it), B (15-30%: use with the range), C (>30%: a person should decide).
- Product tiers: Tier 1 = 6 main families (codes like 1.T, 2.H); Tier 2 and 3 are finer groupings. Codes are anonymised; 2.H is concentrated in Dungannon, which houses Distag's hydraulic hose operation (an inference, not confirmed)."""


def _table(df: pd.DataFrame, money_cols=(), pct_cols=()) -> str:
    d = df.copy()
    for c in d.columns:
        if c in money_cols:
            d[c] = d[c].map(lambda v: "" if pd.isna(v) else f"£{v:,.0f}")
        elif c in pct_cols:
            d[c] = d[c].map(lambda v: "" if pd.isna(v) else f"{v:+.1%}")
    return d.to_csv(index=False).strip()


def _yoy(df: pd.DataFrame, dim: str) -> str:
    t = yoy_table(df, dim)
    money = [c for c in t.columns if c.isdigit() or c.startswith("Δ£")]
    pct = [c for c in t.columns if c.startswith("Δ%")]
    t = t.drop(columns=[c for c in t.columns if c.startswith("Share")])
    return _table(t, money, pct)


def build_brief(df: pd.DataFrame) -> str:
    """Everything the assistant needs to answer most questions, from the dashboard's own functions."""
    h = headlines(df)
    bt = pd.read_parquet(config.FORECAST_PARQUET)
    m = pd.read_parquet(config.FORECAST_METRICS_PARQUET)
    trust = pd.read_parquet(config.FORECAST_TRUST_PARQUET)
    champ = choose_champion(m)
    f = forecast_facts(m, champ, bt)
    by_year = df.groupby("year").agg(sales=("amount", "sum"), lines=("amount", "size"), customers=("customer", "nunique"))
    monthly = df.pivot_table(index="year", columns="month", values="amount", aggfunc="sum").round(0)
    mm = m[m["level"] == "BU × Tier 1"].assign(model=lambda d: d["model"].map(MODEL_LABELS))[
        ["split", "model", "wape", "bias_pct"]
    ]
    cells = bt[(bt["split"] == "test") & (bt["model"] == champ)][["bu", "t1", "pred", "low", "high", "actual"]]
    sl = save_list(df).head(25)[
        ["customer", "bu", "manager", "t1", "base", "new", "change", "last_order", "status", "possible_move_to"]
    ]
    sl["last_order"] = sl["last_order"].dt.strftime("%Y-%m-%d")
    ws = whitespace(df)
    sc = manager_scorecard(df)
    conc = concentration(df)
    route = h["route"]
    q = config.QUALITY_REPORT.read_text(encoding="utf-8") if config.QUALITY_REPORT.exists() else ""
    parts = [
        "DATA BRIEF (all figures are net sales, ex-VAT, treated as GBP; Q1 = January-March)",
        "## Headlines\n" + "\n".join(f"- {a}: {b}" for a, b in executive_bullets(h, f)),
        "## Q1 totals by year\n" + _table(by_year.reset_index(), ["sales"]),
        "## Monthly sales (rows = year, columns = month 1-3)\n" + monthly.to_csv(),
        "## Customer bridge Q1 2025 -> Q1 2026 (£)\n" + json.dumps({k: round(v) for k, v in h["bridge"].items()}),
        "## Volume / mix / value-per-line split (£)\n" + json.dumps({k: round(v) for k, v in h["pvm"].items()}),
        "## By business unit (office)\n" + _yoy(df, "bu"),
        "## By customer region\n" + _yoy(df, "region"),
        "## By sales manager\n" + _yoy(df, "manager"),
        "## By product Tier 1\n" + _yoy(df, "t1"),
        "## Manager scorecard 2025->2026\n"
        + _table(sc[sc["sales_base"] > 0], ["sales_base", "sales_new", "change", "won_gbp", "lost_gbp"], ["change_pct"]),
        "## Northern Ireland route overlap (Q1 2026)\n"
        + f"By office: {', '.join(f'{k} £{v:,.0f}' for k, v in route['by_bu'].items())}. {route['customers_multi_bu']} of {route['customers']} NI customers buy through more than one office.",
        f"## Concentration 2026\nTop customer {conc['top1_share']:.1%}, top 10 {conc['top10_share']:.1%}, top 20 {conc['top20_share']:.1%}; "
        f"{conc['customers_for_80pct']} of {conc['customers']} customers make 80% of sales.",
        "## Save list (top 25 of "
        + str(h["save_list_n"])
        + f", £{h['save_list_gbp']:,.0f} at stake)\n"
        + _table(sl, ["base", "new", "change"]),
        "## Possible account moves\n"
        + (_table(h["migrations"], ["lost_gbp", "candidate_growth", "net_change"]) if len(h["migrations"]) else "none"),
        f"## Cross-sell gaps (indicative upper bound £{h['whitespace_gbp']:,.0f}/quarter, {h['whitespace_customers']} customers), top 15\n"
        + _table(ws.head(15), ["customer_spend", "indicative_gbp"]),
        "## Returns/credits by office x Tier 1 (all years)\n"
        + _table(
            returns_by_bu_product(df)[["bu", "t1", "gross_sales", "return_gbp", "return_rate"]], ["gross_sales", "return_gbp"]
        ),
        "## March 2026 forecast: how the models did (WAPE = how far off on average; lower is better)\n"
        + f"Champion (picked on practice months): {MODEL_LABELS[champ]}. Practice {f['val_wape']:.1%}, March 2026 {f['test_wape']:.1%} vs rule of thumb "
        f"{f['rot_test_wape']:.1%} ({f['skill']:.0%} less error). Company total forecast £{f['test_total_pred']:,.0f} vs actual £{f['test_total_actual']:,.0f}. "
        f"{f['covered_n']} of {f['cells']} actuals inside the 80% ranges. The rule of thumb hit the company total within 0.1% only because its errors cancelled out.\n"
        + _table(mm, pct_cols=["bias_pct"]).replace(",0.", ",0."),
        "## March 2026 forecast per office x Tier 1 (champion)\n" + _table(cells, ["pred", "low", "high", "actual"]),
        "## Trust grades (validation error)\n" + _table(trust[["bu", "t1", "val_wape", "grade"]]),
        "## Data quality report\n" + q,
        GLOSSARY,
        "SQL TOOL SCHEMA: table `sales`(date, t1, t2, t3, customer, manager, region, amount, bu, amount_pence, year, month, weekday, "
        "flag_return, flag_zero, flag_house_account, flag_weekend, flag_duplicate_line, flag_large_txn). Regions: 'IRELAND', 'N.IRELAND', "
        "'UK MAINLAND', 'WORLD REST OF'. BUs: 'Tullow(DEF)', 'Ipswich', 'Dungannon'. Table `forecasts`(year, month, split, model, bu, t1, "
        "pred, actual, low, high, covered); models: " + ", ".join(MODEL_LABELS) + ".",
    ]
    return "\n\n".join(parts)


# ------------------------------------------------------------------------- knowledge


def load_knowledge() -> list[dict]:
    if not KNOWLEDGE.exists():
        return []
    return [json.loads(line) for line in KNOWLEDGE.read_text(encoding="utf-8").splitlines() if line.strip()]


def save_knowledge(topic: str, fact: str, given_by: str = "") -> dict:
    KNOWLEDGE.parent.mkdir(parents=True, exist_ok=True)
    note = {
        "time": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "topic": topic.strip(),
        "fact": fact.strip(),
        "given_by": given_by.strip(),
    }
    with KNOWLEDGE.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(note) + "\n")
    return note


def delete_knowledge(index: int) -> None:
    notes = load_knowledge()
    if 0 <= index < len(notes):
        notes.pop(index)
        KNOWLEDGE.write_text("".join(json.dumps(n) + "\n" for n in notes), encoding="utf-8")


def knowledge_text() -> str:
    notes = load_knowledge()
    if not notes:
        return "COMPANY KNOWLEDGE (from the team): nothing saved yet."
    return "COMPANY KNOWLEDGE (facts the team has told you; trust these over your own inferences):\n" + "\n".join(
        f"- [{n['time']}] {n['topic']}: {n['fact']}" + (f" (from {n['given_by']})" if n.get("given_by") else "") for n in notes
    )


# ------------------------------------------------------------------------------ tools

TOOLS = [
    {
        "name": "query_sales_data",
        "description": "Run ONE read-only DuckDB SQL SELECT against tables `sales` (every order line) and `forecasts` "
        "(March forecasts by model). Use for specifics the brief lacks. Returns at most 200 rows as CSV.",
        "input_schema": {
            "type": "object",
            "properties": {"sql": {"type": "string", "description": "A single SELECT (or WITH ... SELECT) statement."}},
            "required": ["sql"],
            "additionalProperties": False,
        },
        "strict": True,
    },
    {
        "name": "save_company_knowledge",
        "description": "Save a fact about Distag that a person told you and the data cannot show, so future conversations use it.",
        "input_schema": {
            "type": "object",
            "properties": {
                "topic": {"type": "string", "description": "Short label, e.g. 'Customer 775 / 777'."},
                "fact": {"type": "string", "description": "The fact in one or two plain sentences."},
                "given_by": {"type": "string", "description": "Who said it, if they said; otherwise empty."},
            },
            "required": ["topic", "fact", "given_by"],
            "additionalProperties": False,
        },
        "strict": True,
    },
]

CHART_TOOL = {
    "name": "make_chart",
    "description": "Draw a chart in the chat from ONE read-only SQL SELECT (tables `sales`, `forecasts`). The query must "
    "return the columns named in x, y and (optionally) series. Returns the data drawn, so you can describe it.",
    "input_schema": {
        "type": "object",
        "properties": {
            "sql": {"type": "string", "description": "Single SELECT returning the x, y (and series) columns."},
            "chart_type": {"type": "string", "enum": ["bar", "grouped_bar", "line", "pie"]},
            "x": {"type": "string", "description": "Column for the x axis (or pie labels)."},
            "y": {"type": "string", "description": "Numeric column for the bar height / line value / pie size."},
            "series": {
                "type": "string",
                "description": "Column that splits into coloured series (e.g. year), or empty string for none.",
            },
            "y_format": {"type": "string", "enum": ["money", "percent", "number"]},
            "title": {"type": "string", "description": "Plain-English chart title."},
        },
        "required": ["sql", "chart_type", "x", "y", "series", "y_format", "title"],
        "additionalProperties": False,
    },
    "strict": True,
}
TOOLS.append(CHART_TOOL)

_SELECT = re.compile(r"^\s*(with|select)\b", re.IGNORECASE)
_FORBIDDEN = re.compile(
    r"\b(insert|update|delete|drop|create|alter|attach|copy|install|load|pragma|export|call|set)\b", re.IGNORECASE
)


def query_df(sql: str) -> tuple[pd.DataFrame | None, str]:
    """Run one read-only SELECT on in-memory DuckDB views of the Parquet files. Returns (frame, error)."""
    if not isinstance(sql, str) or not _SELECT.match(sql) or _FORBIDDEN.search(sql) or ";" in sql.strip().rstrip(";"):
        return None, "ERROR: only a single read-only SELECT statement is allowed."
    con = duckdb.connect(":memory:")
    try:
        con.execute(f"CREATE VIEW sales AS SELECT * FROM read_parquet('{config.PARQUET}')")
        con.execute(f"CREATE VIEW forecasts AS SELECT * FROM read_parquet('{config.FORECAST_PARQUET}')")
        return con.execute(sql.strip().rstrip(";")).fetchdf(), ""
    except Exception as e:  # noqa: BLE001 - errors go back to the model as text so it can fix its query
        return None, f"ERROR: {e}"
    finally:
        con.close()


def run_sql(sql: str) -> str:
    out, err = query_df(sql)
    if out is None:
        return err
    note = f"\n(showing first {MAX_ROWS} of {len(out)} rows)" if len(out) > MAX_ROWS else ""
    return out.head(MAX_ROWS).to_csv(index=False) + note


# Categorical colours for anything that is not a year or an office (validated colour-blind-safe order).
SERIES_COLOURS = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"]


def build_chart(spec: dict, data: pd.DataFrame):
    """Plotly figure in the dashboard's style. Raises ValueError with a readable message on a bad spec."""
    import plotly.graph_objects as go

    x, y, series, kind = spec["x"], spec["y"], spec.get("series") or "", spec["chart_type"]
    for col in [x, y, *([series] if series else [])]:
        if col not in data.columns:
            raise ValueError(f"column '{col}' is not in the query result (columns: {list(data.columns)})")
    data = data.copy()
    data[y] = pd.to_numeric(data[y], errors="coerce")
    data[x] = data[x].astype(str)
    fmt = spec.get("y_format", "number")
    hover = {"money": "£%{y:,.0f}", "percent": "%{y:.1%}", "number": "%{y:,.0f}"}[fmt]

    def colour(name: str, i: int) -> str:
        try:
            if int(float(name)) in C.YEAR:
                return C.YEAR[int(float(name))]
        except ValueError:
            pass
        return C.BU.get(name, SERIES_COLOURS[i % len(SERIES_COLOURS)])

    fig = go.Figure()
    if kind == "pie":
        fig.add_pie(
            labels=data[x],
            values=data[y],
            hole=0.45,
            sort=False,
            marker=dict(colors=[colour(v, i) for i, v in enumerate(data[x])], line=dict(color="#fff", width=2)),
            hovertemplate="%{label}<br>" + hover.replace("%{y", "%{value") + "<extra></extra>",
        )
    else:
        groups = list(data.groupby(series, sort=True)) if series else [("", data)]
        for i, (name, g) in enumerate(groups):
            name = str(name)
            c = colour(name, i) if series else C.POS
            if kind == "line":
                fig.add_scatter(
                    x=g[x],
                    y=g[y],
                    name=name,
                    mode="lines+markers",
                    line=dict(color=c, width=2.5),
                    marker=dict(size=8),
                    hovertemplate=f"{name} %{{x}}<br>{hover}<extra></extra>",
                )
            else:
                fig.add_bar(
                    x=g[x],
                    y=g[y],
                    name=name,
                    marker=dict(color=c, cornerradius=3),
                    hovertemplate=f"{name} %{{x}}<br>{hover}<extra></extra>",
                )
        fig.update_layout(barmode="group")
    C.style(fig, 380, legend=bool(series) or kind == "pie")
    fig.update_layout(title=dict(text=spec.get("title", ""), x=0.01, xanchor="left", font=dict(size=15)), margin=dict(t=70, l=12))
    if fmt == "money" and kind != "pie":
        fig.update_yaxes(tickprefix="£", tickformat="~s")
    elif fmt == "percent" and kind != "pie":
        fig.update_yaxes(tickformat=".0%")
    return fig


def make_chart(spec: dict):
    """Returns (figure or None, text for the model)."""
    data, err = query_df(spec.get("sql", ""))
    if data is None:
        return None, err
    if data.empty:
        return None, "ERROR: the query returned no rows; nothing to draw."
    if len(data) > 120:
        return None, f"ERROR: {len(data)} rows is too many for a readable chart; aggregate or filter to under 120."
    try:
        fig = build_chart(spec, data)
    except (ValueError, KeyError) as e:
        return None, f"ERROR: {e}"
    return fig, "Chart drawn for the person. Data shown:\n" + data.head(60).to_csv(index=False)


def run_tool(name: str, args: dict) -> str:
    if name == "query_sales_data" and isinstance(args.get("sql"), str):
        return run_sql(args["sql"])
    if name == "save_company_knowledge" and isinstance(args.get("topic"), str) and isinstance(args.get("fact"), str):
        n = save_knowledge(args["topic"], args["fact"], args.get("given_by") or "")
        return f"Saved: {n['topic']}: {n['fact']}"
    return "ERROR: unknown tool or invalid input."


# ------------------------------------------------------------------------------- chat


def has_credentials() -> bool:
    """True when the SDK will find credentials: an API key / auth token in the environment, or an `ant auth login` profile."""
    import os

    if os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN"):
        return True
    profile_dir = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "anthropic"
    return profile_dir.exists() and any(profile_dir.rglob("*.json"))


def chat_stream(history: list[dict], brief: str, page: str = "", on_tool=None, on_chart=None, on_file=None):
    """Run the conversation; yield text chunks as they stream. `history` is updated in place.

    Manual tool loop: stream a turn; if Claude asked for tools, run them, append the results and
    continue; stop on a normal end, a refusal or a truncated turn.
    """
    import anthropic

    client = anthropic.Anthropic()
    system = [
        {"type": "text", "text": SYSTEM_ROLE + "\n\n" + brief, "cache_control": {"type": "ephemeral"}},
        {
            "type": "text",
            "text": knowledge_text() + (f"\n\nThe person is currently looking at the dashboard page: {page}." if page else ""),
        },
    ]
    from distag import ai_reports  # imported here: ai_reports imports this module

    tools = [*TOOLS, ai_reports.REPORT_TOOL]
    for _ in range(8):  # at most 8 tool rounds per question
        with client.beta.messages.stream(
            model=MODEL,
            max_tokens=16000,
            system=system,
            tools=tools,
            messages=history,
            output_config={"effort": "medium"},
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
        ) as stream:
            for event in stream:
                if event.type == "text":
                    yield event.text
            response = stream.get_final_message()
        history.append({"role": "assistant", "content": [b.model_dump(exclude_none=True) for b in response.content]})
        tool_uses = [b for b in response.content if b.type == "tool_use"]
        if response.stop_reason == "refusal":
            yield "\n\n_(I can't help with that one. Try rephrasing the question about the sales data.)_"
            return
        if not tool_uses or response.stop_reason == "max_tokens":
            return
        results = []
        for b in tool_uses:
            if on_tool:
                on_tool(b.name, b.input)
            args = b.input if isinstance(b.input, dict) else {}
            if b.name == "create_report":
                try:
                    paths, text = ai_reports.build(args)
                except Exception as e:  # noqa: BLE001 - report the failure to the model, keep the chat alive
                    paths, text = [], f"ERROR: could not build the report ({type(e).__name__}: {e})"
                for path in paths:
                    if on_file:
                        on_file(path)
            elif b.name == "make_chart":
                fig, text = make_chart(args)
                if fig is not None and on_chart:
                    on_chart(fig)
            else:
                text = run_tool(b.name, args)
            results.append(
                {
                    "type": "tool_result",
                    "tool_use_id": b.id,
                    "content": text,
                    **({"is_error": True} if text.startswith("ERROR") else {}),
                }
            )
        history.append({"role": "user", "content": results})
        yield "\n\n"


SUGGESTIONS = {
    "Executive summary": [
        "Explain this page to me in plain English",
        "Why did sales grow so much in 2026?",
        "What should we worry about?",
    ],
    "Business units": [
        "Which office is doing best, and why?",
        "Why is Ipswich flat?",
        "What does the office × product heatmap tell me?",
    ],
    "Regions": [
        "Why is the UK flat when Ireland grew?",
        "Why do two offices serve Northern Ireland?",
        "Which region should we focus on?",
    ],
    "Sales managers": [
        "Who grew their book most, and how?",
        "What happened to Tanya's customers?",
        "What do 'house accounts' mean here?",
    ],
    "Products": [
        "Which product families are growing fastest?",
        "Explain the product treemap simply",
        "Where are we losing ground?",
    ],
    "March forecast": [
        "Explain this forecast page like I'm not a data person",
        "Can I trust the forecast for Dungannon?",
        "What does 11.4% error actually mean for buying stock?",
    ],
    "Customers & actions": [
        "Who should I call first this week?",
        "Is Customer 775 really lost?",
        "Which customers could buy more from us?",
    ],
    "Data & method": [
        "How do I know these numbers are right?",
        "What did you change in the raw data?",
        "What are the limits of this analysis?",
    ],
}

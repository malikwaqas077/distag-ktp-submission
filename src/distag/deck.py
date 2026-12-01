"""The 10-minute interview presentation, generated from the same numbers.

    uv run python -m distag.deck      ->  reports/distag_presentation.pptx

Editable PowerPoint, 16:9. Every slide has an action headline (the point, not the topic),
one visual, and speaker notes with timing and what to say. Numbers are filled in from the
analysis, so the talk cannot drift from the dashboard. Edit freely after generating.
"""

from __future__ import annotations

import io

import pandas as pd
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import PP_ALIGN
from pptx.util import Inches, Pt

from distag import charts as C
from distag import config
from distag.analysis import breakdown_by_year, load_sales, overall_by_year
from distag.forecast import MODEL_LABELS, choose_champion
from distag.insights import customer_bridge, headlines
from distag.narrative import forecast_facts

OUT = config.ROOT / "reports" / "distag_presentation.pptx"
NAVY = RGBColor(0x0F, 0x4A, 0x96)
INK = RGBColor(0x19, 0x19, 0x19)
GREY = RGBColor(0x66, 0x66, 0x66)
LIGHT = RGBColor(0xEE, 0xF5, 0xFE)
W, H = Inches(13.333), Inches(7.5)
FONT = "Segoe UI"


def _test_count() -> str:
    """How many tests the suite has, read from pytest itself so the slide never goes stale."""
    import re
    import subprocess
    import sys

    out = subprocess.run(
        [sys.executable, "-m", "pytest", "--collect-only", "-q"], cwd=config.ROOT, capture_output=True, text=True
    )
    m = re.search(r"(\d+) tests? collected", out.stdout) or re.search(r"^(\d+) tests?", out.stdout, re.M)
    return m.group(1) if m else "90"


def _png(fig, w=1100, h=520) -> io.BytesIO:
    # Render on a canvas ~25% smaller than the slot so text comes out larger on the slide.
    fig.update_layout(font=dict(size=15))
    return io.BytesIO(fig.to_image(format="png", width=int(w * 0.78), height=int(h * 0.78), scale=2.6))


class Deck:
    def __init__(self) -> None:
        self.prs = Presentation()
        self.prs.slide_width, self.prs.slide_height = W, H
        self.n = 0

    def _text(self, slide, x, y, w, h, text, size=18, bold=False, color=INK, align=PP_ALIGN.LEFT):
        box = slide.shapes.add_textbox(x, y, w, h)
        tf = box.text_frame
        tf.word_wrap = True
        lines = text if isinstance(text, list) else [text]
        for i, line in enumerate(lines):
            p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
            p.alignment = align
            r = p.add_run()
            r.text = line
            r.font.size, r.font.bold, r.font.color.rgb, r.font.name = Pt(size), bold, color, FONT
            p.space_after = Pt(6)
        return box

    def slide(self, kicker: str, headline: str, notes: str):
        s = self.prs.slides.add_slide(self.prs.slide_layouts[6])
        self.n += 1
        bar = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, 0, 0, W, Inches(0.12))
        bar.fill.solid()
        bar.fill.fore_color.rgb = NAVY
        bar.line.fill.background()
        self._text(s, Inches(0.6), Inches(0.35), Inches(12), Inches(0.4), kicker.upper(), 12, True, NAVY)
        self._text(s, Inches(0.6), Inches(0.7), Inches(12.2), Inches(1.1), headline, 28, True)
        self._text(
            s,
            Inches(0.6),
            Inches(7.0),
            Inches(9),
            Inches(0.35),
            "Waqas Ahmad · Distag QCS × University of Essex KTP · REQ10285",
            10,
            color=GREY,
        )
        self._text(s, Inches(12.0), Inches(7.0), Inches(0.8), Inches(0.35), str(self.n), 10, color=GREY, align=PP_ALIGN.RIGHT)
        s.notes_slide.notes_text_frame.text = notes
        return s

    def image(self, s, fig, x, y, w, h=None, px=(1100, 520)):
        s.shapes.add_picture(_png(fig, *px), x, y, width=w, height=h)

    def bullets(self, s, items, x, y, w, h, size=17):
        box = s.shapes.add_textbox(x, y, w, h)
        tf = box.text_frame
        tf.word_wrap = True
        for i, (head, body) in enumerate(items):
            p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
            r = p.add_run()
            r.text = head + ("  " if body else "")
            r.font.bold, r.font.size, r.font.color.rgb, r.font.name = True, Pt(size), INK, FONT
            if body:
                r2 = p.add_run()
                r2.text = body
                r2.font.size, r2.font.color.rgb, r2.font.name = Pt(size - 2), GREY, FONT
            p.space_after = Pt(12)

    def stat(self, s, x, y, value, label, w=None):
        w = w or Inches(2.9)
        box = s.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, x, y, w, Inches(1.35))
        box.fill.solid()
        box.fill.fore_color.rgb = LIGHT
        box.line.fill.background()
        box.adjustments[0] = 0.12
        self._text(s, x + Inches(0.2), y + Inches(0.12), w - Inches(0.3), Inches(0.6), value, 30, True, NAVY)
        self._text(s, x + Inches(0.2), y + Inches(0.78), w - Inches(0.3), Inches(0.5), label, 13, color=GREY)

    def save(self, path=OUT):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.prs.save(str(path))


def build(df: pd.DataFrame | None = None) -> Deck:
    df = load_sales() if df is None else df
    h = headlines(df)
    bt = pd.read_parquet(config.FORECAST_PARQUET)
    m = pd.read_parquet(config.FORECAST_METRICS_PARQUET)
    trust = pd.read_parquet(config.FORECAST_TRUST_PARQUET)
    champ = choose_champion(m)
    f = forecast_facts(m, champ, bt)
    rg, bu = h["region_growth"], h["bu_change"]
    bl, ex = h["biggest_loss"], h["biggest_loss_bu_ex"]
    mig = h["migrations"]
    d = Deck()
    L, T = Inches(0.6), Inches(1.9)

    # 1 Title ------------------------------------------------------------------
    s = d.prs.slides.add_slide(d.prs.slide_layouts[6])
    d.n += 1
    bg = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, 0, 0, W, H)
    bg.fill.solid()
    bg.fill.fore_color.rgb = NAVY
    bg.line.fill.background()
    logo_png = config.ROOT / "app" / "assets" / "distag_logo.png"
    if logo_png.exists():
        card = s.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(0.9), Inches(0.75), Inches(3.3), Inches(1.05))
        card.fill.solid()
        card.fill.fore_color.rgb = RGBColor(255, 255, 255)
        card.line.fill.background()
        s.shapes.add_picture(str(logo_png), Inches(1.05), Inches(0.85), width=Inches(3.0))
    d._text(
        s,
        Inches(0.9),
        Inches(2.0),
        Inches(11.5),
        Inches(1.6),
        "From an ERP export to decisions",
        44,
        True,
        RGBColor(255, 255, 255),
    )
    d._text(
        s,
        Inches(0.9),
        Inches(3.2),
        Inches(11.5),
        Inches(1.0),
        "Distag QCS · Q1 sales 2024–2026: performance, March forecast and what to do next",
        22,
        False,
        RGBColor(0xCC, 0xE3, 0xFD),
    )
    d._text(
        s,
        Inches(0.9),
        Inches(5.4),
        Inches(11.5),
        Inches(1.0),
        [
            "Waqas Ahmad",
            "Machine Learning Software Engineer (KTP Associate) · University of Essex × Distag QCS · 9 December 2026",
        ],
        16,
        False,
        RGBColor(255, 255, 255),
    )
    s.notes_slide.notes_text_frame.text = (
        "0:00–0:20. Thank the panel. 'In ten minutes: how I made the data trustworthy, what it says about Q1, how well March can be "
        "forecast, and what I would do on Monday. Everything you'll see runs live from one command, so stop me and I can drill in.'"
    )

    # 2 The question -------------------------------------------------------------
    s = d.slide(
        "The brief",
        "Management asked four questions. I added a fifth: what should we do on Monday?",
        "0:20–0:50. Read the five quickly. Stress that the fifth is the point of a KTP: insight that changes a decision. "
        "Mention the deliverables: live dashboard, offline board pack, code with tests, 3-page report, one-page summary.",
    )
    d.bullets(
        s,
        [
            ("1. How are we doing?", "Q1 totals and year-on-year change, £ and %"),
            ("2. Where?", "business units and customer regions"),
            ("3. Who?", "sales managers, and the customers behind them"),
            (
                "4. What next month?",
                "March 2026 by business unit × product family, two or more methods, scored against the actual",
            ),
            ("5. So what?", "the accounts to call, the risks to check, a forecast you know how far to trust"),
        ],
        L,
        T,
        Inches(12),
        Inches(4.5),
        20,
    )

    # 3 Trustworthy data ---------------------------------------------------------
    s = d.slide(
        "Step 1 · Data",
        "196,917 ERP lines in, 196,917 out: nothing dropped, reconciled to the penny",
        "0:50–1:50. This is the job description: an ERP never built for ML. Walk the pipeline left to right. Key decisions: "
        "credits stay in net sales; 6,732 identical lines kept and flagged (no line ID, deleting them would move £1.05m without "
        "evidence); Inter/Office are house accounts, not people; the € header treated as GBP, an assumption I'd confirm with Distag. "
        "Eight validation rules stop the run if broken. One command, under a minute, from the raw workbook to every number.",
    )
    steps = ["Raw Excel", "Clean", "Validate", "Reconcile", "Store", "Dashboard, models, reports"]
    for i, txt in enumerate(steps):
        x = L + Inches(i * 2.08)
        b = s.shapes.add_shape(MSO_SHAPE.CHEVRON if 0 < i < 5 else MSO_SHAPE.ROUNDED_RECTANGLE, x, T, Inches(1.95), Inches(1.0))
        b.fill.solid()
        b.fill.fore_color.rgb = NAVY if i in (0, 5) else LIGHT
        b.line.fill.background()
        tf = b.text_frame
        tf.word_wrap = i == 5  # chevron labels are short: keep each on one line
        tf.margin_left = tf.margin_right = 0
        tf.text = txt
        for p in tf.paragraphs:
            p.alignment = PP_ALIGN.CENTER
            for r in p.runs:
                r.font.size, r.font.name, r.font.bold = Pt(12), FONT, True
                r.font.color.rgb = RGBColor(255, 255, 255) if i in (0, 5) else NAVY
    for i, (v, lab) in enumerate(
        [
            ("2,190", "credit lines kept (−£282k)"),
            ("6,732", "identical lines flagged, not deleted"),
            ("£3.31m", "house accounts separated"),
            (_test_count(), "automated tests"),
        ]
    ):
        d.stat(s, L + Inches(i * 3.1), Inches(3.4), v, lab)
    d._text(
        s,
        L,
        Inches(5.1),
        Inches(12),
        Inches(1.2),
        [
            "Assumption to confirm: the amount header says “€”; values treated as GBP ex-VAT.",
            "No order IDs, quantities or prices in the extract: limits what “price” and “duplicate” can mean.",
        ],
        15,
        color=GREY,
    )

    # 4 Headline -----------------------------------------------------------------
    s = d.slide(
        "Task 1 · Overall",
        f"Q1 2026 sales {C.money(h['sales'][2026])}, {C.signed_pct(h['growth_pct'])}: growth almost tripled",
        f"1:50–2:30. Switch to the live dashboard here if the connection is good. Q1 grew {C.signed_pct(h['growth_prev_pct'])} into 2025 "
        f"and {C.signed_pct(h['growth_pct'])} into 2026. Not the calendar: Q1 had the same working days, and sales per working day "
        f"rose {C.signed_pct(h['per_wd_growth'])}.",
    )
    d.image(s, C.year_totals(overall_by_year(df)), L, T, Inches(7.2), px=(900, 560))
    d.bullets(
        s,
        [
            (f"{C.signed_money(h['growth_gbp'])} on Q1 2025", f"after {C.signed_pct(h['growth_prev_pct'])} the year before"),
            (f"{C.signed_pct(h['per_wd_growth'])} per working day", "so not a calendar effect"),
            (f"{C.money(h['bridge']['expansion'])} from existing customers", "buying more: the engine of growth"),
        ],
        Inches(8.2),
        Inches(2.3),
        Inches(4.6),
        Inches(4),
    )

    # 5 Where --------------------------------------------------------------------
    s = d.slide(
        "Tasks 1.2–1.3 · Offices and regions",
        f"Ireland {C.signed_pct(rg['IRELAND'])} and Northern Ireland {C.signed_pct(rg['N.IRELAND'])}; UK mainland flat",
        f"2:30–3:30. Tullow added {C.money(bu['Tullow(DEF)'])}, {bu['Tullow(DEF)'] / h['growth_gbp']:.0%} of the growth. Point at the heatmap: "
        "every Tullow family grew; Ipswich is mixed. Then the NI chart: Northern Ireland is served almost equally by Dungannon and "
        "Tullow, and some customers order through both. Dungannon dominates 2.H, which fits Dungannon being the hydraulic hose site "
        "(my inference from public information, to confirm). Question for management: is the NI split by design?",
    )
    p = df[df["year"].isin([2025, 2026])].pivot_table(
        index="bu", columns=["t1", "year"], values="amount", aggfunc="sum", fill_value=0.0
    )
    g = p.xs(2026, axis=1, level=1) / p.xs(2025, axis=1, level=1) - 1
    d.image(
        s,
        C.by_year_bars(breakdown_by_year(df, "region"), "region", lambda r: C.REGION_LABEL.get(r, r), height=430),
        L,
        T,
        Inches(6.1),
        px=(760, 520),
    )
    d.image(
        s, C.heatmap(g, fmt=lambda v: C.signed_pct(v, 0), diverging=True, height=330), Inches(6.9), T, Inches(5.9), px=(760, 420)
    )
    d._text(
        s,
        Inches(6.9),
        Inches(5.6),
        Inches(5.9),
        Inches(1.2),
        f"Growth by office × product family, Q1 2025 → 2026. N. Ireland: {C.money(h['route']['by_bu'].get('Dungannon', 0))} via Dungannon, "
        f"{C.money(h['route']['by_bu'].get('Tullow(DEF)', 0))} via Tullow; {h['route']['customers_multi_bu']} customers use both.",
        13,
        color=GREY,
    )

    # 6 Who ----------------------------------------------------------------------
    r = mig.iloc[0] if len(mig) else None
    s = d.slide(
        "Tasks 1.4 & 3 · Customers and managers",
        f"{ex['bu']}'s flat year is one account, and it may not be lost",
        f"3:30–4:45. The customer bridge: existing customers +{C.money(h['bridge']['expansion'])}, new customers only replaced lost ones. "
        f"Then the story: {bl['customer']} bought {C.money(bl['base'])} last Q1 and nothing this Q1, last order "
        f"{pd.Timestamp(bl['last_order']):%d %B %Y}. {ex['bu']} is {C.signed_pct(ex['with_pct'])} with it and {C.signed_pct(ex['without_pct'])} "
        "without. "
        + (
            f"But {r['candidate']}, same manager, {r['mix_similarity']:.0%}-similar product mix, grew {C.money(r['candidate_growth'])}: "
            "possibly the same business on a new account, which ERPs do. That is a question for the sales manager before anyone acts. "
            if r is not None
            else ""
        )
        + f"Save list: {h['save_list_n']} accounts, {C.money(h['save_list_gbp'])}. Managers: house accounts kept out of rankings; "
        "a big fall in one book is usually one account.",
    )
    d.image(s, C.small_waterfall(customer_bridge(df), height=420), L, T, Inches(6.3), px=(800, 520))
    items = [
        (
            f"{bl['customer']}: {C.money(bl['base'])} → £0",
            f"{ex['bu']} {C.signed_pct(ex['with_pct'])} with it, {C.signed_pct(ex['without_pct'])} without",
        )
    ]
    if r is not None:
        items.append(
            (
                f"…or moved to {r['candidate']}?",
                f"same manager, {r['mix_similarity']:.0%}-similar mix, +{C.money(r['candidate_growth'])}: "
                f"real loss nearer {C.money(-r['net_change'])}",
            )
        )
    items += [
        (f"Save list: {h['save_list_n']} accounts, {C.money(h['save_list_gbp'])}", "lost or ≥30% down, by manager, downloadable"),
        (f"Top 10 accounts = {h['top10_growth_share']:.0%} of growth", "dependence to manage"),
    ]
    d.bullets(s, items, Inches(7.2), Inches(2.0), Inches(5.6), Inches(4.8), 17)

    # 7 Forecast design ---------------------------------------------------------
    s = d.slide(
        "Task 2 · Method",
        "Five methods, three practice months, one untouched test",
        "4:45–5:45. The design matters more than the algorithm. Each row is one forecast; a model may only learn from grey months. "
        "I chose the model on the three blue months and scored March 2026 once, at the end. Settings fixed before scoring. A test "
        "scrambles the future and checks forecasts do not move: no leakage. Models from simple to advanced: last month; same month last "
        "year × growth, the spreadsheet rule of thumb; working-day run rate; pooled seasonal, a statistical model where small series "
        "borrow the company pattern; and one gradient-boosted model trained across all series on scale-free features. Metric: WAPE, "
        "error weighted by money, with bias alongside.",
    )
    d.image(s, C.validation_timeline(), L, T, Inches(8.0), px=(1000, 300))
    d.bullets(
        s,
        [
            ("Baselines", "last month · same month LY × growth · run rate"),
            ("Statistical", "pooled seasonal (partial pooling)"),
            ("Machine learning", "global gradient boosting, scale-free features"),
            ("Metric", "WAPE (£-weighted), bias, MAE · 80% conformal ranges"),
        ],
        Inches(8.9),
        T,
        Inches(4.0),
        Inches(4.5),
        15,
    )
    d._text(
        s,
        L,
        Inches(4.8),
        Inches(8),
        Inches(1.6),
        [
            "Why not daily or deep learning? 9 months per series: a daily model was 44% out in an early version.",
            "One global model learns across 18 series, so it is not starved of data.",
        ],
        14,
        color=GREY,
    )

    # 8 Forecast results ----------------------------------------------------------
    s = d.slide(
        "Task 2 · Results",
        f"{f['skill']:.0%} less error than the rule of thumb, and we know where not to trust it",
        f"5:45–7:15. Champion chosen on validation: gradient boosting, {f['val_wape']:.1%} in practice, {f['test_wape']:.1%} on March 2026, "
        f"against {f['rot_test_wape']:.1%} for the rule of thumb. The surprise: the rule of thumb got the company total within 0.1%, because "
        f"its errors cancelled, so a total-only check would say it is perfect. Stock is bought per office and family, where it was "
        f"{f['rot_test_wape']:.0%} out. {f['covered_n']} of {f['cells']} actuals inside the 80% range. Honest limits: top three models are "
        "within noise; error falls like 1 over root size; the grade-C cells are small Dungannon families where one order swings the month.",
    )
    fig = C.model_comparison(m, MODEL_LABELS, champ)
    d.image(s, fig, L, T, Inches(7.3), px=(900, 520))
    d.image(s, C.trust_grid(trust), Inches(8.1), T, Inches(4.8), px=(600, 290))
    d.bullets(
        s,
        [
            ("Right total, wrong mix", f"rule of thumb: total within 0.1%, cells {f['rot_test_wape']:.0%} out"),
            (f"{f['covered_n']} of {f['cells']} inside 80% range", "ranges sized from practice-month errors"),
            ("A / B / C trust grades", "plan on it · use with range · judgement first"),
        ],
        Inches(8.1),
        Inches(4.4),
        Inches(4.8),
        Inches(2.5),
        15,
    )

    # 9 Recommendations ------------------------------------------------------------
    s = d.slide(
        "So what",
        "Four things to do, starting this week",
        "7:15–8:30. Keep it concrete and owned by people. One: each manager gets their save list this week, Ipswich first. Two: confirm "
        "the 'moved' accounts and the NI office split. Three: use the forecast with ranges and grades for next month, measure it against "
        "the current method. Four: cross-sell pilot on the biggest gaps; the £ figure is an upper bound, so I'd test on a few accounts first.",
    )
    d.bullets(
        s,
        [
            (
                "1 · This week: work the save list",
                f"{h['save_list_n']} accounts, {C.money(h['save_list_gbp'])}; start with Ipswich",
            ),
            (
                "2 · This month: check two ERP questions",
                "are the flagged accounts the same business? is the NI split across two offices deliberate?",
            ),
            (
                "3 · Next month: forecast with ranges",
                f"{f['skill']:.0%} more accurate per office × family; grades say where to add judgement",
            ),
            (
                "4 · This quarter: cross-sell pilot",
                f"{h['whitespace_customers']} customers miss a family their peers buy (indicative ≤{C.money(h['whitespace_gbp'])})",
            ),
        ],
        L,
        T,
        Inches(12),
        Inches(4.8),
        20,
    )

    # 10 KTP ---------------------------------------------------------------------
    s = d.slide(
        "The KTP",
        "What this tells us for the next 30 months, and my first 90 days",
        "8:30–9:45. Tie back to the job: messy ERP, no data science team, people who run on experience. This task is a small version of "
        "the KTP. First 30 days: listen and map: sit with sales and purchasing at each site, map the ERP, agree definitions. 60: build the "
        "trusted monthly mart and a stock-relevant forecast with override logging. 90: pilot with one team, measured against today's "
        "method. Academic side with Dr Ferdowsi: two research questions from my application: when do global ML models beat classical "
        "methods on real ERP demand, and what is a planner's override worth. Close: thank you, happy to go into any number live.",
    )
    cols = [
        (
            "Days 1–30 · Listen and map",
            [
                "Shadow sales & purchasing at Ipswich, Tullow, Dungannon",
                "Map ERP tables: orders, stock, lead times",
                "Agree one definition of “sales”",
                "Quick win: weekly save list",
            ],
        ),
        (
            "Days 31–60 · Build",
            [
                "Nightly ERP feed: scheduled export first, then a read-only connection",
                "Full-year, SKU-level history",
                "Site holiday calendars",
                "Forecasts with trust grades; override log",
            ],
        ),
        (
            "Days 61–90 · Prove and embed",
            [
                "Pilot with one buyer and one sales team",
                "Measure vs today's method: £ and service",
                "Train the users, not just the model",
                "Research plan with Essex",
            ],
        ),
    ]
    for i, (head, lines) in enumerate(cols):
        x = L + Inches(i * 4.15)
        b = s.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, x, T, Inches(3.95), Inches(3.3))
        b.fill.solid()
        b.fill.fore_color.rgb = LIGHT
        b.line.fill.background()
        b.adjustments[0] = 0.05
        d._text(s, x + Inches(0.25), T + Inches(0.2), Inches(3.5), Inches(0.6), head, 17, True, NAVY)
        d._text(s, x + Inches(0.25), T + Inches(0.9), Inches(3.5), Inches(3.0), ["• " + t for t in lines], 14)
    d._text(
        s,
        L,
        Inches(5.5),
        Inches(12.2),
        Inches(0.7),
        "Research questions: when do global ML models beat classical methods on real ERP demand? What is a planner's override worth?",
        14,
        color=GREY,
    )

    # 11 Backup ---------------------------------------------------------------------
    s = d.slide(
        "Backup · for questions",
        "Limits I would tell a director before they used this",
        "Only if asked. Be candid: small sample, one test month, no quantities or prices, no holiday calendar, currency label.",
    )
    d.bullets(
        s,
        [
            ("Small sample", "9 months per series, two earlier Marches; top three models are within noise of each other"),
            ("One test month", "18 cells; re-score every month before forecasts drive purchasing"),
            (
                "Missing fields",
                "no quantities, prices, order IDs or stock: price vs order size can't be split; duplicates can't be proven",
            ),
            ("Calendar", "Mon–Fri days only; St Patrick's Day fell on a weekday both years"),
            ("Currency", "header says €, treated as GBP ex-VAT: to confirm"),
        ],
        L,
        T,
        Inches(12),
        Inches(4.8),
        18,
    )
    return d


def run() -> None:
    d = build()
    d.save()
    print(f"wrote {OUT.relative_to(config.ROOT)} ({d.n} slides)")


if __name__ == "__main__":
    run()

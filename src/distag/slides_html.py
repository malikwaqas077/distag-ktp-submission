"""The interview presentation as one HTML file (the PowerPoint's twin).

    uv run python -m distag.slides_html     ->  reports/distag_presentation.html

Open it in any browser, or in Claude. Keys: ← → (or click) to move, N = speaker notes and
timer, F = full screen. Charts are live Plotly figures (hover works); Plotly is loaded
from a CDN so the file stays small. Every number comes from the same analysis as the
dashboard and the report.
"""

from __future__ import annotations

import html
import json

import pandas as pd

from distag import brand, config
from distag import charts as C
from distag.analysis import breakdown_by_year, load_sales, overall_by_year
from distag.forecast import MODEL_LABELS, choose_champion
from distag.insights import customer_bridge, headlines
from distag.narrative import forecast_facts

OUT = config.ROOT / "reports" / "distag_presentation.html"
PLOTLY_CDN = "https://cdnjs.cloudflare.com/ajax/libs/plotly.js/3.3.0/plotly.min.js"
NAVY = C.YEAR[2026]


def _fig(fig, height: int) -> str:
    fig.update_layout(
        height=height, autosize=True, font=dict(size=15), paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)"
    )
    spec = json.loads(fig.to_json())
    return f"<div class='chart' data-fig='{html.escape(json.dumps(spec), quote=True)}' style='height:{height}px'></div>"


def _bul(items) -> str:
    return (
        "<ul class='bul'>" + "".join(f"<li><b>{a}</b>{(' <span>' + b + '</span>') if b else ''}</li>" for a, b in items) + "</ul>"
    )


def _stat(v, lab) -> str:
    return f"<div class='stat'><div class='v'>{v}</div><div class='l'>{lab}</div></div>"


def build() -> str:
    df = load_sales()
    h = headlines(df)
    bt = pd.read_parquet(config.FORECAST_PARQUET)
    m = pd.read_parquet(config.FORECAST_METRICS_PARQUET)
    trust = pd.read_parquet(config.FORECAST_TRUST_PARQUET)
    champ = choose_champion(m)
    f = forecast_facts(m, champ, bt)
    rg, bu = h["region_growth"], h["bu_change"]
    bl, ex, route = h["biggest_loss"], h["biggest_loss_bu_ex"], h["route"]
    mig = h["migrations"]
    r = mig.iloc[0] if len(mig) else None
    p = df[df["year"].isin([2025, 2026])].pivot_table(
        index="bu", columns=["t1", "year"], values="amount", aggfunc="sum", fill_value=0.0
    )
    growth_grid = p.xs(2026, axis=1, level=1) / p.xs(2025, axis=1, level=1) - 1

    S = []  # (kicker, headline, body_html, notes, time)

    S.append(
        (
            "title",
            "",
            "",
            (
                "Thank the panel. 'In ten minutes: how I made the data trustworthy, what it says about Q1, how well March can be "
                "forecast, and what I would do on Monday. Everything you'll see runs live from one command, so stop me any time.'"
            ),
            "0:00–0:20",
        )
    )

    S.append(
        (
            "The brief",
            "Management asked four questions. I added a fifth: what should we do on Monday?",
            _bul(
                [
                    ("1. How are we doing?", "Q1 totals and year-on-year change, £ and %"),
                    ("2. Where?", "business units and customer regions"),
                    ("3. Who?", "sales managers, and the customers behind them"),
                    ("4. What next month?", "March 2026 by business unit × product family, scored against the actual"),
                    ("5. So what?", "the accounts to call, the risks to check, a forecast you know how far to trust"),
                ]
            ),
            "Read the five quickly. The fifth is the point of a KTP: insight that changes a decision.",
            "0:20–0:50",
        )
    )

    pipe = "".join(
        f"<div class='step{' dark' if i in (0, 5) else ''}'>{s}</div>"
        for i, s in enumerate(
            [
                "Raw Excel",
                "Clean &amp; flag",
                "Validate (8 rules)",
                "Reconcile to the penny",
                "Parquet + DuckDB",
                "Dashboard · models · reports",
            ]
        )
    )
    S.append(
        (
            "Step 1 · Data",
            "196,917 ERP lines in, 196,917 out: nothing dropped, reconciled to the penny",
            f"<div class='pipe'>{pipe}</div><div class='stats'>"
            + _stat("2,190", "credit lines kept (−£282k)")
            + _stat("6,732", "identical lines flagged, not deleted")
            + _stat("£3.31m", "house accounts separated")
            + _stat("90", "automated tests")
            + "</div>"
            "<p class='muted'>Assumption to confirm: the amount header says “€”; values treated as GBP ex-VAT. "
            "No order IDs, quantities or prices in the extract.</p>",
            "This is the job description: an ERP never built for ML. Decisions: credits stay in net sales; identical lines kept and "
            "flagged (no line ID, deleting them would move £1.05m without evidence); Inter/Office are house accounts; € header treated "
            "as GBP, to confirm. Eight rules stop the run if broken. One command, under a minute, raw file to every number.",
            "0:50–1:50",
        )
    )

    S.append(
        (
            "Task 1 · Overall",
            f"Q1 2026 sales {C.money(h['sales'][2026])}, {C.signed_pct(h['growth_pct'])}: growth almost tripled",
            "<div class='two'><div>"
            + _fig(C.year_totals(overall_by_year(df)), 430)
            + "</div><div>"
            + _bul(
                [
                    (
                        f"{C.signed_money(h['growth_gbp'])} on Q1 2025",
                        f"after {C.signed_pct(h['growth_prev_pct'])} the year before",
                    ),
                    (f"{C.signed_pct(h['per_wd_growth'])} per working day", "so not a calendar effect"),
                    (f"{C.money(h['bridge']['expansion'])} from existing customers", "buying more: the engine of growth"),
                ]
            )
            + "</div></div>",
            f"Switch to the live dashboard here if Teams is stable. Growth {C.signed_pct(h['growth_prev_pct'])} into 2025, "
            f"{C.signed_pct(h['growth_pct'])} into 2026. Same working days in Q1, sales per working day up {C.signed_pct(h['per_wd_growth'])}.",
            "1:50–2:30",
        )
    )

    S.append(
        (
            "Tasks 1.2–1.3 · Offices and regions",
            f"Ireland {C.signed_pct(rg['IRELAND'])} and Northern Ireland {C.signed_pct(rg['N.IRELAND'])}; UK mainland flat",
            "<div class='two'><div>"
            + _fig(C.by_year_bars(breakdown_by_year(df, "region"), "region", lambda x: C.REGION_LABEL.get(x, x), height=420), 420)
            + "</div><div>"
            + _fig(C.heatmap(growth_grid, fmt=lambda v: C.signed_pct(v, 0), diverging=True, height=330), 330)
            + f"<p class='muted'>Growth by office × product family, 2025 → 2026. Northern Ireland: {C.money(route['by_bu'].get('Dungannon', 0))} "
            f"via Dungannon, {C.money(route['by_bu'].get('Tullow(DEF)', 0))} via Tullow; {route['customers_multi_bu']} customers use both.</p></div></div>",
            f"Tullow added {C.money(bu['Tullow(DEF)'])}, {bu['Tullow(DEF)'] / h['growth_gbp']:.0%} of the growth. Heatmap: every Tullow family grew; "
            "Ipswich mixed. Northern Ireland served almost equally by two offices. Dungannon dominates 2.H, which fits it being the hydraulic "
            "hose site (my inference). Question: is the NI split by design?",
            "2:30–3:30",
        )
    )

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
        (f"Save list: {h['save_list_n']} accounts, {C.money(h['save_list_gbp'])}", "lost or ≥30% down, by manager"),
        (f"Top 10 accounts = {h['top10_growth_share']:.0%} of growth", "dependence to manage"),
    ]
    S.append(
        (
            "Tasks 1.4 & 3 · Customers",
            f"{ex['bu']}'s flat year is one account, and it may not be lost",
            "<div class='two'><div>"
            + _fig(C.small_waterfall(customer_bridge(df), height=430), 430)
            + "</div><div>"
            + _bul(items)
            + "</div></div>",
            f"Existing customers +{C.money(h['bridge']['expansion'])}; new customers only replaced lost ones. {bl['customer']} bought "
            f"{C.money(bl['base'])} last Q1, nothing this Q1, last order {pd.Timestamp(bl['last_order']):%d %B %Y}. "
            + (
                "A look-alike account under the same manager grew: possibly the same business on a new account. A question before acting. "
                if r is not None
                else ""
            )
            + "House accounts kept out of manager rankings.",
            "3:30–4:45",
        )
    )

    S.append(
        (
            "Task 2 · Method",
            "Five methods, three practice months, one untouched test",
            _fig(C.validation_timeline(), 300)
            + "<div class='two'><div>"
            + _bul(
                [
                    ("Baselines", "last month · same month last year × growth · run rate"),
                    ("Statistical", "pooled seasonal (partial pooling)"),
                ]
            )
            + "</div><div>"
            + _bul(
                [
                    ("Machine learning", "one global gradient-boosting model, scale-free features"),
                    ("Metric", "WAPE (£-weighted), bias, MAE · 80% conformal ranges"),
                ]
            )
            + "</div></div>",
            "The design matters more than the algorithm. A model may only learn from grey months. Chosen on the three blue months, "
            "March 2026 scored once. Settings fixed before scoring; a test scrambles the future and checks nothing moves. Why not deep "
            "learning: 9 months per series; one global model learns across 18 series instead.",
            "4:45–5:45",
        )
    )

    S.append(
        (
            "Task 2 · Results",
            f"{f['skill']:.0%} less error than the rule of thumb, and we know where not to trust it",
            "<div class='two'><div>"
            + _fig(C.model_comparison(m, MODEL_LABELS, champ), 440)
            + "</div><div>"
            + _fig(C.trust_grid(trust), 250)
            + _bul(
                [
                    ("Right total, wrong mix", f"rule of thumb: total within 0.1%, cells {f['rot_test_wape']:.0%} out"),
                    (f"{f['covered_n']} of {f['cells']} inside the 80% range", "ranges sized from practice-month errors"),
                    ("A / B / C trust grades", "plan on it · use with range · judgement first"),
                ]
            )
            + "</div></div>",
            f"Champion chosen on validation: gradient boosting, {f['val_wape']:.1%} in practice, {f['test_wape']:.1%} on March 2026 vs "
            f"{f['rot_test_wape']:.1%} for the rule of thumb. The rule of thumb got the total within 0.1% because its errors cancelled; per office "
            "and family, where stock is bought, it was 21% out. Honest limit: the top three models are within noise; the solid result is "
            "beating the rule of thumb.",
            "5:45–7:15",
        )
    )

    S.append(
        (
            "So what",
            "Four things to do, starting this week",
            _bul(
                [
                    (
                        "1 · This week: work the save list",
                        f"{h['save_list_n']} accounts, {C.money(h['save_list_gbp'])}; start with Ipswich",
                    ),
                    (
                        "2 · This month: two ERP questions",
                        "are the flagged accounts the same business? is the NI split across two offices deliberate?",
                    ),
                    (
                        "3 · Next month: forecast with ranges",
                        f"{f['skill']:.0%} more accurate per office × family; grades show where to add judgement",
                    ),
                    (
                        "4 · This quarter: cross-sell pilot",
                        f"{h['whitespace_customers']} customers miss a family their peers buy (indicative ≤{C.money(h['whitespace_gbp'])})",
                    ),
                ]
            ),
            "Keep it concrete and owned by people. The cross-sell £ is an upper bound: test on a few accounts first.",
            "7:15–8:30",
        )
    )

    cols = [
        (
            "Days 1–30 · Listen and map",
            [
                "Shadow sales &amp; purchasing at Ipswich, Tullow, Dungannon",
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
    S.append(
        (
            "The KTP",
            "What this tells us for the next 30 months, and my first 90 days",
            "<div class='three'>"
            + "".join(f"<div class='col'><h3>{t}</h3><ul>{''.join(f'<li>{x}</li>' for x in li)}</ul></div>" for t, li in cols)
            + "</div><p class='muted'>Research questions: when do global ML models beat classical methods on real ERP demand? "
            "What is a planner's override worth?</p>",
            "Tie back to the job: messy ERP, no data science team, people who run on experience. This task is a small version of the "
            "KTP. Academic side with Dr Ferdowsi: the two research questions. Close: thank you, happy to go into any number live.",
            "8:30–9:45",
        )
    )

    S.append(
        (
            "Backup · for questions",
            "Limits I would tell a director before they used this",
            _bul(
                [
                    ("Small sample", "9 months per series, two earlier Marches; top three models within noise"),
                    ("One test month", "18 cells; re-score every month before forecasts drive purchasing"),
                    ("Missing fields", "no quantities, prices, order IDs or stock"),
                    ("Calendar", "Mon–Fri only; St Patrick's Day fell on a weekday both years"),
                    ("Currency", "header says €, treated as GBP ex-VAT: to confirm"),
                ]
            ),
            "Only if asked. Be candid.",
            "Q&amp;A",
        )
    )

    slides = []
    for i, (kick, head, body, notes, t) in enumerate(S):
        if kick == "title":
            inner = (
                "<div class='titleslide'><div class='logocard'>"
                + brand.logo_img(54)
                + "</div><h1>From an ERP export to decisions</h1>"
                "<p class='lead'>Distag QCS · Q1 sales 2024–2026: performance, March forecast and what to do next</p>"
                "<p class='who'>Waqas Ahmad<br>Machine Learning Software Engineer (KTP Associate) · University of Essex × Distag QCS · "
                "9 December 2026</p></div>"
            )
        else:
            inner = f"<div class='kick'>{kick}</div><h2>{head}</h2><div class='body'>{body}</div>"
        slides.append(
            f"<section class='slide{' dark' if kick == 'title' else ''}' data-notes='{html.escape(notes, quote=True)}' "
            f"data-time='{t}'>{inner}<footer>Waqas Ahmad · Distag QCS × University of Essex KTP · REQ10285<span>{i + 1} / {len(S)}</span></footer></section>"
        )

    return (
        TEMPLATE.replace("{{SLIDES}}", "\n".join(slides))
        .replace("{{CDN}}", PLOTLY_CDN)
        .replace("{{NAVY}}", NAVY)
        .replace("{{FONT}}", C.FONT)
        .replace("{{FAVICON}}", brand.favicon_link())
    )


TEMPLATE = """<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Distag QCS · Waqas Ahmad · presentation</title>{{FAVICON}}
<script src="{{CDN}}"></script>
<style>
:root { --navy:{{NAVY}}; --ink:#191919; --ink2:#666; --light:#eef5fe; }
* { box-sizing:border-box; }
html,body { margin:0; height:100%; background:#1d2330; font-family:{{FONT}}; color:var(--ink); overflow:hidden; }
#stage { position:absolute; left:50%; top:50%; width:1280px; height:720px; transform-origin:center center; }
.slide { position:absolute; inset:0; background:#fff; padding:34px 56px 50px; display:none; border-top:10px solid var(--navy);
         box-shadow:0 20px 60px rgba(0,0,0,.35); }
.slide.on { display:block; }
.slide.dark { background:var(--navy); color:#fff; border-top:none; }
.kick { font-size:14px; font-weight:800; letter-spacing:.14em; text-transform:uppercase; color:var(--navy); }
h2 { font-size:34px; line-height:1.15; margin:8px 0 22px; letter-spacing:-.02em; }
.titleslide { padding-top:90px; } .logocard { display:inline-block; background:#fff; border-radius:12px; padding:14px 22px; margin-bottom:40px; } .titleslide h1 { font-size:60px; margin:0 0 18px; letter-spacing:-.02em; }
.lead { font-size:26px; color:#cce3fd; margin:0; } .who { font-size:18px; margin-top:90px; line-height:1.6; }
.bul { list-style:none; padding:0; margin:0; } .bul li { margin:0 0 18px; font-size:22px; line-height:1.35; }
.bul li span { color:var(--ink2); font-size:19px; display:block; }
.two { display:grid; grid-template-columns:1.15fr 1fr; gap:34px; align-items:start; }
.three { display:grid; grid-template-columns:repeat(3,1fr); gap:20px; }
.col { background:var(--light); border-radius:14px; padding:20px 22px; min-height:330px; }
.col h3 { color:var(--navy); margin:0 0 12px; font-size:21px; } .col li { font-size:17px; margin-bottom:10px; }
.pipe { display:flex; gap:8px; margin:6px 0 34px; }
.step { flex:1; background:var(--light); color:var(--navy); font-weight:800; font-size:16px; padding:22px 12px; text-align:center;
        clip-path:polygon(0 0, 90% 0, 100% 50%, 90% 100%, 0 100%, 10% 50%); }
.step.dark { background:var(--navy); color:#fff; clip-path:none; border-radius:12px; }
.stats { display:grid; grid-template-columns:repeat(4,1fr); gap:16px; margin-bottom:26px; }
.stat { background:var(--light); border-radius:14px; padding:18px 20px; } .stat .v { font-size:40px; font-weight:800; color:var(--navy); }
.stat .l { color:var(--ink2); font-size:16px; }
.muted { color:var(--ink2); font-size:17px; }
footer { position:absolute; left:56px; right:56px; bottom:16px; font-size:12px; color:#888; display:flex; justify-content:space-between; }
.dark footer { color:#9fc1ee; }
#notes { position:fixed; right:0; top:0; bottom:0; width:380px; background:#fff; padding:20px 22px; display:none; overflow:auto;
         box-shadow:-10px 0 40px rgba(0,0,0,.3); font-size:16px; line-height:1.5; z-index:10; }
#notes.on { display:block; } #notes .t { font-weight:800; color:var(--navy); } #clock { font-size:30px; font-weight:800; margin:6px 0 14px; }
#help { position:fixed; left:14px; bottom:10px; color:#9aa4b5; font-size:12px; }
#bar { position:fixed; left:0; top:0; height:4px; background:#84b9f3; transition:width .2s; z-index:11; }
#nojs { display:none; }
</style></head><body>
<div id="bar"></div>
<div id="stage">{{SLIDES}}</div>
<div id="notes"><div>Speaker notes · <span class="t" id="ntime"></span></div><div id="clock">0:00</div><div id="ntext"></div>
<p style="color:#888;font-size:13px">Timer starts on first key press. R resets it.</p></div>
<div id="help">← → move · N notes &amp; timer · F full screen</div>
<script>
var slides = Array.from(document.querySelectorAll('.slide')), i = 0, t0 = null;
function fit() { var s = Math.min(innerWidth / 1340, innerHeight / 760);
  document.getElementById('stage').style.transform = 'translate(-50%,-50%) scale(' + s + ')'; }
function draw(sl) { if (!window.Plotly) return; sl.querySelectorAll('.chart').forEach(function (d) {
  if (d.dataset.done) { Plotly.Plots.resize(d); return; }
  var f = JSON.parse(d.dataset.fig); f.layout.height = d.clientHeight; delete f.layout.width;
  Plotly.newPlot(d, f.data, f.layout, {displayModeBar:false, responsive:true}); d.dataset.done = 1; }); }
function show(n) { i = Math.max(0, Math.min(slides.length - 1, n)); slides.forEach(function (s, k) { s.classList.toggle('on', k === i); });
  draw(slides[i]); document.getElementById('ntext').textContent = slides[i].dataset.notes;
  document.getElementById('ntime').textContent = slides[i].dataset.time;
  document.getElementById('bar').style.width = ((i + 1) / slides.length * 100) + '%'; location.hash = i + 1; }
function tick() { if (t0) { var s = Math.floor((Date.now() - t0) / 1000);
  document.getElementById('clock').textContent = Math.floor(s / 60) + ':' + String(s % 60).padStart(2, '0'); } }
document.addEventListener('keydown', function (e) { if (!t0) t0 = Date.now();
  if (['ArrowRight','PageDown',' '].includes(e.key)) show(i + 1);
  if (['ArrowLeft','PageUp'].includes(e.key)) show(i - 1);
  if (e.key === 'n' || e.key === 'N') document.getElementById('notes').classList.toggle('on');
  if (e.key === 'r' || e.key === 'R') t0 = Date.now();
  if (e.key === 'f' || e.key === 'F') { document.fullscreenElement ? document.exitFullscreen() : document.documentElement.requestFullscreen(); } });
document.getElementById('stage').addEventListener('click', function (e) { if (!t0) t0 = Date.now(); show(e.clientX > innerWidth / 3 ? i + 1 : i - 1); });
addEventListener('resize', fit); setInterval(tick, 500); fit();
show((parseInt(location.hash.slice(1)) || 1) - 1);
</script></body></html>"""


def run() -> None:
    OUT.write_text(build(), encoding="utf-8")
    print(f"wrote {OUT.relative_to(config.ROOT)} ({OUT.stat().st_size / 1e3:.0f} kB)")


if __name__ == "__main__":
    run()

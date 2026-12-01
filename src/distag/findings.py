"""'Findings to review': the system looks through the history and asks people to verify what it found.

Two sources, one review loop:
  * Detected by code: deterministic checks on the cleaned data, so every finding rests on real numbers.
      - business: possible account moves, big lost or falling accounts, big growers, the NI office split
      - data quality: identical lines, the currency label, £0 lines, customers split across offices,
        manager changes, the anonymised product-family codes
  * Suggested by AI: on request, Claude explores the data with read-only SQL and proposes new things
    to check (`ai_suggest`). Labelled as AI suggestions until a person confirms them.

A person answers each finding (Correct / Not right / Explain), with their name. The answer is saved
to the review log and to company knowledge, so the chat assistant and later findings use it.
"""

from __future__ import annotations

import json
from datetime import datetime

import pandas as pd

from distag import assistant as A
from distag import config
from distag.charts import money
from distag.insights import possible_migrations, route_overlap, top_movers

REVIEWS = config.ROOT / "data" / "knowledge" / "finding_reviews.jsonl"
AI_FINDINGS = config.ROOT / "data" / "knowledge" / "ai_findings.jsonl"


def _f(fid, kind, title, evidence, question, choices):
    return {"id": fid, "kind": kind, "title": title, "evidence": evidence, "question": question, "choices": choices}


def detect(df: pd.DataFrame) -> list[dict]:
    """Findings that need a person, computed from the data. Stable ids so answers stick."""
    out = []
    # --- business ---------------------------------------------------------------
    mig = possible_migrations(df)
    for r in mig.itertuples():
        out.append(
            _f(
                f"move-{r.lost_customer}-{r.candidate}".replace(" ", ""),
                "business",
                f"Did {r.lost_customer} move to {r.candidate}?",
                f"{r.lost_customer} bought {money(r.lost_gbp)} in Q1 2025 and nothing in Q1 2026. In the same period {r.candidate}, "
                f"same manager ({r.manager}) and office ({r.bu}), grew {money(r.candidate_growth)} buying a {r.mix_similarity:.0%}-similar product mix.",
                f"Is {r.candidate} the same business as {r.lost_customer} (new account, rename, takeover)?",
                ["Yes, same business", "No, different customers", "Partly (some business moved)"],
            )
        )
    moved = set(mig["lost_customer"]) if len(mig) else set()
    movers = top_movers(df, n=10)
    down = movers[(movers["direction"] == "down") & (~movers["customer"].isin(moved))].head(3)
    for r in down.itertuples():
        status = "stopped ordering" if r.new <= 0 else f"fell to {money(r.new)}"
        out.append(
            _f(
                f"drop-{r.customer}".replace(" ", ""),
                "business",
                f"Why did {r.customer} drop?",
                f"{r.customer} ({r.bu}, managed by {r.manager}) bought {money(r.base)} in Q1 2025 and {status} in Q1 2026 "
                f"({money(r.change)}). Last order: {pd.Timestamp(r.last_order):%d %b %Y}.",
                f"What happened with {r.customer}?",
                [
                    "Lost to a competitor",
                    "Their business slowed down",
                    "Moved to another account / office",
                    "Timing only, orders will come back",
                ],
            )
        )
    up = movers[movers["direction"] == "up"].head(1)
    for r in up.itertuples():
        out.append(
            _f(
                f"growth-{r.customer}".replace(" ", ""),
                "business",
                f"Is {r.customer}'s growth here to stay?",
                f"{r.customer} ({r.bu}, {r.manager}) grew from {money(r.base)} to {money(r.new)} (+{money(r.change)}), the biggest increase of any customer.",
                "Is this a lasting change, or a one-off project or stock build?",
                ["Lasting (new contract / more lines)", "One-off project or stock build", "Not sure"],
            )
        )
    route = route_overlap(df)
    if route["customers_multi_bu"]:
        parts = ", ".join(f"{money(v)} via {k}" for k, v in route["by_bu"].items())
        out.append(
            _f(
                "route-NI",
                "business",
                "Is the Northern Ireland split between offices deliberate?",
                f"In Q1 2026 Northern Ireland customers bought {parts}. {route['customers_multi_bu']} of {route['customers']} NI customers "
                "order through more than one office.",
                "Why do NI customers order through both Dungannon and Tullow?",
                [
                    "By design (different product ranges)",
                    "Historic, nobody has tidied it up",
                    "Customer's choice (price / stock)",
                ],
            )
        )
    # --- data quality -------------------------------------------------------------
    keys = ["date", "customer", "t3", "amount", "bu", "manager"]
    dup = df[df.duplicated(keys, keep=False)].groupby(keys).size().sort_values(ascending=False)
    if len(dup):
        (d, cust, t3, amt, _bu, _mgr), n = dup.index[0], int(dup.iloc[0])
        out.append(
            _f(
                "data-duplicates",
                "data",
                "Are identical order lines real, or double imports?",
                f"{int(df['flag_duplicate_line'].sum()):,} lines are identical to another on every field "
                f"({money(df.loc[df['flag_duplicate_line'], 'amount'].sum())}). The biggest case: {cust} has the same £{amt:.2f} line for "
                f"product {t3} {n} times on {pd.Timestamp(d):%d %b %Y}. They are kept for now, because the export has no order-line number.",
                "Can the same line appear many times on one order in your ERP, or does this look like a double import?",
                [
                    "Real: we key each item as its own line",
                    "Double import: they should be removed",
                    "Sometimes, depends on the office",
                ],
            )
        )
    out.append(
        _f(
            "data-currency",
            "data",
            "Pounds or euros?",
            "The amount column in the ERP export is headed 'Customer Sales: Amt (VAT Exc) (€)', yet every office is reported together. "
            "The dashboard treats all amounts as pounds, excluding VAT.",
            "Are the amounts in pounds, in euros, or in each office's own currency (Tullow in euros, Ipswich and Dungannon in pounds)?",
            ["All pounds", "All euros", "Each office's own currency"],
        )
    )
    zero = df[df["flag_zero"]]
    if len(zero):
        out.append(
            _f(
                "data-zero-lines",
                "data",
                "What are the £0 order lines?",
                f"{len(zero):,} lines have a value of exactly £0, spread across all three offices, mostly in families 1.T and 2.H.",
                "What does a £0 line mean in your ERP?",
                ["Free replacement / warranty", "Sample or promotion", "Keying error", "Something else"],
            )
        )
    nbu = df.groupby("customer")["bu"].nunique()
    multi = nbu[nbu > 1].index
    if len(multi):
        big = df[df["customer"].isin(multi)].groupby("customer")["amount"].sum().nlargest(1)
        cust = big.index[0]
        offices = ", ".join(sorted(df.loc[df["customer"] == cust, "bu"].unique()))
        out.append(
            _f(
                "data-multi-office",
                "data",
                "One customer, several offices: one account or many?",
                f"{len(multi)} customers order through more than one office. The largest is {cust} ({money(big.iloc[0])} over three years) "
                f"via {offices}.",
                f"Should {cust}'s orders across offices be treated as one customer relationship?",
                ["Yes, one customer", "No, separate sites / buyers", "One customer, but each office manages its own part"],
            )
        )
    mgr = df.groupby(["customer", "year"])["manager"].agg(lambda s: s.mode()[0]).unstack()
    if {2025, 2026} <= set(mgr.columns):
        changed = mgr.dropna(subset=[2025, 2026])
        changed = changed[changed[2025] != changed[2026]]
        if len(changed):
            ex = ", ".join(f"{c} ({r[2025]} → {r[2026]})" for c, r in changed.head(3).iterrows())
            out.append(
                _f(
                    "data-manager-change",
                    "data",
                    "Customers that changed sales manager",
                    f"{len(changed)} customers changed main sales manager between Q1 2025 and Q1 2026: {ex}.",
                    "Were these planned handovers? Should their sales count towards the old or the new manager?",
                    ["Planned handover: credit the new manager", "Credit the original manager", "Data error"],
                )
            )
    out.append(
        _f(
            "data-tier-names",
            "data",
            "What are the six product families?",
            "Product families are coded 1.T, 2.H, 3.B, 4.P, 5.A, 6.O in the export. 2.H is concentrated in Dungannon, which houses "
            "Distag's hydraulic hose operation, so 2.H may be hydraulics (an inference).",
            "What are the names of the six Tier-1 families? (e.g. 2.H = Hydraulics?)",
            [],
        )
    )
    return out


# ------------------------------------------------------------------- reviews


def load_reviews() -> dict[str, dict]:
    if not REVIEWS.exists():
        return {}
    out = {}
    for line in REVIEWS.read_text(encoding="utf-8").splitlines():
        if line.strip():
            r = json.loads(line)
            out[r["id"]] = r  # latest answer wins
    return out


def review(finding: dict, verdict: str, note: str, by: str) -> dict:
    """Record a person's answer and add it to company knowledge for the assistant."""
    REVIEWS.parent.mkdir(parents=True, exist_ok=True)
    r = {
        "id": finding["id"],
        "time": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "verdict": verdict.strip(),
        "note": note.strip(),
        "by": by.strip(),
        "title": finding["title"],
    }
    with REVIEWS.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(r) + "\n")
    fact = " ".join(x for x in [finding["question"], "Answer:", verdict.strip() + ("." if verdict else ""), note.strip()] if x)
    A.save_knowledge(finding["title"], fact, by)
    return r


def undo_review(fid: str) -> None:
    if not REVIEWS.exists():
        return
    keep = [ln for ln in REVIEWS.read_text(encoding="utf-8").splitlines() if ln.strip() and json.loads(ln)["id"] != fid]
    REVIEWS.write_text("".join(k + "\n" for k in keep), encoding="utf-8")


# ---------------------------------------------------------------- AI findings


def load_ai_findings() -> list[dict]:
    if not AI_FINDINGS.exists():
        return []
    return [json.loads(ln) for ln in AI_FINDINGS.read_text(encoding="utf-8").splitlines() if ln.strip()]


PROPOSE_TOOL = {
    "name": "propose_finding",
    "description": "Propose ONE finding for a Distag person to verify. Call it once per finding.",
    "input_schema": {
        "type": "object",
        "properties": {
            "title": {"type": "string", "description": "Short question-style title, under 70 characters."},
            "evidence": {
                "type": "string",
                "description": "The facts you found, with £ figures, customers, dates. Plain English, 1-3 sentences.",
            },
            "question": {"type": "string", "description": "The one question only a person at Distag can answer."},
            "kind": {"type": "string", "enum": ["business", "data"]},
        },
        "required": ["title", "evidence", "question", "kind"],
        "additionalProperties": False,
    },
    "strict": True,
}

AI_TASK = """Explore the sales data with query_sales_data and find {n} NEW things worth checking with the Distag team: patterns
that could be a business opportunity, a risk, or an ERP data problem, which a person could confirm or explain.
Good examples: a customer whose orders shifted between product families, a month with an unusual spike, prices per line
that jumped for one family, a manager whose customers all moved office, credit notes concentrated on one customer.
Rules: base every finding on numbers you queried (quote them); do not repeat any of these existing findings: {existing};
do not repeat anything already in COMPANY KNOWLEDGE. Call propose_finding once for each finding, then stop with a one-line summary."""


def ai_suggest(brief: str, existing: list[str], n: int = 3, on_step=None) -> list[dict]:
    """Let Claude explore the data (read-only SQL) and propose new findings. Saved as AI findings."""
    import anthropic

    client = anthropic.Anthropic()
    system = [
        {"type": "text", "text": A.SYSTEM_ROLE + "\n\n" + brief, "cache_control": {"type": "ephemeral"}},
        {"type": "text", "text": A.knowledge_text()},
    ]
    tools = [A.TOOLS[0], PROPOSE_TOOL]
    msgs = [{"role": "user", "content": AI_TASK.format(n=n, existing="; ".join(existing))}]
    proposed: list[dict] = []
    for _ in range(14):
        resp = client.beta.messages.create(
            model=A.MODEL,
            max_tokens=16000,
            system=system,
            tools=tools,
            messages=msgs,
            output_config={"effort": "medium"},
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
        )
        msgs.append({"role": "assistant", "content": [b.model_dump(exclude_none=True) for b in resp.content]})
        uses = [b for b in resp.content if b.type == "tool_use"]
        if resp.stop_reason in ("refusal", "max_tokens") or not uses:
            break
        results = []
        for b in uses:
            args = b.input if isinstance(b.input, dict) else {}
            if b.name == "propose_finding" and all(
                isinstance(args.get(k), str) and args.get(k) for k in ("title", "evidence", "question")
            ):
                f = {
                    "id": "ai-" + datetime.now().strftime("%Y%m%d%H%M%S") + f"-{len(proposed)}",
                    "kind": args.get("kind", "business"),
                    "title": args["title"],
                    "evidence": args["evidence"],
                    "question": args["question"],
                    "choices": [],
                    "source": "ai",
                }
                proposed.append(f)
                results.append({"type": "tool_result", "tool_use_id": b.id, "content": "Recorded."})
                if on_step:
                    on_step(f"Found: {f['title']}")
            elif b.name == "query_sales_data":
                if on_step:
                    on_step("Looking through the data …")
                results.append({"type": "tool_result", "tool_use_id": b.id, "content": A.run_sql(args.get("sql", ""))})
            else:
                results.append({"type": "tool_result", "tool_use_id": b.id, "content": "ERROR: invalid input", "is_error": True})
        msgs.append({"role": "user", "content": results})
        if len(proposed) >= n:
            break
    if proposed:
        AI_FINDINGS.parent.mkdir(parents=True, exist_ok=True)
        with AI_FINDINGS.open("a", encoding="utf-8") as fh:
            for f in proposed:
                fh.write(json.dumps(f) + "\n")
    return proposed

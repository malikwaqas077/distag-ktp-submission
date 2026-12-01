"""'AI recommendations': the AI digs into the transactions for ideas the other dashboard pages do not show.

How it works
  * The AI gets the same data brief as the assistant, the company knowledge and the team's answers to findings,
    plus a list of what the other pages already cover (save list, account moves, cross-sell gaps, concentration,
    returns, working days, forecasts), which it must not repeat.
  * It explores with the read-only SQL tool (ordering rhythm, basket size, three-year trajectories, new customers,
    sub-family shifts, territories, timing) and calls `recommend` once per idea.
  * Each idea carries a headline, a plain explanation, the queried figures behind it and the sum behind its £ value.
  * People rate each idea 1-5 stars, optionally with reason tags and a comment. All of it is fed into the next run,
    so the ideas drift towards what this organisation finds useful.

Saved in data/knowledge/ai_recommendations.json (latest run plus rated items).
"""

from __future__ import annotations

import json
from datetime import datetime

from distag import assistant as A
from distag import config

STORE = config.ROOT / "data" / "knowledge" / "ai_recommendations.json"

CONFIDENCE = ["High", "Medium", "Low"]

THEMES = ["Ordering patterns", "Customer trajectories", "Product mix", "Team & territory", "Timing & operations"]

RECOMMEND_TOOL = {
    "name": "recommend",
    "description": "Record ONE recommendation for Distag's management. Call it once per recommendation.",
    "input_schema": {
        "type": "object",
        "properties": {
            "title": {"type": "string", "description": "The idea as a short plain headline, under 70 characters."},
            "theme": {"type": "string", "enum": THEMES},
            "finding": {
                "type": "string",
                "description": "What you found in the data, with the key numbers and names. At most 2 short plain sentences.",
            },
            "action": {
                "type": "string",
                "description": "What to do and who does it (by role), concretely. One sentence.",
            },
            "explanation": {
                "type": "string",
                "description": (
                    "Why this matters, in plain words for a non-analyst: what is going on, why it is likely happening, "
                    "and why acting on it pays off. 3-5 short sentences."
                ),
            },
            "evidence": {
                "type": "array",
                "items": {"type": "string"},
                "description": (
                    "The numbers behind it: 3-6 facts, each one figure you actually queried, what it measures and the "
                    "period, e.g. 'Order days, 59 accounts: 887 in Q1 2024 -> 415 in Q1 2026 (-53%)'."
                ),
            },
            "impact_gbp": {
                "type": "number",
                "description": "Rough, conservative £ per quarter (Jan-Mar) if it works; 0 if it cannot honestly be sized.",
            },
            "impact_calc": {
                "type": "string",
                "description": (
                    "How impact_gbp was worked out, as a short sum with its assumption, e.g. "
                    "'£233k lost x 20% won back = ~£45k a quarter'. Say 'Not sized: <reason>' when impact_gbp is 0."
                ),
            },
            "confidence": {
                "type": "string",
                "enum": CONFIDENCE,
                "description": (
                    "How sure you are the idea is right and the £ is achievable. High: clear, consistent pattern over "
                    "several years and many accounts. Medium: clear pattern but the cause is a guess. Low: small "
                    "numbers, one year, or the cause may be outside the data."
                ),
            },
            "confidence_why": {
                "type": "string",
                "description": "One short sentence on why that confidence level.",
            },
        },
        "required": [
            "title", "theme", "finding", "action", "explanation", "evidence", "impact_gbp", "impact_calc",
            "confidence", "confidence_why",
        ],
        "additionalProperties": False,
    },
    "strict": True,
}

ALREADY_COVERED = """The dashboard's other pages ALREADY show these, so do NOT recommend them again or re-package them:
- the save list (customers lost or down 30%+ and £10k on Q1 2025) and calling those accounts;
- lost accounts that may have moved to a look-alike under the same manager;
- cross-sell whitespace (customers missing a product family their peers buy);
- top-20 customer concentration / Pareto;
- returns and credits share by business unit and product;
- the working-day calendar effect;
- forecasts, forecast accuracy and the manager / office / product year-on-year tables."""

TASK = """You are now acting as a sharp commercial analyst advising Distag's directors. Dig into the raw `sales`
transactions with the query_sales_data tool and find {n} NEW, non-obvious, useful ideas, ranked most valuable first.

{covered}

Places worth digging (run several queries; follow whatever looks surprising):
- ordering rhythm: customers ordering less often, gaps between orders lengthening, order-day clustering;
- basket size: lines per order and £ per order changing, customers splitting or shrinking orders;
- three-year trajectories: steady slow decline 2024->2025->2026 that never hit the save-list threshold; customers
  who came back after a gap; 2026 newcomers and whether they are growing;
- product mix below family level (t2/t3): sub-lines replacing others, lines fading across many customers,
  single-line customers;
- team and territory: offices or regions moving differently, managers whose accounts behave unlike their peers;
- timing and operations: end-of-month loading, weekend or very large transactions, credits clustered on a few customers.

Rules:
- every idea must rest on numbers you actually queried; quote the key numbers and names in the finding;
- the title and finding are read in 15 seconds, so keep them plain and short; the explanation says why it matters,
  `evidence` lists the queried figures that prove it, and `impact_calc` shows the sum behind the £ figure
  so a manager can check it on a calculator;
- prices, margins, stock and quantities are NOT in the data; do not pretend otherwise;
- spread the ideas across themes ({themes}) where the data supports it.
Respect the COMPANY KNOWLEDGE and the team's answers. {history}
You have a budget of about 12 query rounds: explore, then call `recommend` once per idea (several in one turn is fine),
then stop with a one-line summary."""


def load() -> dict:
    if not STORE.exists():
        return {"generated": None, "model": None, "items": []}
    return json.loads(STORE.read_text(encoding="utf-8"))


def _save(data: dict) -> None:
    STORE.parent.mkdir(parents=True, exist_ok=True)
    tmp = STORE.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")
    tmp.replace(STORE)


def decide(rec_id: str, status: str, note: str, by: str) -> None:
    """Record a person's decision on one recommendation: Accepted, Parked or Rejected (or '' to clear)."""
    data = load()
    for r in data["items"]:
        if r["id"] == rec_id:
            r["decision"] = (
                {"status": status, "note": note.strip(), "by": by.strip() or "a team member",
                 "time": datetime.now().strftime("%d %b %Y %H:%M")}
                if status else None
            )
    _save(data)


GOOD_TAGS = ["New to us", "Numbers check out", "Easy to act on", "Worth the money"]
BAD_TAGS = ["Already knew this", "Numbers look wrong", "Too vague", "Not practical", "Value overstated"]
TAGS = GOOD_TAGS + BAD_TAGS


def rate(rec_id: str, stars: int, by: str, tags: list[str] | None = None, note: str | None = None) -> None:
    """Record how useful a person found a recommendation: 1-5 stars, plus optional reason tags and a comment.
    One rating per person (latest wins). Leaving tags/note as None keeps what that person said before."""
    data = load()
    who = by.strip() or "a team member"
    for r in data["items"]:
        if r["id"] == rec_id:
            prev = next((x for x in r.get("ratings") or [] if x["by"] == who), {})
            ratings = [x for x in r.get("ratings") or [] if x["by"] != who]
            ratings.append({
                "stars": int(stars),
                "tags": [t for t in (prev.get("tags", []) if tags is None else tags) if t in TAGS],
                "note": (prev.get("note", "") if note is None else note).strip(),
                "by": who,
                "time": datetime.now().strftime("%d %b %Y %H:%M"),
            })
            r["ratings"] = ratings
    _save(data)


def my_rating(r: dict, by: str) -> dict | None:
    return next((x for x in r.get("ratings") or [] if x["by"] == by), None)


def avg_stars(r: dict) -> float | None:
    rs = r.get("ratings") or []
    return sum(x["stars"] for x in rs) / len(rs) if rs else None


def _feedback_text(items: list[dict]) -> str:
    """What this organisation finds useful: star ratings by theme, the reasons people gave, and per-idea scores
    with comments, best first."""
    rated = [(r, avg_stars(r)) for r in items if avg_stars(r) is not None]
    if not rated:
        return ""
    by_theme: dict[str, list[float]] = {}
    tag_count: dict[str, int] = {}
    for r, a in rated:
        by_theme.setdefault(r["theme"], []).append(a)
        for x in r.get("ratings") or []:
            for t in x.get("tags") or []:
                tag_count[t] = tag_count.get(t, 0) + 1
    lines = [
        "How useful the team rated earlier recommendations (1-5 stars) and why. Lean towards the kinds of idea, "
        "detail and sizing they rate highly, fix what they complain about, and move away from what they rate low:"
    ]
    lines += [f"- Theme '{t}': average {sum(v) / len(v):.1f} stars over {len(v)} idea(s)" for t, v in by_theme.items()]
    if tag_count:
        good = [f"'{t}' x{c}" for t, c in sorted(tag_count.items(), key=lambda x: -x[1]) if t in GOOD_TAGS]
        bad = [f"'{t}' x{c}" for t, c in sorted(tag_count.items(), key=lambda x: -x[1]) if t in BAD_TAGS]
        if good:
            lines.append("- What people liked: " + ", ".join(good))
        if bad:
            lines.append("- What people complained about (avoid this): " + ", ".join(bad))
    for r, a in sorted(rated, key=lambda x: -x[1]):
        conf = f", {r['confidence']} confidence" if r.get("confidence") else ""
        lines.append(f"- {a:.1f} stars: '{r['title']}' ({r['theme']}{conf})")
        for x in r.get("ratings") or []:
            why = ", ".join(x.get("tags") or [])
            if why or x.get("note"):
                said = f": \"{x['note']}\"" if x.get("note") else ""
                lines.append(f"    {x['stars']} stars" + (f" [{why}]" if why else "") + said)
    return "\n".join(lines)


def _history_text(items: list[dict]) -> str:
    """Earlier ratings and decisions, so the next run learns what this organisation finds useful."""
    parts = []
    fb = _feedback_text(items)
    if fb:
        parts.append(fb)
    lines = []
    for r in items:
        d = r.get("decision")
        if d:
            reason = f" (reason: {d['note']})" if d["note"] else ""
            lines.append(f"- '{r['title']}': {d['status'].upper()} by {d['by']}" + reason)
    shown = [r["title"] for r in items]
    if shown:
        parts.append(
            "Ideas already shown in earlier runs. Find DIFFERENT ones (a highly rated idea may get a sharper follow-up):\n"
            + "\n".join(f"- {t}" for t in shown)
        )
    if lines:
        parts.append(
            "Earlier recommendations and the team's decisions (do not repeat rejected ideas; you may build on accepted "
            "ones with a next step; parked ideas may come back only with new evidence):\n" + "\n".join(lines)
        )
    return "\n\n".join(parts)


def _valid(args: dict) -> bool:
    text_keys = ("title", "finding", "action", "explanation", "impact_calc", "confidence_why")
    ev = args.get("evidence")
    return (
        all(isinstance(args.get(k), str) and args[k].strip() for k in text_keys)
        and args.get("theme") in THEMES
        and args.get("confidence") in CONFIDENCE
        and isinstance(args.get("impact_gbp"), (int, float))
        and isinstance(ev, list) and any(isinstance(e, str) and e.strip() for e in ev)
    )


def generate(brief: str, n: int = 6, on_step=None) -> list[dict]:
    """Let the AI study the data (read-only SQL) and write ranked recommendations. Replaces the previous run,
    keeping earlier decided items so their history is not lost."""
    import anthropic

    old = load()
    client = anthropic.Anthropic()
    system = [
        {"type": "text", "text": A.SYSTEM_ROLE + "\n\n" + brief, "cache_control": {"type": "ephemeral"}},
        {"type": "text", "text": A.knowledge_text()},
    ]
    tools = [A.TOOLS[0], RECOMMEND_TOOL]
    task = TASK.format(n=n, covered=ALREADY_COVERED, themes=", ".join(THEMES), history=_history_text(old["items"]))
    msgs = [{"role": "user", "content": task}]
    stamp = datetime.now().strftime("%Y%m%d%H%M%S")
    recs: list[dict] = []
    queries: list[str] = []
    for turn in range(30):
        resp = client.beta.messages.create(
            model=A.MODEL,
            max_tokens=16000,
            system=system,
            tools=tools,
            messages=msgs,
            output_config={"effort": "high"},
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
            if b.name == "recommend" and _valid(args):
                rec = {k: args[k] for k in RECOMMEND_TOOL["input_schema"]["required"]}
                rec["evidence"] = [e.strip() for e in rec["evidence"] if isinstance(e, str) and e.strip()]
                rec.update(id=f"rec-{stamp}-{len(recs)}", rank=len(recs) + 1)
                recs.append(rec)
                results.append({"type": "tool_result", "tool_use_id": b.id, "content": "Recorded."})
                if on_step:
                    on_step(f"Recommendation {len(recs)}: {rec['title']}")
            elif b.name == "query_sales_data":
                if on_step:
                    on_step("Checking the numbers …")
                if args.get("sql"):
                    queries.append(args["sql"].strip())
                results.append({"type": "tool_result", "tool_use_id": b.id, "content": A.run_sql(args.get("sql", ""))})
            else:
                results.append({"type": "tool_result", "tool_use_id": b.id, "content": "ERROR: invalid input", "is_error": True})
        if turn >= 12 and len(recs) < n:  # enough digging: make it write the ideas up
            nudge = f"Query budget used. Call `recommend` now for your {n - len(recs)} best remaining ideas."
            results.append({"type": "text", "text": nudge})
        msgs.append({"role": "user", "content": results})
        if len(recs) >= n:
            break
    if recs:
        decided = [r for r in old["items"] if r.get("decision") or r.get("ratings")]
        _save({
            "generated": datetime.now().strftime("%d %b %Y %H:%M"),
            "model": A.MODEL,
            "queries": queries,
            "items": recs + decided,
        })
    return recs

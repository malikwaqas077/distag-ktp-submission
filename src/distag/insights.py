"""Task 3: insights management can act on.

Each function answers one business question and returns a tidy DataFrame (or dict), so
the dashboard, the reports and the tests all read the same numbers.

  customer_bridge       Where did the growth come from: new, lost, existing up/down?
  pvm_bridge            Volume (order lines), product mix, or value per line?
  concentration         How dependent are we on a few customers?
  top_movers            Which accounts moved the total most?
  possible_migrations   Is a "lost" customer really lost, or did it move account?
  save_list             Which accounts should sales call this week, and how much is at stake?
  whitespace            Which customers do not buy product families that their peers buy?
  manager_scorecard     Growth, retention and risk per sales manager
  route_overlap         Are two offices serving the same Northern Ireland customers?
  returns_by_bu_product Where do credits/returns concentrate?
  working_day_effect    How much of a month's change is just the calendar?
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from distag import config
from distag.analysis import gbp, load_sales, pct

BASE, NEW = 2025, 2026


def _by_customer_year(df: pd.DataFrame) -> pd.DataFrame:
    return df.groupby(["customer", "year"])["amount"].sum().unstack(fill_value=0.0)


def _customer_info(df: pd.DataFrame) -> pd.DataFrame:
    """Main BU, manager, region and Tier 1 per customer (the value-weighted mode)."""

    def top(col: str) -> pd.Series:
        g = df.groupby(["customer", col])["amount"].sum().reset_index()
        g = g.sort_values("amount", ascending=False).drop_duplicates("customer")
        return g.set_index("customer")[col]

    info = pd.DataFrame({c: top(c) for c in ["bu", "manager", "region", "t1"]})
    info["last_order"] = df.groupby("customer")["date"].max()
    return info


# ------------------------------------------------------------------- growth bridges


def customer_bridge(df: pd.DataFrame, base: int = BASE, new: int = NEW) -> pd.DataFrame:
    """Split the change in sales into new, lost, expanding and contracting customers.

    Exact: start + components = end, to the penny.
    """
    c = _by_customer_year(df)
    b = c.get(base, pd.Series(0.0, index=c.index))
    n = c.get(new, pd.Series(0.0, index=c.index))
    is_new = (b == 0) & (n != 0)
    is_lost = (b != 0) & (n == 0)
    both = ~is_new & ~is_lost
    d = (n - b)[both]
    rows = [
        ("start", f"Q1 {base}", float(b.sum()), int((b != 0).sum())),
        ("new", "New customers", float(n[is_new].sum()), int(is_new.sum())),
        ("expansion", "Existing customers buying more", float(d[d > 0].sum()), int((d > 0).sum())),
        ("contraction", "Existing customers buying less", float(d[d < 0].sum()), int((d < 0).sum())),
        ("lost", "Customers lost", float(-b[is_lost].sum()), int(is_lost.sum())),
        ("end", f"Q1 {new}", float(n.sum()), int((n != 0).sum())),
    ]
    out = pd.DataFrame(rows, columns=["component", "label", "gbp", "customers"])
    return out


def pvm_bridge(df: pd.DataFrame, base: int = BASE, new: int = NEW, dim: str = "t1") -> pd.DataFrame:
    """Volume / mix / value-per-line split of the change (exact, adds to the total).

    volume = (lines_new - lines_base) x avg value per line (base)
    mix    = sum_i (share_new_i - share_base_i) x lines_new x avg_base_i
    value  = sum_i lines_new_i x (avg_new_i - avg_base_i)

    The ERP extract has no quantities or prices, so "value per line" mixes price changes
    with bigger or smaller orders. Labelled honestly in the dashboard.
    """
    g = df[df["year"].isin([base, new])].groupby(["year", dim])["amount"].agg(["sum", "size"])
    s = g["sum"].unstack(0).fillna(0.0)
    n_lines = g["size"].unstack(0).fillna(0.0)
    lb, ln = n_lines[base].sum(), n_lines[new].sum()
    avg_b_all = s[base].sum() / lb
    avg_b = (s[base] / n_lines[base]).where(n_lines[base] > 0, avg_b_all)
    avg_n = (s[new] / n_lines[new]).where(n_lines[new] > 0, 0.0)
    share_b = n_lines[base] / lb
    share_n = n_lines[new] / ln
    volume = (ln - lb) * avg_b_all
    mix = float(((share_n - share_b) * ln * avg_b).sum())
    value = float((n_lines[new] * (avg_n - avg_b)).sum())
    total = float(s[new].sum() - s[base].sum())
    return pd.DataFrame(
        [
            ("volume", "More order lines", volume),
            ("mix", "Shift towards higher-value product families", mix),
            ("value", "Higher value per line (price / order size)", value),
            ("total", "Total change", total),
        ],
        columns=["component", "label", "gbp"],
    )


# ---------------------------------------------------------------------- customers


def concentration(df: pd.DataFrame, year: int = NEW) -> dict:
    g = df[df["year"] == year].groupby("customer")["amount"].sum().sort_values(ascending=False)
    g = g[g > 0]
    total = g.sum()
    share = g / total
    cum = share.cumsum()
    hhi = float((share**2).sum() * 10_000)
    return {
        "year": year,
        "customers": int(len(g)),
        "top1_share": float(share.iloc[0]),
        "top10_share": float(share.head(10).sum()),
        "top20_share": float(share.head(20).sum()),
        "customers_for_80pct": int((cum < 0.8).sum() + 1),
        "hhi": hhi,
        "pareto": pd.DataFrame({"rank": np.arange(1, len(g) + 1), "cum_share": cum.to_numpy()}, index=g.index),
    }


def top_movers(df: pd.DataFrame, base: int = BASE, new: int = NEW, n: int = 10) -> pd.DataFrame:
    c = _by_customer_year(df)
    out = pd.DataFrame({"base": c.get(base, 0.0), "new": c.get(new, 0.0)}, index=c.index)
    out["change"] = out["new"] - out["base"]
    out = out.join(_customer_info(df))
    up = out.nlargest(n, "change").assign(direction="up")
    down = out.nsmallest(n, "change").assign(direction="down")
    return pd.concat([up, down]).reset_index()


def _mix_vectors(df: pd.DataFrame) -> pd.DataFrame:
    m = df[df["amount"] > 0].pivot_table(index="customer", columns="t2", values="amount", aggfunc="sum", fill_value=0.0)
    norms = np.sqrt((m**2).sum(axis=1)).replace(0, np.nan)
    return m.div(norms, axis=0).fillna(0.0)


def possible_migrations(
    df: pd.DataFrame,
    base: int = BASE,
    new: int = NEW,
    min_lost: float = 20_000,
    min_similarity: float = 0.85,
    min_recovered: float = 0.25,
) -> pd.DataFrame:
    """Flag 'lost' accounts whose business may have moved to another account.

    ERP systems often open a new account when a customer restructures, changes billing
    entity or merges sites. A lost account is flagged when another account under the same
    manager and BU grew by at least a quarter of the lost spend in the same year and buys a
    very similar product mix (cosine similarity of Tier-2 spend >= 0.85). Only the best
    match is kept. A flag is a question for the sales manager, not a fact.
    """
    c = _by_customer_year(df)
    b, n = c.get(base, 0.0), c.get(new, 0.0)
    info = _customer_info(df)
    lost = b[(b >= min_lost) & (n <= 0)].sort_values(ascending=False)
    growth = n - b
    vec = _mix_vectors(df[df["year"].isin([base, new])])
    rows = []
    for cust, lost_gbp in lost.items():
        mgr, bu = info.loc[cust, "manager"], info.loc[cust, "bu"]
        peers = info[(info["manager"] == mgr) & (info["bu"] == bu)].index.difference([cust])
        peers = [p for p in peers if growth.get(p, 0) >= min_recovered * lost_gbp]
        if not peers or cust not in vec.index:
            continue
        sims = vec.loc[[p for p in peers if p in vec.index]] @ vec.loc[cust]
        for p, s in sims[sims >= min_similarity].items():
            rows.append(
                {
                    "lost_customer": cust,
                    "lost_gbp": float(lost_gbp),
                    "candidate": p,
                    "candidate_growth": float(growth[p]),
                    "mix_similarity": float(s),
                    "manager": mgr,
                    "bu": bu,
                    "net_change": float(-lost_gbp + growth[p]),
                }
            )
    out = pd.DataFrame(rows)
    if out.empty:
        return out
    out = out.sort_values("candidate_growth", ascending=False).drop_duplicates("lost_customer")
    return out.reset_index(drop=True)


def save_list(
    df: pd.DataFrame,
    base: int = BASE,
    new: int = NEW,
    min_drop: float = 10_000,
    min_drop_pct: float = 0.30,
) -> pd.DataFrame:
    """Accounts to call this week: lost, or down at least 30% and at least £10k.

    Sorted by £ at stake. Includes manager, office, main product family and last order
    date, so each manager can be handed their own list.
    """
    c = _by_customer_year(df)
    out = pd.DataFrame({"base": c.get(base, 0.0), "new": c.get(new, 0.0)})
    out["change"] = out["new"] - out["base"]
    out["change_pct"] = out["change"] / out["base"].where(out["base"] > 0)
    keep = (out["change"] <= -min_drop) & (out["change_pct"] <= -min_drop_pct)
    out = out[keep].join(_customer_info(df))
    out["status"] = np.where(out["new"] <= 0, "Lost (no Q1 orders)", "Declining")
    mig = possible_migrations(df, base, new)
    if not mig.empty:
        moved = mig.groupby("lost_customer")["candidate"].apply(lambda s: ", ".join(s))
        out["possible_move_to"] = out.index.map(moved)
    else:
        out["possible_move_to"] = np.nan
    return out.sort_values("change").reset_index()


def whitespace(df: pd.DataFrame, year: int = NEW, min_spend: float = 5_000, peer_rate: float = 0.6) -> pd.DataFrame:
    """Cross-sell gaps: product families a customer does not buy but most similar peers do.

    Peers = customers in the same BU and the same size band (quartile of annual spend).
    A gap is a Tier-1 family bought by >= 60% of peers that this customer does not buy at
    all. Indicative value = customer spend x the median share that family has among peers
    who buy it. This is an upper bound to prioritise conversations, not a forecast.
    """
    y = df[(df["year"] == year) & (df["amount"] > 0)]
    m = y.pivot_table(index="customer", columns="t1", values="amount", aggfunc="sum", fill_value=0.0)
    spend = m.sum(axis=1)
    m = m[spend >= min_spend]
    spend = spend[m.index]
    info = _customer_info(df).loc[m.index]
    info["band"] = 0
    for _, idx in info.groupby("bu").groups.items():  # size quartile within each office
        if len(idx) >= 4:
            info.loc[idx, "band"] = pd.qcut(spend[idx].rank(method="first"), 4, labels=False)
    share = m.div(spend, axis=0)
    rows = []
    for (bu, _band), grp in info.groupby(["bu", "band"]):
        buys = m.loc[grp.index] > 0
        rate = buys.mean()
        for fam in rate[rate >= peer_rate].index:
            med_share = float(share.loc[grp.index][buys[fam]][fam].median())
            for cust in buys.index[~buys[fam]]:
                rows.append(
                    {
                        "customer": cust,
                        "bu": bu,
                        "manager": info.loc[cust, "manager"],
                        "t1": fam,
                        "customer_spend": float(spend[cust]),
                        "peer_buy_rate": float(rate[fam]),
                        "indicative_gbp": float(spend[cust] * med_share),
                    }
                )
    cols = ["customer", "bu", "manager", "t1", "customer_spend", "peer_buy_rate", "indicative_gbp"]
    out = pd.DataFrame(rows, columns=cols)
    return out.sort_values("indicative_gbp", ascending=False).reset_index(drop=True)


def customer_movement(df: pd.DataFrame, base: int = BASE, new: int = NEW) -> dict:
    br = customer_bridge(df, base, new).set_index("component")
    return {
        "won_n": int(br.loc["new", "customers"]),
        "won_gbp": float(br.loc["new", "gbp"]),
        "lost_n": int(br.loc["lost", "customers"]),
        "lost_gbp": float(-br.loc["lost", "gbp"]),
        "retained_n": int(br.loc["expansion", "customers"] + br.loc["contraction", "customers"]),
    }


# ----------------------------------------------------------------------- managers


def manager_scorecard(df: pd.DataFrame, base: int = BASE, new: int = NEW) -> pd.DataFrame:
    rows = []
    for mgr, g in df.groupby("manager"):
        c = _by_customer_year(g)
        b = c.get(base, pd.Series(0.0, index=c.index))
        n = c.get(new, pd.Series(0.0, index=c.index))
        active_b = b != 0
        retained = active_b & (n != 0)
        top_share = float(n.max() / n.sum()) if n.sum() > 0 else np.nan
        rows.append(
            {
                "manager": mgr,
                "house_account": mgr in config.HOUSE_ACCOUNTS,
                "main_bu": g.groupby("bu")["amount"].sum().idxmax(),
                "sales_base": float(b.sum()),
                "sales_new": float(n.sum()),
                "change": float(n.sum() - b.sum()),
                "change_pct": float((n.sum() - b.sum()) / b.sum()) if b.sum() else np.nan,
                "customers_new": int((n != 0).sum()),
                "retention": float(retained.sum() / active_b.sum()) if active_b.sum() else np.nan,
                "won_gbp": float(n[(b == 0) & (n != 0)].sum()),
                "lost_gbp": float(b[active_b & (n == 0)].sum()),
                "top_account_share": top_share,
            }
        )
    return pd.DataFrame(rows).sort_values("sales_new", ascending=False).reset_index(drop=True)


# ------------------------------------------------------------------ geography etc.


def route_overlap(df: pd.DataFrame, region: str = "N.IRELAND", year: int = NEW) -> dict:
    """How the same region is served by different offices."""
    r = df[(df["region"] == region) & (df["year"] == year)]
    by_bu = r.groupby("bu")["amount"].sum().sort_values(ascending=False)
    n_bu = r.groupby("customer")["bu"].nunique()
    multi = n_bu[n_bu > 1].index
    mix = r.pivot_table(index="t1", columns="bu", values="amount", aggfunc="sum", fill_value=0.0)
    return {
        "region": region,
        "year": year,
        "by_bu": by_bu,
        "customers": int(len(n_bu)),
        "customers_multi_bu": int(len(multi)),
        "multi_bu_gbp": float(r[r["customer"].isin(multi)]["amount"].sum()),
        "mix": mix,
    }


def returns_by_bu_product(df: pd.DataFrame) -> pd.DataFrame:
    g = df.groupby(["bu", "t1"], as_index=False).agg(
        net_sales=("amount", "sum"),
        gross_sales=("amount", lambda s: s[s > 0].sum()),
        return_gbp=("amount", lambda s: -s[s < 0].sum()),
        return_lines=("flag_return", "sum"),
        lines=("amount", "size"),
    )
    g["return_rate"] = g["return_gbp"] / g["gross_sales"]
    return g.sort_values("return_rate", ascending=False).reset_index(drop=True)


def working_day_effect(df: pd.DataFrame) -> pd.DataFrame:
    from distag.forecast import working_days

    g = df.groupby(["year", "month"], as_index=False).agg(sales=("amount", "sum"))
    g["working_days"] = [working_days(int(y), int(m)) for y, m in zip(g["year"], g["month"], strict=True)]
    g["sales_per_wd"] = g["sales"] / g["working_days"]
    return g.sort_values(["year", "month"]).reset_index(drop=True)


def slice_without(df: pd.DataFrame, bu: str, customers: list[str], base: int = BASE, new: int = NEW) -> dict:
    """A BU's growth with and without named accounts (e.g. one lost key account)."""
    s = df[df["bu"] == bu]
    w = s.groupby("year")["amount"].sum()
    wo = s[~s["customer"].isin(customers)].groupby("year")["amount"].sum()
    return {
        "bu": bu,
        "with_pct": float(w[new] / w[base] - 1),
        "with_gbp": float(w[new] - w[base]),
        "without_pct": float(wo[new] / wo[base] - 1),
        "without_gbp": float(wo[new] - wo[base]),
    }


# ----------------------------------------------------------------------- headlines


def headlines(df: pd.DataFrame) -> dict:
    """The numbers quoted in the summary, presentation and dashboard. One source."""
    yearly = df.groupby("year")["amount"].sum()
    bridge = customer_bridge(df).set_index("component")["gbp"]
    pvm = pvm_bridge(df).set_index("component")["gbp"]
    conc = concentration(df)
    region = df.pivot_table(index="region", columns="year", values="amount", aggfunc="sum")
    bu = df.pivot_table(index="bu", columns="year", values="amount", aggfunc="sum")
    sl = save_list(df)
    mig = possible_migrations(df)
    ws = whitespace(df)
    movers = top_movers(df)
    biggest_loss = movers[movers["direction"] == "down"].iloc[0]
    ex = slice_without(df, biggest_loss["bu"], [biggest_loss["customer"]])
    route = route_overlap(df)
    wd = working_day_effect(df)
    q1_wd = wd.groupby("year").agg(sales=("sales", "sum"), wd=("working_days", "sum"))
    q1_wd["per_wd"] = q1_wd["sales"] / q1_wd["wd"]
    growers = top_movers(df, n=10)
    top10_growth_share = float(growers[growers["direction"] == "up"]["change"].sum() / (yearly[NEW] - yearly[BASE]))
    return {
        "sales": yearly.to_dict(),
        "growth_pct": float(yearly[NEW] / yearly[BASE] - 1),
        "growth_gbp": float(yearly[NEW] - yearly[BASE]),
        "growth_prev_pct": float(yearly[BASE] / yearly[BASE - 1] - 1),
        "bridge": bridge.to_dict(),
        "pvm": pvm.to_dict(),
        "concentration": {k: v for k, v in conc.items() if k != "pareto"},
        "region_growth": (region[NEW] / region[BASE] - 1).to_dict(),
        "bu_growth": (bu[NEW] / bu[BASE] - 1).to_dict(),
        "bu_change": (bu[NEW] - bu[BASE]).to_dict(),
        "save_list_n": int(len(sl)),
        "save_list_gbp": float(-sl["change"].sum()),
        "migrations": mig,
        "whitespace_gbp": float(ws["indicative_gbp"].sum()) if len(ws) else 0.0,
        "whitespace_customers": int(ws["customer"].nunique()) if len(ws) else 0,
        "biggest_loss": biggest_loss.to_dict(),
        "biggest_loss_bu_ex": ex,
        "route": route,
        "per_wd_growth": float(q1_wd.loc[NEW, "per_wd"] / q1_wd.loc[BASE, "per_wd"] - 1),
        "top10_growth_share": top10_growth_share,
    }


# ------------------------------------------------------------------------- report


def write_insights_report(df: pd.DataFrame | None = None, path=config.INSIGHTS_REPORT) -> dict:
    if df is None:
        df = load_sales()
    h = headlines(df)
    br = customer_bridge(df)
    pvm = pvm_bridge(df)
    sc = manager_scorecard(df)
    sl = save_list(df)
    ws = whitespace(df)
    rt = returns_by_bu_product(df)
    mig = h["migrations"]
    route = h["route"]
    bl = h["biggest_loss"]
    ex = h["biggest_loss_bu_ex"]
    c = h["concentration"]

    L = ["# Additional insights (Task 3)", ""]
    L += [
        "## 1. Where the +{:.1%} came from (customer bridge, Q1 2025 → Q1 2026)".format(h["growth_pct"]),
        "",
        "| Component | £ | Customers |",
        "|---|---:|---:|",
        *[f"| {r.label} | {gbp(r.gbp)} | {r.customers:,} |" for r in br.itertuples()],
        "",
        f"Existing customers buying more ({gbp(h['bridge']['expansion'])}) drove the growth. "
        f"New business ({gbp(h['bridge']['new'])}) only just replaced lost business "
        f"({gbp(-h['bridge']['lost'])}). The ten biggest growers delivered "
        f"{h['top10_growth_share']:.0%} of the net increase.",
        "",
        "## 2. Volume, mix or value per line",
        "",
        "| Component | £ |",
        "|---|---:|",
        *[f"| {r.label} | {gbp(r.gbp)} |" for r in pvm.itertuples()],
        "",
        f"Sales per working day rose {h['per_wd_growth']:.1%}, so the calendar is not the story.",
        "",
        "## 3. The Ipswich picture: one account, not the whole office",
        "",
        f"{bl['customer']} ({bl['bu']}, managed by {bl['manager']}) bought {gbp(bl['base'])} in Q1 2025 "
        f"and nothing in Q1 2026 (last order {pd.Timestamp(bl['last_order']):%d %b %Y}). "
        f"{ex['bu']} is {pct(ex['with_pct'])} with it and {pct(ex['without_pct'])} without it.",
        "",
    ]
    if len(mig):
        L += [
            "Possible account moves (same manager and office, very similar product mix):",
            "",
            "| Lost account | Lost £ | Candidate | Candidate growth | Mix similarity | Net |",
            "|---|---:|---|---:|---:|---:|",
            *[
                f"| {r.lost_customer} | {gbp(r.lost_gbp)} | {r.candidate} | {gbp(r.candidate_growth)} | "
                f"{r.mix_similarity:.2f} | {gbp(r.net_change)} |"
                for r in mig.itertuples()
            ],
            "",
        ]
    L += [
        "## 4. Save list: accounts to call",
        "",
        f"{len(sl)} accounts are lost or down ≥30% and ≥£10k: {gbp(-sl['change'].sum())} at stake.",
        "",
        "| Customer | BU | Manager | Q1 2025 | Q1 2026 | Change | Status |",
        "|---|---|---|---:|---:|---:|---|",
        *[
            f"| {r.customer} | {r.bu} | {r.manager} | {gbp(r.base)} | {gbp(r.new)} | {gbp(r.change)} | {r.status} |"
            for r in sl.head(12).itertuples()
        ],
        "",
        "## 5. Customer concentration (2026)",
        "",
        f"- Top customer {c['top1_share']:.1%}, top 10 {c['top10_share']:.1%}, top 20 {c['top20_share']:.1%} of sales.",
        f"- {c['customers_for_80pct']} of {c['customers']:,} customers make 80% of sales. "
        f"HHI {c['hhi']:.0f} (low concentration).",
        "",
        "## 6. Cross-sell whitespace (indicative)",
        "",
        f"{h['whitespace_customers']} customers do not buy a product family that most similar customers "
        f"in their office buy. Indicative upper bound: {gbp(h['whitespace_gbp'])} a quarter.",
        "",
        "| Tier 1 | Gaps | Indicative £ |",
        "|---|---:|---:|",
        *[
            f"| {t} | {n} | {gbp(v)} |"
            for t, n, v in ws.groupby("t1")
            .agg(n=("customer", "size"), v=("indicative_gbp", "sum"))
            .sort_values("v", ascending=False)
            .itertuples()
        ],
        "",
        "## 7. Two offices, one region",
        "",
        f"In Q1 {route['year']}, Northern Ireland customers bought "
        + ", ".join(f"{gbp(v)} through {k}" for k, v in route["by_bu"].items())
        + f". {route['customers_multi_bu']} of {route['customers']} NI customers order through more than one office.",
        "",
        "## 8. Manager scorecard (Q1 2025 → Q1 2026)",
        "",
        "| Manager | Main BU | Q1 2025 | Q1 2026 | Change | Retention | Won £ | Lost £ | Top account |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|",
        *[
            f"| {r.manager}{' (house)' if r.house_account else ''} | {r.main_bu} | {gbp(r.sales_base)} | {gbp(r.sales_new)} | "
            f"{pct(r.change_pct)} | {r.retention:.0%} | {gbp(r.won_gbp)} | {gbp(r.lost_gbp)} | {r.top_account_share:.0%} |"
            for r in sc.itertuples()
            if r.sales_base > 0
        ],
        "",
        "## 9. Returns and credits (all years, highest rate first)",
        "",
        "| BU | Tier 1 | Gross £ | Credits £ | Rate |",
        "|---|---|---:|---:|---:|",
        *[
            f"| {r.bu} | {r.t1} | {gbp(r.gross_sales)} | {gbp(r.return_gbp)} | {r.return_rate:.1%} |"
            for r in rt.head(8).itertuples()
        ],
        "",
    ]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(L), encoding="utf-8")
    print(f"wrote {path.relative_to(config.ROOT)}")
    return h


def run(df: pd.DataFrame | None = None) -> dict:
    return write_insights_report(df)


if __name__ == "__main__":
    run()

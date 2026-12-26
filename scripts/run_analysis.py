import json
import os
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from scipy import stats

PROC_DIR = os.path.join("data", "processed")
VIS_DIR = "visuals"
os.makedirs(VIS_DIR, exist_ok=True)


def cramers_v(chi2: float, n: int, r: int, c: int) -> float:
    return float(np.sqrt(chi2 / (n * (min(r, c) - 1))))


def main():
    df = pd.read_csv(
        os.path.join(PROC_DIR, "olist_orders_master.csv"),
        parse_dates=[
            "order_purchase_timestamp",
            "order_delivered_carrier_date",
            "order_delivered_customer_date",
            "order_estimated_delivery_date",
        ],
    )
    deliv = df[df["is_valid_delivered"] == 1].copy()
    rev = deliv[deliv["review_score"].notna()].copy()
    rev["is_one_star"] = (rev["review_score"] == 1).astype(int)

    # --- 1. Statistical Hypothesis Tests ---
    ct_late = pd.crosstab(rev["is_late"], rev["is_one_star"])
    chi2_late, p_late, _, _ = stats.chi2_contingency(ct_late)
    v_late = cramers_v(chi2_late, len(rev), ct_late.shape[0], ct_late.shape[1])

    ontime_scores = rev.loc[rev["is_late"] == 0, "review_score"]
    late_scores = rev.loc[rev["is_late"] == 1, "review_score"]
    u_stat, p_mwu = stats.mannwhitneyu(ontime_scores, late_scores, alternative="greater")

    # Attribution comparison among late orders: Carrier Transit Late vs Seller Handoff Late
    late_rev = rev[rev["is_late"] == 1]
    ct_attr = pd.crosstab(late_rev["sla_attribution"], late_rev["is_one_star"])
    chi2_attr, p_attr, _, _ = stats.chi2_contingency(ct_attr)

    # First-order SLA breach vs repeat-purchase test
    deliv_sorted = deliv.sort_values("order_purchase_timestamp")
    cust_counts = deliv_sorted.groupby("customer_unique_id")["order_id"].transform("count")
    first_orders = deliv_sorted.assign(total_orders=cust_counts).drop_duplicates("customer_unique_id", keep="first")
    first_orders["is_repeat"] = (first_orders["total_orders"] >= 2).astype(int)
    ct_rep = pd.crosstab(first_orders["is_late"], first_orders["is_repeat"])
    chi2_rep, p_rep, _, _ = stats.chi2_contingency(ct_rep)

    # --- 2. Delay Severity Cliff ---
    def bucket_delay(row):
        if row["is_late"] == 0:
            return "On-Time"
        d = row["delay_days"]
        if d <= 3:
            return "1-3d Late"
        if d <= 7:
            return "4-7d Late"
        if d <= 14:
            return "8-14d Late"
        return "15+d Late"

    bucket_order = ["On-Time", "1-3d Late", "4-7d Late", "8-14d Late", "15+d Late"]
    rev["delay_bucket"] = rev.apply(bucket_delay, axis=1)
    cliff = (
        rev.groupby("delay_bucket", as_index=False)
        .agg(
            orders=("order_id", "count"),
            avg_review=("review_score", "mean"),
            one_star_pct=("is_one_star", lambda s: s.mean() * 100),
        )
    )
    cliff["delay_bucket"] = pd.Categorical(cliff["delay_bucket"], categories=bucket_order, ordered=True)
    cliff = cliff.sort_values("delay_bucket").reset_index(drop=True)
    cliff.to_csv(os.path.join(PROC_DIR, "delay_cliff_summary.csv"), index=False)

    # --- 3. State & Category Aggregations ---
    state_agg = (
        deliv.groupby("customer_state", as_index=False)
        .agg(
            delivered_orders=("order_id", "count"),
            gmv_brl=("order_value", "sum"),
            late_rate_pct=("is_late", lambda s: s.mean() * 100),
            carrier_late_pct=("sla_attribution", lambda s: (s == "Carrier Transit Late").mean() * 100),
            seller_late_pct=("sla_attribution", lambda s: (s == "Seller Handoff Late").mean() * 100),
            median_delivery_days=("delivery_days", "median"),
            median_freight_ratio_pct=("freight_to_price_ratio", lambda s: s.median() * 100),
            avg_review=("review_score", "mean"),
        )
    )
    state_major = state_agg[state_agg["delivered_orders"] >= 500].sort_values("late_rate_pct", ascending=False)
    state_major.to_csv(os.path.join(PROC_DIR, "state_sla_summary.csv"), index=False)

    cat_agg = (
        deliv[deliv["primary_category"] != "unknown"]
        .groupby("primary_category", as_index=False)
        .agg(
            delivered_orders=("order_id", "count"),
            gmv_brl=("order_value", "sum"),
            late_rate_pct=("is_late", lambda s: s.mean() * 100),
            median_freight_ratio_pct=("freight_to_price_ratio", lambda s: s.median() * 100),
            avg_review=("review_score", "mean"),
            one_star_pct=("review_score", lambda s: (s.dropna() == 1).mean() * 100),
        )
    )
    cat_major = cat_agg[cat_agg["delivered_orders"] >= 1000].sort_values("late_rate_pct", ascending=False)
    cat_major.to_csv(os.path.join(PROC_DIR, "category_sla_summary.csv"), index=False)

    # --- 4. Monthly SLA Trend (2017-01 to 2018-08) ---
    monthly = (
        deliv[deliv["order_month"].between("2017-01", "2018-08")]
        .groupby("order_month", as_index=False)
        .agg(
            delivered_orders=("order_id", "count"),
            late_rate_pct=("is_late", lambda s: s.mean() * 100),
            median_delivery_days=("delivery_days", "median"),
        )
        .sort_values("order_month")
    )
    monthly.to_csv(os.path.join(PROC_DIR, "monthly_sla_trend.csv"), index=False)

    # --- 5. Customer RFM Segmentation (on customer_unique_id) ---
    ref_date = deliv["order_purchase_timestamp"].max() + pd.Timedelta(days=1)
    rfm = (
        deliv.groupby("customer_unique_id", as_index=False)
        .agg(
            recency_days=("order_purchase_timestamp", lambda s: (ref_date - s.max()).days),
            frequency=("order_id", "count"),
            monetary_brl=("order_value", "sum"),
            ever_late=("is_late", "max"),
        )
    )
    mon_p75 = rfm["monetary_brl"].quantile(0.75)

    def assign_segment(row):
        if row["frequency"] >= 2:
            return "Repeat Loyal"
        if row["recency_days"] <= 120 and row["monetary_brl"] >= mon_p75:
            return "Recent High-Value"
        if row["recency_days"] <= 120:
            return "Recent Standard"
        if row["monetary_brl"] >= mon_p75:
            return "At-Risk High-Value"
        return "Dormant One-Time"

    rfm["segment"] = rfm.apply(assign_segment, axis=1)
    rfm_summary = (
        rfm.groupby("segment", as_index=False)
        .agg(
            customers=("customer_unique_id", "count"),
            customer_share_pct=("customer_unique_id", lambda s: len(s) / len(rfm) * 100),
            total_gmv_brl=("monetary_brl", "sum"),
            gmv_share_pct=("monetary_brl", lambda s: s.sum() / rfm["monetary_brl"].sum() * 100),
            avg_recency_days=("recency_days", "mean"),
            avg_monetary_brl=("monetary_brl", "mean"),
            ever_late_pct=("ever_late", lambda s: s.mean() * 100),
        )
        .sort_values("total_gmv_brl", ascending=False)
    )
    rfm_summary.to_csv(os.path.join(PROC_DIR, "rfm_summary.csv"), index=False)

    # --- 6. Charts ---
    plt.rcParams.update({"axes.spines.top": False, "axes.spines.right": False, "font.size": 10})

    # Chart 1: Delay Severity Cliff
    fig, ax1 = plt.subplots(figsize=(8.5, 4.8))
    bars = ax1.bar(cliff["delay_bucket"], cliff["one_star_pct"], color=["#2E7D32", "#F9A825", "#EF6C00", "#D84315", "#B71C1C"], width=0.58)
    ax1.set_ylabel("1-Star Review Rate (%)", color="#B71C1C", fontweight="bold")
    ax1.set_ylim(0, 80)
    for b, val in zip(bars, cliff["one_star_pct"]):
        ax1.text(b.get_x() + b.get_width() / 2, val + 1.5, f"{val:.1f}%", ha="center", va="bottom", fontweight="bold")
    ax2 = ax1.twinx()
    ax2.spines["top"].set_visible(False)
    ax2.plot(cliff["delay_bucket"], cliff["avg_review"], color="#1565C0", marker="o", linewidth=2.2, label="Avg Review Score")
    ax2.set_ylabel("Average Review Score (1-5)", color="#1565C0", fontweight="bold")
    ax2.set_ylim(1, 5)
    ax1.set_title("Customer Satisfaction Cliff by Delivery Delay Severity", fontweight="bold", pad=12)
    fig.tight_layout()
    fig.savefig(os.path.join(VIS_DIR, "01_delay_severity_review_cliff.png"), dpi=160)
    plt.close(fig)

    # Chart 2: Top 10 Worst States by SLA Breach (Carrier vs Seller)
    top10_states = state_major.head(10).iloc[::-1]
    fig, ax = plt.subplots(figsize=(8.5, 5.0))
    ax.barh(top10_states["customer_state"], top10_states["carrier_late_pct"], color="#C62828", label="Carrier Transit Late")
    ax.barh(
        top10_states["customer_state"],
        top10_states["seller_late_pct"],
        left=top10_states["carrier_late_pct"],
        color="#FB8C00",
        label="Seller Handoff Late",
    )
    for i, row in enumerate(top10_states.itertuples(index=False)):
        ax.text(row.late_rate_pct + 0.35, i, f"{row.late_rate_pct:.1f}% (n={row.delivered_orders:,})", va="center", fontsize=9)
    ax.set_xlabel("SLA Breach Rate (%)")
    ax.set_xlim(0, top10_states["late_rate_pct"].max() + 5.5)
    ax.set_title("Top 10 States by SLA Breach Rate (>=500 Delivered Orders)", fontweight="bold", pad=12)
    ax.legend(loc="lower right")
    fig.tight_layout()
    fig.savefig(os.path.join(VIS_DIR, "02_sla_attribution_by_state.png"), dpi=160)
    plt.close(fig)

    # Chart 3: Monthly Delivered Orders & SLA Breach Rate
    fig, ax1 = plt.subplots(figsize=(9.5, 4.6))
    ax1.bar(monthly["order_month"], monthly["delivered_orders"], color="#CFD8DC", label="Delivered Orders")
    ax1.set_ylabel("Delivered Orders", color="#455A64", fontweight="bold")
    ax1.tick_params(axis="x", rotation=45)
    ax2 = ax1.twinx()
    ax2.spines["top"].set_visible(False)
    ax2.plot(monthly["order_month"], monthly["late_rate_pct"], color="#C62828", marker="o", linewidth=2.2, label="SLA Breach %")
    ax2.set_ylabel("SLA Breach Rate (%)", color="#C62828", fontweight="bold")
    ax1.set_title("Monthly Order Volume vs. Delivery SLA Breach Rate (2017–2018)", fontweight="bold", pad=12)
    fig.tight_layout()
    fig.savefig(os.path.join(VIS_DIR, "03_monthly_sla_trend.png"), dpi=160)
    plt.close(fig)

    # Chart 4: Top 12 Volume Categories — Freight Ratio vs Late Rate
    top12_cat = cat_major.sort_values("delivered_orders", ascending=False).head(12).sort_values("median_freight_ratio_pct")
    fig, ax = plt.subplots(figsize=(9.0, 5.2))
    y = np.arange(len(top12_cat))
    ax.barh(y - 0.18, top12_cat["median_freight_ratio_pct"], height=0.36, color="#1976D2", label="Median Freight / Price (%)")
    ax.barh(y + 0.18, top12_cat["late_rate_pct"], height=0.36, color="#E53935", label="SLA Breach Rate (%)")
    ax.set_yticks(y)
    ax.set_yticklabels(top12_cat["primary_category"])
    ax.set_xlabel("Percentage (%)")
    ax.set_title("Top 12 Categories by Volume: Freight Burden vs. Late Delivery Rate", fontweight="bold", pad=12)
    ax.legend(loc="lower right")
    fig.tight_layout()
    fig.savefig(os.path.join(VIS_DIR, "04_freight_ratio_by_category.png"), dpi=160)
    plt.close(fig)

    # --- 7. Save Key Metrics JSON & Print Report ---
    ontime_1star = float(rev.loc[rev["is_late"] == 0, "is_one_star"].mean() * 100)
    late_1star = float(rev.loc[rev["is_late"] == 1, "is_one_star"].mean() * 100)
    rep_ontime = float(first_orders.loc[first_orders["is_late"] == 0, "is_repeat"].mean() * 100)
    rep_late = float(first_orders.loc[first_orders["is_late"] == 1, "is_repeat"].mean() * 100)
    overall_rep = float((rfm["frequency"] >= 2).mean() * 100)

    metrics = {
        "valid_delivered_orders": int(len(deliv)),
        "reviewed_delivered_orders": int(len(rev)),
        "unique_delivered_customers": int(len(rfm)),
        "total_gmv_brl": round(float(deliv["order_value"].sum()), 2),
        "total_freight_brl": round(float(deliv["freight_value"].sum()), 2),
        "overall_late_rate_pct": round(float(deliv["is_late"].mean() * 100), 2),
        "carrier_share_of_late_pct": round(float((deliv.loc[deliv["is_late"] == 1, "sla_attribution"] == "Carrier Transit Late").mean() * 100), 2),
        "seller_share_of_late_pct": round(float((deliv.loc[deliv["is_late"] == 1, "sla_attribution"] == "Seller Handoff Late").mean() * 100), 2),
        "ontime_avg_review": round(float(ontime_scores.mean()), 2),
        "late_avg_review": round(float(late_scores.mean()), 2),
        "ontime_one_star_pct": round(ontime_1star, 2),
        "late_one_star_pct": round(late_1star, 2),
        "one_star_risk_multiplier": round(late_1star / ontime_1star, 2),
        "chi2_late_1star": round(float(chi2_late), 2),
        "p_late_1star": float(p_late),
        "cramers_v_late_1star": round(v_late, 4),
        "mwu_p_review": float(p_mwu),
        "chi2_attr_1star": round(float(chi2_attr), 2),
        "p_attr_1star": float(p_attr),
        "overall_repeat_rate_pct": round(overall_rep, 2),
        "first_order_ontime_repeat_pct": round(rep_ontime, 2),
        "first_order_late_repeat_pct": round(rep_late, 2),
        "p_first_order_repeat": round(float(p_rep), 4),
    }
    with open(os.path.join(PROC_DIR, "key_metrics.json"), "w", encoding="utf-8") as f:
        json.dump(metrics, f, indent=2)

    print("=== HYPOTHESIS TESTS (REVIEWED DELIVERED ORDERS) ===")
    print(f"On-Time: avg={metrics['ontime_avg_review']} | 1-star={metrics['ontime_one_star_pct']}%")
    print(f"Late:    avg={metrics['late_avg_review']} | 1-star={metrics['late_one_star_pct']}% ({metrics['one_star_risk_multiplier']}x risk)")
    print(f"Chi-Square (Late vs 1-Star): chi2={metrics['chi2_late_1star']}, p={metrics['p_late_1star']:.3e}, Cramers V={metrics['cramers_v_late_1star']}")
    print(f"Mann-Whitney U (Review Score): p={metrics['mwu_p_review']:.3e}")
    print(f"Late Attribution 1-Star Chi-Square (Carrier vs Seller): chi2={metrics['chi2_attr_1star']}, p={metrics['p_attr_1star']:.3e}")
    print(f"Repeat Rate (Overall): {metrics['overall_repeat_rate_pct']}% | 1st On-Time={rep_ontime:.2f}% vs 1st Late={rep_late:.2f}% (p={metrics['p_first_order_repeat']})")

    print("\n=== DELAY SEVERITY CLIFF ===")
    print(cliff.to_string(index=False))

    print("\n=== TOP 5 WORST STATES (>=500 ORDERS) ===")
    print(state_major.head(5)[["customer_state", "delivered_orders", "late_rate_pct", "carrier_late_pct", "seller_late_pct", "median_freight_ratio_pct"]].to_string(index=False))

    print("\n=== PEAK SLA BREACH MONTHS ===")
    print(monthly.sort_values("late_rate_pct", ascending=False).head(3).to_string(index=False))

    print("\n=== RFM CUSTOMER SEGMENTS ===")
    print(rfm_summary[["segment", "customers", "customer_share_pct", "gmv_share_pct", "avg_monetary_brl"]].to_string(index=False))


if __name__ == "__main__":
    main()

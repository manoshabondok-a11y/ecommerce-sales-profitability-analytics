"""
Stage 4 - Data Analysis Using Python (EDA + Statistical Analysis + Feature Preparation)
Business problem: impact of discounts on profit and profit margin in e-commerce.
Input : warehouse_data/*.csv  (from etl_warehouse.py)
Output: eda_outputs/figures, eda_outputs/tables, eda_outputs/features, eda_outputs/eda_report.txt
"""
from pathlib import Path

import numpy as np
import pandas as pd
import matplotlib

matplotlib.use("Agg")  # save figures to files, no pop-up windows
import matplotlib.pyplot as plt

try:
    from scipy import stats
except ImportError:
    stats = None

BASE_DIR = Path(__file__).resolve().parent
WH_DIR = BASE_DIR / "warehouse_data"
OUT_DIR = BASE_DIR / "eda_outputs"
FIG_DIR, TAB_DIR, FEAT_DIR = OUT_DIR / "figures", OUT_DIR / "tables", OUT_DIR / "features"
for d in (FIG_DIR, TAB_DIR, FEAT_DIR):
    d.mkdir(parents=True, exist_ok=True)

# Optional: exclude statuses from analysis, e.g. ["Cancelled", "Returned"]. Empty = keep all.
EXCLUDE_STATUSES = []

TIER_ORDER = ["0-5%", "5-15%", "15-25%", "25%+"]
NET, PROF, DISC, GROSS = "net_sales_usd", "profit_usd", "discount_amount_usd", "gross_sales_usd"
REPORT = []


def log(msg=""):
    print(msg)
    REPORT.append(str(msg))


def save_fig(fig, name):
    fig.tight_layout()
    fig.savefig(FIG_DIR / name, dpi=130)
    plt.close(fig)


def save_table(df, name):
    df.to_csv(TAB_DIR / name, index=False)


def add_dim(df, dim, key):
    cols = [key] + [c for c in dim.columns if c not in df.columns]
    return df.merge(dim[cols].drop_duplicates(subset=[key]), on=key, how="left")


def summarize(df, by):
    g = df.groupby(by, observed=True).agg(
        items=("order_id", "size"),
        gross_sales=(GROSS, "sum"),
        net_sales=(NET, "sum"),
        discount_amount=(DISC, "sum"),
        profit=(PROF, "sum"),
        avg_discount_pct=("discount_percentage", "mean"),
        loss_items_share=("is_loss_making", "mean"),
    )
    g["avg_discount_pct"] *= 100
    g["loss_items_share"] *= 100
    g["margin_pct"] = g["profit"] / g["net_sales"].replace(0, np.nan) * 100
    return g.reset_index()


# ----------------------------------------------------------------------------
# 0. Load & prepare
# ----------------------------------------------------------------------------
def load_data():
    fact = pd.read_csv(WH_DIR / "Fact_Order_Items.csv", low_memory=False)
    dim_product = pd.read_csv(WH_DIR / "Dim_Product.csv", low_memory=False)
    dim_customer = pd.read_csv(WH_DIR / "Dim_Customer.csv", low_memory=False)
    dim_date = pd.read_csv(WH_DIR / "Dim_Date.csv", low_memory=False)

    required = ["order_id", "product_id", "customer_id", "date_id", "quantity",
                "unit_price", "discount_percentage", NET, PROF, DISC, GROSS]
    missing = [c for c in required if c not in fact.columns]
    if missing:
        raise ValueError(f"Missing columns in Fact_Order_Items: {missing}")

    df = add_dim(fact, dim_date, "date_id")
    df = add_dim(df, dim_product, "product_id")
    df = add_dim(df, dim_customer, "customer_id")

    if EXCLUDE_STATUSES and "order_status" in df.columns:
        before = len(df)
        df = df[~df["order_status"].isin(EXCLUDE_STATUSES)].copy()
        log(f"Excluded statuses {EXCLUDE_STATUSES}: {before - len(df):,} rows removed")

    df["full_date"] = pd.to_datetime(df["full_date"], errors="coerce")
    df["year_month"] = df["full_date"].dt.to_period("M").astype(str)
    df["profit_margin_pct"] = (df[PROF] / df[NET].replace(0, np.nan) * 100).replace([np.inf, -np.inf], np.nan)
    df["is_loss_making"] = (df[PROF] < 0).astype(int)
    df["is_high_discount"] = (df["discount_percentage"] >= 0.15).astype(int)
    df["discount_tier"] = pd.cut(df["discount_percentage"], bins=[-np.inf, 0.05, 0.15, 0.25, np.inf],
                                 labels=TIER_ORDER)  # same boundaries as the OLAP view

    max_d = float(df["discount_percentage"].max())
    edges = np.arange(0, max_d + 0.05 + 1e-9, 0.05)
    labels = [f"{round(edges[i] * 100)}-{round(edges[i + 1] * 100)}%" for i in range(len(edges) - 1)]
    df["discount_bin"] = pd.cut(df["discount_percentage"], bins=edges, labels=labels, include_lowest=True)
    return df


# ----------------------------------------------------------------------------
# 1. Data quality & overview
# ----------------------------------------------------------------------------
def data_quality(df):
    log("=" * 70 + "\n1. DATA OVERVIEW & QUALITY\n" + "=" * 70)
    log(f"Rows: {len(df):,} | Columns: {df.shape[1]} | Orders: {df['order_id'].nunique():,} | "
        f"Customers: {df['customer_id'].nunique():,} | Products: {df['product_id'].nunique():,}")
    log(f"Date range: {df['full_date'].min().date()} -> {df['full_date'].max().date()}")

    miss = df.isna().sum()
    miss = miss[miss > 0].sort_values(ascending=False).to_frame("missing_count")
    miss["missing_pct"] = (miss["missing_count"] / len(df) * 100).round(2)
    log("\nColumns with missing values:\n" + (miss.to_string() if len(miss) else "None"))
    save_table(miss.reset_index().rename(columns={"index": "column"}), "missing_values.csv")

    log(f"\nFully duplicated rows: {int(df.duplicated().sum()):,}")

    num_cols = [c for c in ["quantity", "unit_price", "discount_percentage", GROSS, DISC, NET, PROF,
                            "profit_margin_pct"] if c in df.columns]
    desc = df[num_cols].describe().T
    log("\nDescriptive statistics:\n" + desc.round(3).to_string())
    save_table(desc.reset_index().rename(columns={"index": "metric"}), "descriptive_stats.csv")

    rows = []
    for c in num_cols:
        s = df[c].dropna()
        q1, q3 = s.quantile(0.25), s.quantile(0.75)
        iqr = q3 - q1
        n_out = int(((s < q1 - 1.5 * iqr) | (s > q3 + 1.5 * iqr)).sum())
        rows.append({"metric": c, "outliers_iqr": n_out, "outliers_pct": round(n_out / len(s) * 100, 2)})
    out = pd.DataFrame(rows)
    log("\nOutliers (IQR rule) - kept in data, reported only:\n" + out.to_string(index=False))
    save_table(out, "outliers_iqr.csv")

    if "order_status" in df.columns:
        log("\nOrder status:\n" + df["order_status"].value_counts(dropna=False).to_string())

    tot_net, tot_profit = df[NET].sum(), df[PROF].sum()
    log("\n--- Overall KPIs (USD) ---")
    log(f"Gross Sales: {df[GROSS].sum():,.0f} | Net Sales: {tot_net:,.0f} | Discounts: {df[DISC].sum():,.0f} | "
        f"Profit: {tot_profit:,.0f}")
    log(f"Weighted profit margin: {tot_profit / tot_net * 100:.2f}% | "
        f"Weighted discount rate: {df[DISC].sum() / df[GROSS].sum() * 100:.2f}% | "
        f"Loss-making items: {df['is_loss_making'].mean() * 100:.2f}%")


# ----------------------------------------------------------------------------
# 2. Univariate distributions
# ----------------------------------------------------------------------------
def univariate(df):
    log("\n" + "=" * 70 + "\n2. DISTRIBUTIONS\n" + "=" * 70)
    cols = [("discount_percentage", None), ("unit_price", 0.99), ("quantity", 0.99),
            (NET, 0.99), (PROF, 0.99), ("profit_margin_pct", 0.99)]
    fig, axes = plt.subplots(2, 3, figsize=(15, 8))
    for ax, (c, clip) in zip(axes.ravel(), cols):
        s = df[c].dropna()
        if clip:
            s = s[(s >= s.quantile(1 - clip)) & (s <= s.quantile(clip))]
        ax.hist(s, bins=50, color="#3b6ea5", edgecolor="white")
        ax.set_title(c + (" (1%-99% range)" if clip else ""))
    save_fig(fig, "01_distributions.png")

    tier = df["discount_tier"].value_counts().reindex(TIER_ORDER)
    fig, ax = plt.subplots(figsize=(6, 4))
    ax.bar(tier.index.astype(str), tier.values, color="#3b6ea5")
    ax.set_title("Items count by discount tier")
    save_fig(fig, "02_discount_tier_counts.png")
    log("Items share by discount tier (%):\n" + (tier / tier.sum() * 100).round(2).to_string())


# ----------------------------------------------------------------------------
# 3. Trends over time
# ----------------------------------------------------------------------------
def trends(df):
    log("\n" + "=" * 70 + "\n3. TRENDS\n" + "=" * 70)
    monthly = summarize(df, "year_month").sort_values("year_month")
    save_table(monthly, "monthly_trend.csv")

    fig, axes = plt.subplots(2, 1, figsize=(13, 8), sharex=True)
    axes[0].plot(monthly["year_month"], monthly["net_sales"], label="Net Sales", marker="o", ms=3)
    axes[0].plot(monthly["year_month"], monthly["profit"], label="Profit", marker="o", ms=3)
    axes[0].set_title("Monthly Net Sales vs Profit (USD)")
    axes[0].legend()
    axes[1].plot(monthly["year_month"], monthly["margin_pct"], label="Weighted margin %", color="green")
    axes[1].plot(monthly["year_month"], monthly["avg_discount_pct"], label="Avg discount %", color="red")
    axes[1].set_title("Monthly margin % vs average discount %")
    axes[1].legend()
    step = max(1, len(monthly) // 12)
    axes[1].set_xticks(range(0, len(monthly), step))
    axes[1].set_xticklabels(monthly["year_month"].iloc[::step], rotation=45)
    save_fig(fig, "03_monthly_trends.png")

    if len(monthly) > 2:
        corr = monthly["avg_discount_pct"].corr(monthly["margin_pct"])
        log(f"Monthly correlation (avg discount % vs margin %): {corr:.3f}")

    yearly = summarize(df, "year")
    log("\nYearly summary:\n" + yearly.round(2).to_string(index=False))
    save_table(yearly, "yearly_summary.csv")

    seas = summarize(df, "month").sort_values("month")
    save_table(seas, "seasonality_by_month.csv")
    fig, ax = plt.subplots(figsize=(9, 4))
    ax.bar(seas["month"].astype(int), seas["margin_pct"], color="#3b6ea5")
    ax.set_title("Weighted profit margin % by calendar month")
    ax.set_xlabel("month")
    save_fig(fig, "04_seasonality_margin.png")


# ----------------------------------------------------------------------------
# 4. Discount impact (core of the business problem)
# ----------------------------------------------------------------------------
def discount_impact(df):
    log("\n" + "=" * 70 + "\n4. DISCOUNT IMPACT ON PROFIT & MARGIN\n" + "=" * 70)
    tiers = summarize(df, "discount_tier")
    tiers["sales_share_pct"] = tiers["net_sales"] / tiers["net_sales"].sum() * 100
    tiers["profit_share_pct"] = tiers["profit"] / tiers["profit"].sum() * 100
    log(tiers.round(2).to_string(index=False))
    save_table(tiers, "discount_tier_summary.csv")

    fig, axes = plt.subplots(1, 3, figsize=(16, 4.5))
    axes[0].bar(tiers["discount_tier"].astype(str), tiers["margin_pct"], color="#3b6ea5")
    axes[0].axhline(0, color="black", lw=0.8)
    axes[0].set_title("Weighted margin % by discount tier")
    axes[1].bar(tiers["discount_tier"].astype(str), tiers["loss_items_share"], color="#c0392b")
    axes[1].set_title("% of loss-making items by tier")
    x = np.arange(len(tiers))
    axes[2].bar(x - 0.2, tiers["sales_share_pct"], 0.4, label="Net sales share %")
    axes[2].bar(x + 0.2, tiers["profit_share_pct"], 0.4, label="Profit share %")
    axes[2].set_xticks(x)
    axes[2].set_xticklabels(tiers["discount_tier"].astype(str))
    axes[2].legend()
    axes[2].set_title("Sales share vs profit share")
    save_fig(fig, "05_discount_tier_impact.png")

    # Margin distribution per tier
    data = [df.loc[df["discount_tier"] == t, "profit_margin_pct"].dropna().clip(-150, 150) for t in TIER_ORDER]
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.boxplot(data, showfliers=False)
    ax.set_xticklabels(TIER_ORDER)
    ax.set_title("Profit margin % distribution by discount tier (clipped at +-150)")
    ax.axhline(0, color="black", lw=0.8)
    save_fig(fig, "06_margin_boxplot_by_tier.png")

    # Discount vs margin scatter (sample)
    s = df[["discount_percentage", "profit_margin_pct"]].dropna().sample(min(20000, len(df)), random_state=42)
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.scatter(s["discount_percentage"] * 100, s["profit_margin_pct"].clip(-150, 150), s=4, alpha=0.2)
    ax.set_xlabel("discount %")
    ax.set_ylabel("profit margin %")
    ax.set_title("Discount vs margin (20k sample)")
    save_fig(fig, "07_scatter_discount_margin.png")

    # Fine bins (5% steps): where does margin turn negative?
    fine = summarize(df, "discount_bin")
    log("\nFine discount bins (5% steps):\n" + fine.round(2).to_string(index=False))
    save_table(fine, "discount_fine_bins.csv")

    # Category x tier heatmap
    if "product_category" in df.columns:
        cs = summarize(df, ["product_category", "discount_tier"])
        piv = cs.pivot(index="product_category", columns="discount_tier", values="margin_pct")[TIER_ORDER]
        save_table(piv.reset_index(), "margin_category_x_tier.csv")
        fig, ax = plt.subplots(figsize=(8, max(4, 0.45 * len(piv))))
        im = ax.imshow(piv.values, cmap="RdYlGn", aspect="auto")
        ax.set_xticks(range(len(TIER_ORDER)))
        ax.set_xticklabels(TIER_ORDER)
        ax.set_yticks(range(len(piv)))
        ax.set_yticklabels(piv.index)
        for i in range(piv.shape[0]):
            for j in range(piv.shape[1]):
                v = piv.values[i, j]
                if not np.isnan(v):
                    ax.text(j, i, f"{v:.1f}", ha="center", va="center", fontsize=8)
        fig.colorbar(im, ax=ax, label="margin %")
        ax.set_title("Weighted margin % : category x discount tier")
        save_fig(fig, "08_heatmap_category_tier.png")

        # Break-even discount per category
        top = df.groupby("product_category")[NET].sum().sort_values(ascending=False).index
        rows = []
        for c in top:
            sub = summarize(df[df["product_category"] == c], "discount_bin")
            sub = sub[sub["items"] >= 30]
            neg = sub[sub["margin_pct"] < 0]
            rows.append({"product_category": c,
                         "first_negative_margin_bin": str(neg.iloc[0]["discount_bin"]) if len(neg) else "none"})
        be = pd.DataFrame(rows)
        log("\nFirst discount bin with negative margin per category (bins with >=30 items):\n"
            + be.to_string(index=False))
        save_table(be, "break_even_discount_by_category.csv")

        fig, ax = plt.subplots(figsize=(10, 5))
        for c in list(top[:6]):
            sub = summarize(df[df["product_category"] == c], "discount_bin")
            ax.plot(sub["discount_bin"].astype(str), sub["margin_pct"], marker="o", label=c)
        ax.axhline(0, color="black", lw=0.8)
        ax.legend()
        ax.tick_params(axis="x", rotation=45)
        ax.set_title("Margin % vs discount level (top 6 categories by sales)")
        save_fig(fig, "09_margin_vs_discount_by_category.png")


# ----------------------------------------------------------------------------
# 5. Breakdown by business dimensions
# ----------------------------------------------------------------------------
def dimension_breakdowns(df):
    log("\n" + "=" * 70 + "\n5. BREAKDOWN BY DIMENSIONS\n" + "=" * 70)
    dims = ["product_category", "product_subcategory", "customer_segment", "region",
            "sales_channel", "payment_method", "shipping_method", "warehouse", "order_status"]
    for i, c in enumerate([d for d in dims if d in df.columns], start=1):
        t = summarize(df, c).sort_values("net_sales", ascending=False)
        save_table(t, f"breakdown_{c}.csv")
        log(f"\n[{c}] top rows:\n" + t.head(8).round(2).to_string(index=False))
        p = t.head(15).sort_values("margin_pct")
        fig, ax = plt.subplots(figsize=(8, max(3, 0.35 * len(p))))
        ax.barh(p[c].astype(str), p["margin_pct"], color="#3b6ea5")
        ax.axvline(0, color="black", lw=0.8)
        ax.set_title(f"Weighted margin % by {c} (top 15 by net sales)")
        save_fig(fig, f"10_breakdown_{c}.png")


# ----------------------------------------------------------------------------
# 6. Correlation & statistical tests
# ----------------------------------------------------------------------------
def statistics(df):
    log("\n" + "=" * 70 + "\n6. CORRELATION & STATISTICAL TESTS\n" + "=" * 70)
    cols = [c for c in ["quantity", "unit_price", "discount_percentage", GROSS, DISC, "tax_amount_usd",
                        "shipping_cost_usd", NET, "product_cost_usd", PROF, "profit_margin_pct"]
            if c in df.columns]
    corr = df[cols].corr(method="spearman")
    save_table(corr.reset_index().rename(columns={"index": "feature"}), "spearman_correlation.csv")
    fig, ax = plt.subplots(figsize=(9, 7))
    im = ax.imshow(corr.values, cmap="coolwarm", vmin=-1, vmax=1)
    ax.set_xticks(range(len(cols)))
    ax.set_xticklabels(cols, rotation=60, ha="right")
    ax.set_yticks(range(len(cols)))
    ax.set_yticklabels(cols)
    for i in range(len(cols)):
        for j in range(len(cols)):
            ax.text(j, i, f"{corr.values[i, j]:.2f}", ha="center", va="center", fontsize=7)
    fig.colorbar(im, ax=ax)
    ax.set_title("Spearman correlation matrix")
    save_fig(fig, "11_correlation_heatmap.png")
    log("Spearman correlation with profit_margin_pct:\n" + corr["profit_margin_pct"].round(3).to_string())

    if stats is None:
        log("\n(scipy not installed -> statistical tests skipped. Run: pip install scipy)")
        return
    s = df[["discount_percentage", "profit_margin_pct", "discount_tier"]].dropna()
    s = s.sample(min(100000, len(s)), random_state=42)
    rho, p = stats.spearmanr(s["discount_percentage"], s["profit_margin_pct"])
    log(f"\nSpearman discount% vs margin%: rho={rho:.4f}, p-value={p:.3g}")
    groups = [s.loc[s["discount_tier"] == t, "profit_margin_pct"] for t in TIER_ORDER]
    groups = [g for g in groups if len(g) > 1]
    if len(groups) >= 2:
        h, p = stats.kruskal(*groups)
        log(f"Kruskal-Wallis (margin differs across discount tiers): H={h:.2f}, p-value={p:.3g}")
        log("Interpretation: p < 0.05 => margin distribution differs significantly across tiers.")


# ----------------------------------------------------------------------------
# 7. Feature preparation for Stage 5 (Data Mining)
# ----------------------------------------------------------------------------
def build_features(df):
    log("\n" + "=" * 70 + "\n7. FEATURE PREPARATION FOR DATA MINING\n" + "=" * 70)

    # (a) Item-level dataset -> Classification (target: is_loss_making)
    # Note: do NOT use profit/net-sales-derived columns as inputs when predicting is_loss_making (leakage).
    keep = ["order_id", "product_id", "customer_id", "date_id", "quantity", "unit_price",
            "discount_percentage", "discount_tier", "is_high_discount", "product_category",
            "product_subcategory", "customer_segment", "region", "sales_channel", "payment_method",
            "shipping_method", "warehouse", "order_status", "month", "quarter", "day_name",
            GROSS, NET, PROF, "profit_margin_pct", "is_loss_making"]
    item_df = df[[c for c in keep if c in df.columns]].copy()
    item_df.to_csv(FEAT_DIR / "features_item_level.csv", index=False)
    log(f"Saved features_item_level.csv: {item_df.shape}")
    log("Target balance (is_loss_making):\n" + item_df["is_loss_making"].value_counts(normalize=True).round(4).to_string())

    # (b) Customer-level dataset -> Clustering (RFM + discount behaviour)
    ref_date = df["full_date"].max() + pd.Timedelta(days=1)
    g = df.groupby("customer_id")
    cust = pd.DataFrame({
        "n_orders": g["order_id"].nunique(),
        "n_items": g.size(),
        "total_quantity": g["quantity"].sum(),
        "total_net_sales": g[NET].sum(),
        "total_profit": g[PROF].sum(),
        "total_discount_amount": g[DISC].sum(),
        "avg_discount_pct": g["discount_percentage"].mean() * 100,
        "discounted_items_share": g["discount_percentage"].apply(lambda s: (s > 0).mean()),
        "high_discount_share": g["is_high_discount"].mean(),
        "loss_items_share": g["is_loss_making"].mean(),
        "recency_days": (ref_date - g["full_date"].max()).dt.days,
        "tenure_days": (g["full_date"].max() - g["full_date"].min()).dt.days,
    })
    cust["margin_pct"] = cust["total_profit"] / cust["total_net_sales"].replace(0, np.nan) * 100
    cust["avg_order_value"] = cust["total_net_sales"] / cust["n_orders"]
    for c in ["customer_segment", "region"]:
        if c in df.columns:
            cust[c] = g[c].first()
    cust = cust.reset_index()
    cust.to_csv(FEAT_DIR / "features_customer_level.csv", index=False)
    log(f"Saved features_customer_level.csv: {cust.shape}")

    # (c) Product-level dataset -> Clustering / pricing analysis
    if "product_category" in df.columns:
        gp = df.groupby("product_id")
        prod = pd.DataFrame({
            "product_category": gp["product_category"].first(),
            "n_items": gp.size(),
            "avg_unit_price": gp["unit_price"].mean(),
            "avg_discount_pct": gp["discount_percentage"].mean() * 100,
            "total_net_sales": gp[NET].sum(),
            "total_profit": gp[PROF].sum(),
            "loss_items_share": gp["is_loss_making"].mean(),
        })
        prod["margin_pct"] = prod["total_profit"] / prod["total_net_sales"].replace(0, np.nan) * 100
        prod.reset_index().to_csv(FEAT_DIR / "features_product_level.csv", index=False)
        log(f"Saved features_product_level.csv: {prod.shape}")


def main():
    df = load_data()
    data_quality(df)
    univariate(df)
    trends(df)
    discount_impact(df)
    dimension_breakdowns(df)
    statistics(df)
    build_features(df)
    (OUT_DIR / "eda_report.txt").write_text("\n".join(REPORT), encoding="utf-8")
    print(f"\nDone. Outputs saved in: {OUT_DIR}")


if __name__ == "__main__":
    main()
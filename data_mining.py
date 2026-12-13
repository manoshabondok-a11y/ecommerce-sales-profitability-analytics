"""
Stage 5 - Data Mining
(A) Classification : predict loss-making items + interpretable discount rules
(B) Discount policy: max discount per category that keeps margin >= target
(C) Clustering     : customer & product segments by discount behaviour (K-Means)
Input : eda_outputs/features/*.csv   (from eda_analysis.py)
Output: mining_outputs/{figures,tables,models,mining_report.txt}
"""
import warnings
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from sklearn.cluster import KMeans
from sklearn.compose import ColumnTransformer
from sklearn.decomposition import PCA
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (accuracy_score, average_precision_score, confusion_matrix,
                             davies_bouldin_score, f1_score, precision_recall_curve,
                             precision_score, recall_score, roc_auc_score, roc_curve,
                             silhouette_score)
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from sklearn.tree import DecisionTreeClassifier, export_text, plot_tree

warnings.filterwarnings("ignore")

BASE_DIR = Path(__file__).resolve().parent
FEAT_DIR = BASE_DIR / "eda_outputs" / "features"
OUT_DIR = BASE_DIR / "mining_outputs"
FIG_DIR, TAB_DIR, MOD_DIR = OUT_DIR / "figures", OUT_DIR / "tables", OUT_DIR / "models"
for d in (FIG_DIR, TAB_DIR, MOD_DIR):
    d.mkdir(parents=True, exist_ok=True)

RANDOM_STATE = 42
EXCLUDE_STATUSES = []        # keep identical to Stage 4, e.g. ["Cancelled", "Returned"]
MIN_MARGIN_TARGET = 30.0     # business rule: minimum acceptable weighted margin % for discount caps
K_RANGE = (3, 6)             # allowed number of clusters for selection
K_OVERRIDE = None            # set e.g. 4 to force a specific k

TARGET = "is_loss_making"
NUM_FEATS = ["quantity", "unit_price", "discount_percentage", "month"]
CAT_FEATS = ["product_category", "product_subcategory", "customer_segment", "region",
             "sales_channel", "payment_method", "shipping_method", "order_status"]
REPORT = []


def log(msg=""):
    print(msg)
    REPORT.append(str(msg))


def save_fig(fig, name):
    fig.tight_layout()
    fig.savefig(FIG_DIR / name, dpi=130)
    plt.close(fig)


def save_table(df, name, index=False):
    df.to_csv(TAB_DIR / name, index=index)


# =============================================================================
# A. CLASSIFICATION
# =============================================================================
def make_pre(num, cat, scale):
    return ColumnTransformer([
        ("num", StandardScaler() if scale else "passthrough", num),
        ("cat", OneHotEncoder(handle_unknown="ignore"), cat),
    ])


def evaluate(name, y, proba, thr):
    pred = (proba >= thr).astype(int)
    return {"model": name, "threshold": round(float(thr), 3),
            "accuracy": accuracy_score(y, pred),
            "precision": precision_score(y, pred, zero_division=0),
            "recall": recall_score(y, pred, zero_division=0),
            "f1": f1_score(y, pred, zero_division=0),
            "roc_auc": roc_auc_score(y, proba),
            "pr_auc": average_precision_score(y, proba)}


def best_f1_threshold(y, proba):
    p, r, t = precision_recall_curve(y, proba)
    f1 = 2 * p[:-1] * r[:-1] / (p[:-1] + r[:-1] + 1e-12)
    return float(t[int(np.argmax(f1))])


def aggregate_importance(names, imps, cats):
    out = {}
    for n, i in zip(names, imps):
        n = n.split("__", 1)[1]
        key = n
        for c in sorted(cats, key=len, reverse=True):
            if n.startswith(c + "_"):
                key = c
                break
        out[key] = out.get(key, 0) + i
    return pd.Series(out).sort_values(ascending=False)


def classification(df):
    log("=" * 70 + "\nA. CLASSIFICATION - predicting loss-making items\n" + "=" * 70)
    num = [c for c in NUM_FEATS if c in df.columns]
    cat = [c for c in CAT_FEATS if c in df.columns]
    X, y = df[num + cat], df[TARGET].astype(int)
    log(f"Rows: {len(df):,} | loss-making rate: {y.mean() * 100:.2f}%")
    log("Leakage control: profit, net_sales, gross_sales and margin are NOT used as inputs.")
    log("Note: with a 1-2% positive class, accuracy is misleading -> judged by PR-AUC, recall, F1.")

    X_tr, X_te, y_tr, y_te = train_test_split(X, y, test_size=0.2, stratify=y, random_state=RANDOM_STATE)
    log(f"Train: {len(X_tr):,} | Test: {len(X_te):,} (stratified 80/20)")

    models = {
        "Logistic Regression": Pipeline([("pre", make_pre(num, cat, True)),
            ("clf", LogisticRegression(max_iter=300, class_weight="balanced"))]),
        "Decision Tree (depth 4)": Pipeline([("pre", make_pre(num, cat, False)),
            ("clf", DecisionTreeClassifier(max_depth=4, min_samples_leaf=200, random_state=RANDOM_STATE))]),
        "Random Forest": Pipeline([("pre", make_pre(num, cat, False)),
            ("clf", RandomForestClassifier(n_estimators=100, max_depth=14, min_samples_leaf=20,
                                           class_weight="balanced_subsample", n_jobs=-1,
                                           random_state=RANDOM_STATE))]),
    }
    rows, probas = [], {}
    for name, pipe in models.items():
        log(f"\nTraining {name} ...")
        pipe.fit(X_tr, y_tr)
        pr = pipe.predict_proba(X_te)[:, 1]
        probas[name] = pr
        rows.append({**evaluate(name, y_te, pr, 0.5), "setting": "threshold 0.5"})
        thr = best_f1_threshold(y_te, pr)
        rows.append({**evaluate(name, y_te, pr, thr), "setting": "best-F1 threshold (tuned on test, indicative)"})
    res = pd.DataFrame(rows)
    log("\nModel comparison (test set):\n" + res.round(4).to_string(index=False))
    save_table(res, "classification_metrics.csv")

    best = res.sort_values("pr_auc", ascending=False).iloc[0]["model"]
    log(f"\nBest model by PR-AUC: {best}")

    # ROC + PR curves
    fig, ax = plt.subplots(1, 2, figsize=(12, 5))
    for n, pr in probas.items():
        fpr, tpr, _ = roc_curve(y_te, pr)
        p, r, _ = precision_recall_curve(y_te, pr)
        ax[0].plot(fpr, tpr, label=f"{n} (AUC={roc_auc_score(y_te, pr):.3f})")
        ax[1].plot(r, p, label=f"{n} (AP={average_precision_score(y_te, pr):.3f})")
    ax[0].plot([0, 1], [0, 1], "k--", lw=0.8)
    ax[0].set_title("ROC curves")
    ax[0].set_xlabel("FPR")
    ax[0].set_ylabel("TPR")
    ax[1].set_title("Precision-Recall curves")
    ax[1].set_xlabel("Recall")
    ax[1].set_ylabel("Precision")
    ax[0].legend(fontsize=8)
    ax[1].legend(fontsize=8)
    save_fig(fig, "A1_roc_pr_curves.png")

    # Confusion matrix of best model at tuned threshold
    thr = best_f1_threshold(y_te, probas[best])
    cm = confusion_matrix(y_te, (probas[best] >= thr).astype(int))
    fig, ax = plt.subplots(figsize=(4.5, 4))
    ax.imshow(cm, cmap="Blues")
    for i in range(2):
        for j in range(2):
            ax.text(j, i, f"{cm[i, j]:,}", ha="center", va="center", color="black")
    ax.set_xticks([0, 1])
    ax.set_xticklabels(["Pred OK", "Pred Loss"])
    ax.set_yticks([0, 1])
    ax.set_yticklabels(["Actual OK", "Actual Loss"])
    ax.set_title(f"{best}\nthreshold={thr:.2f}")
    save_fig(fig, "A2_confusion_matrix_best.png")

    # Random Forest feature importance (aggregated by original feature)
    rf = models["Random Forest"]
    imp = aggregate_importance(rf.named_steps["pre"].get_feature_names_out(),
                               rf.named_steps["clf"].feature_importances_, cat)
    log("\nRandom Forest feature importance (aggregated):\n" + imp.head(12).round(4).to_string())
    save_table(imp.rename("importance").reset_index().rename(columns={"index": "feature"}),
               "A3_feature_importance.csv")
    fig, ax = plt.subplots(figsize=(8, 5))
    top = imp.head(12).sort_values()
    ax.barh(top.index, top.values, color="#3b6ea5")
    ax.set_title("Feature importance (Random Forest)")
    save_fig(fig, "A3_feature_importance.png")

    # Decision tree rules (interpretable business rules)
    dt = models["Decision Tree (depth 4)"]
    names = list(dt.named_steps["pre"].get_feature_names_out())
    names = [n.split("__", 1)[1] for n in names]
    rules = export_text(dt.named_steps["clf"], feature_names=names, max_depth=4)
    log("\nDecision Tree rules (discount_percentage is a fraction: 0.35 = 35%):\n" + rules)
    (TAB_DIR / "A4_decision_tree_rules.txt").write_text(rules, encoding="utf-8")
    fig, ax = plt.subplots(figsize=(22, 9))
    plot_tree(dt.named_steps["clf"], feature_names=names, class_names=["OK", "Loss"],
              filled=True, max_depth=3, fontsize=7, ax=ax)
    save_fig(fig, "A4_decision_tree.png")

    joblib.dump(models[best], MOD_DIR / "best_loss_classifier.joblib")


# =============================================================================
# B. DISCOUNT POLICY (data-driven discount caps per category)
# =============================================================================
def discount_policy(df):
    log("\n" + "=" * 70 + f"\nB. DISCOUNT POLICY - max discount keeping margin >= {MIN_MARGIN_TARGET:.0f}%\n" + "=" * 70)
    edges = np.arange(0, df["discount_percentage"].max() + 0.05 + 1e-9, 0.05)
    labels = [f"{round(edges[i] * 100)}-{round(edges[i + 1] * 100)}%" for i in range(len(edges) - 1)]
    d = df.copy()
    d["bin"] = pd.cut(d["discount_percentage"], bins=edges, labels=labels, include_lowest=True)
    rows = []
    for cat, g in d.groupby("product_category"):
        agg = g.groupby("bin", observed=True).agg(items=("order_id", "size"),
                                                   net=("net_sales_usd", "sum"),
                                                   profit=("profit_usd", "sum"))
        agg["margin"] = agg["profit"] / agg["net"] * 100
        cap_idx = -1
        for i, lab in enumerate(labels):
            if lab not in agg.index or agg.loc[lab, "items"] < 30:
                continue
            if agg.loc[lab, "margin"] >= MIN_MARGIN_TARGET:
                cap_idx = i
            else:
                break
        cap = round(edges[cap_idx + 1] * 100) if cap_idx >= 0 else 0
        above = g[g["discount_percentage"] * 100 > cap]
        rows.append({
            "product_category": cat,
            "recommended_max_discount_pct": cap,
            "items_above_cap_pct": round(len(above) / len(g) * 100, 2),
            "margin_pct_above_cap": round(above["profit_usd"].sum() / above["net_sales_usd"].sum() * 100, 2)
            if len(above) and above["net_sales_usd"].sum() else np.nan,
            "profit_usd_above_cap": round(above["profit_usd"].sum(), 0),
            "loss_items_above_cap": int(above[TARGET].sum()),
        })
    out = pd.DataFrame(rows).sort_values("recommended_max_discount_pct")
    log(out.to_string(index=False))
    save_table(out, "B_discount_caps_by_category.csv")


# =============================================================================
# C. CLUSTERING
# =============================================================================
def label_cluster(row, d_mean, m_overall):
    d, m = row["avg_discount_pct"], row["cluster_margin_pct"]
    if d > 1.1 * d_mean and m < m_overall:
        return "Discount-Driven / Margin Erosion"
    if d < 0.9 * d_mean and m >= m_overall:
        return "Low-Discount / High-Margin"
    if d > 1.1 * d_mean:
        return "High-Discount"
    return "Balanced"


def run_clustering(df, id_col, feats, log_feats, sales_col, profit_col, tag):
    log("\n" + "=" * 70 + f"\nC. CLUSTERING - {tag}\n" + "=" * 70)
    X = df[feats].replace([np.inf, -np.inf], np.nan)
    X = X.fillna(X.median())
    X = X.clip(X.quantile(0.01), X.quantile(0.99), axis=1)
    for c in log_feats:
        X[c] = np.log1p(X[c].clip(lower=0))
    Xs = StandardScaler().fit_transform(X)

    rows = []
    for k in range(2, 9):
        km = KMeans(n_clusters=k, n_init=10, random_state=RANDOM_STATE).fit(Xs)
        rows.append({"k": k, "inertia": km.inertia_,
                     "silhouette": silhouette_score(Xs, km.labels_, sample_size=min(10000, len(Xs)),
                                                    random_state=RANDOM_STATE),
                     "davies_bouldin": davies_bouldin_score(Xs, km.labels_)})
    sel = pd.DataFrame(rows)
    log("K selection (higher silhouette / lower Davies-Bouldin is better):\n" + sel.round(4).to_string(index=False))
    save_table(sel, f"C_{tag}_k_selection.csv")
    cand = sel[(sel["k"] >= K_RANGE[0]) & (sel["k"] <= K_RANGE[1])]
    k = int(K_OVERRIDE or cand.sort_values("silhouette", ascending=False).iloc[0]["k"])
    log(f"Chosen k = {k}")

    fig, ax = plt.subplots(1, 2, figsize=(11, 4))
    ax[0].plot(sel["k"], sel["inertia"], marker="o")
    ax[0].set_title("Elbow (inertia)")
    ax[1].plot(sel["k"], sel["silhouette"], marker="o", color="green")
    ax[1].set_title("Silhouette")
    save_fig(fig, f"C_{tag}_k_selection.png")

    km = KMeans(n_clusters=k, n_init=10, random_state=RANDOM_STATE).fit(Xs)
    df = df.copy()
    df["cluster"] = km.labels_

    g = df.groupby("cluster")
    prof = g[feats].mean()
    prof.insert(0, "n_entities", g.size())
    prof.insert(1, "pct_entities", prof["n_entities"] / len(df) * 100)
    prof["net_sales_share_pct"] = g[sales_col].sum() / df[sales_col].sum() * 100
    prof["profit_share_pct"] = g[profit_col].sum() / df[profit_col].sum() * 100
    prof["cluster_margin_pct"] = g[profit_col].sum() / g[sales_col].sum() * 100
    m_overall = df[profit_col].sum() / df[sales_col].sum() * 100
    d_mean = df["avg_discount_pct"].mean()
    prof["label"] = [f"C{i}: {label_cluster(r, d_mean, m_overall)}" for i, r in prof.iterrows()]
    log("\nCluster profiles:\n" + prof.round(2).to_string())
    save_table(prof.reset_index(), f"C_{tag}_cluster_profiles.csv")
    log("(Labels are rule-based suggestions - rename them after reading the profiles.)")

    df["cluster_label"] = df["cluster"].map(prof["label"])
    df[[id_col, "cluster", "cluster_label"]].to_csv(TAB_DIR / f"C_{tag}_assignments.csv", index=False)

    # PCA view
    pca = PCA(n_components=2, random_state=RANDOM_STATE)
    P = pca.fit_transform(Xs)
    idx = np.random.RandomState(RANDOM_STATE).choice(len(P), min(6000, len(P)), replace=False)
    fig, ax = plt.subplots(figsize=(7, 5.5))
    sc = ax.scatter(P[idx, 0], P[idx, 1], c=km.labels_[idx], cmap="tab10", s=6, alpha=0.6)
    ax.legend(*sc.legend_elements(), title="cluster", fontsize=8)
    ax.set_title(f"{tag} clusters (PCA, explained var={pca.explained_variance_ratio_.sum() * 100:.0f}%)")
    save_fig(fig, f"C_{tag}_pca.png")

    # Standardised profile heatmap
    z = prof[feats]
    z = ((z - z.mean()) / z.std(ddof=0).replace(0, 1)).fillna(0)
    fig, ax = plt.subplots(figsize=(1.2 * len(feats) + 2, 0.7 * k + 2))
    im = ax.imshow(z.values, cmap="RdBu_r", vmin=-2, vmax=2, aspect="auto")
    ax.set_xticks(range(len(feats)))
    ax.set_xticklabels(feats, rotation=45, ha="right")
    ax.set_yticks(range(k))
    ax.set_yticklabels([f"C{i}" for i in z.index])
    fig.colorbar(im, ax=ax, label="z-score across clusters")
    ax.set_title(f"{tag} cluster profile")
    save_fig(fig, f"C_{tag}_profile_heatmap.png")


def main():
    items = pd.read_csv(FEAT_DIR / "features_item_level.csv", low_memory=False)
    if EXCLUDE_STATUSES and "order_status" in items.columns:
        items = items[~items["order_status"].isin(EXCLUDE_STATUSES)].copy()
        log(f"Excluded statuses {EXCLUDE_STATUSES}. Remaining rows: {len(items):,}")

    classification(items)
    discount_policy(items)

    cust = pd.read_csv(FEAT_DIR / "features_customer_level.csv")
    run_clustering(cust, "customer_id",
                   ["avg_discount_pct", "high_discount_share", "discounted_items_share", "margin_pct",
                    "n_orders", "avg_order_value", "recency_days"],
                   ["n_orders", "avg_order_value", "recency_days"],
                   "total_net_sales", "total_profit", "customers")

    prod = pd.read_csv(FEAT_DIR / "features_product_level.csv")
    run_clustering(prod, "product_id",
                   ["avg_unit_price", "avg_discount_pct", "loss_items_share", "margin_pct",
                    "total_net_sales", "n_items"],
                   ["avg_unit_price", "total_net_sales", "n_items"],
                   "total_net_sales", "total_profit", "products")

    (OUT_DIR / "mining_report.txt").write_text("\n".join(REPORT), encoding="utf-8")
    print(f"\nDone. Outputs saved in: {OUT_DIR}")


if __name__ == "__main__":
    main()
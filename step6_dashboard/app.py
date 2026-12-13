"""Interactive sales and margin dashboard for the course data mining project."""
from pathlib import Path
import sqlite3

import pandas as pd
import plotly.express as px
import streamlit as st


st.set_page_config(page_title="E-commerce Sales & Profit", page_icon="📊", layout="wide")
st.title("E-commerce Sales & Profit Dashboard")
st.caption("Interactive view of the project warehouse (ROLAP star schema, USD).")

PROJECT_DIR = Path(__file__).resolve().parent.parent
DB_PATH = PROJECT_DIR / "warehouse_data" / "ecommerce_olap.db"


@st.cache_data(show_spinner="Loading warehouse data…")
def load_data(db_path: str, db_mtime: float) -> pd.DataFrame:
    del db_mtime  # Included in the cache key so a refreshed database is reloaded.
    sql = """
    SELECT f.order_id, f.product_id, f.customer_id, d.full_date, d.year, d.quarter,
           d.month, d.month_name, p.product_category, p.product_subcategory,
           c.customer_segment, c.region, f.sales_channel, f.payment_method,
           f.shipping_method, f.warehouse, f.order_status,
           f.discount_percentage, f.gross_sales_usd AS gross_sales,
           f.net_sales_usd AS net_sales, f.discount_amount_usd AS discount_amount,
           f.profit_usd AS profit, f.profit_margin_pct
    FROM Fact_Order_Items AS f
    LEFT JOIN Dim_Date AS d ON f.date_id = d.date_id
    LEFT JOIN Dim_Product AS p ON f.product_id = p.product_id
    LEFT JOIN Dim_Customer AS c ON f.customer_id = c.customer_id
    """
    with sqlite3.connect(db_path) as connection:
        frame = pd.read_sql_query(sql, connection, parse_dates=["full_date"])
    frame["discount_tier"] = pd.cut(
        frame["discount_percentage"],
        bins=[-0.000001, 0.05, 0.15, 0.25, 1.000001],
        labels=["0–5%", "5–15%", "15–25%", "25%+"],
        include_lowest=True,
    )
    return frame


if not DB_PATH.exists():
    st.error(f"Warehouse database not found: {DB_PATH}")
    st.info("Keep this folder beside warehouse_data, or restore the supplied warehouse_data folder.")
    st.stop()

df = load_data(str(DB_PATH), DB_PATH.stat().st_mtime)

with st.sidebar:
    st.header("Dashboard filters")
    min_date, max_date = df["full_date"].min().date(), df["full_date"].max().date()
    date_range = st.date_input("Order date", value=(min_date, max_date), min_value=min_date, max_value=max_date)
    years = st.multiselect("Year", sorted(df["year"].dropna().unique().tolist()), default=sorted(df["year"].dropna().unique().tolist()))

    def choose(label: str, column: str) -> list:
        values = sorted(df[column].dropna().astype(str).unique().tolist())
        return st.multiselect(label, values, default=values)

    categories = choose("Product category", "product_category")
    segments = choose("Customer segment", "customer_segment")
    regions = choose("Region", "region")
    channels = choose("Sales channel", "sales_channel")
    statuses = choose("Order status", "order_status")
    tiers = choose("Discount tier", "discount_tier")

if isinstance(date_range, tuple) and len(date_range) == 2:
    start_date, end_date = date_range
else:
    start_date, end_date = min_date, max_date

filtered = df[
    df["full_date"].dt.date.between(start_date, end_date)
    & df["year"].isin(years)
    & df["product_category"].astype(str).isin(categories)
    & df["customer_segment"].astype(str).isin(segments)
    & df["region"].astype(str).isin(regions)
    & df["sales_channel"].astype(str).isin(channels)
    & df["order_status"].astype(str).isin(statuses)
    & df["discount_tier"].astype(str).isin(tiers)
].copy()

if filtered.empty:
    st.warning("No rows match these filters. Widen one or more selections.")
    st.stop()

gross = filtered["gross_sales"].sum()
net = filtered["net_sales"].sum()
profit = filtered["profit"].sum()
discounts = filtered["discount_amount"].sum()
weighted_margin = profit / net * 100 if net else 0
weighted_discount = discounts / gross * 100 if gross else 0
loss_share = (filtered["profit"] < 0).mean() * 100

kpis = st.columns(6)
kpis[0].metric("Net sales", f"${net:,.0f}")
kpis[1].metric("Profit", f"${profit:,.0f}")
kpis[2].metric("Weighted margin", f"{weighted_margin:.2f}%")
kpis[3].metric("Discount spend", f"${discounts:,.0f}")
kpis[4].metric("Weighted discount", f"{weighted_discount:.2f}%")
kpis[5].metric("Loss-making items", f"{loss_share:.2f}%")
st.caption(f"Filtered item rows: {len(filtered):,} | Orders: {filtered['order_id'].nunique():,} | Currency: USD")

left, right = st.columns(2)
with left:
    monthly = filtered.groupby(pd.Grouper(key="full_date", freq="MS"), as_index=False).agg(
        net_sales=("net_sales", "sum"), profit=("profit", "sum")
    )
    monthly_long = monthly.melt("full_date", var_name="Measure", value_name="USD")
    fig = px.line(monthly_long, x="full_date", y="USD", color="Measure", markers=True,
                  title="Monthly net sales and profit", color_discrete_sequence=["#2563eb", "#10b981"])
    st.plotly_chart(fig, use_container_width=True)
with right:
    category = filtered.groupby("product_category", as_index=False).agg(
        net_sales=("net_sales", "sum"), profit=("profit", "sum"), discount=("discount_amount", "sum")
    ).sort_values("profit", ascending=True)
    fig = px.bar(category, x="profit", y="product_category", orientation="h", color="net_sales",
                 title="Profit by product category", labels={"profit": "Profit (USD)", "product_category": "Category"},
                 color_continuous_scale="Blues")
    st.plotly_chart(fig, use_container_width=True)

left, right = st.columns(2)
with left:
    tier = filtered.groupby("discount_tier", observed=False, as_index=False).agg(
        items=("order_id", "size"), net_sales=("net_sales", "sum"), profit=("profit", "sum"),
        avg_discount=("discount_percentage", "mean")
    )
    tier["margin_pct"] = tier["profit"] / tier["net_sales"].replace(0, pd.NA) * 100
    fig = px.bar(tier, x="discount_tier", y="margin_pct", color="items", title="Weighted profit margin by discount tier",
                 labels={"discount_tier": "Discount tier", "margin_pct": "Margin (%)", "items": "Item rows"},
                 color_continuous_scale="Tealgrn")
    st.plotly_chart(fig, use_container_width=True)
with right:
    segment = filtered.groupby("customer_segment", as_index=False).agg(
        net_sales=("net_sales", "sum"), profit=("profit", "sum")
    )
    segment["margin_pct"] = segment["profit"] / segment["net_sales"].replace(0, pd.NA) * 100
    fig = px.bar(segment, x="customer_segment", y="net_sales", color="margin_pct", title="Net sales by customer segment",
                 labels={"customer_segment": "Customer segment", "net_sales": "Net sales (USD)", "margin_pct": "Margin (%)"},
                 color_continuous_scale="Viridis")
    st.plotly_chart(fig, use_container_width=True)

with st.expander("Filtered detail table"):
    st.dataframe(filtered[["order_id", "full_date", "product_category", "customer_segment", "region",
                           "sales_channel", "discount_percentage", "net_sales", "profit", "order_status"]],
                 use_container_width=True, hide_index=True)
    st.download_button("Download filtered rows (CSV)", filtered.to_csv(index=False).encode("utf-8-sig"),
                       file_name="filtered_sales.csv", mime="text/csv")

st.caption("Source: Fact_Order_Items joined to Dim_Date, Dim_Product and Dim_Customer in ecommerce_olap.db.")

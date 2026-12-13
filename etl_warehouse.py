import gc
from pathlib import Path
import numpy as np
import pandas as pd

BASE_DIR = Path(__file__).resolve().parent
RAW_DIR = BASE_DIR / "raw_data"
OUT_DIR = BASE_DIR / "warehouse_data"
OUT_DIR.mkdir(exist_ok=True)

# أسعار صرف مرجعية ثابتة للتحويل إلى USD (لعدم توفر جدول أسعار صرف تاريخي في الملف الخام)
FX_TO_USD = {
    "USD": 1.00,
    "GBP": 1.27,
    "EUR": 1.09,
    "CAD": 0.74,
    "AUD": 0.66,
    "INR": 0.012,
    "AED": 0.272,
}


def main() -> None:
    # 1. قراءة الملفات الخام
    orders = pd.read_csv(RAW_DIR / "ecommerce_sales_customer_analytics_150k.csv", low_memory=False)
    items = pd.read_csv(RAW_DIR / "order_items.csv", low_memory=False)
    products = pd.read_csv(RAW_DIR / "product_catalog.csv", low_memory=False)
    customers = pd.read_csv(RAW_DIR / "customer_master.csv", low_memory=False)

    # 2. فحوصات جودة البيانات الخام (Missing/Unknown Currency, Quantity, Discount, Financials)
    if "currency" not in orders.columns:
        raise ValueError("Missing 'currency' column in orders dataset.")

    missing_curr_count = int(orders["currency"].isna().sum())
    assert missing_curr_count == 0, f"Found {missing_curr_count} missing currency values in orders."

    cleaned_currencies = orders["currency"].astype(str).str.strip().str.upper()
    unknown_currencies = sorted(set(cleaned_currencies.unique()) - set(FX_TO_USD.keys()))
    assert len(unknown_currencies) == 0, (
        f"Found unknown/unsupported currency codes not in FX_TO_USD: {unknown_currencies}"
    )
    orders["currency"] = cleaned_currencies

    assert (items["quantity"].notna()).all(), "Missing quantity values found in order_items."
    assert (items["quantity"] > 0).all(), "Non-positive/negative quantity values found in order_items."

    assert (items["discount_percentage"].notna()).all(), "Missing discount_percentage in order_items."
    assert (
        (items["discount_percentage"] >= 0) & (items["discount_percentage"] <= 1)
    ).all(), "Invalid discount_percentage outside [0, 1] found in order_items."

    financial_cols = [
        "unit_price", "discount_amount", "gross_sales",
        "tax_amount", "shipping_cost", "net_sales", "product_cost", "profit"
    ]
    for col in financial_cols:
        assert items[col].notna().all(), f"Missing financial value in order_items.{col}"

    # 3. تنظيف وتجهيز أبعاد المنتج والعميل
    dim_product = products.drop_duplicates(subset=["product_id"]).copy()
    dim_customer = customers.drop_duplicates(subset=["customer_id"]).copy()
    del products, customers
    gc.collect()

    # 4. تجهيز جدول الزمن Dim_Date من تواريخ الطلبات (مع normalize لمنع تكرار اليوم باختلاف الساعة)
    orders["order_date"] = pd.to_datetime(orders["order_date"], errors="coerce").dt.normalize()
    assert orders["order_date"].notna().all(), "Found invalid/unparsed order_date values in orders."

    unique_dates = pd.Series(orders["order_date"].dropna().unique()).sort_values()

    dim_date = pd.DataFrame({
        "date_id": unique_dates.dt.strftime("%Y%m%d").astype(int),
        "full_date": unique_dates.dt.date,
        "year": unique_dates.dt.year,
        "quarter": unique_dates.dt.quarter,
        "month": unique_dates.dt.month,
        "month_name": unique_dates.dt.month_name(),
        "day": unique_dates.dt.day,
        "day_name": unique_dates.dt.day_name()
    })

    # 5. بناء جدول الحقائق Fact_Order_Items بربط بنود الطلب مع بيانات الطلب والزمن
    order_context = orders[[
        "order_id", "order_date", "customer_id", "sales_channel",
        "payment_method", "shipping_method", "warehouse", "order_status", "currency"
    ]].copy()
    order_context["date_id"] = order_context["order_date"].dt.strftime("%Y%m%d").astype(int)

    fact_order_items = items.merge(
        order_context.drop(columns=["order_date"]),
        on="order_id",
        how="left"
    )

    # التحقق من نجاح ربط كل بند بطلب صحيح بعد Left Merge
    assert fact_order_items["customer_id"].notna().all(), (
        "Missing order context (customer_id) after left merge with orders."
    )
    assert fact_order_items["date_id"].notna().all(), (
        "Missing order context (date_id) after left merge with orders."
    )
    assert fact_order_items["currency"].isin(FX_TO_USD.keys()).all(), (
        "Unexpected currency in Fact_Order_Items after merge."
    )

    del items, order_context
    gc.collect()

    # 6. توحيد القيم المالية إلى USD (بأسعار صرف مرجعية ثابتة) وحساب هامش الربح الموحد بالدولار
    fx_series = fact_order_items["currency"].map(FX_TO_USD)
    assert fx_series.notna().all(), "FX rate mapping failed for one or more rows."

    fact_order_items["fx_rate_to_usd"] = fx_series
    cols_to_usd = [
        "gross_sales", "discount_amount", "tax_amount",
        "shipping_cost", "net_sales", "product_cost", "profit"
    ]
    for col in cols_to_usd:
        fact_order_items[f"{col}_usd"] = np.round(fact_order_items[col] * fx_series, 2)

    net_sales_usd_safe = fact_order_items["net_sales_usd"].replace(0, np.nan)
    fact_order_items["profit_margin_pct"] = np.round(
        (fact_order_items["profit_usd"] / net_sales_usd_safe) * 100, 2
    )
    del net_sales_usd_safe, fx_series
    gc.collect()

    # 7. Referential Integrity & Composite Key Duplicate Check (بدون حذف تلقائي)
    valid_products = set(dim_product["product_id"].dropna())
    valid_customers = set(dim_customer["customer_id"].dropna())
    valid_dates = set(dim_date["date_id"].dropna())

    assert fact_order_items["order_id"].notna().all(), "Missing order_id in Fact_Order_Items"
    assert fact_order_items["product_id"].isin(valid_products).all(), "Orphan product_id found"
    assert fact_order_items["customer_id"].isin(valid_customers).all(), "Orphan customer_id found"
    assert fact_order_items["date_id"].isin(valid_dates).all(), "Orphan date_id found"

    # لا يوجد order_item_id في الملف الخام؛ نرصد تكرار (order_id, product_id) للتوثيق فقط
    dup_mask = fact_order_items.duplicated(subset=["order_id", "product_id"], keep=False)
    dup_rows_count = int(dup_mask.sum())
    if dup_rows_count > 0:
        print(
            f"Info: {dup_rows_count} rows share an (order_id, product_id) pair "
            "(kept intact for item-level analytical integrity; no order_item_id in raw data)."
        )
    del dup_mask
    gc.collect()

    # 8. تشخيص مستقل لكل Metric بين Orders و Fact_Order_Items (مع الاحتفاظ بـ Fact_Order_Items كـ Grain)
    orders_unique_ids = set(orders["order_id"].dropna())
    items_unique_ids = set(fact_order_items["order_id"].dropna())
    orders_without_items = len(orders_unique_ids - items_unique_ids)
    items_without_orders = len(items_unique_ids - orders_unique_ids)

    items_grouped = fact_order_items.groupby("order_id", as_index=False)[[
        "quantity", "gross_sales", "discount_amount", "tax_amount", "shipping_cost", "net_sales", "profit"
    ]].sum()
    comp = orders.merge(items_grouped, on="order_id", suffixes=("_ord", "_item"), how="outer")

    qty_mismatches = int((comp["quantity_ord"] != comp["quantity_item"]).sum())
    print("=== Orders vs Fact_Order_Items Reconciliation (Diagnostic) ===")
    print(f"Orders without items: {orders_without_items} | Items without orders: {items_without_orders}")
    print(f"Quantity mismatches between Orders and Fact_Items sum: {qty_mismatches}")

    metrics_to_check = ["gross_sales", "discount_amount", "tax_amount", "shipping_cost", "net_sales", "profit"]
    for m in metrics_to_check:
        ord_sum = comp[f"{m}_ord"].sum()
        item_sum = comp[f"{m}_item"].sum()
        diff_orders_cnt = int((comp[f"{m}_ord"] - comp[f"{m}_item"]).abs().gt(0.05).sum())
        print(
            f"Metric [{m}]: Orders={ord_sum:,.2f} | Fact_Items={item_sum:,.2f} | "
            f"Diff(Fact-Ord)={item_sum - ord_sum:,.2f} | Orders with diff={diff_orders_cnt}"
        )

    if "order_status" in orders.columns:
        print("Order status breakdown:", orders["order_status"].value_counts(dropna=False).to_dict())
    if "return_status" in orders.columns:
        print("Return status breakdown:", orders["return_status"].value_counts(dropna=False).to_dict())

    del orders, items_grouped, comp, orders_unique_ids, items_unique_ids
    gc.collect()

    # 9. حفظ الجداول النهائية في warehouse_data
    dim_product.to_csv(OUT_DIR / "Dim_Product.csv", index=False)
    dim_customer.to_csv(OUT_DIR / "Dim_Customer.csv", index=False)
    dim_date.to_csv(OUT_DIR / "Dim_Date.csv", index=False)
    fact_order_items.to_csv(OUT_DIR / "Fact_Order_Items.csv", index=False)

    print("ETL completed successfully! Warehouse tables exported.")
    print("Fact rows:", len(fact_order_items))


if __name__ == "__main__":
    main()
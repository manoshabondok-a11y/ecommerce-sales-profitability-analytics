from pathlib import Path
import sqlite3
import pandas as pd

BASE_DIR = Path(__file__).resolve().parent
WH_DIR = BASE_DIR / "warehouse_data"
DB_PATH = WH_DIR / "ecommerce_olap.db"

OLAP_ARCHITECTURE = "ROLAP (Relational OLAP over Star Schema in SQLite)"
ROLAP_RATIONALE = (
    "Stores Star Schema tables in a relational database and executes SQL aggregations "
    "directly on relational tables with transparent joins and full auditability."
)

STAKEHOLDERS = [
    "Sales Managers",
    "Marketing Managers",
    "Pricing Managers",
    "Business Owners",
]

KPIS = [
    "Net Sales (USD)",
    "Profit (USD)",
    "Weighted Profit Margin % = (SUM(Profit) / SUM(Net Sales)) * 100",
    "Average Discount %",
    "Discount Amount (USD)",
    "Discount Tiers (0-5%, 5-15%, 15-25%, 25%+)",
]


def load_star_schema_to_sqlite(wh_dir: Path, db_path: Path) -> sqlite3.Connection:
    """تحميل جداول الـ Star Schema إلى قاعدة بيانات SQLite وتهيئة جدول التحليل ROLAP."""
    fact = pd.read_csv(wh_dir / "Fact_Order_Items.csv", low_memory=False)
    dim_product = pd.read_csv(wh_dir / "Dim_Product.csv", low_memory=False)
    dim_customer = pd.read_csv(wh_dir / "Dim_Customer.csv", low_memory=False)
    dim_date = pd.read_csv(wh_dir / "Dim_Date.csv", low_memory=False)

    sales_col = "net_sales_usd" if "net_sales_usd" in fact.columns else "net_sales"
    profit_col = "profit_usd" if "profit_usd" in fact.columns else "profit"
    disc_amt_col = "discount_amount_usd" if "discount_amount_usd" in fact.columns else "discount_amount"

    # توحيد أسماء الأعمدة المالية القياسية داخل قاعدة بيانات التحليل لضمان وضوح استعلامات SQL
    fact_sql = fact.copy()
    fact_sql["analysis_net_sales"] = fact_sql[sales_col]
    fact_sql["analysis_profit"] = fact_sql[profit_col]
    fact_sql["analysis_discount_amount"] = fact_sql[disc_amt_col]

    conn = sqlite3.connect(str(db_path))

    fact_sql.to_sql("Fact_Order_Items", conn, if_exists="replace", index=False)
    dim_product.to_sql("Dim_Product", conn, if_exists="replace", index=False)
    dim_customer.to_sql("Dim_Customer", conn, if_exists="replace", index=False)
    dim_date.to_sql("Dim_Date", conn, if_exists="replace", index=False)

    # إنشاء View موحد يربط الحقائق بالأبعاد ويحدد شريحة الخصم مرة واحدة لاستعلامات ROLAP
    conn.execute("DROP VIEW IF EXISTS vw_olap_sales;")
    conn.execute(
        """
        CREATE VIEW vw_olap_sales AS
        SELECT
            f.order_id,
            f.product_id,
            f.customer_id,
            f.date_id,
            f.currency,
            f.fx_rate_to_usd,
            f.discount_percentage,
            CASE
                WHEN f.discount_percentage <= 0.05 THEN '0-5%'
                WHEN f.discount_percentage <= 0.15 THEN '5-15%'
                WHEN f.discount_percentage <= 0.25 THEN '15-25%'
                ELSE '25%+'
            END AS discount_tier,
            f.analysis_net_sales AS net_sales,
            f.analysis_discount_amount AS discount_amount,
            f.analysis_profit AS profit,
            p.product_category,
            p.product_subcategory,
            c.customer_segment,
            c.region,
            d.year,
            d.quarter,
            d.month
        FROM Fact_Order_Items f
        LEFT JOIN Dim_Product p ON f.product_id = p.product_id
        LEFT JOIN Dim_Customer c ON f.customer_id = c.customer_id
        LEFT JOIN Dim_Date d ON f.date_id = d.date_id;
        """
    )
    conn.commit()
    return conn


def run_rolap_queries(conn: sqlite3.Connection) -> None:
    """تنفيذ عمليات ROLAP الخمس عبر استعلامات SQL مباشرة على قاعدة البيانات."""
    print(f"OLAP Architecture: {OLAP_ARCHITECTURE}")
    print(f"Rationale: {ROLAP_RATIONALE}")
    print(f"SQLite Database: {DB_PATH}")
    print(f"Stakeholders: {', '.join(STAKEHOLDERS)}")
    print(f"KPIs: {', '.join(KPIS)}\n")

    # 1. Roll-Up حسب السنة
    q_rollup = """
    SELECT
        year,
        ROUND(SUM(net_sales), 2) AS net_sales,
        ROUND(SUM(discount_amount), 2) AS discount_amount,
        ROUND(SUM(profit), 2) AS profit,
        ROUND(AVG(discount_percentage) * 100, 2) AS avg_discount_pct,
        ROUND(
            CASE WHEN SUM(net_sales) = 0 THEN NULL
                 ELSE (SUM(profit) * 100.0) / SUM(net_sales)
            END, 2
        ) AS weighted_profit_margin_pct
    FROM vw_olap_sales
    GROUP BY year
    ORDER BY year;
    """
    yearly_olap = pd.read_sql_query(q_rollup, conn)
    print("=== 1. OLAP Roll-Up (SQL on Star Schema by Year) ===")
    print(yearly_olap.to_string(index=False))

    # 2A. Drill-Down المستوى الأول: Product Category
    q_drill_cat = """
    SELECT
        product_category,
        ROUND(SUM(net_sales), 2) AS net_sales,
        ROUND(SUM(discount_amount), 2) AS discount_amount,
        ROUND(SUM(profit), 2) AS profit,
        ROUND(AVG(discount_percentage) * 100, 2) AS avg_discount_pct,
        ROUND(
            CASE WHEN SUM(net_sales) = 0 THEN NULL
                 ELSE (SUM(profit) * 100.0) / SUM(net_sales)
            END, 2
        ) AS weighted_profit_margin_pct
    FROM vw_olap_sales
    GROUP BY product_category
    ORDER BY profit DESC;
    """
    category_rollup = pd.read_sql_query(q_drill_cat, conn)
    print("\n=== 2A. OLAP Drill-Down Level 1 (SQL by Product Category) ===")
    print(category_rollup.to_string(index=False))

    # 2B. Drill-Down المستوى الثاني: Category -> Subcategory (أعلى 10 حسب الربح)
    q_drill_subcat = """
    SELECT
        product_category,
        product_subcategory,
        ROUND(SUM(net_sales), 2) AS net_sales,
        ROUND(SUM(discount_amount), 2) AS discount_amount,
        ROUND(SUM(profit), 2) AS profit,
        ROUND(AVG(discount_percentage) * 100, 2) AS avg_discount_pct,
        ROUND(
            CASE WHEN SUM(net_sales) = 0 THEN NULL
                 ELSE (SUM(profit) * 100.0) / SUM(net_sales)
            END, 2
        ) AS weighted_profit_margin_pct
    FROM vw_olap_sales
    GROUP BY product_category, product_subcategory
    ORDER BY profit DESC
    LIMIT 10;
    """
    subcategory_drilldown = pd.read_sql_query(q_drill_subcat, conn)
    print("\n=== 2B. OLAP Drill-Down Level 2 (SQL Category -> Subcategory, Top 10 by Profit) ===")
    print(subcategory_drilldown.to_string(index=False))

    # 3. Slice: تثبيت بُعد واحد فقط (product_category = 'Electronics')
    q_slice = """
    SELECT
        discount_tier,
        COUNT(order_id) AS items_count,
        ROUND(SUM(net_sales), 2) AS net_sales,
        ROUND(SUM(profit), 2) AS profit,
        ROUND(
            CASE WHEN SUM(net_sales) = 0 THEN NULL
                 ELSE (SUM(profit) * 100.0) / SUM(net_sales)
            END, 2
        ) AS weighted_profit_margin_pct
    FROM vw_olap_sales
    WHERE product_category = 'Electronics'
    GROUP BY discount_tier
    ORDER BY CASE discount_tier
        WHEN '0-5%' THEN 1
        WHEN '5-15%' THEN 2
        WHEN '15-25%' THEN 3
        ELSE 4
    END;
    """
    slice_summary = pd.read_sql_query(q_slice, conn)
    print("\n=== 3. OLAP Slice (SQL: product_category = Electronics by Discount Tier) ===")
    print(slice_summary.to_string(index=False))

    # 4. Dice: تحديد عدة أبعاد (Electronics + North + Discount Tier 15-25% or 25%+)
    q_dice = """
    SELECT
        customer_segment,
        discount_tier,
        COUNT(order_id) AS items_count,
        ROUND(SUM(net_sales), 2) AS net_sales,
        ROUND(SUM(profit), 2) AS profit,
        ROUND(
            CASE WHEN SUM(net_sales) = 0 THEN NULL
                 ELSE (SUM(profit) * 100.0) / SUM(net_sales)
            END, 2
        ) AS weighted_profit_margin_pct
    FROM vw_olap_sales
    WHERE product_category = 'Electronics'
      AND region = 'North'
      AND discount_tier IN ('15-25%', '25%+')
    GROUP BY customer_segment, discount_tier
    HAVING COUNT(order_id) > 0
    ORDER BY customer_segment, discount_tier;
    """
    dice_summary = pd.read_sql_query(q_dice, conn)
    print("\n=== 4. OLAP Dice (SQL: Electronics + North + High Discounts by Segment) ===")
    print(dice_summary.to_string(index=False))

    # 5. Pivot: هامش الربح الموزون الموحد عبر الفئات وشرائح الخصم
    q_pivot = """
    SELECT
        product_category,
        ROUND(
            CASE WHEN SUM(CASE WHEN discount_tier = '0-5%' THEN net_sales ELSE 0 END) = 0 THEN NULL
                 ELSE (SUM(CASE WHEN discount_tier = '0-5%' THEN profit ELSE 0 END) * 100.0)
                      / SUM(CASE WHEN discount_tier = '0-5%' THEN net_sales ELSE 0 END)
            END, 2
        ) AS "0-5%",
        ROUND(
            CASE WHEN SUM(CASE WHEN discount_tier = '5-15%' THEN net_sales ELSE 0 END) = 0 THEN NULL
                 ELSE (SUM(CASE WHEN discount_tier = '5-15%' THEN profit ELSE 0 END) * 100.0)
                      / SUM(CASE WHEN discount_tier = '5-15%' THEN net_sales ELSE 0 END)
            END, 2
        ) AS "5-15%",
        ROUND(
            CASE WHEN SUM(CASE WHEN discount_tier = '15-25%' THEN net_sales ELSE 0 END) = 0 THEN NULL
                 ELSE (SUM(CASE WHEN discount_tier = '15-25%' THEN profit ELSE 0 END) * 100.0)
                      / SUM(CASE WHEN discount_tier = '15-25%' THEN net_sales ELSE 0 END)
            END, 2
        ) AS "15-25%",
        ROUND(
            CASE WHEN SUM(CASE WHEN discount_tier = '25%+' THEN net_sales ELSE 0 END) = 0 THEN NULL
                 ELSE (SUM(CASE WHEN discount_tier = '25%+' THEN profit ELSE 0 END) * 100.0)
                      / SUM(CASE WHEN discount_tier = '25%+' THEN net_sales ELSE 0 END)
            END, 2
        ) AS "25%+"
    FROM vw_olap_sales
    GROUP BY product_category
    ORDER BY product_category;
    """
    pivot_margin = pd.read_sql_query(q_pivot, conn)
    print("\n=== 5. OLAP Pivot (SQL: Weighted Profit Margin % by Category & Discount Tier) ===")
    print(pivot_margin.to_string(index=False))


def main() -> None:
    conn = load_star_schema_to_sqlite(WH_DIR, DB_PATH)
    try:
        run_rolap_queries(conn)
    finally:
        conn.close()


if __name__ == "__main__":
    main()
    
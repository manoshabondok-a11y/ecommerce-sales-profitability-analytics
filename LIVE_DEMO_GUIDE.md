# Live Project Demonstration Guide

The live demonstration is a required activity, not a separate executable file. Use this order for a clear 8–12 minute walkthrough.

## 1. Business problem (1 minute)
Explain that discounts may increase sales activity while reducing profit and weighted margin. Name the stakeholders: Sales Managers, Marketing Managers, Pricing Managers and Business Owners. Introduce the core KPIs.

## 2. Data warehouse and ETL (1–2 minutes)
Show the schema diagram in this folder. Explain the item-level grain and the fact/dimension tables. Open the SQLite database and show the four tables and `vw_olap_sales` view.

## 3. OLAP (1 minute)
Run or show `olap_analysis.py`. Explain the five operations:
- Roll-Up: yearly summary.
- Drill-Down: category to subcategory.
- Slice: Electronics only.
- Dice: Electronics + North + high discount tiers.
- Pivot: category by discount tier.

## 4. EDA (1–2 minutes)
Show `eda_outputs/eda_report.txt` and selected outputs under `eda_outputs/tables/`. Highlight overall sales/profit/margin, discount-tier margin differences, category comparison and the negative association between discount depth and margin. State that correlation is not causation.

## 5. Data Mining (1–2 minutes)
Show `mining_outputs/mining_report.txt` and selected tables:
- Classification metrics for loss-making items.
- Random Forest feature importance.
- Customer and product cluster profiles.
- Category discount caps.
Explain the class imbalance and why PR-AUC/Recall/F1 matter more than accuracy alone.

## 6. Python dashboard (1–2 minutes)
Launch from the project root:
`streamlit run step6_dashboard/app.py`
Change a few filters, explain the KPI cards/charts, and demonstrate the filtered CSV download.

## 7. Power BI dashboard (1–2 minutes)
Open `step6_dashboard/ecommerce_olap_dashboard.pbix` in Power BI Desktop. Verify visuals and refresh before the presentation. Show the report page, slicers, KPIs and charts.

## 8. Business recommendations (1 minute)
Present the category-specific discount caps as historical recommendations to pilot, not guaranteed future outcomes. Recommend controlled tests, human review of loss-risk flags and monthly dashboard monitoring.

## Final pre-demo checks
- [ ] Python dependencies installed.
- [ ] Streamlit dashboard opens without errors.
- [ ] Filters and CSV export work.
- [ ] PBIX opens in Power BI Desktop and visuals render.
- [ ] Database and relative paths are intact.
- [ ] Have a backup copy of the ZIP and presentation.

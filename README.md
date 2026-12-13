# E-commerce Discount & Profitability Analysis

## Project question
How do discount levels relate to net sales, profit, weighted profit margin, and loss-making order items in an e-commerce business?

This folder contains the supplied project implementation and its supporting data, code, analysis outputs, dashboards, and documentation for Stages 1–7.

## Submission deliverables map

| Required deliverable | Location |
|---|---|
| Data Warehouse & ETL files | `etl_warehouse.py`, `warehouse_data/`, `raw_data/` |
| Star Schema diagram | `01_Documentation/Star_Schema_Diagram.png` |
| OLAP queries and operations | `olap_analysis.py` and `warehouse_data/ecommerce_olap.db` (`vw_olap_sales`) |
| Python scripts for EDA and Data Mining | `eda_analysis.py`, `data_mining.py`, `mining_outputs/`, `eda_outputs/` |
| Python interactive dashboard | `step6_dashboard/app.py` |
| Power BI dashboard | `step6_dashboard/ecommerce_olap_dashboard.pbix` |
| Power Query and DAX | `step6_dashboard/powerbi_model/` |
| Project documentation report | `01_Documentation/Project_Documentation_Report.pdf` |
| Business insights and recommendations | `step7_insights/Strategic_Recommendations.md` |
| Live project demonstration | Use `01_Documentation/LIVE_DEMO_GUIDE.md` as the walkthrough checklist |

## Project structure

- `raw_data/` — original input CSV files.
- `warehouse_data/` — cleaned star-schema CSV exports and SQLite ROLAP database.
- `eda_outputs/` — EDA report, feature tables, summary tables and analysis outputs.
- `mining_outputs/` — classification, clustering and discount-policy results.
- `step6_dashboard/` — Streamlit dashboard, Power BI PBIX, Power Query and DAX files.
- `step7_insights/` — strategic recommendations and supporting evidence.
- `01_Documentation/` — final project report, schema diagram, submission status and live demo guide.

## Run the pipeline (Windows PowerShell)

Run these commands from this folder's root. The raw input files must remain in `raw_data/`.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt

python etl_warehouse.py
python olap_analysis.py
python eda_analysis.py
python data_mining.py
```

Run the scripts in the listed order if rebuilding the outputs. The scripts regenerate files under `warehouse_data/`, `eda_outputs/` and `mining_outputs/`.

## Run the Python interactive dashboard

From the project root:

```powershell
pip install -r step6_dashboard/requirements.txt
streamlit run step6_dashboard/app.py
```

On Windows, `step6_dashboard/run_dashboard.bat` is also provided. The dashboard expects the database at `warehouse_data/ecommerce_olap.db` relative to the project root.

## Power BI

The PBIX file is included at `step6_dashboard/ecommerce_olap_dashboard.pbix`. Open it using Power BI Desktop on the presentation computer. Verify that the report page and visuals render correctly, check the model and refresh behavior, then save the final file. The `.pq` queries and `Measures.dax` are included as supporting model assets.

## Data and interpretation notes

- The fact table grain is one order item/product line, not one whole order.
- The SQLite database includes `Fact_Order_Items`, `Dim_Product`, `Dim_Customer`, `Dim_Date`, and the `vw_olap_sales` view.
- The ETL script applies fixed reference FX conversion rates; they are not a historical daily FX feed.
- The warehouse tables are related through dimension keys in the analytical queries. The database does not declare enforced foreign-key constraints.
- Correlation and feature importance are associations, not proof of causation.
- Customer clustering is exploratory; the reported silhouette score is modest.
- Validate the classification threshold on a later time-based holdout before operational use.

## Before submission

1. Open the PBIX in Power BI Desktop and verify all report visuals.
2. Run the Streamlit dashboard and test its filters and CSV export.
3. Keep the complete folder structure intact; scripts and dashboards use relative paths.
4. Zip the whole project folder for upload. Submit the presentation separately if your instructor requests it.

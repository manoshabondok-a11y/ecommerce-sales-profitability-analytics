# E-commerce Discount & Profitability Analysis — Submission Guide

## Project question
How do discount levels relate to net sales, profit, weighted profit margin, and loss-making order items in an e-commerce business?

## Required submission deliverables

| Requirement | Project artifact | Status |
|---|---|---|
| Data Warehouse & ETL Files | `etl_warehouse.py`, `warehouse_data/Fact_Order_Items.csv`, the three dimension CSVs, `warehouse_data/ecommerce_olap.db`, `olap_analysis.py` | Present |
| Schema diagram | `ecommerce_star_schema.png` | Created as a companion submission artifact |
| Python Notebook / Scripts | `etl_warehouse.py`, `olap_analysis.py`, `eda_analysis.py`, `data_mining.py`; EDA/mining reports, figures, tables and feature CSVs | Present (scripts satisfy the Notebook / Scripts requirement) |
| Python Interactive Dashboard | `step6_dashboard/app.py`, its requirements file and `run_dashboard.bat` | Present; run locally before demo |
| Power BI Dashboard | `step6_dashboard/ecommerce_olap_dashboard.pbix`, Power Query imports, DAX measures and setup guide | PBIX exists in the archive; open and validate in Power BI Desktop before submission |
| Project Documentation Report | `ecommerce_data_mining_project_report.pdf` | Created as a companion submission artifact |
| Live Project Demonstration | Live walkthrough of architecture, ETL, OLAP, models, dashboards and findings | Must be performed by the team |

## Run the Python dashboard (Windows PowerShell)

From the project root:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
streamlit run step6_dashboard/app.py
```

The dashboard reads `warehouse_data/ecommerce_olap.db` using a path relative to the project root.

## Rebuild the analytical pipeline

Run in this order from the project root:

```powershell
python etl_warehouse.py
python olap_analysis.py
python eda_analysis.py
python data_mining.py
```

Rebuilding requires the raw input files in `raw_data/` and the dependencies in `requirements.txt`.

## Power BI validation

The archive contains `step6_dashboard/ecommerce_olap_dashboard.pbix` (approximately 30.8 MB), as well as Power Query (`.pq`) files and `Measures.dax`. Open the PBIX in Power BI Desktop, verify that the report page and visuals render, refresh the model if required, and save the final copy. The existing Power BI setup README says that the PBIX still needs to be created; this statement conflicts with the PBIX file actually present in the archive and should be replaced after Desktop validation.

## Important interpretation notes

- The warehouse converts financial amounts to USD using fixed reference FX rates defined in the ETL script; these are not historical daily FX rates.
- The SQLite tables are joined through logical dimension keys, but the database does not declare foreign-key constraints.
- The classifier's reported tuned threshold was selected on the test set; validate it on a later time-based holdout before operational use.
- Customer-cluster silhouette is modest, so cluster descriptions are exploratory.
- Correlation between discount and margin does not prove causation.

# Power BI Dashboard — Included PBIX and Supporting Model Assets

The project archive includes `ecommerce_olap_dashboard.pbix` in this folder's parent directory (`step6_dashboard/`). Open that PBIX in Power BI Desktop and verify the report page, visuals, model relationships, and data refresh on the machine used for the final demonstration.

Supporting assets in this folder:
- `Dim_Date.pq`
- `Dim_Product.pq`
- `Dim_Customer.pq`
- `Fact_Order_Items.pq`
- `Measures.dax`

If the PBIX needs to be rebuilt or its data source paths need updating:
1. Open Power BI Desktop.
2. Use Transform Data and load the four Power Query definitions.
3. Update each query's local path to the `warehouse_data` folder in this project.
4. Create one-to-many relationships from each dimension key to the corresponding fact key.
5. Apply the DAX measures from `Measures.dax`.
6. Refresh, verify visuals, and save the PBIX.

Relationships:
- `Dim_Date[date_id]` → `Fact_Order_Items[date_id]`
- `Dim_Product[product_id]` → `Fact_Order_Items[product_id]`
- `Dim_Customer[customer_id]` → `Fact_Order_Items[customer_id]`

The PBIX file is included in the submission package, but it still needs to be opened and visually validated in Power BI Desktop before the live demonstration.

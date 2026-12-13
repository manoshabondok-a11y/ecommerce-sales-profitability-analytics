let
    Source = Csv.Document(File.Contents("C:\EDIT_THIS_PATH\warehouse_data\Fact_Order_Items.csv"), [Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
    Headers = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),
    Types = Table.TransformColumnTypes(Headers, {{"order_id", type text}, {"product_id", type text}, {"customer_id", type text}, {"date_id", Int64.Type}, {"quantity", Int64.Type}, {"unit_price", type number}, {"discount_percentage", type number}, {"gross_sales_usd", type number}, {"discount_amount_usd", type number}, {"net_sales_usd", type number}, {"profit_usd", type number}, {"profit_margin_pct", type number}, {"sales_channel", type text}, {"payment_method", type text}, {"shipping_method", type text}, {"warehouse", type text}, {"order_status", type text}, {"currency", type text}})
in
    Types

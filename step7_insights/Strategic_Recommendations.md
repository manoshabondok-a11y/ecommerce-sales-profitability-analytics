# Business Insights & Strategic Recommendations

## Original business problem

The project investigates how an e-commerce business can grow sales while protecting profitability. The main business risk identified in the earlier OLAP and mining work is discounting that increases sales activity but reduces margin or creates loss-making items.

## Key insights from steps 3–5

1. **Discount depth and margin move in opposite directions.** The weighted discount rate is 17.25% overall. Items in the 0–5% tier have a 52.08% margin; items in the 25%+ tier have a 24.91% margin and an 8.21% loss-making share. The 25%+ tier accounts for 56.78% of discount spend but 11.13% of profit.
2. **Overall margins are steady year to year.** Annual weighted margin stayed between 43.00% and 43.26% from 2021 through 2025. Monthly analysis is still needed because the monthly average discount and margin have a −0.997 correlation in the project output.
3. **Electronics deserves closer discount review.** It generated approximately $39.3M in net sales, with 34.46% margin and a 3.88% loss-making-item share. The step 5 model proposed a 20% discount cap for this category.
4. **Customer cluster C4 is discount intensive.** It makes up 20.17% of customers, has a 22.37% average discount and a 34.63% margin, and contributes 14.35% of profit.
5. **The loss model is a screening aid.** Logistic Regression achieved PR-AUC 0.6964. At its indicative 0.967 threshold, recall was 75.65% and precision 55.59%. Discount percentage was its strongest reported feature, but model scores should be validated on a later time period.
6. **Product clusters vary in contribution.** The largest product cluster contributes 49.84% of net sales and 57.41% of profit at a 49.68% margin. Another cluster contributes 39.99% of net sales at a 33.14% margin.

## Recommendations

- Pilot category-specific discount approval limits using the proposed step 5 caps. Track weighted margin and profit after each campaign and revise the limits from actual results.
- The caps were selected as the highest historical 5-percentage-point discount bin whose weighted margin remained at or above 30%. The source table's margin for items *above* each cap is a separate group; monitor future results because the historical threshold cannot guarantee future margins.
- Test smaller targeted offers for customer cluster C4 against a comparison group. Scale only if incremental profit and repeat-purchase rate improve.
- Use the classifier to flag risky items for staff review. Do not automate price changes; evaluate the model on a later period because the threshold was selected using the test data.
- Review the interactive dashboard monthly with sales, pricing and marketing stakeholders. Consider net sales, profit, margin, discount spend and loss-item share together.

## How success will be measured

Monitor weighted profit margin, weighted discount rate, loss-making-item share, incremental profit per promotion and repeat-purchase rate. Compare pilot results with the pre-pilot period and a suitable comparison group.

## Interpretation note

These are descriptive patterns in the supplied 2021–2025 dataset. Correlation and model importance do not prove that discounts alone caused a particular profit outcome. The customer clustering silhouette score is modest (0.1907), so cluster labels are exploratory.

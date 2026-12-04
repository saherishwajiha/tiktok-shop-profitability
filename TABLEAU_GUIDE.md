# Build the dashboard in Tableau Public (Mac)

Install the free Tableau Public desktop app from public.tableau.com. Anything you publish there is visible to everyone.

## 1. Connect
Connect > Text file > `data/processed/settlements.csv`. Add `order_lines.csv` as a **separate data source** (Data > New Data Source). Do not join them, which would double-count money.
Check that `statement_date` and `order_date` are Date type.

## 2. Calculated fields (settlements)
Right-click in the Data pane > Create Calculated Field.

| Name | Formula |
| --- | --- |
| Shipping % | `-SUM([shipping]) / SUM([net_sales])` |
| Fees % | `-SUM([fees]) / SUM([net_sales])` |
| Kept per Dollar | `SUM([settlement]) / SUM([net_sales])` |

Format the first two as percentages and the third as currency with 2 decimals.

## 3. Sheets
1. **KPIs** (settlements): drag Measure Names to Columns, Measure Values to Text. Keep SUM(net_sales), SUM(settlement), Shipping %, Fees %.
   Expected: $21,639.61, $11,486.60, 31.1%, 16.0%.
2. **Where the dollar goes** (add `payout_bridge.csv` as a third source): `step` to Columns, sorted by `step_order`; `amount` to Rows. Add Quick Table Calculation > Running Total, set the mark type to Gantt Bar, create `Size = -[amount]` and drag it to Size. Show Column Grand Total and label it Payout.
3. **Sales by product line** (order_lines): `product_line` to Rows, SUM(sales_after_seller_discount) to Columns, then Quick Table Calculation > Percent of Total. Car scratch and touch-up should show about 73%.
4. **Sales by source** (order_lines): same as sheet 3 with `sales_source`. Creator affiliate should show about 44%.
5. **Kept per dollar** (settlements): `sales_source` to Rows, Kept per Dollar to Columns. Filter `record_type` to Order. Expected: $0.46 and $0.59.
6. **Monthly sales** (order_lines): `order_date` (continuous month) to Columns, SUM(sales_after_seller_discount) to Rows. Note that October ends on the 30th and January starts on the 12th.

## 4. Dashboard
New Dashboard > size 1200 x 900. KPIs across the top, the payout bridge and kept per dollar in the middle, product line, source and monthly trend below.
Title: "TikTok Shop: where each sales dollar goes". Add a note: "Payout is before product cost."

## 5. Publish
File > Save to Tableau Public. Copy the link into README.md, and add a screenshot as `images/dashboard.png`.

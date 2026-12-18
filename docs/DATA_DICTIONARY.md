# Data dictionary

All amounts are fictional RUB. All data is generated from a deterministic seed. The tables model one retail brand and not actual marketplace transactions.

## products: SKU grain

| Field | Meaning / unit |
|---|---|
| sku | Unique variant key: product × size × color. Primary key. |
| name | Fictional product name. |
| category | Product family for grouping. |
| size | S/M/L. |
| color | Black or beige. |
| unit_cost | Unit cost, RUB/physical unit. |
| base_price | Regular selling price, RUB/unit. |
| commission_rate | Fraction of net revenue. |
| lead_time_days | Simulated supplier lead time, calendar days. |

## daily_facts: calendar day × SKU grain

| Field | Meaning / unit |
|---|---|
| day | ISO calendar date. Composite PK with sku. |
| sku | Product foreign key. |
| opening_stock | Units available at start of day. |
| received | Received units. |
| shipped | Units shipped, limited by available inventory. |
| returned | Same-day sellable return units, no more than shipped. |
| closing_stock | Units = opening + received - shipped + returned. |
| sell_price | Actual price after synthetic promotion, RUB/unit. |
| outbound_fee | RUB per shipment. |
| return_fee | RUB per return. |

## v_daily_metrics: derived fields

| Field | Formula / meaning |
|---|---|
| net_units | shipped - returned |
| revenue | net_units × sell_price |
| cogs | net_units × unit_cost |
| commission | revenue × commission_rate |
| logistics | shipped × outbound_fee + returned × return_fee |
| avg_stock_units | (opening_stock + closing_stock) / 2 |
| stockout_flag | 1 if shipments exhaust available opening stock and receipts; 0 otherwise |
| contribution_profit | revenue - cogs - commission - logistics |

## Planning outputs

`daily_demand`: net units / observed calendar days; `stock`: latest closing stock; `lead_days`: selected supplier lead time; `coverage_days`: stock / daily demand; `target_stock`: rounded-up demand × (lead + safety + review); `order_qty`: max(0, ceil(target - stock)); `estimated_cost`: recommended units × unit cost; `stockout_days`: count of flagged days; `history_days`: available days. Status indicates review/no demand, risk, replenish or sufficient stock.

The model does not include real forecasts, future receipts, taxes, fixed expenses or actual marketplace API data. For null ratios, use undefined rather than inventing a value.

-- 1. Profitability by category. Weighted margin, not average of row margins.
SELECT category, ROUND(SUM(revenue),2) AS revenue,
       ROUND(SUM(contribution_profit),2) AS profit,
       ROUND(100.0 * SUM(contribution_profit)/NULLIF(SUM(revenue),0),2) AS margin_pct
FROM v_daily_metrics GROUP BY category ORDER BY revenue DESC;

-- 2. SKU turnover. Average inventory across days, then net units / stock.
SELECT sku, SUM(net_units) AS net_units,
       ROUND(AVG(avg_stock_units),2) AS avg_stock,
       ROUND(SUM(net_units)/NULLIF(AVG(avg_stock_units),0),2) AS turnover
FROM v_daily_metrics GROUP BY sku ORDER BY turnover DESC;

-- 3. Latest stock, one row per SKU (window function).
WITH ranked AS (
 SELECT *, ROW_NUMBER() OVER(PARTITION BY sku ORDER BY day DESC) AS rn
 FROM v_daily_metrics
)
SELECT sku, name, closing_stock, day FROM ranked WHERE rn=1;

-- 4. Inventory continuity: should return zero rows.
WITH lagged AS (
 SELECT *, LAG(closing_stock) OVER(PARTITION BY sku ORDER BY day) AS prev_stock
 FROM daily_facts
)
SELECT day, sku, opening_stock, prev_stock FROM lagged
WHERE prev_stock IS NOT NULL AND opening_stock <> prev_stock;

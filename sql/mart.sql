CREATE VIEW v_daily_metrics AS
WITH base AS (
 SELECT f.*, p.name, p.category, p.size, p.color, p.unit_cost,
        p.commission_rate, p.lead_time_days,
        shipped - returned AS net_units,
        (shipped - returned) * sell_price AS revenue,
        (shipped - returned) * p.unit_cost AS cogs,
        (shipped - returned) * sell_price * p.commission_rate AS commission,
        shipped * outbound_fee + returned * return_fee AS logistics,
        (opening_stock + closing_stock) / 2.0 AS avg_stock_units,
        CASE WHEN shipped >= opening_stock + received THEN 1 ELSE 0 END AS stockout_flag
 FROM daily_facts f JOIN products p ON f.sku = p.sku
)
SELECT *, revenue - cogs - commission - logistics AS contribution_profit
FROM base;

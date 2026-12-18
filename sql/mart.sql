-- Reusable SQL mart: keeps day × SKU grain, appends product attributes and additive metrics.
CREATE VIEW v_daily_metrics AS
WITH base AS (
 -- Include dimensions and supply parameters from the unique SKU master.
 SELECT f.*, p.name, p.category, p.size, p.color, p.unit_cost,
        p.commission_rate, p.lead_time_days,
        -- Net units exclude same-day returns; the resulting revenue uses actual sale price.
        shipped - returned AS net_units,
        (shipped - returned) * sell_price AS revenue,
        -- Net COGS excludes returned sellable items in this simplified model.
        (shipped - returned) * p.unit_cost AS cogs,
        -- Commission modeled on net revenue.
        (shipped - returned) * sell_price * p.commission_rate AS commission,
        -- Outbound fee applies to every shipment; returning an item incurs an additional return fee.
        shipped * outbound_fee + returned * return_fee AS logistics,
        -- Approximate average daily stock using opening and closing snapshots.
        (opening_stock + closing_stock) / 2.0 AS avg_stock_units,
        -- Flag stock exhaustion as a signal that observed sales may censor demand.
        CASE WHEN shipped >= opening_stock + received THEN 1 ELSE 0 END AS stockout_flag
 -- JOIN against a unique SKU master to preserve one fact row per day and SKU.
 FROM daily_facts f JOIN products p ON f.sku = p.sku
)
-- Contribution profit subtracts variable cost components, not all company costs.
SELECT *, revenue - cogs - commission - logistics AS contribution_profit
FROM base;

"""SQL data access, financial metrics and transparent replenishment rules."""
# Standard library date/math/SQLite helpers plus pandas for tabular analytics.
from datetime import date, timedelta
import math
import sqlite3
import pandas as pd

# Return the SKU master for category, size and product filters.
def get_catalog(conn):
    return pd.read_sql_query("SELECT * FROM products ORDER BY category, sku",conn)

# Retrieve the available calendar date range from actual facts.
def get_dates(conn):
    start,end=conn.execute("SELECT MIN(day),MAX(day) FROM daily_facts").fetchone()
    return date.fromisoformat(start),date.fromisoformat(end)

# Read the filtered daily mart at its original day × SKU grain.
def metrics(conn,start,end,skus):
    # Reject an empty product selection or reversed date range before constructing SQL.
    if not skus:
        raise ValueError("Select at least one SKU")
    if start>end:
        raise ValueError("Start date must be before end date")
    # Construct only the placeholder pattern dynamically; parameterize dates and SKU values.
    placeholders=",".join("?" for _ in skus)
    # Return the filtered mart rows sorted by day and SKU.
    return pd.read_sql_query(
        f"SELECT * FROM v_daily_metrics WHERE day BETWEEN ? AND ? AND sku IN ({placeholders}) ORDER BY day,sku",
        conn,params=[str(start),str(end),*skus])

# Undefined ratios return None rather than fabricating a zero or dividing by zero.
def ratio(n,d):
    return float(n/d) if d else None

# Aggregate the filtered mart into portfolio-level KPIs.
def summarize(frame):
    # Monetary amounts are additive; contribution profit already includes variable costs.
    revenue=frame.revenue.sum()
    profit=frame.contribution_profit.sum()
    # Inventory is semi-additive: sum across SKUs on each day, then average across calendar days.
    avg_stock=frame.groupby("day").avg_stock_units.sum().mean()
    # Sum net sales and gross shipments separately for turnover and return-rate denominators.
    units=frame.net_units.sum()
    shipped=frame.shipped.sum()
    # Use ratios of totals: weighted margin, net units / average stock, returned / shipped.
    return dict(revenue=revenue,profit=profit,margin=ratio(profit,revenue),
                net_units=units,turnover=ratio(units,avg_stock),
                avg_stock=avg_stock,returns=ratio(frame.returned.sum(),shipped))

# Group by SKU and its descriptive attributes to preserve the master-data grain.
def by_sku(frame):
    # Sum profit, revenue and net units; average stock over the selected days for each SKU.
    result=frame.groupby(["sku","name","category","size","color"],as_index=False).agg(
        revenue=("revenue","sum"),profit=("contribution_profit","sum"),
        net_units=("net_units","sum"),avg_stock=("avg_stock_units","mean"))
    # Calculate gross contribution margin as a ratio of totals; mark zero-revenue ratios undefined.
    result["margin_pct"]=100*result.profit/result.revenue.where(result.revenue!=0)
    # Compute period inventory turnover in units; no zero-stock division.
    result["turnover"]=result.net_units/result.avg_stock.where(result.avg_stock!=0)
    # Rank by total revenue for the detail table and export.
    return result.sort_values("revenue",ascending=False)

# Estimate reorder quantities with a transparent order-up-to heuristic at the selected closing date.
def recommend(conn, end, skus, lookback=28, safety_days=7, review_days=7, lead_override=None):
    """Order-up-to policy: no future purchase orders assumed; demand = net daily sales."""
    # Validate lookback, safety buffer, review interval and optional supplier lead time.
    if lookback<1 or safety_days<0 or review_days<0 or (lead_override is not None and lead_override<1):
        raise ValueError("Invalid planning parameters")
    # Clip the requested lookback to available history; demand must not use future facts.
    start=max(get_dates(conn)[0],end-timedelta(days=lookback-1))
    # Fetch the history through end inclusively using the same SKU filter.
    frame=metrics(conn,start,end,skus)
    # Fail explicitly when no history is available for the selected date.
    if frame.empty:
        raise ValueError("No historical data for selected date")
    # Compute one recommendation per SKU; independent supplier lead times may differ.
    out=[]
    for sku,g in frame.groupby("sku"):
        # Use the last observed closing inventory and master attributes at the snapshot date.
        latest=g.sort_values("day").iloc[-1]
        # Use calendar-day denominator, not count of sales days, including zero-sales days.
        days=(end-start).days+1
        # Historical net units per day are a simple demand proxy; stockouts can censor true demand.
        demand=g.net_units.sum()/days
        # Use closing stock, not average or opening inventory, to plan the next order.
        stock=int(latest.closing_stock)
        # Take SKU-specific supplier lead time unless the user has explicitly overridden it.
        lead=int(lead_override if lead_override is not None else latest.lead_time_days)
        # Target = daily demand × (lead time + safety buffer + review interval).
        target=demand*(lead+safety_days+review_days)
        # Round the shortage up to whole units, floor at zero to avoid a negative purchase.
        qty=max(0,math.ceil(target-stock))
        # Days of supply = closing stock / estimated daily demand; undefined at zero demand.
        coverage=ratio(stock,demand)
        # Track stockout-flag days separately so an analyst can question underestimated demand.
        censored=int(g.stockout_flag.sum())
        # Apply priority rules: no demand, then shortage/lead-time risk, then replenish or sufficient stock.
        status=("Нет спроса / проверить" if demand==0 else
                "Дефицит" if stock==0 or coverage<=lead else
                "Пополнить" if qty>0 else "Запаса достаточно")
        # Attach source SKU attributes, demand, snapshot stock, order quantity, history and purchase cost.
        out.append(dict(sku=sku,name=latest["name"],size=latest["size"],color=latest.color,
                        stock=stock,daily_demand=demand,lead_days=lead,coverage_days=coverage,
                        target_stock=math.ceil(target),order_qty=qty,stockout_days=censored,
                        status=status,estimated_cost=qty*latest.unit_cost,
                        history_days=days))
    # Prioritize larger recommendations; sort SKU second for deterministic ranking.
    return pd.DataFrame(out).sort_values(["order_qty","sku"],ascending=[False,True])

# Evaluate the full database, independently of dashboard filtering.
def quality_checks(conn):
    """Return failing-row counts. Calendar completeness checked per product."""
    # Every query returns a count of failing records (zero means the check passes).
    queries={
        # Composite-key duplicates would inflate daily KPIs.
        "Дубли day + sku": """SELECT COUNT(*) FROM (SELECT day,sku FROM daily_facts GROUP BY day,sku HAVING COUNT(*)>1)""",
        # Detect fact rows lacking their product dimension reference using LEFT JOIN.
        "Несуществующий SKU": """SELECT COUNT(*) FROM daily_facts f LEFT JOIN products p USING(sku) WHERE p.sku IS NULL""",
        # Mandatory business dimensions and measures must be present.
        "NULL в обязательных полях": """SELECT COUNT(*) FROM daily_facts WHERE day IS NULL OR sku IS NULL OR opening_stock IS NULL OR received IS NULL OR shipped IS NULL OR returned IS NULL OR closing_stock IS NULL OR sell_price IS NULL OR outbound_fee IS NULL OR return_fee IS NULL""",
        # Enforce inventory bounds, valid price/fees, return and shipment constraints, ISO calendar dates.
        "Некорректные значения": """SELECT COUNT(*) FROM daily_facts WHERE opening_stock<0 OR received<0 OR shipped<0 OR returned<0 OR returned>shipped OR shipped>opening_stock+received OR closing_stock<0 OR sell_price<=0 OR outbound_fee<0 OR return_fee<0 OR day IS NULL OR DATE(day) IS NULL OR DATE(day)<>day""",
        # Reconcile opening + receipts - shipments + returns with closing stock.
        "Баланс остатков": """SELECT COUNT(*) FROM daily_facts WHERE closing_stock<>opening_stock+received-shipped+returned""",
        # LAG compares each SKU's next opening stock with the previous day's closing stock.
        "Непрерывность остатков": """WITH x AS (SELECT *, LAG(closing_stock) OVER(PARTITION BY sku ORDER BY day) prev FROM daily_facts) SELECT COUNT(*) FROM x WHERE prev IS NOT NULL AND prev<>opening_stock""",
        # Build the expected product × calendar grid recursively and find missing daily facts.
        "Пропуски SKU-дней": """WITH RECURSIVE calendar(d) AS (SELECT MIN(day) FROM daily_facts UNION ALL SELECT DATE(d,'+1 day') FROM calendar WHERE d<(SELECT MAX(day) FROM daily_facts)) SELECT COUNT(*) FROM products CROSS JOIN calendar LEFT JOIN daily_facts f ON f.sku=products.sku AND f.day=calendar.d WHERE f.sku IS NULL""",
        # An empty master or fact table is an error, even if other checks return zero.
        "Нет данных": """SELECT CASE WHEN (SELECT COUNT(*) FROM products)=0 OR (SELECT COUNT(*) FROM daily_facts)=0 THEN 1 ELSE 0 END""",
        # Reconcile computed contribution profit to the additive finance components within a rounding tolerance.
        "Сверка прибыли": """SELECT COUNT(*) FROM v_daily_metrics WHERE ABS(contribution_profit-(revenue-cogs-commission-logistics))>0.01""",
    }
    # Run each fixed SQL check and expose a named count for the quality dashboard.
    return pd.DataFrame([{"Проверка":name,"Ошибок":conn.execute(sql).fetchone()[0]} for name,sql in queries.items()])

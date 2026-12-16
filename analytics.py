"""SQL data access, financial metrics and transparent replenishment rules."""
from datetime import date, timedelta
import math
import sqlite3
import pandas as pd

def get_catalog(conn):
    return pd.read_sql_query("SELECT * FROM products ORDER BY category, sku",conn)

def get_dates(conn):
    start,end=conn.execute("SELECT MIN(day),MAX(day) FROM daily_facts").fetchone()
    return date.fromisoformat(start),date.fromisoformat(end)

def metrics(conn,start,end,skus):
    if not skus:
        raise ValueError("Select at least one SKU")
    if start>end:
        raise ValueError("Start date must be before end date")
    placeholders=",".join("?" for _ in skus)
    return pd.read_sql_query(
        f"SELECT * FROM v_daily_metrics WHERE day BETWEEN ? AND ? AND sku IN ({placeholders}) ORDER BY day,sku",
        conn,params=[str(start),str(end),*skus])

def ratio(n,d):
    return float(n/d) if d else None

def summarize(frame):
    revenue=frame.revenue.sum()
    profit=frame.contribution_profit.sum()
    avg_stock=frame.groupby("day").avg_stock_units.sum().mean()
    units=frame.net_units.sum()
    shipped=frame.shipped.sum()
    return dict(revenue=revenue,profit=profit,margin=ratio(profit,revenue),
                net_units=units,turnover=ratio(units,avg_stock),
                avg_stock=avg_stock,returns=ratio(frame.returned.sum(),shipped))

def by_sku(frame):
    result=frame.groupby(["sku","name","category","size","color"],as_index=False).agg(
        revenue=("revenue","sum"),profit=("contribution_profit","sum"),
        net_units=("net_units","sum"),avg_stock=("avg_stock_units","mean"))
    result["margin_pct"]=100*result.profit/result.revenue.where(result.revenue!=0)
    result["turnover"]=result.net_units/result.avg_stock.where(result.avg_stock!=0)
    return result.sort_values("revenue",ascending=False)

def recommend(conn, end, skus, lookback=28, safety_days=7, review_days=7, lead_override=None):
    """Order-up-to policy: no future purchase orders assumed; demand = net daily sales."""
    if lookback<1 or safety_days<0 or review_days<0 or (lead_override is not None and lead_override<1):
        raise ValueError("Invalid planning parameters")
    start=max(get_dates(conn)[0],end-timedelta(days=lookback-1))
    frame=metrics(conn,start,end,skus)
    if frame.empty:
        raise ValueError("No historical data for selected date")
    out=[]
    for sku,g in frame.groupby("sku"):
        latest=g.sort_values("day").iloc[-1]
        days=(end-start).days+1
        demand=g.net_units.sum()/days
        stock=int(latest.closing_stock)
        lead=int(lead_override if lead_override is not None else latest.lead_time_days)
        target=demand*(lead+safety_days+review_days)
        qty=max(0,math.ceil(target-stock))
        coverage=ratio(stock,demand)
        censored=int(g.stockout_flag.sum())
        status=("Нет спроса / проверить" if demand==0 else
                "Дефицит" if stock==0 or coverage<=lead else
                "Пополнить" if qty>0 else "Запаса достаточно")
        out.append(dict(sku=sku,name=latest["name"],size=latest["size"],color=latest.color,
                        stock=stock,daily_demand=demand,lead_days=lead,coverage_days=coverage,
                        target_stock=math.ceil(target),order_qty=qty,stockout_days=censored,
                        status=status,estimated_cost=qty*latest.unit_cost,
                        history_days=days))
    return pd.DataFrame(out).sort_values(["order_qty","sku"],ascending=[False,True])

def quality_checks(conn):
    """Return failing-row counts. Calendar completeness checked per product."""
    queries={
        "Дубли day + sku": """SELECT COUNT(*) FROM (SELECT day,sku FROM daily_facts GROUP BY day,sku HAVING COUNT(*)>1)""",
        "Несуществующий SKU": """SELECT COUNT(*) FROM daily_facts f LEFT JOIN products p USING(sku) WHERE p.sku IS NULL""",
        "NULL в обязательных полях": """SELECT COUNT(*) FROM daily_facts WHERE day IS NULL OR sku IS NULL OR opening_stock IS NULL OR received IS NULL OR shipped IS NULL OR returned IS NULL OR closing_stock IS NULL OR sell_price IS NULL OR outbound_fee IS NULL OR return_fee IS NULL""",
        "Некорректные значения": """SELECT COUNT(*) FROM daily_facts WHERE opening_stock<0 OR received<0 OR shipped<0 OR returned<0 OR returned>shipped OR shipped>opening_stock+received OR closing_stock<0 OR sell_price<=0 OR outbound_fee<0 OR return_fee<0 OR day IS NULL OR DATE(day) IS NULL OR DATE(day)<>day""",
        "Баланс остатков": """SELECT COUNT(*) FROM daily_facts WHERE closing_stock<>opening_stock+received-shipped+returned""",
        "Непрерывность остатков": """WITH x AS (SELECT *, LAG(closing_stock) OVER(PARTITION BY sku ORDER BY day) prev FROM daily_facts) SELECT COUNT(*) FROM x WHERE prev IS NOT NULL AND prev<>opening_stock""",
        "Пропуски SKU-дней": """WITH RECURSIVE calendar(d) AS (SELECT MIN(day) FROM daily_facts UNION ALL SELECT DATE(d,'+1 day') FROM calendar WHERE d<(SELECT MAX(day) FROM daily_facts)) SELECT COUNT(*) FROM products CROSS JOIN calendar LEFT JOIN daily_facts f ON f.sku=products.sku AND f.day=calendar.d WHERE f.sku IS NULL""",
        "Нет данных": """SELECT CASE WHEN (SELECT COUNT(*) FROM products)=0 OR (SELECT COUNT(*) FROM daily_facts)=0 THEN 1 ELSE 0 END""",
        "Сверка прибыли": """SELECT COUNT(*) FROM v_daily_metrics WHERE ABS(contribution_profit-(revenue-cogs-commission-logistics))>0.01""",
    }
    return pd.DataFrame([{"Проверка":name,"Ошибок":conn.execute(sql).fetchone()[0]} for name,sql in queries.items()])

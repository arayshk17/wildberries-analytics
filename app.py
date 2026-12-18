"""Streamlit UI. Run from the repository root: streamlit run app.py."""
# Streamlit rendering is separated from reusable analytics/ETL modules.
import sqlite3
import pandas as pd
import streamlit as st
from analytics import get_catalog,get_dates,metrics,summarize,by_sku,recommend,quality_checks
from seed_data import DB,generate

# Configure the wide-page layout and metric-card theme.
st.set_page_config(page_title="Wildberries Analytics | Portfolio",page_icon="📊",layout="wide")
st.markdown("""<style>
[data-testid="stMetric"] {background:rgba(100,116,139,.08); border:1px solid rgba(100,116,139,.22); border-radius:12px; padding:15px;}
[data-testid="stMetricLabel"] {font-weight:600;}
.block-container {padding-top:2rem;}
</style>""",unsafe_allow_html=True)
# Generate the reproducible local dataset on first run if it is absent.
if not DB.exists():
    generate()
# Read unfiltered master data, date bounds and global quality findings.
def load_data():
    with sqlite3.connect(DB) as conn:
        return get_catalog(conn),get_dates(conn),quality_checks(conn)
# Initialize the filter controls from the actual database contents.
catalog,(min_date,max_date),checks=load_data()
st.title("Wildberries Analytics")
st.caption("Портфолио · аналитика бренда одежды · синтетические данные · ₽")
st.sidebar.header("Фильтры")
# Select the reporting date interval, bounded by the available history.
period=st.sidebar.date_input("Период продаж",(min_date,max_date),min_value=min_date,max_value=max_date)
# Filter by category and size before constructing the optional explicit SKU selection.
categories=st.sidebar.multiselect("Категории",catalog.category.unique().tolist(),default=catalog.category.unique().tolist())
sizes=st.sidebar.multiselect("Размеры",sorted(catalog["size"].unique()),default=sorted(catalog["size"].unique()))
# Derive available SKUs from the category and size filters.
choices=catalog[catalog.category.isin(categories)&catalog["size"].isin(sizes)]
skus=st.sidebar.multiselect("SKU (пусто — все выбранные)",choices.sku.tolist())
# If the user leaves the SKU selector empty, use all SKUs satisfying the other filters.
skus=skus or choices.sku.tolist()
st.sidebar.divider()
st.sidebar.header("Планирование закупок")
# Independent replenishment parameters: historical window, safety stock and review interval.
lookback=st.sidebar.slider("История спроса, дней",7,60,28)
safety=st.sidebar.slider("Страховой запас, дней",0,30,7)
review=st.sidebar.slider("Период между заказами, дней",0,30,7)
# Optional override makes one lead-time value apply to all selected SKUs.
override=st.sidebar.checkbox("Единый срок поставки")
lead=st.sidebar.slider("Срок поставки, дней",1,60,14) if override else None
# Stop instead of running invalid report queries with missing dates or products.
if len(period)!=2 or not skus:
    st.info("Выберите две даты и хотя бы один товар.")
    st.stop()
start,end=period
# Expose quality warnings before displaying potentially unreliable metrics.
if checks["Ошибок"].sum():
    st.error("Найдены ошибки качества данных. Расчёты могут быть недостоверны.")
# Query the selected sales period and compute end-date purchasing recommendations separately.
with sqlite3.connect(DB) as conn:
    frame=metrics(conn,start,end,skus)
    plan=recommend(conn,end,skus,lookback,safety,review,lead)
# Avoid presenting KPI cards for an empty selection.
if frame.empty:
    st.warning("Нет данных для выбранного периода.")
    st.stop()
# Create weighted portfolio-wide KPIs from the filtered facts.
k=summarize(frame)
# Formatting helpers: currency, integer quantities, percent and undefined ratio display.
def money(v):
    return f"{v:,.0f} ₽".replace(","," ")
def number(v):
    return f"{v:,.0f}".replace(","," ")
def percent(v):
    return f"{v:.1%}" if v is not None else "—"
def fmt(v):
    return f"{v:.2f}" if v is not None else "—"
# Render five executive metrics calculated by analytics.summarize().
cols=st.columns(5)
for col,(label,value) in zip(cols,[("Выручка",money(k["revenue"])),("Маржинальная прибыль",money(k["profit"])),("Маржинальность",percent(k["margin"])),("Нетто-продажи, шт.",number(k["net_units"])),("Оборачиваемость, раз",fmt(k["turnover"]))]):
    col.metric(label,value)
# Group views by overview, SKU detail, purchasing, data quality and definitions.
overview,items,purchases,quality,method=st.tabs(["Обзор","Товары","Закупки","Качество данных","Методология"])
# Show daily revenue/contribution profit and category/cost summaries.
with overview:
    st.subheader("Динамика продаж и прибыли")
    # Aggregate at day grain before plotting time series.
    daily=frame.groupby("day")[["revenue","contribution_profit"]].sum().rename(columns={"revenue":"Выручка","contribution_profit":"Маржинальная прибыль"})
    st.line_chart(daily,color=["#7C3AED","#059669"])
    a,b=st.columns(2)
    with a:
        st.subheader("Выручка по категориям")
        # Sum revenue by category to compare product family contribution.
        cat=frame.groupby("category").revenue.sum().sort_values(ascending=False)
        st.bar_chart(cat,color="#7C3AED")
    with b:
        st.subheader("Структура затрат")
        # Show additive COGS, commission and logistics expenses separately.
        cost=frame[["cogs","commission","logistics"]].sum().rename({"cogs":"Себестоимость","commission":"Комиссия","logistics":"Логистика"})
        st.bar_chart(cost,color="#64748B")
    # Display return rate and average inventory context.
    st.caption(f"Доля возвратов: {percent(k['returns'])} · Средний запас: {number(k['avg_stock'])} шт.")
# Show per-SKU financial and stock metrics for the selected filters; allow local CSV export.
with items:
    st.subheader("Экономика каждого SKU")
    # Rename metrics to understandable dashboard labels and preserve the original numerical values for export.
    table=by_sku(frame).rename(columns={"sku":"SKU","name":"Товар","category":"Категория","size":"Размер","color":"Цвет","revenue":"Выручка, ₽","profit":"Прибыль, ₽","net_units":"Продано, шт.","avg_stock":"Средний запас, шт.","margin_pct":"Маржа, %","turnover":"Обороты"})
    st.dataframe(table.round(2),hide_index=True,width="stretch")
    st.download_button("Скачать показатели SKU (CSV)",table.to_csv(index=False).encode("utf-8-sig"),"sku_metrics.csv","text/csv")
# Present order-up-to results at the selected reporting end date.
with purchases:
    st.subheader(f"План пополнения на {end:%d.%m.%Y}")
    st.caption("Спрос рассчитан по нетто-продажам до выбранной конечной даты, независимо от начала фильтра продаж.")
    # Aggregate risk-SKU count, units recommended and estimated purchase cost.
    c1,c2,c3=st.columns(3)
    c1.metric("SKU с риском дефицита",int((plan.status=="Дефицит").sum()))
    c2.metric("Рекомендуемый заказ, шт.",number(plan.order_qty.sum()))
    c3.metric("Стоимость закупки",money(plan.estimated_cost.sum()))
    # Warn when observed demand may be censored by inventory shortage.
    if plan.stockout_days.gt(0).any():
        st.warning("У части SKU были дни исчерпания доступного запаса. Продажи могут занижать реальный спрос; проверьте прогноз вручную.")
    # Warn if available history is shorter than the requested lookback.
    if plan.history_days.min()<lookback:
        st.info("История короче выбранного окна: расчёт основан на доступных днях.")
    # Display the planning inputs and outputs for every SKU; download the same table as CSV.
    p=plan.rename(columns={"sku":"SKU","name":"Товар","size":"Размер","color":"Цвет","stock":"Остаток","daily_demand":"Спрос, шт./день","lead_days":"Срок поставки","coverage_days":"Запас, дней","target_stock":"Целевой запас","order_qty":"Заказать, шт.","stockout_days":"Дни риска дефицита","status":"Статус","estimated_cost":"Закупка, ₽","history_days":"Дней истории"})
    st.dataframe(p.round(2),hide_index=True,width="stretch")
    st.download_button("Скачать план закупок (CSV)",p.to_csv(index=False).encode("utf-8-sig"),"purchase_plan.csv","text/csv")
    # Select one SKU and show the individual order calculation for transparency.
    selected=st.selectbox("Разбор расчёта SKU",plan.sku.tolist())
    r=plan.loc[plan.sku==selected].iloc[0]
    st.write(f"**{selected}:** средний спрос {r.daily_demand:.2f} шт./день × ({r.lead_days} + {safety} + {review}) дней, минус {r.stock} шт. на складе. После округления вверх: **{r.order_qty} шт.**")
# Show full-database quality controls, independent of selected filters.
with quality:
    st.subheader("Контроль качества всей базы")
    # Summarize all failing-row counts; show pass/fail per validation rule.
    failed=int(checks["Ошибок"].sum())
    if failed==0:
        st.success(f"Все {len(checks)} проверок пройдены")
    else:
        st.error(f"Обнаружено нарушений: {failed}")
    st.dataframe(checks.assign(Статус=checks["Ошибок"].map(lambda x:"OK" if x==0 else "FAIL")),hide_index=True,width="stretch")
# Explain the implemented formulas and model assumptions, rather than implying a production demand forecast.
with method:
    st.subheader("Определения показателей")
    st.markdown("""
- **Выручка** = (отгружено − возвращено) × цена продажи.
- **Маржинальная прибыль** = выручка − себестоимость − комиссия − логистика.
- **Маржинальность** = сумма маржинальной прибыли / сумма выручки.
- **Оборачиваемость** = нетто-продажи за период / средний дневной запас в штуках.
- **Покрытие** = текущий остаток / средний дневной спрос.
- **Заказ** = max(0, округление вверх(спрос × (срок поставки + страховые дни + период между заказами) − остаток)).
    """)
    st.info("Учебная модель: возвраты происходят в день продажи и возвращаются на склад; нет НДС, рекламы, хранения, постоянных расходов, будущих поставок и ограничений MOQ. При нулевом спросе покрытие не определено. Маржинальная прибыль не равна чистой прибыли.")

"""Streamlit UI. Run from the repository root: streamlit run app.py."""
import sqlite3
import pandas as pd
import streamlit as st
from analytics import get_catalog,get_dates,metrics,summarize,by_sku,recommend,quality_checks
from seed_data import DB,generate

st.set_page_config(page_title="Wildberries Analytics | Portfolio",page_icon="📊",layout="wide")
st.markdown("""<style>
[data-testid="stMetric"] {background:rgba(100,116,139,.08); border:1px solid rgba(100,116,139,.22); border-radius:12px; padding:15px;}
[data-testid="stMetricLabel"] {font-weight:600;}
.block-container {padding-top:2rem;}
</style>""",unsafe_allow_html=True)
if not DB.exists():
    generate()
def load_data():
    with sqlite3.connect(DB) as conn:
        return get_catalog(conn),get_dates(conn),quality_checks(conn)
catalog,(min_date,max_date),checks=load_data()
st.title("Wildberries Analytics")
st.caption("Портфолио · аналитика бренда одежды · синтетические данные · ₽")
st.sidebar.header("Фильтры")
period=st.sidebar.date_input("Период продаж",(min_date,max_date),min_value=min_date,max_value=max_date)
categories=st.sidebar.multiselect("Категории",catalog.category.unique().tolist(),default=catalog.category.unique().tolist())
sizes=st.sidebar.multiselect("Размеры",sorted(catalog["size"].unique()),default=sorted(catalog["size"].unique()))
choices=catalog[catalog.category.isin(categories)&catalog["size"].isin(sizes)]
skus=st.sidebar.multiselect("SKU (пусто — все выбранные)",choices.sku.tolist())
skus=skus or choices.sku.tolist()
st.sidebar.divider()
st.sidebar.header("Планирование закупок")
lookback=st.sidebar.slider("История спроса, дней",7,60,28)
safety=st.sidebar.slider("Страховой запас, дней",0,30,7)
review=st.sidebar.slider("Период между заказами, дней",0,30,7)
override=st.sidebar.checkbox("Единый срок поставки")
lead=st.sidebar.slider("Срок поставки, дней",1,60,14) if override else None
if len(period)!=2 or not skus:
    st.info("Выберите две даты и хотя бы один товар.")
    st.stop()
start,end=period
if checks["Ошибок"].sum():
    st.error("Найдены ошибки качества данных. Расчёты могут быть недостоверны.")
with sqlite3.connect(DB) as conn:
    frame=metrics(conn,start,end,skus)
    plan=recommend(conn,end,skus,lookback,safety,review,lead)
if frame.empty:
    st.warning("Нет данных для выбранного периода.")
    st.stop()
k=summarize(frame)
def money(v):
    return f"{v:,.0f} ₽".replace(","," ")
def number(v):
    return f"{v:,.0f}".replace(","," ")
def percent(v):
    return f"{v:.1%}" if v is not None else "—"
def fmt(v):
    return f"{v:.2f}" if v is not None else "—"
cols=st.columns(5)
for col,(label,value) in zip(cols,[("Выручка",money(k["revenue"])),("Маржинальная прибыль",money(k["profit"])),("Маржинальность",percent(k["margin"])),("Нетто-продажи, шт.",number(k["net_units"])),("Оборачиваемость, раз",fmt(k["turnover"]))]):
    col.metric(label,value)
overview,items,purchases,quality,method=st.tabs(["Обзор","Товары","Закупки","Качество данных","Методология"])
with overview:
    st.subheader("Динамика продаж и прибыли")
    daily=frame.groupby("day")[["revenue","contribution_profit"]].sum().rename(columns={"revenue":"Выручка","contribution_profit":"Маржинальная прибыль"})
    st.line_chart(daily,color=["#7C3AED","#059669"])
    a,b=st.columns(2)
    with a:
        st.subheader("Выручка по категориям")
        cat=frame.groupby("category").revenue.sum().sort_values(ascending=False)
        st.bar_chart(cat,color="#7C3AED")
    with b:
        st.subheader("Структура затрат")
        cost=frame[["cogs","commission","logistics"]].sum().rename({"cogs":"Себестоимость","commission":"Комиссия","logistics":"Логистика"})
        st.bar_chart(cost,color="#64748B")
    st.caption(f"Доля возвратов: {percent(k['returns'])} · Средний запас: {number(k['avg_stock'])} шт.")
with items:
    st.subheader("Экономика каждого SKU")
    table=by_sku(frame).rename(columns={"sku":"SKU","name":"Товар","category":"Категория","size":"Размер","color":"Цвет","revenue":"Выручка, ₽","profit":"Прибыль, ₽","net_units":"Продано, шт.","avg_stock":"Средний запас, шт.","margin_pct":"Маржа, %","turnover":"Обороты"})
    st.dataframe(table.round(2),hide_index=True,width="stretch")
    st.download_button("Скачать показатели SKU (CSV)",table.to_csv(index=False).encode("utf-8-sig"),"sku_metrics.csv","text/csv")
with purchases:
    st.subheader(f"План пополнения на {end:%d.%m.%Y}")
    st.caption("Спрос рассчитан по нетто-продажам до выбранной конечной даты, независимо от начала фильтра продаж.")
    c1,c2,c3=st.columns(3)
    c1.metric("SKU с риском дефицита",int((plan.status=="Дефицит").sum()))
    c2.metric("Рекомендуемый заказ, шт.",number(plan.order_qty.sum()))
    c3.metric("Стоимость закупки",money(plan.estimated_cost.sum()))
    if plan.stockout_days.gt(0).any():
        st.warning("У части SKU были дни исчерпания доступного запаса. Продажи могут занижать реальный спрос; проверьте прогноз вручную.")
    if plan.history_days.min()<lookback:
        st.info("История короче выбранного окна: расчёт основан на доступных днях.")
    p=plan.rename(columns={"sku":"SKU","name":"Товар","size":"Размер","color":"Цвет","stock":"Остаток","daily_demand":"Спрос, шт./день","lead_days":"Срок поставки","coverage_days":"Запас, дней","target_stock":"Целевой запас","order_qty":"Заказать, шт.","stockout_days":"Дни риска дефицита","status":"Статус","estimated_cost":"Закупка, ₽","history_days":"Дней истории"})
    st.dataframe(p.round(2),hide_index=True,width="stretch")
    st.download_button("Скачать план закупок (CSV)",p.to_csv(index=False).encode("utf-8-sig"),"purchase_plan.csv","text/csv")
    selected=st.selectbox("Разбор расчёта SKU",plan.sku.tolist())
    r=plan.loc[plan.sku==selected].iloc[0]
    st.write(f"**{selected}:** средний спрос {r.daily_demand:.2f} шт./день × ({r.lead_days} + {safety} + {review}) дней, минус {r.stock} шт. на складе. После округления вверх: **{r.order_qty} шт.**")
with quality:
    st.subheader("Контроль качества всей базы")
    failed=int(checks["Ошибок"].sum())
    if failed==0:
        st.success(f"Все {len(checks)} проверок пройдены")
    else:
        st.error(f"Обнаружено нарушений: {failed}")
    st.dataframe(checks.assign(Статус=checks["Ошибок"].map(lambda x:"OK" if x==0 else "FAIL")),hide_index=True,width="stretch")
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

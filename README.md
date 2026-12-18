# Wildberries Analytics | Retail BI & Replenishment

Учебный портфолио-проект: от генерации данных до интерактивного инструмента планирования закупок для бренда одежды на маркетплейсе. Проект не связан с компанией или Wildberries и не использует их конфиденциальные данные и реальные API.

**English summary:** An end-to-end retail analytics demo using Python, SQLite, SQL and Streamlit. It models SKU-level sales, returns, inventory, contribution profitability, data-quality checks and an adjustable inventory replenishment policy on reproducible synthetic data.

## Business problem / Бизнес-задача

Менеджеру необходимо видеть экономику каждого SKU (товар × размер × цвет), обнаруживать дефицит и рассчитывать объём заказа с учётом спроса, срока поставки и страхового запаса.

| Модуль | Польза |
|---|---|
| Обзор | Выручка, маржинальная прибыль, маржа, продажи, оборачиваемость, динамика и затраты |
| Товары | Детализация по SKU, фильтры; экспорт показателей |
| Закупки | Текущий запас, средний спрос, дни покрытия, риск дефицита, объём и стоимость закупки |
| Качество | Дубли, NULL, ссылки, допустимые значения, баланс, непрерывность, календарные пропуски |
| Методология | Формулы и ограничения модели |

## Quick start / Запуск

Нужен Python 3.10–3.12, терминал и интернет для установки зависимостей. Распакуйте архив и откройте папку `wildberries-analytics` в VS Code либо терминале.

**Windows PowerShell (активация окружения не требуется):**

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe seed_data.py --csv
.\.venv\Scripts\python.exe -m streamlit run app.py
```

**macOS / Linux / WSL:**

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python seed_data.py --csv
python -m streamlit run app.py
```

Откройте адрес, который появится в терминале (обычно http://localhost:8501). Остановка приложения: Ctrl+C. База уже включена, шаг генерации можно пропустить. Не запускайте повторную генерацию при работающем приложении.

## Architecture

```mermaid
flowchart TD
 A[Synthetic source: Python random seed] --> B[ETL: seed_data.py]
 B --> C[(SQLite: products + daily_facts)]
 C --> D[SQL view: v_daily_metrics]
 D --> E[Python: analytics.py]
 C --> Q[SQL quality checks]
 E --> F[Streamlit: app.py]
 Q --> F
 F --> G[CSV reports]
```

| File | Purpose |
|---|---|
| app.py | Streamlit UI, filters, charts, CSV downloads |
| seed_data.py | deterministic synthetic data and database initialization |
| analytics.py | SQL access, KPI aggregation, reorder logic, quality checks |
| sql/schema.sql | DDL, keys, constraints, index |
| sql/mart.sql | analytical view and business rules |
| sql/analysis.sql | standalone SQL examples (aggregation, window functions) |
| data/ | database and two source tables in CSV |
| tests/ | automated regression tests |
| docs/INTERVIEW_RU.md | architecture and interview preparation in Russian |
| .github/workflows/tests.yml | GitHub Actions test workflow |

## Data model

`products` — 36 distinct SKUs, one row per SKU: SKU (PK), name, category, size, color, unit cost, base price, commission rate, lead time.

`daily_facts` — 3,276 rows, one row per calendar day × SKU (composite PK), September–November 2026 (91 days), FK to products. Opening/closing inventory, deliveries, shipments, returns, actual price, outbound and return fee.

Relation: products (1) → daily_facts (many). The mart joins facts to a unique product dimension, preserving the grain. Data is illustrative (6 categories × 3 sizes × 2 colors); amounts are in RUB.

## Metrics

| KPI | Formula |
|---|---|
| Net units | shipments − returns |
| Revenue | net units × selling price |
| COGS | net units × unit cost |
| Commission | revenue × commission rate |
| Logistics | shipments × outbound fee + returns × return fee |
| Contribution profit | revenue − COGS − commission − logistics |
| Contribution margin | total contribution profit / total revenue |
| Average inventory | average daily (opening + closing) / 2; sum across SKUs first |
| Inventory turnover | net sold units / avg inventory units for selected period |
| Daily demand | historical net units / calendar days in lookback window |
| Coverage days | closing stock / daily demand |
| Recommended order | max(0, ceil(daily demand × (lead + safety + review days) − closing stock)) |

Return fee and outbound fee are included even for returned items. Ratios with zero denominators are shown as undefined. Reorder is an order-up-to heuristic, not a statistical forecasting or optimization algorithm. Coverage at or below the lead time is flagged as risk. No-sales SKUs are flagged for review rather than forcing an automatic purchase.

## Reproducible baseline

Default seed 42, all 36 SKUs, 01 Sep–30 Nov 2026:

- Revenue: 43,564,015.50 RUB
- Contribution profit: 15,757,977.56 RUB (display rounding)
- Contribution margin: 36.17%
- Net units: 19,567
- Turnover: 8.17 times over 91 days
- Returns / shipments: 9.03%
- Default 28-day demand, 7 safety days, 7 review days, individual lead times: 25 risk SKUs; recommended 4,002 units costing 3,838,050 RUB.

Results are generated, not real business achievements.

## Testing

```bash
python -m unittest discover -s tests -v
```

Tests verify row counts, quality checks, finance calculations, weighted margins, inventory turnover, filters, latest inventory, monotonicity of safety stock, short history and detecting deleted SKU-days. Workflow runs on push/pull request. To run standalone SQL, open data/analytics.sqlite in DB Browser for SQLite or use Python sqlite3 and sql/analysis.sql.

## Limitations & Next Steps

- Same-day return and sellable restock; no separate transaction dates, taxes, advertising, storage, fixed overhead, MOQ, budgets, open purchase orders, or supplier capacity. Profit is contribution profit, not net income.
- Sales are a censored demand proxy on stockout days. Monitor warning flags; use lost-sales estimation or a forecast based on available stock in real production.
- Simple rolling mean ignores promotions, seasonality and forecast uncertainty; validate against a time-based holdout and measure MAE/WAPE, then compare alternatives.
- Daily average stock is an approximation using the two snapshots; receipt timing is not modeled.
- The SQLite demo is local and single-user. Production expansion: authenticated marketplace API ingestion, incremental load with stable keys, raw landing/staging, data contracts, BigQuery/PostgreSQL, orchestration, observability, secrets, purchasing constraints, user permissions.
- Model uses floating point for simplicity; production financial accounting should use integer minor units or fixed-precision decimal and reconcile against settlement reports.

## Add to GitHub

1. Create a new repository named `wildberries-analytics` in GitHub (public if you want recruiters to view it). Leave initial README unchecked.
2. Open the project directory in the terminal:
   ```bash
   git init
   git add .
   git commit -m "Build retail analytics and replenishment demo"
   git branch -M main
   git remote add origin https://github.com/YOUR_USERNAME/wildberries-analytics.git
   git push -u origin main
   ```
   Replace YOUR_USERNAME with your actual GitHub login. Git authentication may be required.
3. Optional: deploy on Streamlit Community Cloud by selecting your repository, branch main, app.py. Do not add private data or credentials.
4. Describe your role honestly: AI-assisted educational project; explain what you tested, understood and changed yourself.

## Portfolio pitch

«Учебный end-to-end проект: Python → SQLite → SQL data mart → Streamlit. С помощью синтетических данных реализованы KPI, проверка качества, анализ SKU, расчёт рекомендуемого пополнения и выгрузки для менеджера. Показываю понимание гранулярности, бизнес-логики и валидации расчётов».

## Reviewer guide / Как читать код

The code now includes English explanations for the calculation rules, data grain, validation, expected outputs and test cases. Start with the schema and mart, then follow the data flow:

1. `seed_data.py` — reproducible synthetic master/fact generation, stock movements, promotion and CSV export.
2. `sql/schema.sql` and `sql/mart.sql` — keys, constraints, source-to-mart JOIN and variable-cost formulas.
3. `analytics.py` — SQL filtering, weighted KPI aggregation, independent order-up-to replenishment logic and the nine quality controls.
4. `sql/analysis.sql` — category profitability, stock turnover, latest stock, inventory continuity.
5. `app.py` — Streamlit filters, cards, charts, recommendation table, exports and methodology.
6. `tests/test_analytics.py` and `tests/test_app.py` — regression checks and UI interactions.
7. [Data dictionary](docs/DATA_DICTIONARY.md) — field definitions, grains and units.
8. [Interview guide](docs/INTERVIEW_RU.md) — Russian-language explanation and practice topics.

The comments clarify decisions and assumptions, not basic syntax. All results are generated; there is no marketplace API integration or production deployment.

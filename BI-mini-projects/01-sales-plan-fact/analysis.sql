-- Plan attainment and gross margin, calculated from totals
SELECT region,
       SUM(plan_kzt) AS plan,
       SUM(actual_kzt) AS actual,
       SUM(actual_kzt) - SUM(plan_kzt) AS variance,
       ROUND(100.0 * SUM(actual_kzt) / NULLIF(SUM(plan_kzt), 0), 2) AS attainment_pct,
       ROUND(100.0 * (SUM(actual_kzt)-SUM(cost_kzt)) / NULLIF(SUM(actual_kzt), 0), 2) AS gross_margin_pct
FROM sales
GROUP BY region
ORDER BY attainment_pct DESC;

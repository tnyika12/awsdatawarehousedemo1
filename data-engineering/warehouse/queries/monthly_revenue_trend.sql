-- Monthly revenue trend with a 3-month moving average for forecasting context.

SELECT
    d.year,
    d.month,
    SUM(f.line_total) AS revenue,
    AVG(SUM(f.line_total)) OVER (
        ORDER BY d.year, d.month
        ROWS BETWEEN 2 PRECEDING AND CURRENT ROW
    ) AS revenue_3mo_avg
FROM analytics.fact_sales AS f
JOIN analytics.dim_date AS d ON f.date_sk = d.date_sk
WHERE f.order_status <> 'cancelled'
GROUP BY d.year, d.month
ORDER BY d.year, d.month;

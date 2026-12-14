-- Revenue, margin, and order volume by quarter and channel.
-- Used by the NL2SQL few-shot examples and the executive dashboard.

SELECT
    d.year,
    d.quarter,
    f.channel,
    COUNT(DISTINCT f.order_id) AS orders,
    SUM(f.line_total) AS revenue,
    SUM(f.gross_margin) AS gross_margin,
    SUM(f.quantity) AS units,
    ROUND(SUM(f.gross_margin) / NULLIF(SUM(f.line_total), 0) * 100, 2) AS gross_margin_pct
FROM analytics.fact_sales AS f
JOIN analytics.dim_date AS d ON f.date_sk = d.date_sk
WHERE f.order_status <> 'cancelled'
  AND d.date >= DATEADD(month, -12, CURRENT_DATE)
GROUP BY d.year, d.quarter, f.channel
ORDER BY d.year DESC, d.quarter DESC, revenue DESC;

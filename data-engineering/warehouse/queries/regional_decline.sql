-- Regions whose current-quarter revenue declined versus the prior quarter.

WITH quarterly AS (
    SELECT
        s.region,
        d.year,
        d.quarter,
        SUM(f.line_total) AS revenue
    FROM analytics.fact_sales AS f
    JOIN analytics.dim_store AS s ON f.store_sk = s.store_sk
    JOIN analytics.dim_date AS d ON f.date_sk = d.date_sk
    WHERE f.order_status <> 'cancelled'
    GROUP BY s.region, d.year, d.quarter
),
ranked AS (
    SELECT
        region,
        year,
        quarter,
        revenue,
        LAG(revenue) OVER (PARTITION BY region ORDER BY year, quarter) AS prior_quarter_revenue
    FROM quarterly
)
SELECT
    region,
    year,
    quarter,
    revenue,
    prior_quarter_revenue,
    ROUND((revenue - prior_quarter_revenue) / NULLIF(prior_quarter_revenue, 0) * 100, 2) AS change_pct
FROM ranked
WHERE prior_quarter_revenue IS NOT NULL
  AND revenue < prior_quarter_revenue
ORDER BY change_pct ASC;

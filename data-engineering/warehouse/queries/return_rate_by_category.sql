-- Return rate and refund exposure by product category.

WITH sales AS (
    SELECT
        p.category,
        SUM(f.line_total) AS revenue,
        SUM(f.quantity) AS units
    FROM analytics.fact_sales AS f
    JOIN analytics.dim_product AS p ON f.product_sk = p.product_sk
    WHERE f.order_status <> 'cancelled'
    GROUP BY p.category
),
returns AS (
    SELECT
        p.category,
        COUNT(DISTINCT r.return_id) AS returns,
        SUM(r.refund_amount) AS refunds
    FROM analytics.fact_returns AS r
    JOIN analytics.dim_product AS p ON r.product_sk = p.product_sk
    GROUP BY p.category
)
SELECT
    s.category,
    s.revenue,
    s.units,
    COALESCE(r.returns, 0) AS returns,
    COALESCE(r.refunds, 0) AS refunds,
    ROUND(COALESCE(r.refunds, 0) / NULLIF(s.revenue, 0) * 100, 2) AS refund_rate_pct
FROM sales AS s
LEFT JOIN returns AS r ON s.category = r.category
ORDER BY refund_rate_pct DESC;

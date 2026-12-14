-- Customer value by loyalty tier and acquisition cohort.

SELECT
    c.loyalty_tier,
    DATE_TRUNC('year', c.signup_date) AS signup_year,
    COUNT(DISTINCT c.customer_id) AS customers,
    COUNT(DISTINCT f.order_id) AS orders,
    SUM(f.line_total) AS revenue,
    ROUND(SUM(f.line_total) / NULLIF(COUNT(DISTINCT c.customer_id), 0), 2) AS revenue_per_customer,
    ROUND(COUNT(DISTINCT f.order_id)::DECIMAL / NULLIF(COUNT(DISTINCT c.customer_id), 0), 2) AS orders_per_customer
FROM analytics.fact_sales AS f
JOIN analytics.dim_customer AS c ON f.customer_sk = c.customer_sk
WHERE f.order_status <> 'cancelled'
GROUP BY c.loyalty_tier, DATE_TRUNC('year', c.signup_date)
ORDER BY revenue DESC;

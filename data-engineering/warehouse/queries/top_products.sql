-- Top products by revenue for the trailing 90 days.

SELECT
    p.product_id,
    p.product_name,
    p.category,
    p.subcategory,
    p.brand,
    SUM(f.line_total) AS revenue,
    SUM(f.quantity) AS units,
    SUM(f.gross_margin) AS gross_margin,
    COUNT(DISTINCT f.order_id) AS orders
FROM analytics.fact_sales AS f
JOIN analytics.dim_product AS p ON f.product_sk = p.product_sk
WHERE f.order_status <> 'cancelled'
  AND f.order_date >= DATEADD(day, -90, CURRENT_DATE)
GROUP BY p.product_id, p.product_name, p.category, p.subcategory, p.brand
ORDER BY revenue DESC
LIMIT 25;

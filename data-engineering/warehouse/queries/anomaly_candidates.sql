-- Daily revenue anomalies relative to a 28-day trailing mean and standard deviation.

WITH daily AS (
    SELECT
        order_date,
        SUM(line_total) AS revenue
    FROM analytics.fact_sales
    WHERE order_status <> 'cancelled'
    GROUP BY order_date
),
stats AS (
    SELECT
        order_date,
        revenue,
        AVG(revenue) OVER (
            ORDER BY order_date
            ROWS BETWEEN 28 PRECEDING AND 1 PRECEDING
        ) AS trailing_mean,
        STDDEV_SAMP(revenue) OVER (
            ORDER BY order_date
            ROWS BETWEEN 28 PRECEDING AND 1 PRECEDING
        ) AS trailing_stddev
    FROM daily
)
SELECT
    order_date,
    revenue,
    ROUND(trailing_mean, 2) AS trailing_mean,
    ROUND(trailing_stddev, 2) AS trailing_stddev,
    ROUND((revenue - trailing_mean) / NULLIF(trailing_stddev, 0), 2) AS z_score
FROM stats
WHERE trailing_stddev > 0
  AND ABS((revenue - trailing_mean) / NULLIF(trailing_stddev, 0)) >= 2
ORDER BY order_date DESC;

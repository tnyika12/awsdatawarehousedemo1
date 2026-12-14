-- Nexus AI Data Warehouse: Redshift Spectrum access to the Gold Iceberg catalog
-- Replace __GLUE_DATABASE__ and __REDSHIFT_ROLE_ARN__ at render time.

CREATE EXTERNAL SCHEMA IF NOT EXISTS spectrum_gold
FROM DATA CATALOG
DATABASE '__GLUE_DATABASE__'
IAM_ROLE '__REDSHIFT_ROLE_ARN__'
CREATE EXTERNAL TABLE IF NOT EXISTS spectrum_gold.fact_sales
(
    order_item_id   VARCHAR(32),
    order_id        VARCHAR(32),
    customer_sk     VARCHAR(64),
    product_sk      VARCHAR(64),
    store_sk        VARCHAR(64),
    date_sk         INTEGER,
    order_date      DATE,
    channel         VARCHAR(20),
    order_status    VARCHAR(20),
    product_id      VARCHAR(20),
    quantity        INTEGER,
    unit_price      DECIMAL(18,2),
    discount_amount DECIMAL(18,2),
    line_total      DECIMAL(18,2),
    gross_margin    DECIMAL(18,2)
)
STORED AS PARQUET
LOCATION 's3://__LAKE_BUCKET__/gold_exports/fact_sales/';

-- Gold tables are registered in the Glue Data Catalog by the Iceberg jobs.
-- Spectrum can query them directly once the external schema exists:
--   SELECT * FROM spectrum_gold.fact_sales LIMIT 10;

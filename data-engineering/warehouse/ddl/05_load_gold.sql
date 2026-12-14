-- Nexus AI Data Warehouse: load Gold Parquet exports into Redshift
-- Replace __REDSHIFT_ROLE_ARN__ and __LAKE_BUCKET__ at render time.
-- The Gold job writes Parquet exports under gold_exports/ for COPY.

BEGIN;

CREATE TABLE IF NOT EXISTS staging.dim_date (LIKE analytics.dim_date);
CREATE TABLE IF NOT EXISTS staging.dim_store (LIKE analytics.dim_store);
CREATE TABLE IF NOT EXISTS staging.dim_customer (LIKE analytics.dim_customer);
CREATE TABLE IF NOT EXISTS staging.dim_product (LIKE analytics.dim_product);
CREATE TABLE IF NOT EXISTS staging.fact_sales (LIKE analytics.fact_sales);
CREATE TABLE IF NOT EXISTS staging.fact_returns (LIKE analytics.fact_returns);
CREATE TABLE IF NOT EXISTS staging.agg_revenue_daily (LIKE analytics.agg_revenue_daily);
CREATE TABLE IF NOT EXISTS staging.agg_customer_segment (LIKE analytics.agg_customer_segment);

TRUNCATE staging.dim_date;
COPY staging.dim_date
FROM 's3://__LAKE_BUCKET__/gold_exports/dim_date/'
IAM_ROLE '__REDSHIFT_ROLE_ARN__'
FORMAT AS PARQUET;

TRUNCATE staging.dim_store;
COPY staging.dim_store
FROM 's3://__LAKE_BUCKET__/gold_exports/dim_store/'
IAM_ROLE '__REDSHIFT_ROLE_ARN__'
FORMAT AS PARQUET;

TRUNCATE staging.dim_customer;
COPY staging.dim_customer
FROM 's3://__LAKE_BUCKET__/gold_exports/dim_customer/'
IAM_ROLE '__REDSHIFT_ROLE_ARN__'
FORMAT AS PARQUET;

TRUNCATE staging.dim_product;
COPY staging.dim_product
FROM 's3://__LAKE_BUCKET__/gold_exports/dim_product/'
IAM_ROLE '__REDSHIFT_ROLE_ARN__'
FORMAT AS PARQUET;

TRUNCATE staging.fact_sales;
COPY staging.fact_sales
FROM 's3://__LAKE_BUCKET__/gold_exports/fact_sales/'
IAM_ROLE '__REDSHIFT_ROLE_ARN__'
FORMAT AS PARQUET;

TRUNCATE staging.fact_returns;
COPY staging.fact_returns
FROM 's3://__LAKE_BUCKET__/gold_exports/fact_returns/'
IAM_ROLE '__REDSHIFT_ROLE_ARN__'
FORMAT AS PARQUET;

TRUNCATE staging.agg_revenue_daily;
COPY staging.agg_revenue_daily
FROM 's3://__LAKE_BUCKET__/gold_exports/agg_revenue_daily/'
IAM_ROLE '__REDSHIFT_ROLE_ARN__'
FORMAT AS PARQUET;

TRUNCATE staging.agg_customer_segment;
COPY staging.agg_customer_segment
FROM 's3://__LAKE_BUCKET__/gold_exports/agg_customer_segment/'
IAM_ROLE '__REDSHIFT_ROLE_ARN__'
FORMAT AS PARQUET;

TRUNCATE analytics.dim_date;
INSERT INTO analytics.dim_date SELECT * FROM staging.dim_date;

TRUNCATE analytics.dim_store;
INSERT INTO analytics.dim_store SELECT * FROM staging.dim_store;

TRUNCATE analytics.dim_customer;
INSERT INTO analytics.dim_customer SELECT * FROM staging.dim_customer;

TRUNCATE analytics.dim_product;
INSERT INTO analytics.dim_product SELECT * FROM staging.dim_product;

TRUNCATE analytics.fact_sales;
INSERT INTO analytics.fact_sales SELECT * FROM staging.fact_sales;

TRUNCATE analytics.fact_returns;
INSERT INTO analytics.fact_returns SELECT * FROM staging.fact_returns;

TRUNCATE analytics.agg_revenue_daily;
INSERT INTO analytics.agg_revenue_daily SELECT * FROM staging.agg_revenue_daily;

TRUNCATE analytics.agg_customer_segment;
INSERT INTO analytics.agg_customer_segment SELECT * FROM staging.agg_customer_segment;

COMMIT;

ANALYZE analytics.dim_date;
ANALYZE analytics.dim_store;
ANALYZE analytics.dim_customer;
ANALYZE analytics.dim_product;
ANALYZE analytics.fact_sales;
ANALYZE analytics.fact_returns;
ANALYZE analytics.agg_revenue_daily;
ANALYZE analytics.agg_customer_segment;

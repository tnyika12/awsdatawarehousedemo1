"""Glue PySpark job: build the Gold star schema in Apache Iceberg.

Dimensions use SCD Type 2 and are updated incrementally and idempotently.
Facts and aggregates are rebuilt from Silver on every run, which keeps the
model deterministic while the data volumes remain modest. The rebuild strategy
is documented in docs/04-warehouse-design.md.
"""

from __future__ import annotations

import argparse
import json
from datetime import UTC, datetime
from typing import Any

import boto3
from common.scd import (
    SCD2Table,
    close_changed_rows_sql,
    create_dimension_ddl,
    insert_new_versions_sql,
    prepare_incoming_sql,
)
from common.spark import get_glue_context

from common.config import JobConfig


def parse_args() -> JobConfig:
    parser = argparse.ArgumentParser()
    parser.add_argument("--JOB_NAME", default="silver-to-gold")
    parser.add_argument("--ENV", default="dev")
    parser.add_argument("--BRONZE_BUCKET", required=True)
    parser.add_argument("--SILVER_BUCKET", required=True)
    parser.add_argument("--GOLD_BUCKET", required=True)
    parser.add_argument("--GLUE_DATABASE", required=True)
    parser.add_argument("--ANALYTICS_DATABASE", required=True)
    parser.add_argument("--BATCH_ID", required=True)
    parser.add_argument("--ENTITIES", default="")
    parser.add_argument("--INGEST_DATE", default="")
    parser.add_argument("--MODE", default="incremental")
    args, _ = parser.parse_known_args()
    return JobConfig(
        job_name=args.JOB_NAME,
        environment=args.ENV,
        bronze_bucket=args.BRONZE_BUCKET,
        silver_bucket=args.SILVER_BUCKET,
        gold_bucket=args.GOLD_BUCKET,
        glue_database=args.GLUE_DATABASE,
        analytics_database=args.ANALYTICS_DATABASE,
        batch_id=args.BATCH_ID,
        entities=tuple(item for item in args.ENTITIES.split(",") if item),
        ingest_date=args.INGEST_DATE,
        mode=args.MODE,
    )


def create_silver_views(spark: Any, config: JobConfig) -> None:
    for entity in ("orders", "order_items", "customers", "products", "stores", "payments", "returns"):
        spark.read.parquet(config.silver_path(entity)).createOrReplaceTempView(f"silver_{entity}")


def create_dim_date(spark: Any, database: str) -> None:
    bounds = spark.sql(
        "SELECT coalesce(min(order_date), current_date()) AS min_date, "
        "coalesce(max(order_date), current_date()) AS max_date FROM silver_orders"
    ).first()
    start = bounds["min_date"].replace(month=1, day=1)
    end = bounds["max_date"].replace(month=12, day=31)
    spark.sql(
        f"""
        CREATE OR REPLACE TABLE {database}.dim_date
        USING iceberg
        AS
        SELECT
          CAST(date_format(d, 'yyyyMMdd') AS INT) AS date_sk,
          d AS date,
          year(d) AS year,
          quarter(d) AS quarter,
          month(d) AS month,
          date_format(d, 'MMMM') AS month_name,
          weekofyear(d) AS week_of_year,
          dayofweek(d) AS day_of_week,
          date_format(d, 'EEEE') AS day_name,
          CASE WHEN dayofweek(d) IN (1, 7) THEN true ELSE false END AS is_weekend
        FROM (
          SELECT explode(sequence(to_date('{start.isoformat()}'), to_date('{end.isoformat()}'), interval 1 day)) AS d
        )
        """
    )


def create_dim_store(spark: Any, database: str) -> None:
    spark.sql(
        f"""
        CREATE OR REPLACE TABLE {database}.dim_store
        USING iceberg
        AS
        SELECT
          sha2(store_id, 256) AS store_sk,
          store_id,
          store_name,
          region,
          city,
          state,
          country,
          store_type,
          square_feet,
          opened_date
        FROM silver_stores
        """
    )


def upsert_dimension(spark: Any, database: str, table: SCD2Table, source_view: str) -> None:
    spark.sql(create_dimension_ddl(table))
    spark.sql(prepare_incoming_sql(table, source_view))
    spark.sql(close_changed_rows_sql(table))
    spark.sql(insert_new_versions_sql(table))


def build_dimensions(spark: Any, database: str) -> None:
    customer = SCD2Table(
        name=f"{database}.dim_customer",
        natural_key="customer_id",
        attributes=(
            "email",
            "first_name",
            "last_name",
            "loyalty_tier",
            "city",
            "state",
            "postal_code",
            "marketing_opt_in",
            "signup_date",
        ),
        attribute_types=(
            "STRING",
            "STRING",
            "STRING",
            "STRING",
            "STRING",
            "STRING",
            "STRING",
            "BOOLEAN",
            "DATE",
        ),
    )
    product = SCD2Table(
        name=f"{database}.dim_product",
        natural_key="product_id",
        attributes=(
            "sku",
            "product_name",
            "category",
            "subcategory",
            "brand",
            "unit_cost",
            "list_price",
            "is_active",
        ),
        attribute_types=(
            "STRING",
            "STRING",
            "STRING",
            "STRING",
            "STRING",
            "DECIMAL(18,2)",
            "DECIMAL(18,2)",
            "BOOLEAN",
        ),
    )
    upsert_dimension(spark, database, customer, "silver_customers")
    upsert_dimension(spark, database, product, "silver_products")


def build_facts(spark: Any, database: str) -> None:
    spark.sql(
        f"""
        CREATE OR REPLACE TABLE {database}.fact_sales
        USING iceberg
        PARTITIONED BY (months(order_date))
        AS
        SELECT
          oi.order_item_id,
          o.order_id,
          dc.customer_sk,
          dp.product_sk,
          ds.store_sk,
          dd.date_sk,
          o.order_date,
          o.channel,
          o.order_status,
          oi.product_id,
          oi.quantity,
          oi.unit_price,
          oi.discount_amount,
          oi.line_total,
          oi.line_total - (oi.quantity * dp.unit_cost) AS gross_margin,
          o._batch_id
        FROM silver_order_items AS oi
        JOIN silver_orders AS o ON oi.order_id = o.order_id
        LEFT JOIN {database}.dim_customer AS dc
          ON o.customer_id = dc.customer_id
         AND o.order_date >= dc.valid_from
         AND o.order_date < coalesce(dc.valid_to, date '9999-12-31')
        LEFT JOIN {database}.dim_product AS dp
          ON oi.product_id = dp.product_id
         AND o.order_date >= dp.valid_from
         AND o.order_date < coalesce(dp.valid_to, date '9999-12-31')
        LEFT JOIN {database}.dim_store AS ds ON o.store_id = ds.store_id
        LEFT JOIN {database}.dim_date AS dd ON o.order_date = dd.date
        """
    )
    spark.sql(
        f"""
        CREATE OR REPLACE TABLE {database}.fact_returns
        USING iceberg
        PARTITIONED BY (months(return_date))
        AS
        SELECT
          r.return_id,
          r.order_id,
          r.order_item_id,
          dc.customer_sk,
          dp.product_sk,
          dd.date_sk,
          r.return_date,
          r.reason_code,
          r.quantity_returned,
          r.refund_amount,
          r.status,
          r._batch_id
        FROM silver_returns AS r
        JOIN silver_orders AS o ON r.order_id = o.order_id
        LEFT JOIN silver_order_items AS oi ON r.order_item_id = oi.order_item_id
        LEFT JOIN {database}.dim_customer AS dc
          ON o.customer_id = dc.customer_id
         AND o.order_date >= dc.valid_from
         AND o.order_date < coalesce(dc.valid_to, date '9999-12-31')
        LEFT JOIN {database}.dim_product AS dp
          ON oi.product_id = dp.product_id
         AND o.order_date >= dp.valid_from
         AND o.order_date < coalesce(dp.valid_to, date '9999-12-31')
        LEFT JOIN {database}.dim_date AS dd ON r.return_date = dd.date
        """
    )


def build_aggregates(spark: Any, database: str) -> None:
    spark.sql(
        f"""
        CREATE OR REPLACE TABLE {database}.agg_revenue_daily
        USING iceberg
        AS
        SELECT
          order_date,
          channel,
          count(DISTINCT order_id) AS orders,
          sum(line_total) AS revenue,
          sum(quantity) AS units,
          sum(gross_margin) AS gross_margin
        FROM {database}.fact_sales
        WHERE order_status <> 'cancelled'
        GROUP BY order_date, channel
        """
    )
    spark.sql(
        f"""
        CREATE OR REPLACE TABLE {database}.agg_customer_segment
        USING iceberg
        AS
        SELECT
          dc.customer_sk,
          dc.customer_id,
          dc.loyalty_tier,
          count(DISTINCT f.order_id) AS orders,
          sum(f.line_total) AS revenue,
          max(f.order_date) AS last_order_date
        FROM {database}.fact_sales AS f
        JOIN {database}.dim_customer AS dc ON f.customer_sk = dc.customer_sk
        GROUP BY dc.customer_sk, dc.customer_id, dc.loyalty_tier
        """
    )


def run() -> dict[str, Any]:
    config = parse_args()
    _, spark = get_glue_context(warehouse=f"s3://{config.gold_bucket}/")
    spark.sql(f"CREATE DATABASE IF NOT EXISTS {config.analytics_database}")
    create_silver_views(spark, config)
    create_dim_date(spark, config.analytics_database)
    create_dim_store(spark, config.analytics_database)
    build_dimensions(spark, config.analytics_database)
    build_facts(spark, config.analytics_database)
    build_aggregates(spark, config.analytics_database)

    tables = (
        "dim_date",
        "dim_store",
        "dim_customer",
        "dim_product",
        "fact_sales",
        "fact_returns",
        "agg_revenue_daily",
        "agg_customer_segment",
    )
    counts = {table: spark.table(f"{config.analytics_database}.{table}").count() for table in tables}
    # Parquet exports make the same Gold data available to Redshift COPY and
    # Spectrum without coupling those engines to Iceberg metadata details.
    for table in tables:
        spark.table(f"{config.analytics_database}.{table}").write.mode("overwrite").parquet(
            f"s3://{config.gold_bucket}/gold_exports/{table}/"
        )
    report = {
        "batch_id": config.batch_id,
        "database": config.analytics_database,
        "tables": counts,
        "built_at": datetime.now(UTC).isoformat(),
    }
    boto3.client("s3").put_object(
        Bucket=config.gold_bucket,
        Key=f"gold/_reports/batch_id={config.batch_id}/gold_build.json",
        Body=json.dumps(report, indent=2).encode(),
        ContentType="application/json",
        ServerSideEncryption="aws:kms",
    )
    return report


def main() -> None:
    print(json.dumps(run(), indent=2))


if __name__ == "__main__":
    main()

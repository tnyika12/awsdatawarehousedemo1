"""Glue PySpark job: cleanse Bronze objects into validated Silver Parquet.

The job is idempotent per partition. It reads raw CSV/NDJSON, normalizes names
and types, deduplicates on business keys, splits invalid rows into a quarantine
prefix, and dynamically overwrites only the affected `event_date` partitions.
"""

from __future__ import annotations

import json
import sys
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

import boto3
from awsglue.utils import getResolvedOptions
from common.cleaning import (
    add_ingestion_metadata,
    cast_columns,
    deduplicate,
    event_date_column,
    normalize_booleans,
    snake_case_columns,
    split_valid_invalid,
    trim_strings,
)
from common.spark import get_glue_context

from common.config import JobConfig


@dataclass(frozen=True)
class EntityConfig:
    source: str
    keys: tuple[str, ...]
    required: tuple[str, ...]
    date_column: str
    casts: dict[str, str]
    boolean_columns: tuple[str, ...] = ()
    format: str = "csv"
    partition_column: str = "event_date"


ENTITIES: dict[str, EntityConfig] = {
    "customers": EntityConfig(
        source="crm",
        keys=("customer_id", "snapshot_date"),
        required=("customer_id", "email", "snapshot_date"),
        date_column="snapshot_date",
        casts={"signup_date": "date", "birth_date": "date", "snapshot_date": "date"},
        boolean_columns=("marketing_opt_in",),
    ),
    "products": EntityConfig(
        source="pim",
        keys=("product_id", "snapshot_date"),
        required=("product_id", "sku", "snapshot_date"),
        date_column="snapshot_date",
        casts={
            "unit_cost": "decimal(18,2)",
            "list_price": "decimal(18,2)",
            "launch_date": "date",
            "snapshot_date": "date",
        },
        boolean_columns=("is_active",),
    ),
    "orders": EntityConfig(
        source="oms",
        keys=("order_id",),
        required=("order_id", "customer_id", "order_date", "order_total"),
        date_column="order_date",
        casts={
            "order_date": "date",
            "subtotal": "decimal(18,2)",
            "tax_amount": "decimal(18,2)",
            "shipping_amount": "decimal(18,2)",
            "discount_amount": "decimal(18,2)",
            "order_total": "decimal(18,2)",
            "updated_at": "timestamp",
        },
    ),
    "order_items": EntityConfig(
        source="oms",
        keys=("order_item_id",),
        required=("order_item_id", "order_id", "product_id", "quantity", "line_total"),
        date_column="order_date",
        casts={
            "quantity": "integer",
            "unit_price": "decimal(18,2)",
            "discount_amount": "decimal(18,2)",
            "line_total": "decimal(18,2)",
        },
    ),
    "payments": EntityConfig(
        source="oms",
        keys=("payment_id",),
        required=("payment_id", "order_id", "payment_date", "amount"),
        date_column="payment_date",
        casts={"payment_date": "date", "amount": "decimal(18,2)"},
    ),
    "returns": EntityConfig(
        source="returns",
        keys=("return_id",),
        required=("return_id", "order_id", "return_date", "refund_amount"),
        date_column="return_date",
        casts={"return_date": "date", "refund_amount": "decimal(18,2)", "quantity_returned": "integer"},
    ),
    "web_events": EntityConfig(
        source="web",
        keys=("event_id",),
        required=("event_id", "event_timestamp", "session_id", "event_type"),
        date_column="event_timestamp",
        casts={"event_timestamp": "timestamp"},
        format="ndjson",
    ),
    "stores": EntityConfig(
        source="reference",
        keys=("store_id",),
        required=("store_id", "store_name", "region"),
        date_column="opened_date",
        casts={"opened_date": "date", "square_feet": "integer"},
    ),
}


def read_bronze(spark: Any, path: str, config: EntityConfig) -> Any:
    if config.format == "ndjson":
        return spark.read.option("pathGlobFilter", "*.ndjson").json(path)
    return (
        spark.read.option("header", True)
        .option("pathGlobFilter", "*.csv")
        .option("inferSchema", True)
        .option("mode", "PERMISSIVE")
        .option("multiLine", False)
        .csv(path)
    )


def attach_order_dates(spark: Any, df: Any, silver_bucket: str, entity: str) -> Any:
    """Attach the order date to child records for consistent partitioning."""
    from pyspark.sql import functions as F

    if entity not in {"order_items", "payments", "returns"}:
        return df
    try:
        orders = spark.read.parquet(f"s3://{silver_bucket}/silver/orders/")
        order_dates = orders.select("order_id", F.col("order_date").alias("_order_date")).dropDuplicates(["order_id"])
        return df.join(order_dates, on="order_id", how="left").withColumn(
            "order_date", F.coalesce(F.col("_order_date"), F.current_date())
        ).drop("_order_date")
    except Exception:
        return df.withColumn("order_date", F.current_date())


def process_entity(spark: Any, config: JobConfig, entity: str) -> dict[str, Any]:
    entity_config = ENTITIES[entity]
    bronze_path = config.bronze_path(entity_config.source, entity)
    if config.ingest_date:
        bronze_path = f"{bronze_path}ingest_date={config.ingest_date}/"

    df = read_bronze(spark, bronze_path, entity_config)
    df = snake_case_columns(df)
    df = trim_strings(df)
    df = add_ingestion_metadata(df, config.batch_id)
    df = cast_columns(df, entity_config.casts)
    df = normalize_booleans(df, entity_config.boolean_columns)

    if entity == "web_events":
        df = event_date_column(df, "event_timestamp")
    elif entity_config.date_column in df.columns:
        df = event_date_column(df, entity_config.date_column)

    if entity in {"order_items", "payments", "returns"}:
        df = attach_order_dates(spark, df, config.silver_bucket, entity)
        df = event_date_column(df, "order_date")

    before = df.count()
    df = deduplicate(df, entity_config.keys)
    deduplicated = df.count()
    valid, invalid = split_valid_invalid(df, entity_config.required)

    valid_path = config.silver_path(entity)
    valid.write.mode("overwrite").option("partitionOverwriteMode", "dynamic").partitionBy(
        entity_config.partition_column
    ).parquet(valid_path)

    invalid_count = invalid.count()
    if invalid_count:
        invalid.write.mode("append").partitionBy(entity_config.partition_column).parquet(
            config.quarantine_path(entity)
        )

    report = {
        "entity": entity,
        "batch_id": config.batch_id,
        "ingest_date": config.ingest_date,
        "mode": config.mode,
        "records_read": before,
        "records_after_deduplication": deduplicated,
        "duplicates_removed": before - deduplicated,
        "records_valid": valid.count(),
        "records_quarantined": invalid_count,
        "written_at": datetime.now(UTC).isoformat(),
        "silver_path": valid_path,
    }
    boto3.client("s3").put_object(
        Bucket=config.silver_bucket,
        Key=f"silver/_reports/{entity}/batch_id={config.batch_id}/report.json",
        Body=json.dumps(report, indent=2, default=str).encode(),
        ContentType="application/json",
        ServerSideEncryption="aws:kms",
    )
    print(json.dumps(report, default=str))
    return report


def main() -> None:
    args = getResolvedOptions(
        sys.argv,
        [
            "JOB_NAME",
            "ENV",
            "BRONZE_BUCKET",
            "SILVER_BUCKET",
            "GOLD_BUCKET",
            "GLUE_DATABASE",
            "ANALYTICS_DATABASE",
            "BATCH_ID",
        ],
    )
    config = JobConfig.from_args([f"--{key}={value}" for key, value in args.items()])
    _, spark = get_glue_context(warehouse=f"s3://{config.gold_bucket}/")
    reports = []
    for entity in config.entities:
        if entity not in ENTITIES:
            raise ValueError(f"Unknown entity: {entity}")
        reports.append(process_entity(spark, config, entity))
    print(json.dumps({"batch_id": config.batch_id, "reports": reports}, default=str))


if __name__ == "__main__":
    main()

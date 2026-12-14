"""Glue PySpark job: compact Iceberg files, expire snapshots, remove orphans."""

from __future__ import annotations

import argparse
import json
from datetime import UTC, datetime, timedelta

from common.spark import get_glue_context

from common.config import JobConfig

DEFAULT_TABLES = (
    "dim_customer",
    "dim_product",
    "fact_sales",
    "fact_returns",
    "agg_revenue_daily",
    "agg_customer_segment",
)


def parse_args() -> tuple[JobConfig, tuple[str, ...], int]:
    parser = argparse.ArgumentParser()
    parser.add_argument("--JOB_NAME", default="iceberg-maintenance")
    parser.add_argument("--ENV", default="dev")
    parser.add_argument("--BRONZE_BUCKET", required=True)
    parser.add_argument("--SILVER_BUCKET", required=True)
    parser.add_argument("--GOLD_BUCKET", required=True)
    parser.add_argument("--GLUE_DATABASE", required=True)
    parser.add_argument("--ANALYTICS_DATABASE", required=True)
    parser.add_argument("--BATCH_ID", required=True)
    parser.add_argument("--TABLES", default=",".join(DEFAULT_TABLES))
    parser.add_argument("--SNAPSHOT_RETENTION_HOURS", type=int, default=72)
    parser.add_argument("--INGEST_DATE", default="")
    parser.add_argument("--MODE", default="maintenance")
    args, _ = parser.parse_known_args()
    config = JobConfig(
        job_name=args.JOB_NAME,
        environment=args.ENV,
        bronze_bucket=args.BRONZE_BUCKET,
        silver_bucket=args.SILVER_BUCKET,
        gold_bucket=args.GOLD_BUCKET,
        glue_database=args.GLUE_DATABASE,
        analytics_database=args.ANALYTICS_DATABASE,
        batch_id=args.BATCH_ID,
        entities=tuple(item for item in args.TABLES.split(",") if item),
        ingest_date=args.INGEST_DATE,
        mode=args.MODE,
    )
    return config, tuple(item for item in args.TABLES.split(",") if item), args.SNAPSHOT_RETENTION_HOURS


def run() -> dict[str, object]:
    config, tables, retention_hours = parse_args()
    _, spark = get_glue_context(warehouse=f"s3://{config.gold_bucket}/")
    cutoff = (datetime.now(UTC) - timedelta(hours=retention_hours)).strftime("%Y-%m-%d %H:%M:%S")
    actions: dict[str, str] = {}
    for table in tables:
        qualified = f"{config.analytics_database}.{table}"
        try:
            spark.sql(
                "CALL glue_catalog.system.rewrite_data_files("
                f"table => '{qualified}', "
                "options => map('target-file-size-bytes', '134217728', 'min-input-files', '5'))"
            )
            spark.sql(
                "CALL glue_catalog.system.expire_snapshots("
                f"table => '{qualified}', older_than => TIMESTAMP '{cutoff}', retain_last => 5)"
            )
            spark.sql(
                "CALL glue_catalog.system.remove_orphan_files("
                f"table => '{qualified}', older_than => TIMESTAMP '{cutoff}')"
            )
            actions[table] = "ok"
        except Exception as exc:
            actions[table] = f"error: {exc}"
    return {
        "batch_id": config.batch_id,
        "database": config.analytics_database,
        "actions": actions,
        "completed_at": datetime.now(UTC).isoformat(),
    }


def main() -> None:
    print(json.dumps(run(), indent=2))


if __name__ == "__main__":
    main()

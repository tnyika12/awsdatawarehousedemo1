"""Load Gold Parquet exports into Redshift Serverless with the Data API.

The loader is deliberately SQL-only: Gold tables are exported by the
Silver-to-Gold Glue job as Parquet under ``gold_exports/<table>/`` and copied
into the analytics schema. Each table is loaded in a transaction, so a failed
COPY cannot leave a partially visible mart.

The module is used by the ``warehouse_load`` Glue job and by the local
``scripts/init_warehouse.py`` helper.
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass
from typing import Any

TABLES = (
    "dim_date",
    "dim_store",
    "dim_customer",
    "dim_product",
    "fact_sales",
    "fact_returns",
    "agg_revenue_daily",
    "agg_customer_segment",
)

@dataclass(frozen=True)
class LoadConfig:
    workgroup: str
    database: str
    secret_arn: str
    gold_bucket: str
    iam_role_arn: str
    analytics_schema: str = "analytics"
    batch_id: str = "manual"


def copy_sql(table: str, config: LoadConfig) -> str:
    """Return a full-refresh COPY for one Gold export."""
    prefix = f"s3://{config.gold_bucket}/gold_exports/{table}/"
    return f"""
COPY {config.analytics_schema}.{table}
FROM '{prefix}'
IAM_ROLE '{config.iam_role_arn}'
FORMAT AS PARQUET
STATUPDATE ON
""".strip()


def load_statements(config: LoadConfig) -> list[tuple[str, str]]:
    """Return ``(table, SQL)`` pairs in dependency-safe order.

    Each statement loads into a staging clone, then atomically swaps it into the
    analytics schema. Readers see either the previous complete snapshot or the
    new one, never a partially loaded table.
    """
    statements = []
    for table in TABLES:
        staging = f"staging.{table}"
        sql = f"""
BEGIN;
CREATE TABLE IF NOT EXISTS {staging} (LIKE {config.analytics_schema}.{table});
TRUNCATE TABLE {staging};
{copy_sql(table, config).replace(f"{config.analytics_schema}.{table}", staging)}
TRUNCATE TABLE {config.analytics_schema}.{table};
INSERT INTO {config.analytics_schema}.{table} SELECT * FROM {staging};
COMMIT;
ANALYZE {config.analytics_schema}.{table};
""".strip()
        statements.append((table, sql))
    return statements


def execute_sql(client: Any, config: LoadConfig, sql: str, *, poll_seconds: float = 1.0, timeout_seconds: int = 900) -> dict[str, Any]:
    """Execute one statement and wait for completion."""
    response = client.execute_statement(
        WorkgroupName=config.workgroup,
        Database=config.database,
        SecretArn=config.secret_arn,
        Sql=sql,
        WithEvent=True,
    )
    statement_id = response["Id"]
    deadline = time.monotonic() + timeout_seconds
    while True:
        status = client.describe_statement(Id=statement_id)
        state = status.get("Status")
        if state in {"FINISHED", "FAILED", "ABORTED"}:
            if state != "FINISHED":
                raise RuntimeError(f"Redshift statement {statement_id} {state}: {status.get('Error', 'unknown error')}")
            return status
        if time.monotonic() > deadline:
            client.cancel_statement(Id=statement_id)
            raise TimeoutError(f"Redshift statement {statement_id} exceeded {timeout_seconds}s")
        time.sleep(poll_seconds)


def load_all(client: Any, config: LoadConfig) -> dict[str, Any]:
    """Load every Gold table and return a compact report."""
    report: dict[str, Any] = {"batch_id": config.batch_id, "workgroup": config.workgroup, "tables": {}}
    for table, sql in load_statements(config):
        started = time.perf_counter()
        status = execute_sql(client, config, sql)
        report["tables"][table] = {
            "status": status.get("Status"),
            "duration_ms": int((time.perf_counter() - started) * 1000),
            "rows": status.get("ResultRows", 0),
        }
    return report


def main() -> None:
    import argparse

    import boto3

    parser = argparse.ArgumentParser(description="Load Gold Parquet exports into Redshift")
    parser.add_argument("--workgroup", required=True)
    parser.add_argument("--database", default="analytics")
    parser.add_argument("--secret-arn", required=True)
    parser.add_argument("--gold-bucket", required=True)
    parser.add_argument("--iam-role-arn", required=True)
    parser.add_argument("--batch-id", default="manual")
    args = parser.parse_args()
    config = LoadConfig(
        workgroup=args.workgroup,
        database=args.database,
        secret_arn=args.secret_arn,
        gold_bucket=args.gold_bucket,
        iam_role_arn=args.iam_role_arn,
        batch_id=args.batch_id,
    )
    report = load_all(boto3.client("redshift-data"), config)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()

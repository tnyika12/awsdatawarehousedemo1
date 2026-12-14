"""Glue PySpark job: evaluate declarative quality rules and gate promotion.

Critical failures raise an exception so Step Functions stops before Gold is
published. Non-critical failures are recorded as warnings and metrics.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import UTC, datetime
from typing import Any

import boto3
from common.spark import get_glue_context

from common.config import JobConfig
from validation.engine import (
    evaluate_ruleset,
    load_rule_directory,
    report_to_cloudwatch,
    report_to_dynamodb,
    summarize,
)


class DataQualityError(RuntimeError):
    """Raised when a critical quality rule fails."""


def parse_args() -> tuple[JobConfig, str, str, str]:
    parser = argparse.ArgumentParser()
    parser.add_argument("--JOB_NAME", default="data-quality")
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
    parser.add_argument("--RULES_PATH", default="rules")
    parser.add_argument("--DQ_TABLE", required=True)
    parser.add_argument("--ALERT_TOPIC_ARN", default="")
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
        entities=tuple(item for item in args.ENTITIES.split(",") if item),
        ingest_date=args.INGEST_DATE,
        mode=args.MODE,
    )
    return config, args.RULES_PATH, args.DQ_TABLE, args.ALERT_TOPIC_ARN


def reference_loader(spark: Any, config: JobConfig):
    def load(table_name: str) -> Any:
        entity = table_name.split(".")[-1].removeprefix("dim_").removesuffix("_clean")
        return spark.read.parquet(config.silver_path(entity))

    return load


def run() -> dict[str, Any]:
    config, rules_path, dq_table, alert_topic = parse_args()
    _, spark = get_glue_context(warehouse=f"s3://{config.gold_bucket}/")
    rule_sets = load_rule_directory(rules_path)
    if config.entities:
        rule_sets = [rule_set for rule_set in rule_sets if rule_set.entity in config.entities]

    dynamodb = boto3.resource("dynamodb")
    table = dynamodb.Table(dq_table)
    cloudwatch = boto3.client("cloudwatch")
    s3 = boto3.client("s3")
    sns = boto3.client("sns") if alert_topic else None

    reports = []
    critical_failures = 0
    for rule_set in rule_sets:
        df = spark.read.parquet(config.silver_path(rule_set.entity))
        df.createOrReplaceTempView(f"silver_{rule_set.entity}")
        results = evaluate_ruleset(
            spark,
            df,
            rule_set,
            reference_loader=reference_loader(spark, config),
        )
        report = summarize(results, rule_set.entity)
        report["batch_id"] = config.batch_id
        reports.append(report)
        critical_failures += int(report["critical_failures"])

        body = json.dumps(report, indent=2, default=str).encode()
        s3.put_object(
            Bucket=config.silver_bucket,
            Key=f"silver/_dq/{rule_set.entity}/batch_id={config.batch_id}/report.json",
            Body=body,
            ContentType="application/json",
            ServerSideEncryption="aws:kms",
        )
        report_to_dynamodb(table, report, config.batch_id)
        report_to_cloudwatch(cloudwatch, "Nexus/DataQuality", report)
        print(json.dumps(report, default=str))

    overall = {
        "batch_id": config.batch_id,
        "evaluated_at": datetime.now(UTC).isoformat(),
        "entities": len(reports),
        "critical_failures": critical_failures,
        "status": "FAIL" if critical_failures else "PASS",
        "reports": reports,
    }
    if critical_failures and sns:
        sns.publish(
            TopicArn=alert_topic,
            Subject=f"Nexus data quality failure: {config.environment}",
            Message=json.dumps(overall, indent=2, default=str),
        )
    if critical_failures:
        raise DataQualityError(
            f"{critical_failures} critical data-quality failure(s) in batch {config.batch_id}"
        )
    return overall


def main() -> None:
    try:
        print(json.dumps(run(), default=str))
    except DataQualityError as exc:
        print(f"DATA QUALITY FAILURE: {exc}", file=sys.stderr)
        raise


if __name__ == "__main__":
    main()

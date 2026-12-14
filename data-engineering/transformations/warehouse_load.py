"""Glue job that loads Gold Parquet exports into Redshift Serverless.

This is the warehouse-loading state after Silver-to-Gold. It uses the Redshift
Data API rather than a JDBC connection, so no database password is ever placed
in job arguments or Spark configuration; the API uses the admin secret ARN and
the Glue execution role.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime

from common.config import get_glue_context  # noqa: F401  (ensures shared packaging)
from warehouse.redshift_loader import LoadConfig, load_all


def parse_args() -> LoadConfig:
    import sys

    from awsglue.utils import getResolvedOptions

    args = getResolvedOptions(
        sys.argv,
        [
            "WORKGROUP",
            "DATABASE",
            "SECRET_ARN",
            "GOLD_BUCKET",
            "IAM_ROLE_ARN",
            "BATCH_ID",
        ],
    )
    return LoadConfig(
        workgroup=args["WORKGROUP"],
        database=args["DATABASE"],
        secret_arn=args["SECRET_ARN"],
        gold_bucket=args["GOLD_BUCKET"],
        iam_role_arn=args["IAM_ROLE_ARN"],
        batch_id=args["BATCH_ID"],
    )


def run() -> dict:
    import boto3

    config = parse_args()
    client = boto3.client("redshift-data")
    report = load_all(client, config)
    report["loaded_at"] = datetime.now(UTC).isoformat()
    boto3.client("s3").put_object(
        Bucket=config.gold_bucket,
        Key=f"gold/_reports/batch_id={config.batch_id}/warehouse_load.json",
        Body=json.dumps(report, indent=2).encode(),
        ContentType="application/json",
        ServerSideEncryption="aws:kms",
    )
    return report


def main() -> None:
    print(json.dumps(run(), indent=2))


if __name__ == "__main__":
    main()

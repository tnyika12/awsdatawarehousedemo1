"""Moto-backed integration test for the Bronze ingestion path.

Unlike the unit tests, this exercises real S3, DynamoDB, and SQS clients. The
Step Functions client is a small stub so the test does not need an AWS account.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime

import boto3
import pytest
from handler import Dependencies, process_object
from moto import mock_aws

pytestmark = pytest.mark.integration

BUCKET = "nexus-dev-lake-123456789012"
TABLE = "nexus-dev-ingestion-ledger"
QUEUE = "nexus-dev-ingestion-dlq"
KEY = "bronze/oms/orders/ingest_date=2026-12-01/orders_2026-12-01.csv"
ORDERS_CSV = (
    b"order_id,customer_id,store_id,order_date,order_status,channel,currency,subtotal,"
    b"tax_amount,shipping_amount,discount_amount,order_total,payment_method,updated_at\n"
    b"ORD-202612-000001,CUS-0000001,STR-001,2026-12-01,completed,web,USD,"
    b"100.00,8.25,0.00,0.00,108.25,card,2026-12-01T10:00:00+00:00\n"
)


class StubStepFunctions:
    def __init__(self) -> None:
        self.calls: list[dict] = []

    def start_execution(self, **kwargs):
        self.calls.append(kwargs)
        return {"executionArn": f"arn:aws:states:us-east-1:123456789012:execution:nexus:{len(self.calls)}"}


@pytest.fixture()
def aws_dependencies():
    with mock_aws():
        s3 = boto3.client("s3", region_name="us-east-1")
        dynamodb = boto3.resource("dynamodb", region_name="us-east-1")
        sqs = boto3.client("sqs", region_name="us-east-1")
        s3.create_bucket(Bucket=BUCKET)
        dynamodb.create_table(
            TableName=TABLE,
            KeySchema=[{"AttributeName": "idempotency_key", "KeyType": "HASH"}],
            AttributeDefinitions=[{"AttributeName": "idempotency_key", "AttributeType": "S"}],
            BillingMode="PAY_PER_REQUEST",
        )
        queue_url = sqs.create_queue(QueueName=QUEUE)["QueueUrl"]
        sfn = StubStepFunctions()
        dependencies = Dependencies(
            s3=s3,
            dynamodb=dynamodb,
            sfn=sfn,
            sqs=sqs,
            state_machine_arn="arn:aws:states:us-east-1:123456789012:stateMachine:nexus-dev-medallion",
            ledger_table_name=TABLE,
            dlq_url=queue_url,
            lake_bucket=BUCKET,
            now=lambda: datetime(2026, 12, 1, tzinfo=UTC),
        )
        yield dependencies, sfn


def test_valid_object_writes_manifest_and_ledger(aws_dependencies):
    dependencies, sfn = aws_dependencies
    dependencies.s3.put_object(Bucket=BUCKET, Key=KEY, Body=ORDERS_CSV)

    result = process_object(bucket=BUCKET, key=KEY, dependencies=dependencies)

    assert result["status"] == "started"
    assert len(sfn.calls) == 1
    manifest_key = KEY.rsplit("/", 1)[0] + "/_manifest.json"
    manifest = json.loads(dependencies.s3.get_object(Bucket=BUCKET, Key=manifest_key)["Body"].read())
    assert manifest["record_count"] == 1
    assert manifest["checksum_sha256"]
    ledger = dependencies.dynamodb.Table(TABLE).get_item(Key={"idempotency_key": manifest["idempotency_key"]})["Item"]
    assert ledger["status"] == "started"
    assert ledger["execution_arn"] == result["execution_arn"]


def test_replaying_the_same_object_is_idempotent(aws_dependencies):
    dependencies, sfn = aws_dependencies
    dependencies.s3.put_object(Bucket=BUCKET, Key=KEY, Body=ORDERS_CSV)

    first = process_object(bucket=BUCKET, key=KEY, dependencies=dependencies)
    second = process_object(bucket=BUCKET, key=KEY, dependencies=dependencies)

    assert first["status"] == "started"
    assert second["status"] == "duplicate"
    assert second["execution_arn"] == first["execution_arn"]
    assert len(sfn.calls) == 1

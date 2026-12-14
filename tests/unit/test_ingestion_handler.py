from __future__ import annotations

import json
import re
from datetime import UTC, datetime

import pytest
from botocore.exceptions import ClientError
from handler import (
    Dependencies,
    ObjectTooLargeError,
    PermanentIngestionError,
    handle_event,
    process_object,
)

ORDERS_CSV = (
    b"order_id,customer_id,store_id,order_date,order_status,channel,currency,subtotal,"
    b"tax_amount,shipping_amount,discount_amount,order_total,payment_method,updated_at\n"
    b"ORD-202612-000001,CUS-0000001,STR-001,2026-12-01,completed,web,USD,"
    b"100.00,8.25,0.00,0.00,108.25,card,2026-12-01T10:00:00+00:00\n"
)


class FakeBody:
    def __init__(self, payload: bytes) -> None:
        self.payload = payload

    def read(self) -> bytes:
        return self.payload


class FakeS3:
    def __init__(self) -> None:
        self.objects: dict[tuple[str, str], bytes] = {}
        self.puts: list[dict] = []

    def head_object(self, Bucket: str, Key: str) -> dict:
        payload = self.objects[(Bucket, Key)]
        return {"ContentLength": len(payload), "ContentType": "text/csv"}

    def get_object(self, Bucket: str, Key: str) -> dict:
        return {"Body": FakeBody(self.objects[(Bucket, Key)])}

    def put_object(self, **kwargs) -> None:
        self.puts.append(kwargs)
        self.objects[(kwargs["Bucket"], kwargs["Key"])] = kwargs["Body"].encode()


class FakeTable:
    def __init__(self) -> None:
        self.items: dict[str, dict] = {}

    def get_item(self, Key: dict) -> dict:
        item = self.items.get(Key["idempotency_key"])
        return {"Item": dict(item)} if item else {}

    def put_item(self, Item: dict, ConditionExpression: str | None = None) -> None:
        key = Item["idempotency_key"]
        if ConditionExpression and key in self.items:
            raise ClientError(
                {"Error": {"Code": "ConditionalCheckFailedException", "Message": "exists"}}, "PutItem"
            )
        self.items[key] = dict(Item)

    def update_item(
        self,
        Key: dict,
        UpdateExpression: str,
        ExpressionAttributeValues: dict,
        ExpressionAttributeNames: dict | None = None,
    ) -> None:
        item = self.items.setdefault(Key["idempotency_key"], dict(Key))
        if UpdateExpression.startswith("ADD attempts"):
            item["attempts"] = int(item.get("attempts", 0)) + int(ExpressionAttributeValues[":one"])
        for name_placeholder, value_placeholder in re.findall(r"(#\w+) = (:\w+)", UpdateExpression):
            assert ExpressionAttributeNames is not None
            item[ExpressionAttributeNames[name_placeholder]] = ExpressionAttributeValues[value_placeholder]


class FakeDynamoDB:
    def __init__(self) -> None:
        self.table = FakeTable()

    def Table(self, name: str) -> FakeTable:
        return self.table


class FakeSFN:
    def __init__(self, fail: bool = False) -> None:
        self.calls: list[dict] = []
        self.fail = fail

    def start_execution(self, **kwargs) -> dict:
        if self.fail:
            raise RuntimeError("transient Step Functions error")
        self.calls.append(kwargs)
        return {"executionArn": f"arn:aws:states:us-east-1:123456789012:execution:nexus:{len(self.calls)}"}


class FakeSQS:
    def __init__(self) -> None:
        self.messages: list[dict] = []

    def send_message(self, **kwargs) -> None:
        self.messages.append(kwargs)


@pytest.fixture()
def dependencies() -> Dependencies:
    return Dependencies(
        s3=FakeS3(),
        dynamodb=FakeDynamoDB(),
        sfn=FakeSFN(),
        sqs=FakeSQS(),
        state_machine_arn="arn:aws:states:us-east-1:123456789012:stateMachine:nexus-dev-medallion",
        ledger_table_name="nexus-dev-ingestion-ledger",
        dlq_url="https://sqs.us-east-1.amazonaws.com/123456789012/nexus-dev-ingestion-dlq",
        lake_bucket="nexus-dev-lake-123456789012",
        now=lambda: datetime(2026, 12, 1, tzinfo=UTC),
    )


def _put_object(deps: Dependencies, key: str, payload: bytes = ORDERS_CSV) -> None:
    deps.s3.objects[("nexus-dev-lake-123456789012", key)] = payload


def test_process_object_writes_manifest_and_starts_workflow(dependencies):
    key = "bronze/oms/orders/ingest_date=2026-12-01/orders_2026-12-01.csv"
    _put_object(dependencies, key)
    result = process_object(bucket="nexus-dev-lake-123456789012", key=key, dependencies=dependencies)
    assert result["status"] == "started"
    assert dependencies.sfn.calls[0]["stateMachineArn"].endswith("nexus-dev-medallion")
    assert any(put["Key"].endswith("_manifest.json") for put in dependencies.s3.puts)
    ledger = dependencies.dynamodb.table.items[result["batch_id"]]
    assert ledger["status"] == "started"
    assert ledger.get("record_count", True)


def test_duplicate_object_is_idempotent(dependencies):
    key = "bronze/oms/orders/ingest_date=2026-12-01/orders_2026-12-01.csv"
    _put_object(dependencies, key)
    first = process_object(bucket="nexus-dev-lake-123456789012", key=key, dependencies=dependencies)
    second = process_object(bucket="nexus-dev-lake-123456789012", key=key, dependencies=dependencies)
    assert first["status"] == "started"
    assert second["status"] == "duplicate"
    assert len(dependencies.sfn.calls) == 1


def test_missing_contract_column_is_permanent(dependencies):
    key = "bronze/oms/orders/ingest_date=2026-12-01/orders_bad.csv"
    _put_object(dependencies, key, b"order_id,customer_id\nORD-202612-000001,CUS-0000001\n")
    with pytest.raises(PermanentIngestionError):
        process_object(bucket="nexus-dev-lake-123456789012", key=key, dependencies=dependencies)


def test_object_too_large_is_permanent(dependencies):
    key = "bronze/oms/orders/ingest_date=2026-12-01/orders_big.csv"
    _put_object(dependencies, key)
    dependencies.max_object_bytes = 10
    with pytest.raises(ObjectTooLargeError):
        process_object(bucket="nexus-dev-lake-123456789012", key=key, dependencies=dependencies)


def test_invalid_sqs_record_is_rejected_without_retry(dependencies):
    key = "bronze/oms/orders/ingest_date=2026-12-01/orders_bad.csv"
    _put_object(dependencies, key, b"order_id\n1\n")
    s3_event = {
        "Records": [
            {
                "eventName": "ObjectCreated:Put",
                "s3": {"bucket": {"name": "nexus-dev-lake-123456789012"}, "object": {"key": key}},
            }
        ]
    }
    event = {"Records": [{"messageId": "m-1", "body": json.dumps(s3_event)}]}
    result = handle_event(event, dependencies)
    assert result["batchItemFailures"] == []
    assert dependencies.sqs.messages
    assert any("_rejected" in put["Key"] for put in dependencies.s3.puts)


def test_transient_failure_returns_batch_item_failure(dependencies):
    key = "bronze/oms/orders/ingest_date=2026-12-01/orders_2026-12-01.csv"
    _put_object(dependencies, key)
    dependencies.sfn.fail = True
    s3_event = {
        "Records": [
            {
                "eventName": "ObjectCreated:Put",
                "s3": {"bucket": {"name": "nexus-dev-lake-123456789012"}, "object": {"key": key}},
            }
        ]
    }
    event = {"Records": [{"messageId": "m-2", "body": json.dumps(s3_event)}]}
    result = handle_event(event, dependencies)
    assert result["batchItemFailures"] == [{"itemIdentifier": "m-2"}]


def test_transient_failure_can_be_retried_after_sfn_recovers(dependencies):
    key = "bronze/oms/orders/ingest_date=2026-12-01/orders_2026-12-01.csv"
    _put_object(dependencies, key)
    dependencies.sfn.fail = True
    first = handle_event(
        {"Records": [{"messageId": "m-3", "body": json.dumps({
            "Records": [{"eventName": "ObjectCreated:Put", "s3": {"bucket": {"name": "nexus-dev-lake-123456789012"}, "object": {"key": key}}}]
        })}]},
        dependencies,
    )
    assert first["batchItemFailures"] == [{"itemIdentifier": "m-3"}]
    dependencies.sfn.fail = False
    second = handle_event(
        {"Records": [{"messageId": "m-3", "body": json.dumps({
            "Records": [{"eventName": "ObjectCreated:Put", "s3": {"bucket": {"name": "nexus-dev-lake-123456789012"}, "object": {"key": key}}}]
        })}]},
        dependencies,
    )
    assert second["batchItemFailures"] == []
    assert len(dependencies.sfn.calls) == 1

from __future__ import annotations

import io
import json
from datetime import UTC, datetime

import pytest
from manifest import (
    ManifestError,
    build_idempotency_key,
    build_manifest,
    checksum_bytes,
    checksum_stream,
    manifest_key_for,
    parse_bronze_key,
    parse_s3_event,
)


def test_parse_bronze_key_extracts_partitions():
    location = parse_bronze_key(
        "bronze/oms/orders/ingest_date=2026-12-01/orders_2026-12-01.csv"
    )
    assert location.source == "oms"
    assert location.entity == "orders"
    assert location.ingest_date == "2026-12-01"
    assert location.filename == "orders_2026-12-01.csv"


@pytest.mark.parametrize(
    "key",
    [
        "raw/orders/file.csv",
        "bronze/orders/file.csv",
        "bronze/oms/orders/ingest_date=2026-12-01/_manifest.json",
        "bronze/_rejected/oms/orders/file.csv",
    ],
)
def test_parse_bronze_key_rejects_invalid_keys(key):
    with pytest.raises(ManifestError):
        parse_bronze_key(key)


def test_checksum_is_stable():
    payload = b"order_id,amount\n1,10.00\n"
    assert checksum_bytes(payload) == checksum_bytes(payload)
    digest, size = checksum_stream(io.BytesIO(payload))
    assert digest == checksum_bytes(payload)
    assert size == len(payload)


def test_manifest_round_trip():
    location = parse_bronze_key("bronze/oms/orders/ingest_date=2026-12-01/orders.csv")
    manifest = build_manifest(
        location=location,
        checksum="a" * 64,
        size_bytes=100,
        record_count=5,
        schema_version="1.0.0",
        ingested_by="test",
        ingested_at=datetime(2026, 12, 1, tzinfo=UTC),
    )
    restored = json.loads(manifest.to_json())
    assert restored["idempotency_key"] == manifest.idempotency_key
    assert restored["source"] == "oms"
    assert manifest_key_for(location.object_key).endswith("/_manifest.json")


def test_idempotency_key_is_delivery_independent():
    assert build_idempotency_key("oms", "orders", "abc123" * 10) == build_idempotency_key(
        "oms", "orders", "abc123" * 10
    )


def test_parse_s3_event_supports_sqs_wrapper():
    s3_event = {
        "Records": [
            {
                "eventName": "ObjectCreated:Put",
                "s3": {
                    "bucket": {"name": "lake"},
                    "object": {"key": "bronze/oms/orders/ingest_date=2026-12-01/orders.csv"},
                },
            }
        ]
    }
    event = {"Records": [{"messageId": "m-1", "body": json.dumps(s3_event)}]}
    objects = parse_s3_event(event)
    assert objects[0]["bucket"] == "lake"
    assert objects[0]["record_id"] == "m-1"

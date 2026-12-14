"""Kinesis consumer that lands web events in Bronze as NDJSON micro-batches."""

from __future__ import annotations

import base64
import json
import logging
import os
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

import boto3
from jsonschema import Draft7Validator
from ledger import Ledger
from manifest import build_manifest, checksum_bytes, manifest_key_for, parse_bronze_key
from validator import load_contract

LOGGER = logging.getLogger("nexus.kinesis")
LOGGER.setLevel(os.getenv("LOG_LEVEL", "INFO"))

MAX_BATCH_EVENTS = int(os.getenv("MAX_BATCH_EVENTS", "5000"))


@dataclass
class Dependencies:
    s3: Any
    dynamodb: Any
    sqs: Any
    ledger_table_name: str
    dlq_url: str
    lake_bucket: str
    now: Callable[[], datetime] = lambda: datetime.now(UTC)


def build_dependencies() -> Dependencies:
    return Dependencies(
        s3=boto3.client("s3"),
        dynamodb=boto3.resource("dynamodb"),
        sqs=boto3.client("sqs"),
        ledger_table_name=os.environ["LEDGER_TABLE_NAME"],
        dlq_url=os.getenv("DLQ_URL", ""),
        lake_bucket=os.environ["LAKE_BUCKET"],
    )


def lambda_handler(event: dict[str, Any], context: Any | None = None) -> dict[str, Any]:
    return handle_records(event.get("Records", []), build_dependencies())


def handle_records(records: list[dict[str, Any]], dependencies: Dependencies) -> dict[str, Any]:
    """Validate, buffer, and persist a Kinesis batch with partial failure reporting."""
    validator = Draft7Validator(load_contract("web_events"))
    valid_events: list[dict[str, Any]] = []
    failures: list[dict[str, str]] = []

    for record in records:
        sequence_number = str(record.get("kinesis", {}).get("sequenceNumber", ""))
        try:
            payload = base64.b64decode(record["kinesis"]["data"]).decode("utf-8")
            event = json.loads(payload)
            errors = sorted(validator.iter_errors(event), key=lambda error: list(error.path))
            if errors:
                raise ValueError("; ".join(error.message for error in errors[:5]))
            valid_events.append(event)
        except Exception as exc:
            LOGGER.warning("Rejecting Kinesis record %s: %s", sequence_number, exc)
            failures.append({"itemIdentifier": sequence_number})
            _send_to_dlq(dependencies, record, str(exc))

    if not valid_events:
        return {"batchItemFailures": failures, "written": 0}

    if len(valid_events) > MAX_BATCH_EVENTS:
        LOGGER.warning("Batch has %d events; writing all to one object", len(valid_events))

    today = dependencies.now().date().isoformat()
    object_key = (
        f"bronze/web/web_events/ingest_date={today}/"
        f"kinesis_{dependencies.now().strftime('%Y%m%dT%H%M%SZ')}_{uuid.uuid4().hex[:8]}.ndjson"
    )
    body = ("\n".join(json.dumps(event, separators=(",", ":")) for event in valid_events) + "\n").encode("utf-8")
    checksum = checksum_bytes(body)
    location = parse_bronze_key(object_key)
    manifest = build_manifest(
        location=location,
        checksum=checksum,
        size_bytes=len(body),
        record_count=len(valid_events),
        schema_version="1.0.0",
        ingested_by="kinesis-consumer",
        ingested_at=dependencies.now(),
        metadata={"stream": "web_events", "batch_size": len(valid_events)},
    )
    ledger = Ledger(dependencies.dynamodb.Table(dependencies.ledger_table_name))
    claimed = ledger.claim(
        idempotency_key=manifest.idempotency_key,
        object_key=object_key,
        source="web",
        entity="web_events",
        batch_id=manifest.batch_id,
    )
    if not claimed:
        LOGGER.info("Skipping duplicate Kinesis micro-batch %s", manifest.batch_id)
        return {"batchItemFailures": failures, "written": 0, "duplicate": True}

    dependencies.s3.put_object(
        Bucket=dependencies.lake_bucket,
        Key=object_key,
        Body=body,
        ContentType="application/x-ndjson",
        ServerSideEncryption="aws:kms",
    )
    dependencies.s3.put_object(
        Bucket=dependencies.lake_bucket,
        Key=manifest_key_for(object_key),
        Body=manifest.to_json(),
        ContentType="application/json",
        ServerSideEncryption="aws:kms",
    )
    ledger.mark_succeeded(manifest.idempotency_key, len(valid_events))
    return {"batchItemFailures": failures, "written": len(valid_events), "object_key": object_key}


def _send_to_dlq(dependencies: Dependencies, record: dict[str, Any], error: str) -> None:
    if not dependencies.dlq_url:
        return
    try:
        dependencies.sqs.send_message(
            QueueUrl=dependencies.dlq_url,
            MessageBody=json.dumps(
                {
                    "stream": "web_events",
                    "sequence_number": record.get("kinesis", {}).get("sequenceNumber", ""),
                    "error": error,
                    "raw": base64.b64encode(record.get("kinesis", {}).get("data", b"")).decode("ascii"),
                }
            ),
            MessageAttributes={"source": {"DataType": "String", "StringValue": "kinesis"}},
        )
    except Exception:
        LOGGER.exception("Failed to send poison record to DLQ")

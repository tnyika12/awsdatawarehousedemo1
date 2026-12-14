"""Lambda entry point for Bronze ingestion.

The handler accepts either direct S3 ObjectCreated events or SQS events whose
body is an S3 event. It validates the object against its contract, writes a
manifest, claims an idempotency key in DynamoDB, and starts the Step Functions
medallion workflow. Permanent validation failures are quarantined and sent to
the dead-letter queue; transient failures are returned as batch item failures
so SQS retries only the affected message.
"""

from __future__ import annotations

import json
import logging
import os
import re
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

import boto3
from botocore.exceptions import ClientError
from ledger import Ledger
from manifest import (
    build_manifest,
    checksum_bytes,
    manifest_key_for,
    parse_bronze_key,
    parse_s3_event,
)
from validator import ContractError, validate_object

LOGGER = logging.getLogger("nexus.ingestion")
LOGGER.setLevel(os.getenv("LOG_LEVEL", "INFO"))

MAX_OBJECT_BYTES = int(os.getenv("MAX_OBJECT_BYTES", str(100 * 1024 * 1024)))
EXECUTION_NAME_PATTERN = re.compile(r"[^a-zA-Z0-9_-]")


class PermanentIngestionError(Exception):
    """An error that will not succeed on retry."""


class ObjectTooLargeError(PermanentIngestionError):
    """The object exceeds the configured ingestion size limit."""


@dataclass
class Dependencies:
    """Injectable AWS clients and configuration."""

    s3: Any
    dynamodb: Any
    sfn: Any
    sqs: Any
    state_machine_arn: str
    ledger_table_name: str
    dlq_url: str
    lake_bucket: str
    max_object_bytes: int = MAX_OBJECT_BYTES
    now: Callable[[], datetime] = lambda: datetime.now(UTC)


def build_dependencies() -> Dependencies:
    return Dependencies(
        s3=boto3.client("s3"),
        dynamodb=boto3.resource("dynamodb"),
        sfn=boto3.client("stepfunctions"),
        sqs=boto3.client("sqs"),
        state_machine_arn=os.environ["STATE_MACHINE_ARN"],
        ledger_table_name=os.environ["LEDGER_TABLE_NAME"],
        dlq_url=os.getenv("DLQ_URL", ""),
        lake_bucket=os.getenv("LAKE_BUCKET", ""),
    )


def lambda_handler(event: dict[str, Any], context: Any | None = None) -> dict[str, Any]:
    """AWS Lambda entry point."""
    dependencies = build_dependencies()
    return handle_event(event, dependencies)


def handle_event(event: dict[str, Any], dependencies: Dependencies) -> dict[str, Any]:
    """Process an S3 or SQS event and return SQS batch item failures."""
    objects = parse_s3_event(event)
    if not objects:
        LOGGER.info("Event contained no supported S3 objects")
        return {"batchItemFailures": [], "processed": 0}

    failures: list[dict[str, str]] = []
    processed = 0
    for obj in objects:
        record_id = obj.get("record_id", "")
        try:
            result = process_object(
                bucket=obj["bucket"],
                key=obj["key"],
                dependencies=dependencies,
            )
            LOGGER.info(
                "ingestion_result",
                extra={
                    "bucket": obj["bucket"],
                    "key": obj["key"],
                    "result": result.get("status"),
                    "execution_arn": result.get("execution_arn", ""),
                },
            )
            processed += 1
        except PermanentIngestionError as exc:
            LOGGER.warning("Permanent ingestion failure for %s: %s", obj["key"], exc)
            reject_object(
                bucket=obj["bucket"],
                key=obj["key"],
                error=str(exc),
                dependencies=dependencies,
            )
        except Exception:
            LOGGER.exception("Transient ingestion failure for %s", obj["key"])
            if record_id:
                failures.append({"itemIdentifier": record_id})
            else:
                raise
    return {"batchItemFailures": failures, "processed": processed}


def process_object(*, bucket: str, key: str, dependencies: Dependencies) -> dict[str, str]:
    """Validate, manifest, claim, and start a workflow for one object."""
    location = parse_bronze_key(key)
    head = dependencies.s3.head_object(Bucket=bucket, Key=key)
    size = int(head.get("ContentLength", 0))
    if size > dependencies.max_object_bytes:
        raise ObjectTooLargeError(
            f"Object {key} is {size} bytes, exceeding the {dependencies.max_object_bytes} byte limit"
        )

    payload = dependencies.s3.get_object(Bucket=bucket, Key=key)["Body"].read()
    checksum = checksum_bytes(payload)
    try:
        validation = validate_object(payload, location.entity)
    except ContractError as exc:
        raise PermanentIngestionError(str(exc)) from exc
    if not validation.valid:
        raise PermanentIngestionError(
            f"Contract validation failed for {location.entity}: {'; '.join(validation.errors)}"
        )

    manifest = build_manifest(
        location=location,
        checksum=checksum,
        size_bytes=size,
        record_count=validation.record_count,
        schema_version=validation.schema_version,
        ingested_by=os.getenv("AWS_LAMBDA_FUNCTION_NAME", "ingestion-handler"),
        ingested_at=dependencies.now(),
        metadata={"headers": validation.headers, "content_type": head.get("ContentType", "")},
    )
    manifest_key = manifest_key_for(key)
    dependencies.s3.put_object(
        Bucket=bucket,
        Key=manifest_key,
        Body=manifest.to_json(),
        ContentType="application/json",
        ServerSideEncryption="aws:kms",
    )

    ledger = Ledger(dependencies.dynamodb.Table(dependencies.ledger_table_name))
    claimed = ledger.claim(
        idempotency_key=manifest.idempotency_key,
        object_key=key,
        source=location.source,
        entity=location.entity,
        batch_id=manifest.batch_id,
    )
    if not claimed:
        existing = ledger.get(manifest.idempotency_key)
        if existing and existing.status in {"succeeded", "started"}:
            return {
                "status": "duplicate",
                "execution_arn": existing.execution_arn,
                "batch_id": manifest.batch_id,
            }
        ledger.increment_attempts(manifest.idempotency_key)

    execution_arn = start_workflow(
        manifest=manifest,
        manifest_key=manifest_key,
        bucket=bucket,
        dependencies=dependencies,
    )
    ledger.mark_started(manifest.idempotency_key, execution_arn)
    return {"status": "started", "execution_arn": execution_arn, "batch_id": manifest.batch_id}


def start_workflow(
    *,
    manifest: Any,
    manifest_key: str,
    bucket: str,
    dependencies: Dependencies,
) -> str:
    execution_name = _execution_name(manifest.entity, manifest.batch_id)
    payload = {
        "bucket": bucket,
        "object_key": manifest.object_key,
        "manifest_key": manifest_key,
        "source": manifest.source,
        "entity": manifest.entity,
        "batch_id": manifest.batch_id,
        "schema_version": manifest.schema_version,
        "record_count": manifest.record_count,
        "ingest_date": parse_bronze_key(manifest.object_key).ingest_date,
        "mode": "incremental",
    }
    response = dependencies.sfn.start_execution(
        stateMachineArn=dependencies.state_machine_arn,
        name=execution_name,
        input=json.dumps(payload),
    )
    return str(response["executionArn"])


def reject_object(*, bucket: str, key: str, error: str, dependencies: Dependencies) -> None:
    """Write a rejection marker next to the rejected object and notify the DLQ."""
    rejection_key = key.replace("bronze/", "bronze/_rejected/", 1) + ".error.json"
    marker = {
        "object_key": key,
        "rejected_at": dependencies.now().isoformat(),
        "error": error,
        "handled_by": "nexus-ingestion",
    }
    try:
        dependencies.s3.put_object(
            Bucket=bucket,
            Key=rejection_key,
            Body=json.dumps(marker, indent=2),
            ContentType="application/json",
            ServerSideEncryption="aws:kms",
        )
    except ClientError:
        LOGGER.exception("Failed to write rejection marker for %s", key)

    if dependencies.dlq_url:
        try:
            dependencies.sqs.send_message(
                QueueUrl=dependencies.dlq_url,
                MessageBody=json.dumps(marker),
                MessageAttributes={
                    "source": {"DataType": "String", "StringValue": "ingestion"},
                    "severity": {"DataType": "String", "StringValue": "permanent"},
                },
            )
        except ClientError:
            LOGGER.exception("Failed to publish rejection to DLQ for %s", key)


def _execution_name(entity: str, batch_id: str) -> str:
    """Build a Step Functions-safe execution name (max 80 chars)."""
    safe = EXECUTION_NAME_PATTERN.sub("-", f"{entity}-{batch_id}")[:64]
    return f"{safe}-{uuid.uuid4().hex[:8]}"


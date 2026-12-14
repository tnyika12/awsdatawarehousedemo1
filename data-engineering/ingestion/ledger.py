"""DynamoDB ingestion ledger with conditional claims and execution tracking."""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any

from botocore.exceptions import ClientError


@dataclass
class LedgerEntry:
    idempotency_key: str
    status: str
    execution_arn: str
    object_key: str
    source: str
    entity: str
    updated_at: int


class Ledger:
    """Thin, testable wrapper around the ingestion ledger table."""

    def __init__(self, table: Any, ttl_days: int = 400) -> None:
        self.table = table
        self.ttl_days = ttl_days

    def get(self, idempotency_key: str) -> LedgerEntry | None:
        response = self.table.get_item(Key={"idempotency_key": idempotency_key})
        item = response.get("Item")
        if not item:
            return None
        return LedgerEntry(
            idempotency_key=item["idempotency_key"],
            status=item.get("status", "unknown"),
            execution_arn=item.get("execution_arn", ""),
            object_key=item.get("object_key", ""),
            source=item.get("source", ""),
            entity=item.get("entity", ""),
            updated_at=int(item.get("updated_at", 0)),
        )

    def claim(self, *, idempotency_key: str, object_key: str, source: str, entity: str, batch_id: str) -> bool:
        """Atomically claim an object. Returns False when it was already claimed."""
        now = int(time.time())
        try:
            self.table.put_item(
                Item={
                    "idempotency_key": idempotency_key,
                    "batch_id": batch_id,
                    "object_key": object_key,
                    "source": source,
                    "entity": entity,
                    "status": "claimed",
                    "execution_arn": "",
                    "attempts": 1,
                    "created_at": now,
                    "updated_at": now,
                    "expires_at": now + self.ttl_days * 86400,
                },
                ConditionExpression="attribute_not_exists(idempotency_key)",
            )
            return True
        except ClientError as exc:
            if exc.response.get("Error", {}).get("Code") == "ConditionalCheckFailedException":
                return False
            raise

    def mark_started(self, idempotency_key: str, execution_arn: str) -> None:
        self._update(idempotency_key, status="started", execution_arn=execution_arn)

    def mark_succeeded(self, idempotency_key: str, record_count: int) -> None:
        self._update(idempotency_key, status="succeeded", record_count=record_count)

    def mark_failed(self, idempotency_key: str, error: str) -> None:
        self._update(idempotency_key, status="failed", error=error[:1000])

    def mark_rejected(self, idempotency_key: str, error: str) -> None:
        self._update(idempotency_key, status="rejected", error=error[:1000])

    def increment_attempts(self, idempotency_key: str) -> None:
        self.table.update_item(
            Key={"idempotency_key": idempotency_key},
            UpdateExpression="ADD attempts :one SET updated_at = :now",
            ExpressionAttributeValues={":one": 1, ":now": int(time.time())},
        )

    def _update(self, idempotency_key: str, **attributes: Any) -> None:
        names = {"#updated_at": "updated_at"}
        values: dict[str, Any] = {":updated_at": int(time.time())}
        assignments = ["#updated_at = :updated_at"]
        for index, (name, value) in enumerate(attributes.items()):
            placeholder_name = f"#attr{index}"
            placeholder_value = f":val{index}"
            names[placeholder_name] = name
            values[placeholder_value] = value
            assignments.append(f"{placeholder_name} = {placeholder_value}")
        self.table.update_item(
            Key={"idempotency_key": idempotency_key},
            UpdateExpression="SET " + ", ".join(assignments),
            ExpressionAttributeNames=names,
            ExpressionAttributeValues=values,
        )

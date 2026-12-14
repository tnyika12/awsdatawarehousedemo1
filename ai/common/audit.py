"""Audit trail for every AI request.

The audit item deliberately stores a SHA-256 digest of the question instead of
the raw text so the table does not become a second copy of potentially
sensitive business questions. SQL, row counts, latency, token usage, and the
decision outcome are stored for investigation and cost attribution.
"""

from __future__ import annotations

import hashlib
import logging
import time
import uuid
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from typing import Any

from ai.common.telemetry import record_ai_request

LOGGER = logging.getLogger(__name__)


@dataclass
class AuditRecord:
    request_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    user_id: str = ""
    user_groups: list[str] = field(default_factory=list)
    question_hash: str = ""
    sql: str = ""
    status: str = "started"
    error: str = ""
    row_count: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    latency_ms: int = 0
    created_at: str = field(default_factory=lambda: datetime.now(UTC).isoformat())

    @staticmethod
    def hash_question(question: str) -> str:
        return hashlib.sha256(question.strip().lower().encode("utf-8")).hexdigest()

    def as_item(self, ttl_days: int = 90) -> dict[str, Any]:
        item = asdict(self)
        item["expires_at"] = int(time.time()) + ttl_days * 86_400
        return item


class AuditLogger:
    """Writes audit records to DynamoDB with on-demand capacity."""

    def __init__(self, table_name: str, *, table: Any | None = None) -> None:
        self.table_name = table_name
        self._table = table

    def _get_table(self) -> Any:
        if self._table is None:
            import boto3

            self._table = boto3.resource("dynamodb").Table(self.table_name)
        return self._table

    def write(self, record: AuditRecord) -> None:
        record_ai_request(
            status=record.status,
            latency_ms=record.latency_ms,
            input_tokens=record.input_tokens,
            output_tokens=record.output_tokens,
        )
        try:
            self._get_table().put_item(Item=record.as_item())
        except Exception:
            LOGGER.exception("Failed to write AI audit record %s", record.request_id)

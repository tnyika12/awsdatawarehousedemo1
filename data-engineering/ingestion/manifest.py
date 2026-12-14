"""Manifest construction, checksum, and S3 event parsing utilities."""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from typing import Any, BinaryIO
from urllib.parse import unquote_plus

MANIFEST_VERSION = "1.0"
KEY_PATTERN = re.compile(
    r"^bronze/(?P<source>[a-z0-9_-]+)/(?P<entity>[a-z0-9_]+)/ingest_date=(?P<ingest_date>\d{4}-\d{2}-\d{2})/"
    r"(?P<filename>[^/]+)$"
)
IGNORED_PREFIXES = ("bronze/_rejected/", "bronze/_quarantine/")


class ManifestError(ValueError):
    """Raised when an S3 object does not match the Bronze naming contract."""


@dataclass(frozen=True)
class BronzeLocation:
    """Parsed location of a Bronze object."""

    source: str
    entity: str
    ingest_date: str
    filename: str
    object_key: str


@dataclass(frozen=True)
class Manifest:
    """Sidecar metadata written next to every Bronze object."""

    manifest_version: str
    source: str
    entity: str
    object_key: str
    checksum_sha256: str
    size_bytes: int
    record_count: int
    schema_version: str
    idempotency_key: str
    ingested_at: str
    ingested_by: str
    batch_id: str
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), indent=2, sort_keys=True)

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> Manifest:
        known = set(cls.__dataclass_fields__)
        filtered = {key: value for key, value in payload.items() if key in known}
        return cls(**filtered)

    @classmethod
    def from_json(cls, payload: str) -> Manifest:
        return cls.from_dict(json.loads(payload))


def parse_bronze_key(object_key: str) -> BronzeLocation:
    """Parse a Bronze object key or raise :class:`ManifestError`."""
    decoded = unquote_plus(object_key)
    if decoded.startswith(IGNORED_PREFIXES):
        raise ManifestError(f"Object is in an ignored prefix: {decoded}")
    match = KEY_PATTERN.match(decoded)
    if not match:
        raise ManifestError(
            "Object key does not match bronze/<source>/<entity>/ingest_date=YYYY-MM-DD/<file>: "
            f"{decoded}"
        )
    if match.group("filename").startswith("_") or match.group("filename").startswith("."):
        raise ManifestError(f"Metadata or hidden file is not a data object: {decoded}")
    return BronzeLocation(
        source=match.group("source"),
        entity=match.group("entity"),
        ingest_date=match.group("ingest_date"),
        filename=match.group("filename"),
        object_key=decoded,
    )


def checksum_stream(stream: BinaryIO, chunk_size: int = 1024 * 1024) -> tuple[str, int]:
    """Return the SHA-256 hex digest and byte count for a binary stream."""
    digest = hashlib.sha256()
    size = 0
    while True:
        chunk = stream.read(chunk_size)
        if not chunk:
            break
        digest.update(chunk)
        size += len(chunk)
    return digest.hexdigest(), size


def checksum_bytes(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def build_idempotency_key(source: str, entity: str, checksum: str) -> str:
    """Stable key for a logical object, independent of delivery retries."""
    return f"{source}:{entity}:{checksum[:32]}"


def build_manifest(
    *,
    location: BronzeLocation,
    checksum: str,
    size_bytes: int,
    record_count: int,
    schema_version: str,
    ingested_by: str,
    ingested_at: datetime | None = None,
    metadata: dict[str, Any] | None = None,
) -> Manifest:
    ingested_at = ingested_at or datetime.now(UTC)
    batch_id = build_idempotency_key(location.source, location.entity, checksum)
    return Manifest(
        manifest_version=MANIFEST_VERSION,
        source=location.source,
        entity=location.entity,
        object_key=location.object_key,
        checksum_sha256=checksum,
        size_bytes=size_bytes,
        record_count=record_count,
        schema_version=schema_version,
        idempotency_key=batch_id,
        ingested_at=ingested_at.isoformat(),
        ingested_by=ingested_by,
        batch_id=batch_id,
        metadata=metadata or {},
    )


def manifest_key_for(object_key: str) -> str:
    """Return the sidecar manifest key for a data object."""
    prefix = object_key.rsplit("/", 1)[0]
    return f"{prefix}/_manifest.json"


def parse_s3_event(event: dict[str, Any]) -> list[dict[str, str]]:
    """Extract bucket/key/version pairs from S3 or SQS-wrapped S3 events.

    Supports:
    - direct S3 ObjectCreated events (``Records[].s3``)
    - SQS events whose body is an S3 event (``Records[].body``)
    """
    objects: list[dict[str, str]] = []
    for record in event.get("Records", []):
        if "s3" in record:
            objects.append(_extract_s3_record(record, record_id=""))
        elif "body" in record:
            body = record["body"]
            payload = json.loads(body) if isinstance(body, str) else body
            if isinstance(payload, dict) and "Records" in payload:
                for nested in payload["Records"]:
                    if "s3" in nested:
                        objects.append(_extract_s3_record(nested, record_id=str(record.get("messageId", ""))))
        elif "detail" in record and record.get("source") == "aws.s3":
            detail = record["detail"]
            objects.append(
                {
                    "bucket": detail["bucket"]["name"],
                    "key": unquote_plus(detail["object"]["key"]),
                    "version_id": detail["object"].get("version-id", ""),
                    "event_name": detail.get("reason", "ObjectCreated"),
                    "record_id": str(record.get("id", "")),
                }
            )
    return objects


def _extract_s3_record(record: dict[str, Any], record_id: str) -> dict[str, str]:
    s3 = record["s3"]
    return {
        "bucket": s3["bucket"]["name"],
        "key": unquote_plus(s3["object"]["key"]),
        "version_id": s3["object"].get("versionId", ""),
        "event_name": record.get("eventName", "ObjectCreated"),
        "record_id": record_id,
    }

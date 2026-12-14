"""Presigned S3 uploads into the Bronze uploads landing prefix."""

from __future__ import annotations

import re
import uuid
from datetime import UTC, date, datetime
from typing import Any

_SAFE_NAME = re.compile(r"[^A-Za-z0-9._-]+")


class UploadService:
    def __init__(self, bucket: str, *, s3: Any | None = None, max_bytes: int = 50 * 1024 * 1024, expires_in: int = 900) -> None:
        if not bucket:
            raise ValueError("A lake bucket is required for uploads.")
        self.bucket = bucket
        self.max_bytes = max_bytes
        self.expires_in = expires_in
        if s3 is None:
            import boto3

            s3 = boto3.client("s3")
        self.s3 = s3

    def presign(self, *, entity: str, filename: str, content_type: str, user_id: str, ingest_date: str | None = None) -> dict[str, Any]:
        day = ingest_date or date.today().isoformat()
        safe_name = _SAFE_NAME.sub("-", filename).strip("-")[:120] or "upload.csv"
        key = f"bronze/uploads/{entity}/ingest_date={day}/{uuid.uuid4().hex[:12]}-{safe_name}"
        conditions: list[Any] = [
            {"Content-Type": content_type},
            ["content-length-range", 1, self.max_bytes],
        ]
        post = self.s3.generate_presigned_post(
            Bucket=self.bucket,
            Key=key,
            Fields={"Content-Type": content_type, "x-amz-meta-uploaded-by": user_id[:100]},
            Conditions=conditions,
            ExpiresIn=self.expires_in,
        )
        return {
            "upload_url": post["url"],
            "fields": post["fields"],
            "key": key,
            "expires_in": self.expires_in,
            "max_bytes": self.max_bytes,
        }


def upload_timestamp() -> str:
    return datetime.now(UTC).isoformat()

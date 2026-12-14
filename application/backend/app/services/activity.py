"""Recent AI activity for the platform activity dashboard."""

from __future__ import annotations

from typing import Any


class ActivityService:
    def __init__(self, table_name: str, *, table: Any | None = None) -> None:
        self.table_name = table_name
        if table is None:
            import boto3

            table = boto3.resource("dynamodb").Table(table_name)
        self.table = table

    def recent(self, *, limit: int = 25) -> list[dict[str, Any]]:
        response = self.table.scan(Limit=max(1, min(limit, 100)))
        items = response.get("Items", [])
        items.sort(key=lambda item: str(item.get("created_at", "")), reverse=True)
        return [
            {
                "request_id": str(item.get("request_id", "")),
                "user_id": str(item.get("user_id", "")),
                "status": str(item.get("status", "")),
                "row_count": int(item.get("row_count", 0)),
                "latency_ms": int(item.get("latency_ms", 0)),
                "created_at": str(item.get("created_at", "")),
            }
            for item in items[:limit]
        ]

"""Read-only warehouse metadata and preview queries."""

from __future__ import annotations

import re
from typing import Any

from ai.nl2sql.executor import RedshiftExecutor

_IDENTIFIER = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,127}$")


class WarehouseService:
    def __init__(self, executor: RedshiftExecutor) -> None:
        self.executor = executor

    def list_tables(self) -> list[dict[str, str]]:
        sql = (
            "SELECT table_schema, table_name, table_type FROM svv_tables "
            "WHERE table_schema NOT IN ('pg_catalog', 'information_schema') "
            "ORDER BY table_schema, table_name LIMIT 500"
        )
        result = self.executor.execute(sql, max_rows=500)
        return [
            {"schema_name": str(row[0]), "table_name": str(row[1]), "table_type": str(row[2])}
            for row in result.rows
        ]

    def preview(self, schema: str, table: str, *, limit: int = 50) -> dict[str, Any]:
        _validate_identifier(schema, "schema")
        _validate_identifier(table, "table")
        limit = max(1, min(limit, 100))
        sql = f'SELECT * FROM "{schema}"."{table}" LIMIT {limit}'
        result = self.executor.execute(sql, max_rows=limit)
        return {
            "schema_name": schema,
            "table_name": table,
            "columns": result.columns,
            "rows": result.rows,
            "row_count": result.row_count,
        }


def _validate_identifier(value: str, kind: str) -> None:
    if not _IDENTIFIER.match(value):
        raise ValueError(f"Invalid {kind} identifier.")

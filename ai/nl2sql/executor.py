"""Read-only Redshift Data API execution with polling and typed results."""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from typing import Any

LOGGER = logging.getLogger(__name__)


class ExecutionError(RuntimeError):
    """Raised when Redshift rejects or fails a statement."""


@dataclass
class QueryResult:
    columns: list[str]
    rows: list[list[Any]]
    row_count: int
    statement_id: str = ""
    truncated: bool = False


@dataclass
class RedshiftExecutor:
    """Executes already-validated SQL through the Redshift Data API.

    The caller must pass SQL that has been through
    :meth:`ai.semantic.catalog.SchemaCatalog.validate_sql`. The database user
    should be a read-only Redshift role; the Data API IAM policy is also
    scoped to the workgroup.
    """

    workgroup_name: str
    database: str
    db_user: str = "nexus_readonly"
    poll_interval: float = 0.5
    timeout_seconds: float = 60.0
    client: Any | None = None

    def __post_init__(self) -> None:
        if self.client is None:
            import boto3

            self.client = boto3.client("redshift-data")

    def execute(self, sql: str, *, max_rows: int = 500) -> QueryResult:
        if self.client is None:
            raise ExecutionError("Redshift Data API client is not configured.")
        try:
            response = self.client.execute_statement(
                WorkgroupName=self.workgroup_name,
                Database=self.database,
                DbUser=self.db_user,
                Sql=sql,
                WithEvent=False,
            )
        except Exception as exc:
            LOGGER.exception("Redshift Data API execute_statement failed")
            raise ExecutionError("The warehouse rejected the query.") from exc
        statement_id = str(response.get("Id", ""))
        self._wait(statement_id)
        return self._fetch(statement_id, max_rows=max_rows)

    def _wait(self, statement_id: str) -> None:
        if self.client is None:
            raise ExecutionError("Redshift Data API client is not configured.")
        deadline = time.monotonic() + self.timeout_seconds
        while time.monotonic() < deadline:
            description = self.client.describe_statement(Id=statement_id)
            status = str(description.get("Status", "")).upper()
            if status == "FINISHED":
                return
            if status in {"FAILED", "ABORTED"}:
                error = description.get("Error", "unknown warehouse error")
                raise ExecutionError(f"Query failed: {error}")
            time.sleep(self.poll_interval)
        raise ExecutionError("Query timed out waiting for Redshift.")

    def _fetch(self, statement_id: str, *, max_rows: int) -> QueryResult:
        if self.client is None:
            raise ExecutionError("Redshift Data API client is not configured.")
        columns: list[str] = []
        rows: list[list[Any]] = []
        next_token: str | None = None
        while True:
            request: dict[str, Any] = {"Id": statement_id}
            if next_token:
                request["NextToken"] = next_token
            page = self.client.get_statement_result(**request)
            if not columns:
                columns = [column.get("name", f"column_{index}") for index, column in enumerate(page.get("ColumnMetadata", []))]
            for record in page.get("Records", []):
                rows.append([_typed_value(cell) for cell in record])
                if len(rows) >= max_rows:
                    return QueryResult(columns=columns, rows=rows, row_count=len(rows), statement_id=statement_id, truncated=True)
            next_token = page.get("NextToken")
            if not next_token:
                break
        return QueryResult(columns=columns, rows=rows, row_count=len(rows), statement_id=statement_id)


def _typed_value(cell: dict[str, Any]) -> Any:
    if cell.get("isNull"):
        return None
    for key in ("stringValue", "longValue", "doubleValue", "booleanValue"):
        if key in cell:
            return cell[key]
    return None

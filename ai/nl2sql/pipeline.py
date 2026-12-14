"""End-to-end natural-language analytics with deterministic safety gates."""

from __future__ import annotations

import time
from dataclasses import asdict, dataclass, field
from typing import Any

from ai.common.audit import AuditLogger, AuditRecord
from ai.common.bedrock import BedrockClient
from ai.common.config import AISettings
from ai.nl2sql.executor import ExecutionError, RedshiftExecutor
from ai.nl2sql.explain import infer_chart, summarize
from ai.nl2sql.generator import GenerationError, NL2SQLGenerator, safe_generation_error
from ai.semantic.catalog import SchemaCatalog


class QueryPipelineError(RuntimeError):
    """A safe, user-facing pipeline failure."""


@dataclass
class QueryResponse:
    request_id: str
    question: str
    sql: str
    explanation: str
    assumptions: list[str]
    columns: list[str]
    rows: list[list[Any]]
    row_count: int
    summary: str
    chart: dict[str, Any]
    tables: list[str]
    repaired: bool = False
    input_tokens: int = 0
    output_tokens: int = 0
    latency_ms: int = 0
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class QueryPipeline:
    """Generate -> validate -> execute -> explain, with audit on every path."""

    def __init__(
        self,
        settings: AISettings,
        catalog: SchemaCatalog,
        *,
        bedrock: BedrockClient | None = None,
        executor: RedshiftExecutor | None = None,
        audit: AuditLogger | None = None,
    ) -> None:
        self.settings = settings
        self.catalog = catalog
        self.bedrock = bedrock or BedrockClient(
            settings.model_id, region=settings.region, guardrail_config=settings.guardrail_config
        )
        self.generator = NL2SQLGenerator(self.bedrock, catalog, max_rows=settings.max_result_rows)
        self.executor = executor or RedshiftExecutor(
            settings.workgroup_name, settings.database_name, settings.db_user
        )
        self.audit = audit or AuditLogger(settings.audit_table)

    def answer(self, question: str, *, user_id: str, user_groups: list[str] | None = None) -> QueryResponse:
        started = time.perf_counter()
        record = AuditRecord(
            user_id=user_id,
            user_groups=user_groups or [],
            question_hash=AuditRecord.hash_question(question),
        )
        try:
            generation = self.generator.generate(question)
            record.sql = generation.guarded.sql
            result = self.executor.execute(generation.guarded.sql, max_rows=self.settings.max_result_rows)
            pii_names = {item.split(".", 1)[1] for item in self.catalog.pii_columns()}
            summary = summarize(
                self.bedrock,
                question,
                result.columns,
                result.rows,
                pii_columns=pii_names,
            )
            record.status = "succeeded"
            record.row_count = result.row_count
            record.input_tokens = generation.input_tokens
            record.output_tokens = generation.output_tokens
            record.latency_ms = int((time.perf_counter() - started) * 1_000)
            self.audit.write(record)
            return QueryResponse(
                request_id=record.request_id,
                question=question,
                sql=generation.guarded.sql,
                explanation=generation.explanation,
                assumptions=generation.assumptions,
                columns=result.columns,
                rows=result.rows,
                row_count=result.row_count,
                summary=summary,
                chart=infer_chart(result.columns, result.rows),
                tables=list(generation.guarded.tables),
                repaired=generation.repaired,
                input_tokens=generation.input_tokens,
                output_tokens=generation.output_tokens,
                latency_ms=record.latency_ms,
            )
        except (GenerationError, ExecutionError) as exc:
            record.status = "failed"
            record.error = safe_generation_error(exc)
            record.latency_ms = int((time.perf_counter() - started) * 1_000)
            self.audit.write(record)
            raise QueryPipelineError(record.error) from exc
        except Exception as exc:
            record.status = "failed"
            record.error = "internal_error"
            record.latency_ms = int((time.perf_counter() - started) * 1_000)
            self.audit.write(record)
            raise QueryPipelineError("The analytics service encountered an unexpected error.") from exc

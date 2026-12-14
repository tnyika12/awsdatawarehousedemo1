from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ai.common.bedrock import BedrockClient
from ai.common.config import AISettings
from ai.nl2sql.executor import QueryResult
from ai.nl2sql.generator import NL2SQLGenerator
from ai.nl2sql.pipeline import QueryPipeline
from ai.semantic.catalog import SchemaCatalog

ROOT = Path(__file__).resolve().parents[2]
CATALOG_PATH = ROOT / "data-engineering" / "warehouse" / "semantic" / "metrics.yml"


class FakeConverse:
    def __init__(self, responses: list[str]) -> None:
        self.responses = responses
        self.calls: list[dict[str, Any]] = []

    def converse(self, **request: Any) -> dict[str, Any]:
        self.calls.append(request)
        text = self.responses.pop(0)
        return {
            "output": {"message": {"content": [{"text": text}]}},
            "usage": {"inputTokens": 100, "outputTokens": 50},
            "stopReason": "end_turn",
        }


class FakeExecutor:
    def __init__(self) -> None:
        self.sql = ""

    def execute(self, sql: str, *, max_rows: int = 500) -> QueryResult:
        self.sql = sql
        return QueryResult(columns=["category", "revenue"], rows=[["Books", 1250.0]], row_count=1)


class FakeAudit:
    def __init__(self) -> None:
        self.records = []

    def write(self, record: Any) -> None:
        self.records.append(record)


def _response(sql: str) -> str:
    return json.dumps({"sql": sql, "explanation": "Revenue by category.", "assumptions": []})


def test_generator_repairs_one_invalid_response():
    fake = FakeConverse(
        [
            _response("DELETE FROM fact_sales"),
            _response(
                "SELECT p.category, SUM(f.line_total) AS revenue FROM fact_sales f "
                "JOIN dim_product p ON f.product_sk = p.product_sk GROUP BY p.category"
            ),
        ]
    )
    client = BedrockClient("test-model", region="us-east-1", client=fake)
    catalog = SchemaCatalog.from_file(CATALOG_PATH)
    generation = NL2SQLGenerator(client, catalog, max_rows=10).generate("revenue by category")
    assert generation.repaired is True
    assert "LIMIT 10" in generation.guarded.sql
    assert len(fake.calls) == 2


def test_pipeline_returns_rows_chart_and_audit_record():
    fake = FakeConverse(
        [
            _response(
                "SELECT p.category, SUM(f.line_total) AS revenue FROM fact_sales f "
                "JOIN dim_product p ON f.product_sk = p.product_sk GROUP BY p.category"
            ),
            "Books generated the most revenue in the result.",
        ]
    )
    settings = AISettings(region="us-east-1", model_id="test-model", guardrail_id="", guardrail_version="", knowledge_base_id="", workgroup_name="wg", database_name="analytics", db_user="reader", audit_table="audit")
    catalog = SchemaCatalog.from_file(CATALOG_PATH)
    audit = FakeAudit()
    executor = FakeExecutor()
    pipeline = QueryPipeline(
        settings,
        catalog,
        bedrock=BedrockClient("test-model", region="us-east-1", client=fake),
        executor=executor,  # type: ignore[arg-type]
        audit=audit,  # type: ignore[arg-type]
    )
    response = pipeline.answer("Which category has the most revenue?", user_id="user-1", user_groups=["analysts"])
    assert response.row_count == 1
    assert response.chart["type"] == "bar"
    assert "LIMIT 500" in executor.sql
    assert audit.records[0].status == "succeeded"
    assert audit.records[0].user_id == "user-1"

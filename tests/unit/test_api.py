from __future__ import annotations

from dataclasses import dataclass
from typing import Any, ClassVar

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from app.auth import Authenticator, Principal, get_principal
from app.config import Settings
from app.main import create_app, get_services


@dataclass
class FakeWarehouse:
    def list_tables(self) -> list[dict[str, str]]:
        return [{"schema_name": "analytics", "table_name": "fact_sales", "table_type": "TABLE"}]

    def preview(self, schema: str, table: str, *, limit: int = 25) -> dict[str, Any]:
        if schema != "analytics":
            raise ValueError("Invalid schema identifier.")
        return {"schema_name": schema, "table_name": table, "columns": ["revenue"], "rows": [[100.0]], "row_count": 1}


@dataclass
class FakePipelines:
    def list_executions(self) -> list[dict[str, Any]]:
        return []

    def start(self, batch_id: str, entities: list[str], mode: str = "incremental") -> str:
        return "arn:aws:states:us-east-1:123456789012:execution:nexus-dev-medallion:test"

    def glue_job_status(self, job_name: str) -> dict[str, Any]:
        return {"job_name": job_name, "runs": []}


@dataclass
class FakeUploads:
    def presign(self, **kwargs: Any) -> dict[str, Any]:
        return {
            "upload_url": "https://example-bucket.s3.amazonaws.com/",
            "fields": {"key": "bronze/uploads/orders/ingest_date=2026-01-01/test.csv"},
            "key": "bronze/uploads/orders/ingest_date=2026-01-01/test.csv",
            "expires_in": 900,
            "max_bytes": 1000,
        }


@dataclass
class FakeActivity:
    def recent(self) -> list[dict[str, Any]]:
        return []


class FakeQueryPipeline:
    def answer(self, question: str, *, user_id: str, user_groups: list[str]) -> Any:
        class Response:
            def to_dict(self) -> dict[str, Any]:
                return {
                    "request_id": "req-1",
                    "question": question,
                    "sql": "SELECT 1",
                    "explanation": "A test query.",
                    "assumptions": [],
                    "columns": ["value"],
                    "rows": [[1]],
                    "row_count": 1,
                    "summary": "One row.",
                    "chart": {"type": "metric"},
                    "tables": ["fact_sales"],
                    "repaired": False,
                    "input_tokens": 1,
                    "output_tokens": 1,
                    "latency_ms": 1,
                    "warnings": [],
                }

        return Response()


class FakeRAG:
    def answer(self, question: str) -> Any:
        class Response:
            answer = "Grounded answer [1]."
            citations: ClassVar[list[dict[str, str]]] = [{"index": 1, "source": "s3://docs/a.pdf"}]
            input_tokens = 2
            output_tokens = 3

        return Response()


@pytest.fixture
def client() -> TestClient:
    settings = Settings(environment="test", auth_disabled=True, lake_bucket="test-lake")
    app = create_app(settings)
    services = type(
        "Services",
        (),
        {
            "warehouse": FakeWarehouse(),
            "pipelines": FakePipelines(),
            "uploads": FakeUploads(),
            "activity": FakeActivity(),
            "query_pipeline": FakeQueryPipeline(),
            "rag": FakeRAG(),
        },
    )()
    app.dependency_overrides[get_services] = lambda: services
    return TestClient(app)


def test_health_and_identity(client: TestClient):
    assert client.get("/health").json()["status"] == "ok"
    body = client.get("/api/v1/me").json()
    assert body["is_admin"] is True


def test_list_and_preview_tables(client: TestClient):
    tables = client.get("/api/v1/datasets/tables").json()
    assert tables[0]["table_name"] == "fact_sales"
    preview = client.get("/api/v1/datasets/tables/analytics/fact_sales/preview?limit=5").json()
    assert preview["row_count"] == 1
    assert client.get("/api/v1/datasets/tables/bad-name/fact_sales/preview").status_code == 400


def test_presign_upload_validates_entity(client: TestClient):
    response = client.post(
        "/api/v1/datasets/uploads/presign",
        json={"entity": "orders", "filename": "orders.csv", "content_type": "text/csv"},
    )
    assert response.status_code == 200
    assert response.json()["key"].startswith("bronze/uploads/orders/")
    bad = client.post(
        "/api/v1/datasets/uploads/presign",
        json={"entity": "not_an_entity", "filename": "x.csv"},
    )
    assert bad.status_code == 422


def test_assistant_query_returns_sql_and_chart(client: TestClient):
    response = client.post("/api/v1/assistant/query", json={"question": "What is total revenue?"})
    assert response.status_code == 200
    assert response.json()["sql"] == "SELECT 1"
    assert response.json()["chart"]["type"] == "metric"


def test_document_assistant_returns_citations(client: TestClient):
    response = client.post("/api/v1/assistant/documents", json={"question": "What is the refund policy?"})
    assert response.status_code == 200
    assert response.json()["citations"][0]["source"].startswith("s3://")


def test_start_pipeline(client: TestClient):
    response = client.post("/api/v1/pipelines/executions", json={"batch_id": "batch-1", "entities": ["orders"]})
    assert response.status_code == 200
    assert response.json()["execution_arn"].startswith("arn:aws:states:")


def test_security_headers_are_present(client: TestClient):
    response = client.get("/health")
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["X-Frame-Options"] == "DENY"
    assert response.headers["Referrer-Policy"] == "no-referrer"
    assert response.headers["Cache-Control"] == "no-store"
    assert "default-src 'none'" in response.headers["Content-Security-Policy"]


def test_authentication_required_when_auth_is_enabled():
    settings = Settings(
        environment="test",
        auth_disabled=False,
        lake_bucket="test-lake",
        cognito_user_pool_id="us-east-1_TestPool",
        cognito_client_id="client-id",
    )
    app = create_app(settings)
    app.dependency_overrides[get_services] = lambda: type("S", (), {"warehouse": FakeWarehouse()})()
    client = TestClient(app)
    response = client.get("/api/v1/me")
    assert response.status_code == 401
    assert response.headers["WWW-Authenticate"] == "Bearer"


def test_invalid_bearer_token_is_rejected(monkeypatch):
    settings = Settings(
        environment="test",
        auth_disabled=False,
        lake_bucket="test-lake",
        cognito_user_pool_id="us-east-1_TestPool",
        cognito_client_id="client-id",
    )
    app = create_app(settings)
    app.dependency_overrides[get_services] = lambda: type("S", (), {"warehouse": FakeWarehouse()})()

    def reject(self, token: str) -> Principal:
        raise HTTPException(status_code=401, detail="Invalid or expired access token.")

    monkeypatch.setattr(Authenticator, "verify", reject)
    response = TestClient(app).get("/api/v1/me", headers={"Authorization": "Bearer not-a-jwt"})
    assert response.status_code == 401


def test_analyst_cannot_start_pipeline_or_upload():
    settings = Settings(environment="test", auth_disabled=True, lake_bucket="test-lake")
    app = create_app(settings)
    services = type(
        "Services",
        (),
        {
            "warehouse": FakeWarehouse(),
            "pipelines": FakePipelines(),
            "uploads": FakeUploads(),
            "activity": FakeActivity(),
        },
    )()
    app.dependency_overrides[get_services] = lambda: services
    app.dependency_overrides[get_principal] = lambda: Principal(subject="u1", username="analyst", groups=["analysts"])
    client = TestClient(app)
    assert client.get("/api/v1/datasets/tables").status_code == 200
    assert client.post("/api/v1/pipelines/executions", json={"batch_id": "b", "entities": ["orders"]}).status_code == 403
    assert client.post(
        "/api/v1/datasets/uploads/presign",
        json={"entity": "orders", "filename": "orders.csv"},
    ).status_code == 403

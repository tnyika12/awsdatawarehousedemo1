"""Pydantic request and response models for the Nexus API."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator


class PrincipalResponse(BaseModel):
    subject: str
    username: str
    groups: list[str]
    is_admin: bool


class TableSummary(BaseModel):
    schema_name: str
    table_name: str
    table_type: str = "TABLE"


class PreviewResponse(BaseModel):
    schema_name: str
    table_name: str
    columns: list[str]
    rows: list[list[Any]]
    row_count: int


class UploadRequest(BaseModel):
    entity: Literal[
        "customers",
        "products",
        "stores",
        "orders",
        "order_items",
        "payments",
        "returns",
        "web_events",
    ]
    filename: str = Field(min_length=1, max_length=200)
    content_type: Literal["text/csv", "application/x-ndjson", "application/json"] = "text/csv"
    ingest_date: str | None = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")

    @field_validator("filename")
    @classmethod
    def safe_filename(cls, value: str) -> str:
        if "/" in value or "\\" in value or value.startswith("."):
            raise ValueError("filename must be a plain file name")
        return value


class UploadResponse(BaseModel):
    upload_url: str
    fields: dict[str, str]
    key: str
    expires_in: int
    max_bytes: int


class PipelineExecution(BaseModel):
    execution_arn: str
    name: str
    status: str
    started_at: str | None = None
    stopped_at: str | None = None


class StartPipelineRequest(BaseModel):
    batch_id: str = Field(min_length=1, max_length=80, pattern=r"^[A-Za-z0-9_-]+$")
    entities: list[str] = Field(default_factory=list)
    mode: Literal["incremental", "backfill"] = "incremental"


class QueryRequest(BaseModel):
    question: str = Field(min_length=5, max_length=1_000)

    @field_validator("question")
    @classmethod
    def no_control_characters(cls, value: str) -> str:
        if any(ord(char) < 32 and char not in "\n\t" for char in value):
            raise ValueError("question contains unsupported control characters")
        return value.strip()


class QueryResponseModel(BaseModel):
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
    repaired: bool
    input_tokens: int
    output_tokens: int
    latency_ms: int
    warnings: list[str]


class RAGRequest(BaseModel):
    question: str = Field(min_length=3, max_length=1_000)


class RAGResponse(BaseModel):
    answer: str
    citations: list[dict[str, Any]]
    input_tokens: int
    output_tokens: int


class ActivityItem(BaseModel):
    request_id: str
    user_id: str
    status: str
    row_count: int
    latency_ms: int
    created_at: str

"""Nexus analytics API.

The API never accepts SQL from a client. Natural-language questions pass through
the guarded NL2SQL pipeline; warehouse previews use identifier validation and a
read-only database user.
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from typing import Any

from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.auth import Principal, get_principal, require_groups
from app.config import Settings, get_settings
from app.models import (
    ActivityItem,
    PipelineExecution,
    PreviewResponse,
    PrincipalResponse,
    QueryRequest,
    QueryResponseModel,
    RAGRequest,
    RAGResponse,
    StartPipelineRequest,
    TableSummary,
    UploadRequest,
    UploadResponse,
)
from app.services.activity import ActivityService
from app.services.pipelines import PipelineService
from app.services.uploads import UploadService
from app.services.warehouse import WarehouseService
from app.telemetry import record_request

LOGGER = logging.getLogger(__name__)


@dataclass
class Services:
    warehouse: WarehouseService
    pipelines: PipelineService
    uploads: UploadService
    activity: ActivityService
    query_pipeline: Any
    rag: Any


def build_services(settings: Settings) -> Services:
    from ai.common.bedrock import BedrockClient
    from ai.common.config import AISettings
    from ai.nl2sql.executor import RedshiftExecutor
    from ai.nl2sql.pipeline import QueryPipeline
    from ai.rag.answering import RAGAnswerer
    from ai.rag.retriever import KnowledgeBaseRetriever
    from ai.semantic.catalog import SchemaCatalog

    ai_settings = AISettings(
        region=settings.aws_region,
        model_id=settings.bedrock_model_id,
        guardrail_id=settings.guardrail_id,
        guardrail_version=settings.guardrail_version,
        knowledge_base_id=settings.knowledge_base_id,
        workgroup_name=settings.workgroup_name,
        database_name=settings.database_name,
        db_user=settings.db_user,
        audit_table=settings.ai_audit_table,
    )
    executor = RedshiftExecutor(settings.workgroup_name, settings.database_name, settings.db_user)
    catalog = SchemaCatalog.from_file(_catalog_path())
    bedrock = BedrockClient(settings.bedrock_model_id, region=settings.aws_region, guardrail_config=ai_settings.guardrail_config)
    rag = None
    if settings.knowledge_base_id:
        rag = RAGAnswerer(KnowledgeBaseRetriever(settings.knowledge_base_id, region=settings.aws_region), bedrock)
    return Services(
        warehouse=WarehouseService(executor),
        pipelines=PipelineService(settings.state_machine_arn),
        uploads=UploadService(settings.lake_bucket),
        activity=ActivityService(settings.ai_audit_table),
        query_pipeline=QueryPipeline(ai_settings, catalog, bedrock=bedrock, executor=executor),
        rag=rag,
    )


def _catalog_path() -> str:
    from pathlib import Path

    candidates = [
        Path(__file__).resolve().parents[3] / "data-engineering" / "warehouse" / "semantic" / "metrics.yml",
        Path("/app/data-engineering/warehouse/semantic/metrics.yml"),
    ]
    for candidate in candidates:
        if candidate.exists():
            return str(candidate)
    raise RuntimeError("Semantic layer metrics.yml was not found in the container image.")


def get_services(request: Request) -> Services:
    if request.app.state.services is None:
        request.app.state.services = build_services(request.app.state.settings)
    return request.app.state.services


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    app = FastAPI(
        title="Nexus Analytics API",
        version="0.1.0",
        description="Authenticated analytics, pipeline, and AI assistant API for the Nexus data warehouse.",
        docs_url="/docs" if settings.environment != "prod" else None,
        redoc_url=None,
    )
    app.state.settings = settings
    # Services are built on the first request so importing the module (for
    # tests or OpenAPI generation) never creates AWS clients.
    app.state.services = None
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=False,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-Request-ID"],
        max_age=600,
    )

    @app.middleware("http")
    async def security_headers(request: Request, call_next):
        started = time.perf_counter()
        response = await call_next(request)
        route = getattr(request.scope.get("route"), "path", request.url.path)
        if settings.environment != "test":
            record_request(
                route=route,
                method=request.method,
                status_code=response.status_code,
                duration_ms=(time.perf_counter() - started) * 1_000,
                environment=settings.environment,
            )
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Cache-Control"] = "no-store"
        response.headers["Content-Security-Policy"] = "default-src 'none'; frame-ancestors 'none'"
        return response

    @app.exception_handler(ValueError)
    async def value_error_handler(request: Request, exc: ValueError):
        return JSONResponse(status_code=400, content={"detail": str(exc)})

    @app.get("/health", tags=["system"])
    def health() -> dict[str, str]:
        return {"status": "ok", "environment": settings.environment}

    @app.get("/api/v1/me", response_model=PrincipalResponse, tags=["auth"])
    def me(principal: Principal = Depends(get_principal)) -> PrincipalResponse:
        return PrincipalResponse(
            subject=principal.subject,
            username=principal.username,
            groups=principal.groups,
            is_admin=principal.is_admin,
        )

    @app.get("/api/v1/datasets/tables", response_model=list[TableSummary], tags=["datasets"])
    def list_tables(
        principal: Principal = Depends(require_groups("analysts", "engineers", "admins")),
        services: Services = Depends(get_services),
    ) -> list[TableSummary]:
        return [TableSummary(**item) for item in services.warehouse.list_tables()]

    @app.get("/api/v1/datasets/tables/{schema}/{table}/preview", response_model=PreviewResponse, tags=["datasets"])
    def preview_table(
        schema: str,
        table: str,
        limit: int = Query(default=25, ge=1, le=100),
        principal: Principal = Depends(require_groups("analysts", "engineers", "admins")),
        services: Services = Depends(get_services),
    ) -> PreviewResponse:
        try:
            return PreviewResponse(**services.warehouse.preview(schema, table, limit=limit))
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/v1/datasets/uploads/presign", response_model=UploadResponse, tags=["datasets"])
    def presign_upload(
        request: UploadRequest,
        principal: Principal = Depends(require_groups("engineers", "admins")),
        services: Services = Depends(get_services),
    ) -> UploadResponse:
        return UploadResponse(
            **services.uploads.presign(
                entity=request.entity,
                filename=request.filename,
                content_type=request.content_type,
                user_id=principal.subject,
                ingest_date=request.ingest_date,
            )
        )

    @app.get("/api/v1/pipelines/executions", response_model=list[PipelineExecution], tags=["pipelines"])
    def list_executions(
        principal: Principal = Depends(require_groups("analysts", "engineers", "admins")),
        services: Services = Depends(get_services),
    ) -> list[PipelineExecution]:
        return [PipelineExecution(**item) for item in services.pipelines.list_executions()]

    @app.post("/api/v1/pipelines/executions", response_model=dict[str, str], tags=["pipelines"])
    def start_execution(
        request: StartPipelineRequest,
        principal: Principal = Depends(require_groups("engineers", "admins")),
        services: Services = Depends(get_services),
    ) -> dict[str, str]:
        try:
            arn = services.pipelines.start(request.batch_id, request.entities, request.mode)
        except RuntimeError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        return {"execution_arn": arn}

    @app.get("/api/v1/pipelines/jobs/{job_name}", response_model=dict[str, Any], tags=["pipelines"])
    def job_status(
        job_name: str,
        principal: Principal = Depends(require_groups("analysts", "engineers", "admins")),
        services: Services = Depends(get_services),
    ) -> dict[str, Any]:
        return services.pipelines.glue_job_status(job_name)

    @app.post("/api/v1/assistant/query", response_model=QueryResponseModel, tags=["assistant"])
    def ask_warehouse(
        request: QueryRequest,
        principal: Principal = Depends(require_groups("analysts", "engineers", "admins")),
        services: Services = Depends(get_services),
    ) -> QueryResponseModel:
        from ai.nl2sql.pipeline import QueryPipelineError

        try:
            result = services.query_pipeline.answer(
                request.question, user_id=principal.subject, user_groups=principal.groups
            )
        except QueryPipelineError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        return QueryResponseModel(**result.to_dict())

    @app.post("/api/v1/assistant/documents", response_model=RAGResponse, tags=["assistant"])
    def ask_documents(
        request: RAGRequest,
        principal: Principal = Depends(require_groups("analysts", "engineers", "admins")),
        services: Services = Depends(get_services),
    ) -> RAGResponse:
        if services.rag is None:
            raise HTTPException(status_code=503, detail="Document retrieval is not configured.")
        answer = services.rag.answer(request.question)
        return RAGResponse(
            answer=answer.answer,
            citations=answer.citations,
            input_tokens=answer.input_tokens,
            output_tokens=answer.output_tokens,
        )

    @app.get("/api/v1/activity", response_model=list[ActivityItem], tags=["activity"])
    def activity(
        principal: Principal = Depends(require_groups("engineers", "admins")),
        services: Services = Depends(get_services),
    ) -> list[ActivityItem]:
        return [ActivityItem(**item) for item in services.activity.recent()]

    return app


app = create_app()

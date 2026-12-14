from __future__ import annotations

import io
import json

from ai.common.telemetry import record_ai_request

from app.telemetry import record_request


def test_api_request_emits_emf_document():
    stream = io.StringIO()
    record_request(
        route="/api/v1/datasets/tables",
        method="GET",
        status_code=200,
        duration_ms=12.5,
        environment="dev",
        stream=stream,
    )
    document = json.loads(stream.getvalue())
    metric_directive = document["_aws"]["CloudWatchMetrics"][0]
    assert metric_directive["Namespace"] == "Nexus/API"
    assert document["Route"] == "/api/v1/datasets/tables"
    assert document["RequestCount"] == 1
    assert document["ErrorCount"] == 0
    assert document["LatencyMs"] == 12.5


def test_api_5xx_sets_error_metric():
    stream = io.StringIO()
    record_request(route="/health", method="GET", status_code=503, duration_ms=2, environment="prod", stream=stream)
    assert json.loads(stream.getvalue())["ErrorCount"] == 1


def test_ai_metrics_include_tokens_and_failure():
    stream = io.StringIO()
    record_ai_request(status="failed", latency_ms=900, input_tokens=120, output_tokens=0, stream=stream)
    document = json.loads(stream.getvalue())
    assert document["_aws"]["CloudWatchMetrics"][0]["Namespace"] == "Nexus/AI"
    assert document["AIErrors"] == 1
    assert document["AIInputTokens"] == 120
    assert document["AIOutputTokens"] == 0

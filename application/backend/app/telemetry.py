"""CloudWatch Embedded Metric Format (EMF) telemetry for the API.

The API runs on Lambda or ECS and writes structured EMF records to stdout. The
CloudWatch agent extracts them as metrics in the ``Nexus/API`` namespace without
a synchronous PutMetricData call, so request latency never waits on telemetry.
"""

from __future__ import annotations

import json
import sys
import time
from typing import Any

NAMESPACE = "Nexus/API"


def emit_metrics(
    metrics: list[dict[str, Any]],
    dimensions: dict[str, str],
    *,
    namespace: str = NAMESPACE,
    stream: Any = None,
) -> None:
    """Write one EMF document with up to 100 metrics."""
    if not metrics:
        return
    document = {
        "_aws": {
            "Timestamp": int(time.time() * 1000),
            "CloudWatchMetrics": [
                {
                    "Namespace": namespace,
                    "Dimensions": [list(dimensions)],
                    "Metrics": [{"Name": item["name"], "Unit": item.get("unit", "Count")} for item in metrics],
                }
            ],
        },
        **dimensions,
    }
    for item in metrics:
        document[item["name"]] = item["value"]
    print(json.dumps(document, separators=(",", ":")), file=stream or sys.stdout, flush=True)


def record_request(
    *,
    route: str,
    method: str,
    status_code: int,
    duration_ms: float,
    environment: str,
    stream: Any = None,
) -> None:
    """Emit request count, errors, and latency for one completed request."""
    emit_metrics(
        [
            {"name": "RequestCount", "value": 1, "unit": "Count"},
            {"name": "ErrorCount", "value": 1 if status_code >= 500 else 0, "unit": "Count"},
            {"name": "LatencyMs", "value": round(duration_ms, 2), "unit": "Milliseconds"},
        ],
        {"Route": route, "Method": method, "Environment": environment},
        stream=stream,
    )


def record_ai_request(
    *,
    status: str,
    latency_ms: int,
    input_tokens: int,
    output_tokens: int,
    stream: Any = None,
) -> None:
    """Emit AI latency, token, and error metrics for the Nexus/AI alarms."""
    emit_metrics(
        [
            {"name": "AIRequests", "value": 1, "unit": "Count"},
            {"name": "AIErrors", "value": 1 if status == "failed" else 0, "unit": "Count"},
            {"name": "AILatencyMs", "value": latency_ms, "unit": "Milliseconds"},
            {"name": "AIInputTokens", "value": input_tokens, "unit": "Count"},
            {"name": "AIOutputTokens", "value": output_tokens, "unit": "Count"},
        ],
        {"Service": "nexus-ai"},
        namespace="Nexus/AI",
        stream=stream,
    )

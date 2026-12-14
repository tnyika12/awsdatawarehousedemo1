"""CloudWatch EMF metrics for AI latency, tokens, and failures."""

from __future__ import annotations

import json
import sys
import time
from typing import Any


def record_ai_request(
    *,
    status: str,
    latency_ms: int,
    input_tokens: int,
    output_tokens: int,
    stream: Any = None,
) -> None:
    """Emit one EMF document in the ``Nexus/AI`` namespace."""
    metrics = [
        ("AIRequests", 1, "Count"),
        ("AIErrors", 1 if status == "failed" else 0, "Count"),
        ("AILatencyMs", latency_ms, "Milliseconds"),
        ("AIInputTokens", input_tokens, "Count"),
        ("AIOutputTokens", output_tokens, "Count"),
    ]
    document: dict[str, Any] = {
        "_aws": {
            "Timestamp": int(time.time() * 1000),
            "CloudWatchMetrics": [
                {
                    "Namespace": "Nexus/AI",
                    "Dimensions": [["Service"]],
                    "Metrics": [{"Name": name, "Unit": unit} for name, _, unit in metrics],
                }
            ],
        },
        "Service": "nexus-ai",
    }
    for name, value, _ in metrics:
        document[name] = value
    print(json.dumps(document, separators=(",", ":")), file=stream or sys.stdout, flush=True)

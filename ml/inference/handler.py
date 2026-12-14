"""SageMaker inference handler for Nexus predictive models.

The container is deployed with the model artifacts from a training job mounted at
``SM_MODEL_DIR``. Requests are JSON documents such as::

    {"model": "revenue_forecast", "horizon": 6,
     "history": [{"week_start": "2025-01-06", "revenue": 210000}, ...]}

The handler is framework-agnostic and can also be used by local Lambda or
FastAPI adapters.
"""

from __future__ import annotations

import json
import os
from typing import Any

try:  # SageMaker mounts the code at /opt/ml/code
    from predictor import ModelPredictor, parse_input, summarize_prediction
except ImportError:  # local package import
    from ml.inference.predictor import ModelPredictor, parse_input, summarize_prediction


def model_fn(model_dir: str) -> ModelPredictor:
    """Load all available model bundles once per container."""
    predictor = ModelPredictor(model_dir)
    available = predictor.available_models()
    if not available:
        raise RuntimeError(f"No model artifacts found in {model_dir}")
    for name in available:
        predictor.load(name)
    return predictor


def input_fn(request_body: Any, content_type: str = "application/json") -> dict[str, Any]:
    payload = parse_input(request_body, content_type)
    if "model" not in payload:
        raise ValueError("Request must include a 'model' field")
    return payload


def predict_fn(payload: dict[str, Any], predictor: ModelPredictor) -> dict[str, Any]:
    result = predictor.predict(payload["model"], payload)
    result["summary"] = summarize_prediction(result)
    return result


def output_fn(prediction: dict[str, Any], accept: str = "application/json") -> tuple[str, str]:
    if accept not in ("application/json", "*/*", ""):
        raise ValueError(f"Unsupported Accept header: {accept}")
    return json.dumps(prediction, default=str), "application/json"


if __name__ == "__main__":  # pragma: no cover - manual container smoke test
    loaded = model_fn(os.getenv("SM_MODEL_DIR", "model"))
    print(json.dumps({"available_models": loaded.available_models()}))

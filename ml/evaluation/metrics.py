"""Model evaluation metrics and model-card generation.

Metrics are intentionally dependency-light (numpy/sklearn only) so the same
functions run in SageMaker Processing jobs, CI, and local notebooks.
"""

from __future__ import annotations

import json
import math
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score, silhouette_score


def regression_metrics(actual: Any, predicted: Any) -> dict[str, float]:
    actual_array = np.asarray(actual, dtype=float)
    predicted_array = np.asarray(predicted, dtype=float)
    if actual_array.shape != predicted_array.shape or actual_array.size == 0:
        raise ValueError("actual and predicted must be non-empty arrays of equal shape")
    denominator = np.where(actual_array == 0, np.nan, actual_array)
    mape = float(np.nanmean(np.abs((actual_array - predicted_array) / denominator)) * 100)
    return {
        "mae": round(float(mean_absolute_error(actual_array, predicted_array)), 4),
        "rmse": round(float(math.sqrt(mean_squared_error(actual_array, predicted_array))), 4),
        "r2": round(float(r2_score(actual_array, predicted_array)), 4) if len(actual_array) > 1 else 0.0,
        "mape": round(mape, 4) if not math.isnan(mape) else 0.0,
        "observations": int(actual_array.size),
    }


def anomaly_metrics(labels: Any, predictions: Any) -> dict[str, float]:
    truth = np.asarray(labels).astype(bool)
    predicted = np.asarray(predictions).astype(bool)
    if truth.shape != predicted.shape or truth.size == 0:
        raise ValueError("labels and predictions must be non-empty arrays of equal shape")
    true_positive = int(np.sum(truth & predicted))
    false_positive = int(np.sum(~truth & predicted))
    false_negative = int(np.sum(truth & ~predicted))
    precision = true_positive / (true_positive + false_positive) if true_positive + false_positive else 0.0
    recall = true_positive / (true_positive + false_negative) if true_positive + false_negative else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return {
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "f1": round(f1, 4),
        "false_positive_rate": round(
            false_positive / int(np.sum(~truth)) if np.any(~truth) else 0.0, 4
        ),
        "observations": int(truth.size),
    }


def clustering_metrics(features: Any, labels: Any) -> dict[str, float]:
    matrix = np.asarray(features, dtype=float)
    assignments = np.asarray(labels)
    unique = np.unique(assignments)
    if matrix.ndim != 2 or len(matrix) != len(assignments):
        raise ValueError("features must be 2-D and align with labels")
    score = float(silhouette_score(matrix, assignments)) if len(unique) > 1 else 0.0
    counts: np.ndarray = np.bincount(assignments.astype(int)) if assignments.min() >= 0 else np.array([])
    balance = float(counts.std() / counts.mean()) if len(counts) and counts.mean() else 0.0
    return {
        "silhouette": round(score, 4),
        "clusters": len(unique),
        "cluster_balance": round(balance, 4),
        "observations": len(assignments),
    }


def evaluate_bundle(model_name: str, metrics: dict[str, Any], thresholds: dict[str, float] | None = None) -> dict[str, Any]:
    """Apply promotion thresholds used by the SageMaker pipeline condition step."""
    defaults = {
        "revenue_forecast": {"mape_max": 25.0, "r2_min": 0.3},
        "anomaly_detector": {"f1_min": 0.5},
        "customer_segmentation": {"silhouette_min": 0.15},
    }
    limits = thresholds or defaults.get(model_name, {})
    failures = []
    for key, limit in limits.items():
        metric = key.rsplit("_", 1)[0]
        value = metrics.get(metric)
        if value is None:
            failures.append(f"{metric} missing")
        elif key.endswith("_max") and float(value) > limit:
            failures.append(f"{metric}={value} exceeds {limit}")
        elif key.endswith("_min") and float(value) < limit:
            failures.append(f"{metric}={value} below {limit}")
    return {"model": model_name, "approved": not failures, "failures": failures, "thresholds": limits}


def write_model_card(
    model_name: str,
    metrics: dict[str, Any],
    destination: str | Path,
    *,
    version: str = "unversioned",
    notes: str = "",
) -> Path:
    """Write a JSON model card alongside the registered model artifact."""
    target = Path(destination)
    target.parent.mkdir(parents=True, exist_ok=True)
    card = {
        "model": model_name,
        "version": version,
        "generated_at": datetime.now(UTC).isoformat(),
        "metrics": metrics,
        "intended_use": "Decision support for retail revenue, operations and customer analytics.",
        "limitations": "Trained on synthetic/demo data; validate on production data before business use.",
        "notes": notes,
    }
    target.write_text(json.dumps(card, indent=2), encoding="utf-8")
    return target


def model_card_markdown(card: dict[str, Any]) -> str:
    lines = [
        f"# Model card: {card.get('model', 'unknown')}",
        "",
        f"- Version: {card.get('version', 'unversioned')}",
        f"- Generated: {card.get('generated_at', 'unknown')}",
        f"- Intended use: {card.get('intended_use', '')}",
        f"- Limitations: {card.get('limitations', '')}",
        "",
        "## Metrics",
        "",
        "| Metric | Value |",
        "| --- | --- |",
    ]
    for key, value in card.get("metrics", {}).items():
        lines.append(f"| {key} | {value} |")
    if card.get("notes"):
        lines.extend(["", "## Notes", "", str(card["notes"])])
    return "\n".join(lines) + "\n"

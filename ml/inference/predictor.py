"""Model inference for the Nexus predictive analytics endpoints.

The same logic powers the SageMaker inference container (``handler.py``) and the
FastAPI ``/predictive`` routes, so local development and production use one code
path. Models are loaded from the joblib bundles written by ``ml/training``.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd

from ml.training.train_anomaly import FEATURES as ANOMALY_FEATURES
from ml.training.train_revenue_forecast import FEATURES as FORECAST_FEATURES
from ml.training.train_revenue_forecast import build_features
from ml.training.train_segmentation import FEATURES as SEGMENT_FEATURES

MODEL_FILES = {
    "revenue_forecast": "revenue_forecast.joblib",
    "anomaly_detector": "anomaly_detector.joblib",
    "customer_segmentation": "customer_segmentation.joblib",
}


class ModelNotLoadedError(RuntimeError):
    """Raised when a prediction is requested for an unavailable model."""


class ModelPredictor:
    """Loads model bundles from a directory and serves typed predictions."""

    def __init__(self, model_dir: str | Path) -> None:
        self.model_dir = Path(model_dir)
        self._bundles: dict[str, dict[str, Any]] = {}

    def available_models(self) -> list[str]:
        return [name for name in MODEL_FILES if (self.model_dir / MODEL_FILES[name]).exists()]

    def load(self, name: str) -> dict[str, Any]:
        if name in self._bundles:
            return self._bundles[name]
        if name not in MODEL_FILES:
            raise ModelNotLoadedError(f"Unknown model: {name}")
        path = self.model_dir / MODEL_FILES[name]
        if not path.exists():
            raise ModelNotLoadedError(f"Model artifact not found: {path}")
        bundle = joblib.load(path)
        if not isinstance(bundle, dict) or "model" not in bundle:
            raise ModelNotLoadedError(f"Invalid model bundle: {path}")
        self._bundles[name] = bundle
        return bundle

    def predict_revenue(self, history: pd.DataFrame, horizon: int = 4) -> dict[str, Any]:
        """Forecast revenue recursively using the model's lag features."""
        if horizon < 1 or horizon > 26:
            raise ValueError("horizon must be between 1 and 26 weeks")
        required = {"week_start", "revenue"}
        missing = required.difference(history.columns)
        if missing:
            raise ValueError(f"history is missing columns: {sorted(missing)}")
        frame = history.copy()
        frame["week_start"] = pd.to_datetime(frame["week_start"])
        frame = frame.sort_values("week_start").reset_index(drop=True)
        if len(frame) < 5:
            raise ValueError("At least five weeks of history are required")
        bundle = self.load("revenue_forecast")
        model = bundle["model"]
        working = frame[["week_start", "revenue"]].copy()
        forecasts: list[dict[str, Any]] = []
        for step in range(horizon):
            featured = build_features(working)
            if featured.empty:
                raise ValueError("Not enough history to build forecast features")
            row = featured.iloc[[-1]][FORECAST_FEATURES]
            prediction = float(model.predict(row)[0])
            next_week = pd.Timestamp(working["week_start"].iloc[-1]) + pd.Timedelta(7, unit="D")
            forecasts.append(
                {
                    "week_start": next_week.date().isoformat(),
                    "revenue": round(max(prediction, 0.0), 2),
                    "step": step + 1,
                }
            )
            working = pd.concat(
                [working, pd.DataFrame({"week_start": [next_week], "revenue": [prediction]})],
                ignore_index=True,
            )
        total = round(sum(item["revenue"] for item in forecasts), 2)
        metadata = bundle.get("metadata", {})
        return {
            "model": "revenue_forecast",
            "horizon_weeks": horizon,
            "forecast_total": total,
            "forecast": forecasts,
            "training_metrics": metadata.get("metrics", {}),
            "model_version": metadata.get("version", "unversioned"),
        }

    def score_anomalies(self, frame: pd.DataFrame, threshold: float = -0.05) -> dict[str, Any]:
        """Score daily metrics and flag observations below the decision threshold."""
        missing = [column for column in ANOMALY_FEATURES if column not in frame.columns]
        if missing:
            raise ValueError(f"frame is missing columns: {missing}")
        if frame.empty:
            raise ValueError("frame must contain at least one observation")
        bundle = self.load("anomaly_detector")
        model = bundle["model"]
        scaler = bundle["scaler"]
        matrix = scaler.transform(frame[ANOMALY_FEATURES].fillna(0.0))
        scores = model.decision_function(matrix)
        predicted = model.predict(matrix)
        rows = []
        for index, (score, label) in enumerate(zip(scores, predicted, strict=True)):
            rows.append(
                {
                    "row": int(index),
                    "anomaly_score": round(float(score), 4),
                    "is_anomaly": bool(label == -1 or score < threshold),
                }
            )
        anomalies = sum(1 for row in rows if row["is_anomaly"])
        return {
            "model": "anomaly_detector",
            "observations": len(rows),
            "anomalies": anomalies,
            "anomaly_rate": round(anomalies / len(rows), 4),
            "results": rows,
            "training_metrics": bundle.get("metadata", {}).get("metrics", {}),
        }

    def segment_customers(self, frame: pd.DataFrame) -> dict[str, Any]:
        """Assign customers to learned segments and return segment profiles."""
        missing = [column for column in SEGMENT_FEATURES if column not in frame.columns]
        if missing:
            raise ValueError(f"frame is missing columns: {missing}")
        if frame.empty:
            raise ValueError("frame must contain at least one customer")
        bundle = self.load("customer_segmentation")
        model = bundle["model"]
        scaler = bundle["scaler"]
        matrix = scaler.transform(frame[SEGMENT_FEATURES].fillna(0.0))
        labels = model.predict(matrix)
        profiles = bundle.get("profiles", {})
        segments = []
        for index, label in enumerate(labels):
            segment_id = int(label)
            profile = profiles.get(segment_id, profiles.get(str(segment_id), {}))
            segments.append(
                {
                    "row": index,
                    "segment": segment_id,
                    "profile": profile,
                }
            )
        distribution = pd.Series(labels).value_counts().sort_index().to_dict()
        return {
            "model": "customer_segmentation",
            "customers": len(segments),
            "distribution": {int(key): int(value) for key, value in distribution.items()},
            "segments": segments,
            "training_metrics": bundle.get("metadata", {}).get("metrics", {}),
        }

    def predict(self, model: str, payload: dict[str, Any]) -> dict[str, Any]:
        """Dispatch a JSON payload to the matching model."""
        if model == "revenue_forecast":
            return self.predict_revenue(
                pd.DataFrame(payload.get("history", [])),
                horizon=int(payload.get("horizon", 4)),
            )
        if model == "anomaly_detector":
            return self.score_anomalies(
                pd.DataFrame(payload.get("observations", [])),
                threshold=float(payload.get("threshold", -0.05)),
            )
        if model == "customer_segmentation":
            return self.segment_customers(pd.DataFrame(payload.get("customers", [])))
        raise ModelNotLoadedError(f"Unknown model: {model}")


def parse_input(body: Any, content_type: str = "application/json") -> dict[str, Any]:
    """Parse a SageMaker request body into a prediction payload."""
    if isinstance(body, dict):
        return body
    text = body.decode("utf-8") if isinstance(body, bytes) else str(body)
    if "csv" in content_type:
        frame = pd.read_csv(pd.io.common.StringIO(text))
        model = "anomaly_detector" if set(ANOMALY_FEATURES).issubset(frame.columns) else "revenue_forecast"
        key = "observations" if model == "anomaly_detector" else "history"
        return {"model": model, key: frame.to_dict(orient="records")}
    return json.loads(text)


def summarize_prediction(result: dict[str, Any]) -> str:
    """Produce a short human-readable summary for the API and UI."""
    if result.get("model") == "revenue_forecast":
        return (
            f"Forecasted ${result['forecast_total']:,.0f} over the next "
            f"{result['horizon_weeks']} weeks (model {result['model_version']})."
        )
    if result.get("model") == "anomaly_detector":
        return (
            f"Flagged {result['anomalies']} of {result['observations']} observations as anomalies "
            f"({result['anomaly_rate']:.1%})."
        )
    if result.get("model") == "customer_segmentation":
        return f"Assigned {result['customers']} customers across {len(result['distribution'])} segments."
    return "Prediction completed."


def clamp_score(value: float) -> float:
    """Clamp a probability-like score into [0, 1] for UI display."""
    return float(np.clip(value, 0.0, 1.0))

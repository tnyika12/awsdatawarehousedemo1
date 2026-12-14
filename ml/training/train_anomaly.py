"""Train an Isolation Forest for daily revenue and order anomalies."""

from __future__ import annotations

import argparse

import numpy as np
import pandas as pd

try:
    from .common import data_path, save_model, write_metrics
except ImportError:  # SageMaker runs this file directly
    from common import data_path, save_model, write_metrics  # type: ignore[no-redef]

FEATURES = ["revenue", "orders", "units", "return_rate", "discount_rate"]


def train(frame: pd.DataFrame, *, contamination: float = 0.03) -> tuple[object, dict[str, float]]:
    from sklearn.ensemble import IsolationForest
    from sklearn.preprocessing import StandardScaler

    missing = [column for column in FEATURES if column not in frame.columns]
    if missing:
        raise ValueError(f"Missing anomaly features: {missing}")
    if len(frame) < 30:
        raise ValueError("At least 30 daily observations are required.")
    scaler = StandardScaler()
    matrix = scaler.fit_transform(frame[FEATURES].fillna(0.0))
    model = IsolationForest(n_estimators=250, contamination=contamination, random_state=42)
    labels = model.fit_predict(matrix)
    scores = model.decision_function(matrix)
    metrics = {
        "anomaly_rate": round(float((labels == -1).mean()), 4),
        "anomalies": int((labels == -1).sum()),
        "score_mean": round(float(np.mean(scores)), 4),
        "score_std": round(float(np.std(scores)), 4),
        "observations": len(frame),
    }
    model_bundle = {"model": model, "scaler": scaler}
    return model_bundle, metrics


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", default="daily_metrics.csv")
    parser.add_argument("--contamination", type=float, default=0.03)
    args = parser.parse_args()
    frame = pd.read_csv(data_path(args.input))
    model, metrics = train(frame, contamination=args.contamination)
    save_model(model, "anomaly_detector", {"model_type": "IsolationForest", "features": FEATURES, "metrics": metrics})
    write_metrics(metrics)


if __name__ == "__main__":
    main()

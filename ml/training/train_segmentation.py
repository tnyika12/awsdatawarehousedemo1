"""Train a KMeans customer segmentation model on RFM features."""

from __future__ import annotations

import argparse

import pandas as pd

try:
    from .common import data_path, save_model, write_metrics
except ImportError:  # SageMaker runs this file directly
    from common import data_path, save_model, write_metrics  # type: ignore[no-redef]

FEATURES = ["recency_days", "frequency", "monetary", "avg_order_value"]


def train(frame: pd.DataFrame, *, clusters: int = 5) -> tuple[object, dict[str, float]]:
    from sklearn.cluster import KMeans
    from sklearn.metrics import silhouette_score
    from sklearn.preprocessing import StandardScaler

    missing = [column for column in FEATURES if column not in frame.columns]
    if missing:
        raise ValueError(f"Missing RFM features: {missing}")
    if len(frame) < clusters * 10:
        raise ValueError("At least 10 customers per cluster are required.")
    scaler = StandardScaler()
    matrix = scaler.fit_transform(frame[FEATURES].fillna(0.0))
    model = KMeans(n_clusters=clusters, n_init=20, random_state=42)
    labels = model.fit_predict(matrix)
    silhouette = float(silhouette_score(matrix, labels)) if len(set(labels)) > 1 else 0.0
    profiles = (
        frame.assign(segment=labels)
        .groupby("segment")[FEATURES]
        .mean()
        .round(2)
        .to_dict(orient="index")
    )
    metrics = {
        "clusters": int(clusters),
        "silhouette": round(silhouette, 4),
        "inertia": round(float(model.inertia_), 2),
        "customers": len(frame),
    }
    bundle = {"model": model, "scaler": scaler, "profiles": profiles}
    return bundle, metrics


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", default="customer_rfm.csv")
    parser.add_argument("--clusters", type=int, default=5)
    args = parser.parse_args()
    frame = pd.read_csv(data_path(args.input))
    model, metrics = train(frame, clusters=args.clusters)
    save_model(model, "customer_segmentation", {"model_type": "KMeans", "features": FEATURES, "metrics": metrics})
    write_metrics(metrics)


if __name__ == "__main__":
    main()

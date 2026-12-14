from __future__ import annotations

import numpy as np
import pandas as pd
from ml.training.train_anomaly import train as train_anomaly
from ml.training.train_revenue_forecast import train as train_forecast
from ml.training.train_segmentation import train as train_segmentation


def test_revenue_forecast_trains_with_chronological_split():
    rng = np.random.default_rng(42)
    weeks = pd.date_range("2025-01-06", periods=80, freq="W-MON")
    revenue = 200_000 + np.arange(80) * 1_800 + rng.normal(0, 12_000, 80)
    frame = pd.DataFrame(
        {
            "week_start": weeks,
            "revenue": revenue,
            "orders": rng.integers(2_000, 4_000, 80),
            "units": rng.integers(5_000, 9_000, 80),
            "avg_order_value": revenue / 3_000,
        }
    )
    model, metrics = train_forecast(frame, test_fraction=0.2)
    assert model is not None
    assert metrics["mae"] > 0
    assert metrics["test_rows"] == 16


def test_anomaly_detector_scores_daily_metrics():
    rng = np.random.default_rng(7)
    frame = pd.DataFrame(
        {
            "revenue": rng.normal(50_000, 3_000, 120),
            "orders": rng.normal(700, 40, 120),
            "units": rng.normal(1_500, 90, 120),
            "return_rate": rng.normal(0.05, 0.01, 120),
            "discount_rate": rng.normal(0.08, 0.02, 120),
        }
    )
    bundle, metrics = train_anomaly(frame, contamination=0.05)
    assert bundle["model"] is not None
    assert 0 < metrics["anomaly_rate"] < 0.2
    assert metrics["observations"] == 120


def test_customer_segmentation_returns_profiles():
    rng = np.random.default_rng(11)
    frame = pd.DataFrame(
        {
            "recency_days": rng.integers(1, 365, 250),
            "frequency": rng.integers(1, 50, 250),
            "monetary": rng.uniform(50, 10_000, 250),
            "avg_order_value": rng.uniform(20, 500, 250),
        }
    )
    bundle, metrics = train_segmentation(frame, clusters=4)
    assert len(bundle["profiles"]) == 4
    assert -1 <= metrics["silhouette"] <= 1
    assert metrics["customers"] == 250

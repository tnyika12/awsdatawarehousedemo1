from __future__ import annotations

import json

import joblib
import numpy as np
import pandas as pd
import pytest
from ml.evaluation.metrics import (
    anomaly_metrics,
    clustering_metrics,
    evaluate_bundle,
    model_card_markdown,
    regression_metrics,
    write_model_card,
)
from ml.inference.handler import input_fn, model_fn, output_fn, predict_fn
from ml.inference.predictor import ModelNotLoadedError, ModelPredictor
from ml.pipelines.build_pipeline import build_pipeline_definition
from ml.training.train_anomaly import train as train_anomaly
from ml.training.train_revenue_forecast import train as train_forecast
from ml.training.train_segmentation import train as train_segmentation


@pytest.fixture()
def model_directory(tmp_path):
    rng = np.random.default_rng(3)
    weeks = pd.date_range("2024-01-01", periods=70, freq="W-MON")
    revenue = 150_000 + np.arange(70) * 1_500 + rng.normal(0, 8_000, 70)
    forecast_frame = pd.DataFrame({"week_start": weeks, "revenue": revenue})
    forecast_model, forecast_metrics = train_forecast(forecast_frame)
    joblib.dump(
        {"model": forecast_model, "metadata": {"version": "test-v1", "metrics": forecast_metrics}},
        tmp_path / "revenue_forecast.joblib",
    )

    anomaly_frame = pd.DataFrame(
        {
            "revenue": rng.normal(50_000, 3_000, 100),
            "orders": rng.normal(700, 40, 100),
            "units": rng.normal(1_500, 90, 100),
            "return_rate": rng.normal(0.05, 0.01, 100),
            "discount_rate": rng.normal(0.08, 0.02, 100),
        }
    )
    anomaly_model, anomaly_metrics_result = train_anomaly(anomaly_frame)
    joblib.dump(
        {"model": anomaly_model["model"], "scaler": anomaly_model["scaler"],
         "metadata": {"metrics": anomaly_metrics_result}},
        tmp_path / "anomaly_detector.joblib",
    )

    segmentation_frame = pd.DataFrame(
        {
            "recency_days": rng.integers(1, 365, 200),
            "frequency": rng.integers(1, 40, 200),
            "monetary": rng.uniform(50, 8_000, 200),
            "avg_order_value": rng.uniform(20, 400, 200),
        }
    )
    segmentation_model, segmentation_metrics = train_segmentation(segmentation_frame, clusters=4)
    joblib.dump(
        {"model": segmentation_model["model"], "scaler": segmentation_model["scaler"],
         "profiles": segmentation_model["profiles"], "metadata": {"metrics": segmentation_metrics}},
        tmp_path / "customer_segmentation.joblib",
    )
    return tmp_path, forecast_frame, anomaly_frame, segmentation_frame


def test_forecast_predictor_returns_recursive_horizon(model_directory):
    directory, history, _, _ = model_directory
    predictor = ModelPredictor(directory)
    result = predictor.predict_revenue(history, horizon=4)
    assert result["horizon_weeks"] == 4
    assert len(result["forecast"]) == 4
    assert result["forecast_total"] > 0
    assert result["model_version"] == "test-v1"
    weeks = [pd.Timestamp(item["week_start"]) for item in result["forecast"]]
    assert weeks == sorted(weeks)
    assert all(result["forecast"][i]["revenue"] >= 0 for i in range(4))


def test_anomaly_predictor_flags_clear_outlier(model_directory):
    directory, _, _observations, _ = model_directory
    predictor = ModelPredictor(directory)
    outlier = pd.DataFrame(
        [{"revenue": 900_000, "orders": 5_000, "units": 9_000, "return_rate": 0.3, "discount_rate": 0.5}]
    )
    result = predictor.score_anomalies(outlier, threshold=0.0)
    assert result["observations"] == 1
    assert result["anomalies"] == 1


def test_segmentation_predictor_returns_profiles(model_directory):
    directory, _, _, customers = model_directory
    predictor = ModelPredictor(directory)
    result = predictor.segment_customers(customers.head(12))
    assert result["customers"] == 12
    assert sum(result["distribution"].values()) == 12
    assert all("segment" in row for row in result["segments"])


def test_predictor_rejects_unknown_or_missing_model(tmp_path):
    predictor = ModelPredictor(tmp_path)
    with pytest.raises(ModelNotLoadedError):
        predictor.load("unknown")
    with pytest.raises(ValueError):
        predictor.predict_revenue(pd.DataFrame({"week_start": [], "revenue": []}))


def test_sagemaker_handler_round_trip(model_directory):
    directory, history, _, _ = model_directory
    predictor = model_fn(str(directory))
    history = history.tail(20).copy()
    history["week_start"] = history["week_start"].dt.strftime("%Y-%m-%d")
    payload = input_fn(json.dumps({"model": "revenue_forecast", "horizon": 2,
                                   "history": history.to_dict(orient="records")}))
    prediction = predict_fn(payload, predictor)
    body, content_type = output_fn(prediction)
    assert content_type == "application/json"
    assert json.loads(body)["horizon_weeks"] == 2
    with pytest.raises(ValueError):
        output_fn(prediction, accept="text/csv")


def test_evaluation_metrics_and_model_card(tmp_path):
    regression = regression_metrics([100, 200, 300], [110, 190, 310])
    assert regression["mae"] == pytest.approx(10.0)
    anomaly = anomaly_metrics([True, False, False, True], [True, False, True, True])
    assert anomaly["f1"] == pytest.approx(0.8, rel=1e-3)
    clustering = clustering_metrics([[0, 0], [0.1, 0], [10, 10], [10.1, 10]], [0, 0, 1, 1])
    assert clustering["clusters"] == 2
    assert clustering["silhouette"] > 0.5
    decision = evaluate_bundle("revenue_forecast", {"mape": 40.0, "r2": 0.1})
    assert decision["approved"] is False
    assert len(decision["failures"]) == 2
    card_path = write_model_card("revenue_forecast", regression, tmp_path / "card.json", version="1.2.3")
    card = json.loads(card_path.read_text())
    assert card["version"] == "1.2.3"
    assert "Model card" in model_card_markdown(card)


def test_pipeline_definition_has_training_evaluation_and_registration():
    definition = build_pipeline_definition()
    assert definition["Version"] == "2020-12-01"
    names = [step["Name"] for step in definition["Steps"]]
    assert names.count("EvaluateModels") == 1
    assert "CheckPromotionThresholds" in names
    assert "RegisterRevenueModel" in names
    assert sum(step["Type"] == "Training" for step in definition["Steps"]) == 3
    condition = next(step for step in definition["Steps"] if step["Type"] == "Condition")
    assert condition["Arguments"]["Conditions"][0]["RightValue"] == "{{parameters.MapeThreshold}}"
    json.dumps(definition)

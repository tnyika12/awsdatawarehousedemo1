"""Train a weekly revenue forecast model.

Expected CSV columns: ``week_start,revenue,orders,units,avg_order_value``.
The model predicts revenue from calendar and lag features; the evaluation is a
chronological holdout, never a random split.
"""

from __future__ import annotations

import argparse
import math

import numpy as np
import pandas as pd

try:
    from .common import data_path, save_model, time_split, write_metrics
except ImportError:  # SageMaker runs this file directly
    from common import data_path, save_model, time_split, write_metrics  # type: ignore[no-redef]

FEATURES = ["week_of_year", "month", "quarter", "lag_1", "lag_2", "lag_4", "rolling_4"]


def build_features(frame: pd.DataFrame) -> pd.DataFrame:
    frame = frame.copy()
    frame["week_start"] = pd.to_datetime(frame["week_start"])
    frame = frame.sort_values("week_start")
    frame["week_of_year"] = frame["week_start"].dt.isocalendar().week.astype(int)
    frame["month"] = frame["week_start"].dt.month
    frame["quarter"] = frame["week_start"].dt.quarter
    frame["lag_1"] = frame["revenue"].shift(1)
    frame["lag_2"] = frame["revenue"].shift(2)
    frame["lag_4"] = frame["revenue"].shift(4)
    frame["rolling_4"] = frame["revenue"].shift(1).rolling(4).mean()
    return frame.dropna().reset_index(drop=True)


def train(frame: pd.DataFrame, *, test_fraction: float = 0.2) -> tuple[object, dict[str, float]]:
    from sklearn.ensemble import GradientBoostingRegressor

    featured = build_features(frame)
    if len(featured) < 12:
        raise ValueError("At least 12 complete weeks are required to train the forecast.")
    train_frame, test_frame = time_split(featured, "week_start", test_fraction)
    model = GradientBoostingRegressor(n_estimators=300, learning_rate=0.05, max_depth=3, random_state=42)
    model.fit(train_frame[FEATURES], train_frame["revenue"])
    predictions = model.predict(test_frame[FEATURES])
    actual = test_frame["revenue"].to_numpy()
    mae = float(np.mean(np.abs(actual - predictions)))
    rmse = float(math.sqrt(np.mean((actual - predictions) ** 2)))
    mape = float(np.mean(np.abs((actual - predictions) / np.where(actual == 0, np.nan, actual))) * 100)
    return model, {"mae": round(mae, 2), "rmse": round(rmse, 2), "mape": round(mape, 2), "test_rows": len(test_frame)}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", default="revenue_weekly.csv")
    parser.add_argument("--test-fraction", type=float, default=0.2)
    args = parser.parse_args()
    frame = pd.read_csv(data_path(args.input))
    model, metrics = train(frame, test_fraction=args.test_fraction)
    metadata = {"model_type": "GradientBoostingRegressor", "features": FEATURES, "target": "revenue", "metrics": metrics}
    save_model(model, "revenue_forecast", metadata)
    write_metrics(metrics)


if __name__ == "__main__":
    main()

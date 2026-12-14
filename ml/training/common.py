"""Shared helpers for SageMaker training jobs."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

import joblib
import pandas as pd


def data_path(default_filename: str) -> Path:
    """Resolve a SageMaker channel path or a local file."""
    channel = Path(os.getenv("SM_CHANNEL_TRAIN", "data"))
    if channel.is_file():
        return channel
    candidate = channel / default_filename
    if candidate.exists():
        return candidate
    raise FileNotFoundError(f"Training data not found at {candidate}")


def model_dir() -> Path:
    path = Path(os.getenv("SM_MODEL_DIR", "model"))
    path.mkdir(parents=True, exist_ok=True)
    return path


def output_dir() -> Path:
    path = Path(os.getenv("SM_OUTPUT_DATA_DIR", "output"))
    path.mkdir(parents=True, exist_ok=True)
    return path


def write_metrics(metrics: dict[str, Any]) -> None:
    target = output_dir() / "metrics.json"
    target.write_text(json.dumps(metrics, indent=2), encoding="utf-8")
    print(json.dumps({"metrics": metrics}))


def save_model(model: Any, name: str, metadata: dict[str, Any]) -> Path:
    path = model_dir() / f"{name}.joblib"
    joblib.dump({"model": model, "metadata": metadata}, path)
    (model_dir() / "model_metadata.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    return path


def time_split(frame: pd.DataFrame, date_column: str, test_fraction: float = 0.2) -> tuple[pd.DataFrame, pd.DataFrame]:
    ordered = frame.sort_values(date_column).reset_index(drop=True)
    split = max(1, int(len(ordered) * (1 - test_fraction)))
    return ordered.iloc[:split], ordered.iloc[split:]

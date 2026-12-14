"""SageMaker Processing entrypoint that evaluates trained model bundles.

The training jobs write ``metrics.json`` into their output data directories.
This script aggregates those metrics, applies promotion thresholds, writes a
model card, and emits a property file consumed by the pipeline condition step.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, "/opt/ml/processing/code")
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from ml.evaluation.metrics import evaluate_bundle, write_model_card

MODEL_DIRS = {
    "revenue_forecast": "revenue_forecast",
    "anomaly_detector": "anomaly_detector",
    "customer_segmentation": "customer_segmentation",
}


def collect_metrics(models_root: Path) -> dict[str, dict]:
    collected: dict[str, dict] = {}
    for model, directory in MODEL_DIRS.items():
        candidates = list(models_root.glob(f"**/{directory}/output/output/metrics.json"))
        candidates += list(models_root.glob(f"**/{directory}/output/metrics.json"))
        if candidates:
            collected[model] = json.loads(candidates[0].read_text(encoding="utf-8"))
    return collected


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--models", default="/opt/ml/processing/models")
    parser.add_argument("--output", default="/opt/ml/processing/evaluation")
    args = parser.parse_args()
    metrics = collect_metrics(Path(args.models))
    output = Path(args.output)
    output.mkdir(parents=True, exist_ok=True)
    evaluations = {name: evaluate_bundle(name, values) for name, values in metrics.items()}
    forecast = metrics.get("revenue_forecast", {})
    (output / "evaluation_report.json").write_text(
        json.dumps({"metrics": metrics, "evaluations": evaluations}, indent=2), encoding="utf-8"
    )
    (output / "evaluation.property").write_text(
        f"mape={forecast.get('mape', 100.0)}\napproved={int(all(e['approved'] for e in evaluations.values()))}\n",
        encoding="utf-8",
    )
    for name, values in metrics.items():
        write_model_card(name, values, output / f"{name}_model_card.json")
    print(json.dumps({"evaluations": evaluations}, indent=2))


if __name__ == "__main__":
    main()

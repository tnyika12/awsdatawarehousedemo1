"""Structural checks for the medallion Step Functions definition."""

from __future__ import annotations

import json
from pathlib import Path

ASL_PATH = (
    Path(__file__).resolve().parents[2]
    / "data-engineering"
    / "orchestration"
    / "state_machines"
    / "medallion_pipeline.asl.json"
)


def load_definition() -> dict:
    return json.loads(ASL_PATH.read_text(encoding="utf-8"))


def test_definition_is_valid_json_with_required_states() -> None:
    definition = load_definition()

    assert definition["StartAt"]
    states = definition["States"]
    assert {"BronzeToSilver", "DataQuality", "SilverToGold", "WarehouseLoad"} <= set(states)


def test_every_transition_targets_a_declared_state() -> None:
    states = load_definition()["States"]
    targets = set()

    def collect(value: object) -> None:
        if isinstance(value, dict):
            for key, item in value.items():
                if key in {"Next", "StartAt"} and isinstance(item, str):
                    targets.add(item)
                collect(item)
        elif isinstance(value, list):
            for item in value:
                collect(item)

    collect(states)

    assert targets <= set(states)


def test_glue_tasks_have_retry_and_catch_blocks() -> None:
    states = load_definition()["States"]
    glue_tasks = [state for state in states.values() if state.get("Resource") == "arn:aws:states:::glue:startJobRun.sync"]

    assert glue_tasks
    for task in glue_tasks:
        assert task.get("Retry")
        assert task.get("Catch")

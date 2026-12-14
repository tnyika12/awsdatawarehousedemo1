"""File-level schema validation for Bronze ingestion.

Ingestion validation is deliberately **structural**: it proves that the file
has the required columns and that values are parseable as the declared types.
Value-level rules (enums, ranges, uniqueness, referential integrity) belong to
the Silver data-quality gate, where invalid rows are quarantined rather than
rejecting an entire batch. NDJSON streaming events are validated more strictly
because a poison event should be isolated at the stream boundary.
"""

from __future__ import annotations

import csv
import io
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from jsonschema import Draft7Validator

CONTRACT_DIR = Path(__file__).resolve().parent / "contracts"
MAX_SAMPLE_ROWS = 100


class ContractError(ValueError):
    """Raised when a source has no contract or the contract is invalid."""


@dataclass
class ValidationResult:
    valid: bool
    record_count: int
    schema_version: str
    errors: list[str] = field(default_factory=list)
    headers: list[str] = field(default_factory=list)


def load_contract(entity: str, contract_dir: Path | None = None) -> dict[str, Any]:
    path = (contract_dir or CONTRACT_DIR) / f"{entity}.json"
    if not path.exists():
        raise ContractError(f"No contract found for entity '{entity}' at {path}")
    try:
        contract = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ContractError(f"Contract for '{entity}' is not valid JSON: {exc}") from exc
    try:
        Draft7Validator.check_schema(contract)
    except Exception as exc:  # jsonschema raises SchemaError
        raise ContractError(f"Contract for '{entity}' is not a valid JSON Schema: {exc}") from exc
    return contract


def schema_version(contract: dict[str, Any]) -> str:
    contract_id = str(contract.get("$id", "1.0.0"))
    return contract_id.rstrip("/").rsplit("/", 1)[-1]


def structural_schema(contract: dict[str, Any]) -> dict[str, Any]:
    """Reduce a contract to column presence and primitive types.

    Nullable types are allowed so that missing values reach the quality gate
    instead of causing a whole-file rejection. Extra columns are allowed for
    forward-compatible schema evolution.
    """
    properties: dict[str, Any] = {}
    for column, definition in contract.get("properties", {}).items():
        declared = definition.get("type")
        if isinstance(declared, str):
            properties[column] = {"type": [declared, "null"]}
        elif isinstance(declared, list):
            properties[column] = {"type": list({*declared, "null"})}
        else:
            properties[column] = {}
    return {
        "type": "object",
        "required": list(contract.get("required", [])),
        "properties": properties,
        "additionalProperties": True,
    }


def coerce_csv_row(row: dict[str, str], properties: dict[str, Any]) -> dict[str, Any]:
    """Convert CSV strings to the primitive types declared by the contract."""
    typed: dict[str, Any] = {}
    for column, value in row.items():
        declared = properties.get(column, {}).get("type")
        if isinstance(declared, list):
            declared = next((item for item in declared if item != "null"), None)
        if value == "":
            typed[column] = None
            continue
        try:
            if declared == "integer":
                typed[column] = int(float(value))
            elif declared == "number":
                typed[column] = float(value)
            elif declared == "boolean":
                lowered = value.strip().lower()
                if lowered in {"true", "1", "yes"}:
                    typed[column] = True
                elif lowered in {"false", "0", "no"}:
                    typed[column] = False
                else:
                    typed[column] = value
            else:
                typed[column] = value
        except (TypeError, ValueError):
            typed[column] = value
    return typed


def validate_csv(
    payload: bytes,
    contract: dict[str, Any],
    *,
    sample_rows: int = MAX_SAMPLE_ROWS,
) -> ValidationResult:
    errors: list[str] = []
    text = payload.decode("utf-8-sig")
    reader = csv.DictReader(io.StringIO(text))
    headers = reader.fieldnames or []
    required = contract.get("required", [])
    missing = [column for column in required if column not in headers]
    if missing:
        errors.append(f"Missing required columns: {', '.join(sorted(missing))}")

    schema = structural_schema(contract)
    validator = Draft7Validator(schema)
    properties = schema.get("properties", {})
    record_count = 0
    for index, row in enumerate(reader):
        record_count += 1
        if index >= sample_rows:
            continue
        if missing:
            continue
        typed_row = coerce_csv_row(row, properties)
        row_errors = sorted(validator.iter_errors(typed_row), key=lambda error: list(error.path))
        for error in row_errors:
            location = ".".join(str(part) for part in error.path) or "row"
            errors.append(f"row {index + 1} {location}: {error.message}")
    return ValidationResult(
        valid=not errors,
        record_count=record_count,
        schema_version=schema_version(contract),
        errors=errors[:25],
        headers=list(headers),
    )


def validate_ndjson(
    payload: bytes,
    contract: dict[str, Any],
    *,
    sample_rows: int = MAX_SAMPLE_ROWS,
) -> ValidationResult:
    errors: list[str] = []
    validator = Draft7Validator(contract)
    record_count = 0
    for line_number, line in enumerate(payload.decode("utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        record_count += 1
        if record_count > sample_rows:
            continue
        try:
            record = json.loads(line)
        except json.JSONDecodeError as exc:
            errors.append(f"line {line_number}: invalid JSON ({exc.msg})")
            continue
        for error in sorted(validator.iter_errors(record), key=lambda item: list(item.path)):
            location = ".".join(str(part) for part in error.path) or "record"
            errors.append(f"line {line_number} {location}: {error.message}")
    return ValidationResult(
        valid=not errors,
        record_count=record_count,
        schema_version=schema_version(contract),
        errors=errors[:25],
    )


def validate_object(
    payload: bytes,
    entity: str,
    *,
    content_type: str = "",
    contract_dir: Path | None = None,
) -> ValidationResult:
    contract = load_contract(entity, contract_dir)
    if entity == "web_events" or content_type in {"application/x-ndjson", "application/jsonl"}:
        return validate_ndjson(payload, contract)
    return validate_csv(payload, contract)

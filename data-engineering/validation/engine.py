"""Declarative data-quality engine used by the Glue quality gate.

Rules are YAML documents with a stable schema. The engine translates each rule
into a Spark SQL predicate (or a set-based check for uniqueness and referential
integrity), records pass rates, and decides whether the workflow may continue.
"""

from __future__ import annotations

import json
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import yaml

VALID_TYPES = {
    "not_null",
    "unique",
    "accepted_values",
    "range",
    "regex",
    "expression",
    "referential_integrity",
    "freshness",
    "volume",
}
VALID_SEVERITIES = {"critical", "high", "medium", "low"}


class RuleDefinitionError(ValueError):
    """Raised when a YAML rule is malformed."""


@dataclass(frozen=True)
class Rule:
    id: str
    name: str
    type: str
    severity: str
    threshold: float = 1.0
    column: str = ""
    columns: tuple[str, ...] = ()
    values: tuple[str, ...] = ()
    min: float | None = None
    max: float | None = None
    pattern: str = ""
    expression: str = ""
    reference_table: str = ""
    reference_column: str = ""
    max_age_days: int | None = None
    min_rows: int | None = None

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> Rule:
        missing = [key for key in ("id", "name", "type", "severity") if not payload.get(key)]
        if missing:
            raise RuleDefinitionError(f"Rule is missing required fields: {', '.join(missing)}")
        rule_type = str(payload["type"])
        if rule_type not in VALID_TYPES:
            raise RuleDefinitionError(f"Rule {payload['id']} has unsupported type '{rule_type}'")
        severity = str(payload["severity"])
        if severity not in VALID_SEVERITIES:
            raise RuleDefinitionError(f"Rule {payload['id']} has invalid severity '{severity}'")
        columns = tuple(payload.get("columns", ()))
        if rule_type == "unique" and not columns:
            raise RuleDefinitionError(f"Rule {payload['id']} requires columns")
        if rule_type in {"not_null", "accepted_values", "range", "regex"} and not payload.get("column"):
            raise RuleDefinitionError(f"Rule {payload['id']} requires column")
        return cls(
            id=str(payload["id"]),
            name=str(payload["name"]),
            type=rule_type,
            severity=severity,
            threshold=float(payload.get("threshold", 1.0)),
            column=str(payload.get("column", "")),
            columns=columns,
            values=tuple(str(value) for value in payload.get("values", ())),
            min=float(payload["min"]) if payload.get("min") is not None else None,
            max=float(payload["max"]) if payload.get("max") is not None else None,
            pattern=str(payload.get("pattern", "")),
            expression=str(payload.get("expression", "")),
            reference_table=str(payload.get("reference_table", "")),
            reference_column=str(payload.get("reference_column", "")),
            max_age_days=int(payload["max_age_days"]) if payload.get("max_age_days") is not None else None,
            min_rows=int(payload["min_rows"]) if payload.get("min_rows") is not None else None,
        )


@dataclass(frozen=True)
class RuleSet:
    entity: str
    table: str
    description: str
    rules: tuple[Rule, ...]


@dataclass
class RuleResult:
    rule_id: str
    rule_name: str
    rule_type: str
    severity: str
    status: str
    total_rows: int
    failed_rows: int
    pass_rate: float
    threshold: float
    message: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "rule_id": self.rule_id,
            "rule_name": self.rule_name,
            "rule_type": self.rule_type,
            "severity": self.severity,
            "status": self.status,
            "total_rows": self.total_rows,
            "failed_rows": self.failed_rows,
            "pass_rate": round(self.pass_rate, 6),
            "threshold": self.threshold,
            "message": self.message,
        }


def load_rule_set(path: str | Path) -> RuleSet:
    payload = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise RuleDefinitionError(f"Rule file {path} must contain a mapping")
    entity = payload.get("entity")
    table = payload.get("table")
    if not entity or not table:
        raise RuleDefinitionError(f"Rule file {path} must define entity and table")
    rules = tuple(Rule.from_dict(item) for item in payload.get("rules", []))
    if not rules:
        raise RuleDefinitionError(f"Rule file {path} defines no rules")
    return RuleSet(entity=str(entity), table=str(table), description=str(payload.get("description", "")), rules=rules)


def load_rule_directory(directory: str | Path) -> list[RuleSet]:
    return [load_rule_set(path) for path in sorted(Path(directory).glob("*.yml"))]


def sql_literal(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def predicate_for_rule(rule: Rule) -> str:
    """Return a Spark SQL predicate that is TRUE for valid rows."""
    if rule.type == "not_null":
        return f"{rule.column} IS NOT NULL AND trim(CAST({rule.column} AS STRING)) <> ''"
    if rule.type == "accepted_values":
        values = ", ".join(sql_literal(value) for value in rule.values)
        return f"{rule.column} IN ({values})"
    if rule.type == "range":
        clauses = []
        if rule.min is not None:
            clauses.append(f"{rule.column} >= {rule.min}")
        if rule.max is not None:
            clauses.append(f"{rule.column} <= {rule.max}")
        return " AND ".join(clauses) if clauses else "TRUE"
    if rule.type == "regex":
        return f"{rule.column} RLIKE {sql_literal(rule.pattern)}"
    if rule.type == "expression":
        return f"({rule.expression})"
    raise RuleDefinitionError(f"Rule type {rule.type} does not use a simple predicate")


def evaluate_rule(spark: Any, df: Any, rule: Rule, *, reference_loader: Any | None = None) -> RuleResult:
    """Evaluate one rule against a Spark DataFrame."""
    total = int(df.count())
    failed = 0
    message = ""

    if rule.type == "unique":
        from pyspark.sql import functions as F

        duplicates = (
            df.groupBy(*[F.col(column) for column in rule.columns])
            .count()
            .filter(F.col("count") > 1)
            .count()
        )
        failed = int(duplicates)
        message = f"{failed} duplicate key group(s) across {', '.join(rule.columns)}"
    elif rule.type == "referential_integrity":
        if reference_loader is None:
            raise RuleDefinitionError("reference_loader is required for referential integrity rules")
        from pyspark.sql import functions as F

        reference = reference_loader(rule.reference_table)
        orphaned = (
            df.select(F.col(rule.column).alias("_fk"))
            .filter(F.col("_fk").isNotNull())
            .distinct()
            .join(
                reference.select(F.col(rule.reference_column).alias("_pk")).distinct(),
                F.col("_fk") == F.col("_pk"),
                "left_anti",
            )
            .count()
        )
        failed = int(orphaned)
        message = f"{failed} distinct {rule.column} value(s) missing from {rule.reference_table}"
    elif rule.type == "freshness":
        from pyspark.sql import functions as F

        latest = df.select(F.max(F.col(rule.column))).first()
        latest_value = latest[0] if latest else None
        age_days = None
        if latest_value is not None:
            latest_date = latest_value.date() if isinstance(latest_value, datetime) else latest_value
            if isinstance(latest_date, date):
                age_days = (datetime.now(UTC).date() - latest_date).days
        max_age = rule.max_age_days or 1
        failed = 0 if age_days is not None and age_days <= max_age else total
        message = f"latest {rule.column}={latest_value}, age={age_days} days (max {max_age})"
    elif rule.type == "volume":
        minimum = rule.min_rows or 1
        failed = 0 if total >= minimum else 1
        message = f"{total} row(s), minimum {minimum}"
    else:
        predicate = predicate_for_rule(rule)
        failed = int(df.filter(f"NOT ({predicate})").count())
        message = f"{failed} row(s) failed predicate: {predicate}"

    pass_rate = 1.0 if total == 0 else (total - failed) / total
    passed = pass_rate >= rule.threshold
    if rule.type == "volume":
        passed = failed == 0
    status = "PASS" if passed else "FAIL"
    return RuleResult(
        rule_id=rule.id,
        rule_name=rule.name,
        rule_type=rule.type,
        severity=rule.severity,
        status=status,
        total_rows=total,
        failed_rows=failed,
        pass_rate=pass_rate,
        threshold=rule.threshold,
        message=message,
    )


def evaluate_ruleset(spark: Any, df: Any, ruleset: RuleSet, *, reference_loader: Any | None = None) -> list[RuleResult]:
    results = []
    for rule in ruleset.rules:
        results.append(evaluate_rule(spark, df, rule, reference_loader=reference_loader))
    return results


def summarize(results: Iterable[RuleResult], entity: str) -> dict[str, Any]:
    result_list = list(results)
    critical_failures = [result for result in result_list if result.status == "FAIL" and result.severity == "critical"]
    failures = [result for result in result_list if result.status == "FAIL"]
    return {
        "entity": entity,
        "evaluated_at": datetime.now(UTC).isoformat(),
        "rules_total": len(result_list),
        "rules_passed": len(result_list) - len(failures),
        "rules_failed": len(failures),
        "critical_failures": len(critical_failures),
        "overall_status": "FAIL" if critical_failures else ("WARN" if failures else "PASS"),
        "results": [result.to_dict() for result in result_list],
    }


def write_report(report: Mapping[str, Any], path: str | Path) -> None:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(report, indent=2, default=str), encoding="utf-8")


def report_to_cloudwatch(cloudwatch: Any, namespace: str, report: Mapping[str, Any]) -> None:
    dimensions = [{"Name": "Entity", "Value": str(report["entity"])}]
    cloudwatch.put_metric_data(
        Namespace=namespace,
        MetricData=[
            {"MetricName": "RulesEvaluated", "Value": report["rules_total"], "Unit": "Count", "Dimensions": dimensions},
            {"MetricName": "RulesFailed", "Value": report["rules_failed"], "Unit": "Count", "Dimensions": dimensions},
            {
                "MetricName": "CriticalFailures",
                "Value": report["critical_failures"],
                "Unit": "Count",
                "Dimensions": dimensions,
            },
        ],
    )


def report_to_dynamodb(table: Any, report: Mapping[str, Any], batch_id: str) -> None:
    table.put_item(
        Item={
            "entity": report["entity"],
            "batch_id": batch_id,
            "evaluated_at": report["evaluated_at"],
            "overall_status": report["overall_status"],
            "rules_total": report["rules_total"],
            "rules_failed": report["rules_failed"],
            "critical_failures": report["critical_failures"],
            "report": json.dumps(report, default=str),
            "expires_at": int(datetime.now(UTC).timestamp()) + 400 * 86400,
        }
    )


def rule_field_names() -> set[str]:
    return set(Rule.__dataclass_fields__)

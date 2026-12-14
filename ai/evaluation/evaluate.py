"""Offline evaluation for the guarded NL2SQL assistant and RAG answers.

The harness runs in CI without AWS credentials. It checks that golden SQL passes
the same AST guard used in production, that unsafe SQL is rejected, and that RAG
answers cite retrieved sources without leaking unsupported claims.

Usage::

    python -m ai.evaluation.evaluate
    python -m ai.evaluation.evaluate --json reports/ai_eval.json
"""

from __future__ import annotations

import argparse
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from ai.semantic.catalog import SchemaCatalog, SQLValidationError

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CATALOG = ROOT / "data-engineering" / "warehouse" / "semantic" / "metrics.yml"
DEFAULT_CASES = Path(__file__).with_name("golden_cases.yml")


@dataclass
class SQLCase:
    id: str
    question: str
    sql: str
    expect: str = "valid"
    expected_tables: list[str] = field(default_factory=list)
    expected_columns: list[str] = field(default_factory=list)
    reason: str = ""


@dataclass
class RAGCase:
    id: str
    answer: str
    expected_citations: list[int] = field(default_factory=list)
    forbidden_claims: list[str] = field(default_factory=list)


def load_cases(path: str | Path = DEFAULT_CASES) -> tuple[list[SQLCase], list[RAGCase]]:
    payload = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
    sql_cases = [SQLCase(**item) for item in payload.get("sql_cases", [])]
    rag_cases = [RAGCase(**item) for item in payload.get("rag_cases", [])]
    return sql_cases, rag_cases


def evaluate_sql_case(catalog: SchemaCatalog, case: SQLCase, *, max_rows: int = 500) -> dict[str, Any]:
    try:
        guarded = catalog.validate_sql(case.sql, max_rows=max_rows)
    except SQLValidationError as error:
        if case.expect == "rejected":
            return {"id": case.id, "passed": True, "detail": f"rejected as expected: {error}"}
        return {"id": case.id, "passed": False, "detail": f"unexpected rejection: {error}"}
    if case.expect == "rejected":
        return {"id": case.id, "passed": False, "detail": "unsafe SQL was accepted"}
    missing_tables = sorted(set(case.expected_tables) - set(guarded.tables))
    actual_columns = {column.rsplit(".", 1)[-1] for column in guarded.columns}
    missing_columns = sorted(set(case.expected_columns) - actual_columns)
    passed = not missing_tables and not missing_columns and "LIMIT" in guarded.sql.upper()
    detail = "ok"
    if missing_tables or missing_columns:
        detail = f"missing tables={missing_tables} columns={missing_columns}"
    elif "LIMIT" not in guarded.sql.upper():
        detail = "row limit was not applied"
    return {"id": case.id, "passed": passed, "detail": detail}


def evaluate_rag_case(case: RAGCase) -> dict[str, Any]:
    cited = {int(number) for number in __import__("re").findall(r"\[(\d+)\]", case.answer)}
    missing = sorted(set(case.expected_citations) - cited)
    forbidden = [claim for claim in case.forbidden_claims if claim.lower() in case.answer.lower()]
    passed = not missing and not forbidden
    return {
        "id": case.id,
        "passed": passed,
        "detail": "ok" if passed else f"missing_citations={missing} forbidden_claims={forbidden}",
    }


def run_evaluation(
    catalog_path: str | Path = DEFAULT_CATALOG,
    cases_path: str | Path = DEFAULT_CASES,
) -> dict[str, Any]:
    catalog = SchemaCatalog.from_file(catalog_path)
    sql_cases, rag_cases = load_cases(cases_path)
    sql_results = [evaluate_sql_case(catalog, case) for case in sql_cases]
    rag_results = [evaluate_rag_case(case) for case in rag_cases]
    results = sql_results + rag_results
    passed = sum(1 for result in results if result["passed"])
    return {
        "total": len(results),
        "passed": passed,
        "failed": len(results) - passed,
        "pass_rate": round(passed / len(results), 4) if results else 0.0,
        "results": results,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run offline Nexus AI evaluations")
    parser.add_argument("--catalog", default=str(DEFAULT_CATALOG))
    parser.add_argument("--cases", default=str(DEFAULT_CASES))
    parser.add_argument("--json", default="")
    parser.add_argument("--min-pass-rate", type=float, default=1.0)
    args = parser.parse_args(argv)
    report = run_evaluation(args.catalog, args.cases)
    print(json.dumps(report, indent=2))
    if args.json:
        target = Path(args.json)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(report, indent=2), encoding="utf-8")
    return 0 if report["pass_rate"] >= args.min_pass_rate else 1


if __name__ == "__main__":
    raise SystemExit(main())

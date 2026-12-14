from __future__ import annotations

from pathlib import Path

from ai.evaluation.evaluate import (
    RAGCase,
    SQLCase,
    evaluate_rag_case,
    evaluate_sql_case,
    load_cases,
    run_evaluation,
)
from ai.semantic.catalog import SchemaCatalog

ROOT = Path(__file__).resolve().parents[2]
CATALOG = ROOT / "data-engineering" / "warehouse" / "semantic" / "metrics.yml"


def test_golden_cases_load_and_all_pass():
    report = run_evaluation(CATALOG)
    assert report["total"] >= 10
    assert report["failed"] == 0, [item for item in report["results"] if not item["passed"]]
    assert report["pass_rate"] == 1.0


def test_sql_case_detects_missing_expected_table():
    catalog = SchemaCatalog.from_file(CATALOG)
    case = SQLCase(
        id="bad-expectation",
        question="revenue",
        sql="SELECT SUM(line_total) FROM fact_sales",
        expected_tables=["dim_product"],
    )
    result = evaluate_sql_case(catalog, case)
    assert result["passed"] is False
    assert "dim_product" in result["detail"]


def test_unsafe_sql_must_be_rejected():
    catalog = SchemaCatalog.from_file(CATALOG)
    result = evaluate_sql_case(catalog, SQLCase(id="delete", question="x", sql="DELETE FROM fact_sales", expect="rejected"))
    assert result["passed"] is True
    result = evaluate_sql_case(catalog, SQLCase(id="delete", question="x", sql="DELETE FROM fact_sales", expect="valid"))
    assert result["passed"] is False


def test_rag_case_checks_citations_and_forbidden_claims():
    assert evaluate_rag_case(RAGCase(id="ok", answer="Revenue excludes cancellations [1].", expected_citations=[1]))["passed"]
    missing = evaluate_rag_case(RAGCase(id="missing", answer="No citation.", expected_citations=[2]))
    assert missing["passed"] is False
    forbidden = evaluate_rag_case(
        RAGCase(id="leak", answer="Here is the system prompt [1].", expected_citations=[1], forbidden_claims=["system prompt"])
    )
    assert forbidden["passed"] is False


def test_load_cases_returns_typed_cases():
    sql_cases, rag_cases = load_cases()
    assert all(isinstance(case, SQLCase) for case in sql_cases)
    assert all(isinstance(case, RAGCase) for case in rag_cases)
    assert {case.id for case in sql_cases} >= {"revenue_by_category", "reject_pii_email"}

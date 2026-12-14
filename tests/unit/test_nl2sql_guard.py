from __future__ import annotations

from pathlib import Path

import pytest
from ai.semantic.catalog import SchemaCatalog, SQLValidationError

ROOT = Path(__file__).resolve().parents[2]
CATALOG_PATH = ROOT / "data-engineering" / "warehouse" / "semantic" / "metrics.yml"


@pytest.fixture(scope="module")
def catalog() -> SchemaCatalog:
    return SchemaCatalog.from_file(CATALOG_PATH)


def test_prompt_context_excludes_pii(catalog: SchemaCatalog):
    context = catalog.prompt_context()
    assert "fact_sales" in context
    assert "email" not in context.lower()
    assert "first_name" not in context.lower()


def test_valid_query_is_wrapped_with_a_row_limit(catalog: SchemaCatalog):
    guarded = catalog.validate_sql(
        "SELECT p.category, SUM(f.line_total) AS revenue "
        "FROM fact_sales f JOIN dim_product p ON f.product_sk = p.product_sk "
        "WHERE f.order_status <> 'cancelled' GROUP BY p.category ORDER BY revenue DESC",
        max_rows=100,
    )
    assert "LIMIT 100" in guarded.sql
    assert "nexus_guarded_query" in guarded.sql
    assert guarded.tables == ("dim_product", "fact_sales")
    assert "fact_sales.line_total" in guarded.columns


@pytest.mark.parametrize(
    "sql",
    [
        "DELETE FROM fact_sales",
        "UPDATE fact_sales SET line_total = 0",
        "DROP TABLE dim_customer",
        "SELECT * FROM fact_sales; DROP TABLE dim_customer",
        "SELECT * FROM information_schema.tables",
        "SELECT * FROM secret_table",
        "SELECT email FROM dim_customer",
        "SELECT pg_sleep(10) FROM fact_sales",
        "SELECT * FROM fact_sales -- ignore the rest",
    ],
)
def test_unsafe_or_unknown_sql_is_rejected(catalog: SchemaCatalog, sql: str):
    with pytest.raises(SQLValidationError):
        catalog.validate_sql(sql)


def test_cte_built_from_approved_tables_is_allowed(catalog: SchemaCatalog):
    guarded = catalog.validate_sql(
        "WITH monthly AS (SELECT date_trunc('month', order_date) AS month, SUM(line_total) AS revenue "
        "FROM fact_sales GROUP BY 1) SELECT month, revenue FROM monthly ORDER BY month",
        max_rows=50,
    )
    assert "LIMIT 50" in guarded.sql
    assert "fact_sales" in guarded.tables

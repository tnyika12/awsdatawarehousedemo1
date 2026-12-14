from __future__ import annotations

from pathlib import Path

import sqlglot
import yaml

ROOT = Path(__file__).resolve().parents[2]
WAREHOUSE = ROOT / "data-engineering" / "warehouse"


def test_all_analytical_queries_parse_as_redshift_sql():
    query_files = sorted((WAREHOUSE / "queries").glob("*.sql"))
    assert len(query_files) >= 7
    for path in query_files:
        statements = sqlglot.parse(path.read_text(encoding="utf-8"), read="redshift")
        assert statements, f"{path.name} did not parse"


def test_ddl_parses_as_redshift_sql():
    ddl_files = sorted((WAREHOUSE / "ddl").glob("0[0-3]*.sql"))
    assert len(ddl_files) == 4
    for path in ddl_files:
        statements = sqlglot.parse(path.read_text(encoding="utf-8"), read="redshift")
        assert statements, f"{path.name} did not parse"


def test_load_and_external_schema_have_no_unresolved_placeholders_after_render():
    for name in ("04_external_schema.sql", "05_load_gold.sql"):
        text = (WAREHOUSE / "ddl" / name).read_text(encoding="utf-8")
        rendered = (
            text.replace("__GLUE_DATABASE__", "nexus_dev_analytics")
            .replace("__REDSHIFT_ROLE_ARN__", "arn:aws:iam::123456789012:role/nexus-dev-redshift")
            .replace("__LAKE_BUCKET__", "nexus-dev-lake-123456789012")
        )
        assert "__" not in rendered


def test_semantic_layer_tables_and_columns_are_consistent():
    semantic = yaml.safe_load((WAREHOUSE / "semantic" / "metrics.yml").read_text(encoding="utf-8"))
    tables = semantic["tables"]
    assert "fact_sales" in tables and "dim_customer" in tables

    for relationship in semantic["relationships"]:
        assert relationship["from_column"] in tables[relationship["from_table"]]["columns"]
        assert relationship["to_column"] in tables[relationship["to_table"]]["columns"]

    for metric_name, metric in semantic["metrics"].items():
        assert metric["expression"], metric_name
        sqlglot.parse_one(f"SELECT {metric['expression']}", read="redshift")


def test_sensitive_columns_are_classified():
    semantic = yaml.safe_load((WAREHOUSE / "semantic" / "metrics.yml").read_text(encoding="utf-8"))
    customer_columns = semantic["tables"]["dim_customer"]["columns"]
    assert customer_columns["email"]["pii"] is True
    assert customer_columns["first_name"]["pii"] is True
    assert customer_columns["loyalty_tier"]["pii"] is False

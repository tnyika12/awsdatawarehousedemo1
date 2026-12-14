from __future__ import annotations

import json
from pathlib import Path

import pytest
from common.scd import (
    SCD2Table,
    close_changed_rows_sql,
    create_dimension_ddl,
    insert_new_versions_sql,
    prepare_incoming_sql,
)

from dq_report import default_table, summarize
from run_pipeline import build_input
from upload_to_bronze import discover_files

CUSTOMER = SCD2Table(
    name="gold.dim_customer",
    natural_key="customer_id",
    attributes=("first_name", "last_name", "email", "loyalty_tier"),
    attribute_types=("STRING", "STRING", "STRING", "STRING"),
)


def test_scd2_ddl_contains_natural_key_history_and_iceberg_format():
    ddl = create_dimension_ddl(CUSTOMER)
    assert "customer_id STRING" in ddl
    assert "valid_from DATE" in ddl
    assert "is_current BOOLEAN" in ddl
    assert "USING iceberg" in ddl
    assert "bucket(16, customer_id)" in ddl


def test_scd2_sql_closes_changed_rows_and_guards_reinserts():
    close_sql = close_changed_rows_sql(CUSTOMER)
    assert "MERGE INTO gold.dim_customer" in close_sql
    assert "target.attribute_hash <> source.attribute_hash" in close_sql
    assert "target.is_current = false" in close_sql
    insert_sql = insert_new_versions_sql(CUSTOMER)
    assert "NOT EXISTS" in insert_sql
    assert "existing.valid_from = source.snapshot_date" in insert_sql
    assert "sha2(concat_ws('|', source.customer_id" in insert_sql
    prepared = prepare_incoming_sql(CUSTOMER)
    assert "row_number() OVER" in prepared
    assert "rn = 1" in prepared


def test_scd2_unknown_attribute_defaults_to_string():
    table = SCD2Table("dim", "id", ("name",))
    assert table.type_for("name") == "STRING"
    assert table.type_for("missing") == "STRING"
    assert "COALESCE(CAST(name AS STRING), '~')" in table.attribute_hash_expression


def test_build_pipeline_input_validates_entities_and_mode():
    payload = build_input(entities=["orders", "customers"], mode="replay", batch_id="batch-1")
    assert payload["entities"] == "orders,customers"
    assert payload["mode"] == "replay"
    with pytest.raises(ValueError, match="Unknown entities"):
        build_input(entities=["secrets"], mode="full", batch_id="x")
    with pytest.raises(ValueError, match="At least one entity"):
        build_input(entities=[], mode="full", batch_id="x")
    with pytest.raises(ValueError, match="mode"):
        build_input(entities=["orders"], mode="danger", batch_id="x")


def test_dq_summary_orders_latest_and_counts_failures():
    summary = summarize(
        [
            {"batch_id": "b1", "entity": "orders", "status": "PASSED"},
            {"batch_id": "b2", "entity": "customers", "status": "FAILED"},
        ]
    )
    assert summary["results"] == 2
    assert summary["failed"] == 1
    assert summary["latest"]["batch_id"] == "b2"
    assert default_table("staging") == "nexus-staging-dq-results"


def test_bronze_discovery_requires_data_and_includes_manifests(tmp_path):
    bronze = tmp_path / "bronze" / "oms" / "orders" / "ingest_date=2026-12-01"
    bronze.mkdir(parents=True)
    (bronze / "orders.csv").write_text("order_id\n1\n")
    (bronze / "_manifest.json").write_text(json.dumps({"object_key": "bronze/orders.csv"}))
    files = discover_files(tmp_path)
    assert files[-1].name == "_manifest.json"
    assert files[0].name == "orders.csv"
    with pytest.raises(FileNotFoundError):
        discover_files(tmp_path / "missing")


def test_warehouse_sql_is_present_and_uses_redshift_types():
    warehouse = Path(__file__).resolve().parents[2] / "data-engineering" / "warehouse"
    ddl = "\n".join(path.read_text() for path in sorted((warehouse / "ddl").glob("*.sql")))
    assert "CREATE TABLE" in ddl
    assert "fact_sales" in ddl
    assert "dim_customer" in ddl
    assert "DISTKEY" in ddl or "DISTSTYLE" in ddl
    queries = list((warehouse / "queries").glob("*.sql"))
    assert len(queries) >= 7
    for query in queries:
        text = query.read_text().upper()
        assert "SELECT" in text
        assert "DROP " not in text
        assert "DELETE " not in text

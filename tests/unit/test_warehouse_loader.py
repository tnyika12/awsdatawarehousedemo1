from __future__ import annotations

from init_warehouse import split_statements
from warehouse.redshift_loader import LoadConfig, copy_sql, load_all, load_statements

CONFIG = LoadConfig(
    workgroup="nexus-dev-wg",
    database="analytics",
    secret_arn="arn:aws:secretsmanager:us-east-1:123456789012:secret:nexus-dev-redshift-admin",
    gold_bucket="nexus-dev-lake-123456789012",
    iam_role_arn="arn:aws:iam::123456789012:role/nexus-dev-redshift",
    batch_id="batch-1",
)


class FakeDataApi:
    def __init__(self) -> None:
        self.statements: list[str] = []
        self.counter = 0

    def execute_statement(self, **kwargs):
        self.statements.append(kwargs["Sql"])
        self.counter += 1
        return {"Id": f"stmt-{self.counter}"}

    def describe_statement(self, Id: str):
        return {"Status": "FINISHED", "ResultRows": 10}

    def cancel_statement(self, Id: str):
        return {}


def test_copy_sql_uses_parquet_and_iam_role():
    sql = copy_sql("fact_sales", CONFIG)
    assert "COPY analytics.fact_sales" in sql
    assert "s3://nexus-dev-lake-123456789012/gold_exports/fact_sales/" in sql
    assert "FORMAT AS PARQUET" in sql
    assert CONFIG.iam_role_arn in sql


def test_load_statements_use_staging_and_atomic_swap():
    statements = dict(load_statements(CONFIG))
    assert set(statements) == {
        "dim_date",
        "dim_store",
        "dim_customer",
        "dim_product",
        "fact_sales",
        "fact_returns",
        "agg_revenue_daily",
        "agg_customer_segment",
    }
    sales = statements["fact_sales"]
    assert "CREATE TABLE IF NOT EXISTS staging.fact_sales" in sales
    assert "COPY staging.fact_sales" in sales
    assert "TRUNCATE TABLE analytics.fact_sales" in sales
    assert "INSERT INTO analytics.fact_sales SELECT * FROM staging.fact_sales" in sales
    assert "BEGIN;" in sales and "COMMIT;" in sales


def test_load_all_executes_every_table_and_reports():
    client = FakeDataApi()
    report = load_all(client, CONFIG)
    assert len(client.statements) == 8
    assert all(item["status"] == "FINISHED" for item in report["tables"].values())
    assert report["batch_id"] == "batch-1"


def test_split_statements_preserves_dollar_quoted_procedure():
    sql = """
CREATE TABLE x (id INT);
CREATE OR REPLACE PROCEDURE p() AS $$
BEGIN
  INSERT INTO x VALUES (1);
END;
$$ LANGUAGE plpgsql;
"""
    statements = split_statements(sql)
    assert len(statements) == 2
    assert "CREATE TABLE" in statements[0]
    assert "PROCEDURE" in statements[1]
    assert "INSERT INTO x" in statements[1]

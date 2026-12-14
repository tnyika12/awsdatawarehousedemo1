"""SCD Type 2 helpers for Iceberg dimensions.

The implementation uses two idempotent statements per snapshot:

1. Close current rows whose attribute hash changed.
2. Insert rows that are new or changed, guarded against re-inserting a version
   that already exists for the same natural key and snapshot date.

This makes reruns of the same snapshot safe, which is required by the pipeline's
retry and backfill semantics.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class SCD2Table:
    name: str
    natural_key: str
    attributes: tuple[str, ...]
    attribute_types: tuple[str, ...] = ()
    snapshot_column: str = "snapshot_date"

    def type_for(self, attribute: str) -> str:
        try:
            index = self.attributes.index(attribute)
        except ValueError:
            return "STRING"
        return self.attribute_types[index] if index < len(self.attribute_types) else "STRING"

    @property
    def attribute_hash_expression(self) -> str:
        parts = ", ".join(f"COALESCE(CAST({attribute} AS STRING), '~')" for attribute in self.attributes)
        return f"sha2(concat_ws('|', {parts}), 256)"


def create_dimension_ddl(table: SCD2Table, table_format: str = "iceberg") -> str:
    attribute_columns = ",\n  ".join(
        f"{attribute} {table.type_for(attribute)}" for attribute in table.attributes
    )
    return f"""
CREATE TABLE IF NOT EXISTS {table.name} (
  {table.natural_key} STRING,
  {table.natural_key}_sk STRING,
  {attribute_columns},
  valid_from DATE,
  valid_to DATE,
  is_current BOOLEAN,
  attribute_hash STRING,
  _batch_id STRING,
  _updated_at TIMESTAMP
)
USING {table_format}
PARTITIONED BY (bucket(16, {table.natural_key}))
"""


def close_changed_rows_sql(table: SCD2Table, incoming_view: str = "incoming_dim") -> str:
    return f"""
MERGE INTO {table.name} AS target
USING {incoming_view} AS source
ON target.{table.natural_key} = source.{table.natural_key}
   AND target.is_current = true
WHEN MATCHED AND target.attribute_hash <> source.attribute_hash THEN
  UPDATE SET target.valid_to = source.{table.snapshot_column},
             target.is_current = false,
             target._updated_at = current_timestamp()
"""


def insert_new_versions_sql(table: SCD2Table, incoming_view: str = "incoming_dim") -> str:
    attributes = ", ".join(table.attributes)
    return f"""
INSERT INTO {table.name}
SELECT
  source.{table.natural_key},
  sha2(concat_ws('|', source.{table.natural_key}, CAST(source.{table.snapshot_column} AS STRING)), 256) AS {table.natural_key}_sk,
  {attributes},
  source.{table.snapshot_column} AS valid_from,
  CAST(NULL AS DATE) AS valid_to,
  true AS is_current,
  source.attribute_hash,
  source._batch_id,
  current_timestamp() AS _updated_at
FROM {incoming_view} AS source
LEFT JOIN {table.name} AS current_row
  ON current_row.{table.natural_key} = source.{table.natural_key}
 AND current_row.is_current = true
WHERE current_row.{table.natural_key} IS NULL
  AND NOT EXISTS (
    SELECT 1 FROM {table.name} AS existing
    WHERE existing.{table.natural_key} = source.{table.natural_key}
      AND existing.valid_from = source.{table.snapshot_column}
  )
"""


def prepare_incoming_sql(table: SCD2Table, source_view: str = "silver_source") -> str:
    attributes = ", ".join(table.attributes)
    return f"""
CREATE OR REPLACE TEMP VIEW incoming_dim AS
SELECT * FROM (
  SELECT
    {table.natural_key},
    {attributes},
    {table.snapshot_column},
    {table.attribute_hash_expression} AS attribute_hash,
    _batch_id,
    row_number() OVER (
      PARTITION BY {table.natural_key}
      ORDER BY {table.snapshot_column} DESC, _processed_at DESC
    ) AS rn
  FROM {source_view}
  WHERE {table.natural_key} IS NOT NULL
) WHERE rn = 1
"""

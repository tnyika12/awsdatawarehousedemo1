"""Reusable, deterministic DataFrame cleaning functions."""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from typing import Any


def snake_case_columns(df: Any) -> Any:
    """Normalize column names to lower snake_case and remove surrounding spaces."""
    for column in df.columns:
        normalized = re.sub(r"(?<!^)(?=[A-Z])", "_", column.strip()).lower()
        normalized = re.sub(r"[^a-z0-9_]+", "_", normalized)
        normalized = re.sub(r"_+", "_", normalized).strip("_")
        if normalized != column:
            df = df.withColumnRenamed(column, normalized)
    return df


def add_ingestion_metadata(df: Any, batch_id: str, source_file_column: str = "_source_file") -> Any:
    """Attach lineage and batch metadata used by every downstream layer."""
    from pyspark.sql import functions as F

    return (
        df.withColumn(source_file_column, F.input_file_name())
        .withColumn("_batch_id", F.lit(batch_id))
        .withColumn("_ingested_at", F.current_timestamp())
        .withColumn("_processed_at", F.current_timestamp())
    )


def trim_strings(df: Any) -> Any:
    from pyspark.sql import functions as F

    for field in df.schema.fields:
        if field.dataType.simpleString() == "string":
            df = df.withColumn(field.name, F.trim(F.col(field.name)))
    return df


def cast_columns(df: Any, casts: Mapping[str, str]) -> Any:
    from pyspark.sql import functions as F

    for column, data_type in casts.items():
        if column in df.columns:
            df = df.withColumn(column, F.col(column).cast(data_type))
    return df


def deduplicate(df: Any, keys: Iterable[str], order_column: str = "_ingested_at") -> Any:
    """Keep the latest record per business key."""
    from pyspark.sql import Window
    from pyspark.sql import functions as F

    key_list = list(keys)
    ordering = F.col(order_column).desc() if order_column in df.columns else F.lit(1)
    window = Window.partitionBy(*[F.col(key) for key in key_list]).orderBy(ordering)
    return df.withColumn("_row_number", F.row_number().over(window)).filter(F.col("_row_number") == 1).drop("_row_number")


def split_valid_invalid(df: Any, required_columns: Iterable[str]) -> tuple[Any, Any]:
    """Split into valid and invalid rows, adding a readable failure reason."""
    from pyspark.sql import functions as F

    reason = F.concat_ws(
        "; ",
        *[
            F.when(F.col(column).isNull() | (F.trim(F.col(column).cast("string")) == ""), F.lit(f"{column} is required"))
            for column in required_columns
            if column in df.columns
        ],
    )
    invalid = df.filter(reason != "").withColumn("_dq_reason", reason)
    valid = df.filter(reason == "")
    return valid, invalid


def normalize_booleans(df: Any, columns: Iterable[str]) -> Any:
    from pyspark.sql import functions as F

    for column in columns:
        if column in df.columns:
            df = df.withColumn(
                column,
                F.when(F.lower(F.col(column).cast("string")).isin("true", "1", "yes"), F.lit(True))
                .when(F.lower(F.col(column).cast("string")).isin("false", "0", "no"), F.lit(False))
                .otherwise(F.lit(None).cast("boolean")),
            )
    return df


def event_date_column(df: Any, source_column: str, target_column: str = "event_date") -> Any:
    from pyspark.sql import functions as F

    return df.withColumn(target_column, F.to_date(F.col(source_column)))

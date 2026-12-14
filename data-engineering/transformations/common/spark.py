"""Spark/Glue session construction with Iceberg and Glue Catalog settings."""

from __future__ import annotations

from typing import Any


def get_glue_context(warehouse: str, catalog_name: str = "glue_catalog") -> tuple[Any, Any]:
    """Return a configured GlueContext and SparkSession.

    Imports are local so that pure transformation helpers remain importable in
    unit tests without PySpark installed.
    """
    from awsglue.context import GlueContext
    from pyspark.context import SparkContext

    spark_context = SparkContext.getOrCreate()
    glue_context = GlueContext(spark_context)
    spark = glue_context.spark_session
    spark.conf.set("spark.sql.session.timeZone", "UTC")
    spark.conf.set("spark.sql.sources.partitionOverwriteMode", "dynamic")
    spark.conf.set("spark.sql.extensions", "org.apache.iceberg.spark.extensions.IcebergSparkSessionExtensions")
    spark.conf.set(f"spark.sql.catalog.{catalog_name}", "org.apache.iceberg.spark.SparkCatalog")
    spark.conf.set(f"spark.sql.catalog.{catalog_name}.catalog-impl", "org.apache.iceberg.aws.glue.GlueCatalog")
    spark.conf.set(f"spark.sql.catalog.{catalog_name}.warehouse", warehouse)
    spark.conf.set(f"spark.sql.catalog.{catalog_name}.io-impl", "org.apache.iceberg.aws.s3.S3FileIO")
    spark.conf.set("spark.sql.catalog.glue_catalog.glue.skip-name-validation", "true")
    return glue_context, spark


def build_local_spark(app_name: str = "nexus-local") -> Any:
    """Create a local SparkSession for tests and local development."""
    from pyspark.sql import SparkSession

    return (
        SparkSession.builder.appName(app_name)
        .master("local[2]")
        .config("spark.sql.session.timeZone", "UTC")
        .config("spark.sql.shuffle.partitions", "4")
        .config("spark.ui.enabled", "false")
        .getOrCreate()
    )

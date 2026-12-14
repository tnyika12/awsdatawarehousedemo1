# ADR-0001: Medallion lakehouse with Parquet and Apache Iceberg

- **Status:** Accepted
- **Date:** 2026-12-14
- **Deciders:** Data Platform Architecture
- **Consulted:** Analytics Engineering, Security, Platform Operations

## Context

The platform must ingest heterogeneous batch and streaming data, preserve raw records for audit and replay, and expose trustworthy, high-performance analytical datasets to Redshift, QuickSight, and AI services. The organization has no existing lakehouse standard, and the team needs a design that is understandable to engineers without deep distributed-systems specialization.

Key forces:

- Raw source files must remain replayable for at least 12 months.
- Downstream consumers require ACID semantics, time travel, and schema evolution as business rules change.
- The design must work with the Glue Data Catalog so Redshift Spectrum, Athena, and Spark share one metastore.
- Operational cost must remain low in development while scaling to production volumes.

## Decision

Adopt a three-layer **Medallion architecture** on Amazon S3:

1. **Bronze** stores original files unchanged, partitioned by `source/entity/ingest_date`, with a sidecar `_manifest.json` containing checksum, source system, schema version, ingestion timestamp, record count, and an idempotency key. Bronze is write-once; corrections arrive as new files.
2. **Silver** stores cleansed, typed, deduplicated, and validated records as **Parquet**, partitioned by event date. Invalid records are routed to a `quarantine/` prefix with failure reasons rather than dropped.
3. **Gold** stores conformed dimensional models and aggregates as **Apache Iceberg** tables registered in the Glue Data Catalog. Iceberg provides ACID commits, snapshot isolation, time travel, hidden partitioning, and schema evolution for SCD2 dimensions and fact tables.

Iceberg tables use the Glue catalog, S3 storage, and periodic compaction/expiration maintenance jobs. Redshift accesses Gold either through `COPY` into native tables for low-latency BI or through Redshift Spectrum for ad hoc lake queries.

## Alternatives considered

| Alternative | Why not chosen |
| --- | --- |
| All-Parquet lake with no table format | No ACID commits, no reliable concurrent writes, weak schema evolution, and expensive SCD2 merges |
| Delta Lake on S3 | Viable, but Iceberg has stronger native integration with the Glue Data Catalog and Redshift Spectrum in this account/region |
| Apache Hudi | Powerful but operationally heavier for a small platform team; Iceberg's engine-neutral model is a better fit |
| All data in Redshift | High storage cost, limited replay/lineage, and vendor lock-in for raw history |
| Lake Formation governed tables only | Managed ACID is attractive but constrains engine choice and increases coupling to Lake Formation APIs |

## Consequences

**Positive**

- Raw history is immutable and replayable, simplifying incident recovery and audit.
- Silver and Gold can be rebuilt deterministically from Bronze.
- Iceberg enables SCD2 merges, snapshot queries, and safe schema evolution.
- One catalog serves Spark, Redshift Spectrum, Athena, and future engines.

**Negative / mitigations**

- Small-file accumulation requires scheduled compaction and snapshot expiration (implemented as a Glue maintenance job).
- Iceberg writes add commit overhead; micro-batches should target 128–512 MB files.
- Teams must understand three layers; naming conventions and data contracts are documented and enforced in CI.

## Compliance

- S3 buckets use SSE-KMS, versioning, Block Public Access, and TLS-only policies.
- Lake Formation governs table-level and column-level access.
- Lifecycle rules transition Silver/Gold to cheaper storage classes and expire temporary staging data.

## References

- [Apache Iceberg specification](https://iceberg.apache.org/spec/)
- [AWS Glue Data Catalog and Iceberg](https://docs.aws.amazon.com/glue/latest/dg/aws-glue-programming-etl-format-iceberg.html)
- [Redshift Spectrum and Iceberg](https://docs.aws.amazon.com/redshift/latest/dg/c-using-spectrum.html)

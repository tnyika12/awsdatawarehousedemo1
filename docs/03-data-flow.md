# 03 — Data Flow

- **Audience:** Data engineers, analytics engineers, reviewers
- **Scope:** End-to-end batch and streaming flows, layer contracts, lineage
- **Last reviewed:** 2026-12-14

![Medallion data flow](../architecture/diagrams/medallion.png)

## End-to-end batch flow

```text
Source extract
  → upload API (presigned PUT) or scheduled puller
  → s3://<lake>/bronze/<source>/<entity>/ingest_date=YYYY-MM-DD/<file>
  → S3 ObjectCreated event
  → ingestion Lambda: contract validation, checksum, manifest, DynamoDB ledger
  → Step Functions execution
      → Glue bronze_to_silver (PySpark)
      → Glue data_quality gate
      → Glue silver_to_gold (Iceberg MERGE / SCD2)
      → Lambda redshift_load (COPY into staging, MERGE into analytics)
      → Lambda refresh_ai_index (optional, on semantic changes)
      → SNS notification
  → QuickSight refresh / API cache invalidation
```

### 1. Landing

Files land under a deterministic prefix: `bronze/<source>/<entity>/ingest_date=YYYY-MM-DD/<source>_<entity>_<logical_date>_<checksum8>.csv`. The upload API validates content type, file size (≤ 500 MB), and the entity against an allow-list before issuing a presigned URL. Direct source drops use the same prefix convention.

### 2. Manifest and ledger

The ingestion Lambda writes a sidecar `_manifest.json` next to the object:

```json
{
  "manifest_version": "1.0",
  "source": "orders",
  "entity": "orders",
  "object_key": "bronze/orders/orders/ingest_date=2026-12-13/orders_2026-12-13_ab12cd34.csv",
  "checksum_sha256": "…",
  "size_bytes": 48213,
  "record_count": 1042,
  "schema_version": "1.3.0",
  "idempotency_key": "orders:2026-12-13:ab12cd34",
  "ingested_at": "2026-12-13T02:15:04Z",
  "ingested_by": "arn:aws:iam::…:role/nexus-dev-ingest-lambda"
}
```

The ledger item uses `idempotency_key` as its partition key with a conditional write. If the key exists and the prior execution succeeded, the Lambda returns success without starting a duplicate workflow.

### 3. Bronze → Silver

The Glue job reads only new objects from the execution's manifest list, applies the entity contract, and writes Parquet partitioned by `event_date`. Transformations are deterministic and documented per entity:

| Rule | Implementation |
| --- | --- |
| Type casting | Explicit schemas; malformed casts become null with a `_cast_error` flag |
| Deduplication | `ROW_NUMBER()` over business key ordered by `_ingested_at` descending |
| Missing values | Entity-specific defaults or nulls per policy; required fields route to quarantine |
| Validation | Contract rules (types, ranges, regex, referential checks) |
| Quarantine | Invalid rows written to `silver/_quarantine/<entity>/` with rule IDs and reasons |
| Metadata | `_source_file`, `_ingested_at`, `_processed_at`, `_batch_id`, `_record_hash` |

Silver is written in overwrite-by-partition mode for batch entities and merge mode for CDC/streaming entities, making reruns idempotent.

### 4. Data-quality gate

The quality job evaluates declarative rules from `data-engineering/validation/rules/<entity>.yml`:

| Dimension | Example rule | Severity |
| --- | --- | --- |
| Completeness | `customer_id` not null ≥ 99.5% | Critical |
| Uniqueness | `order_id` unique = 100% | Critical |
| Validity | `order_status` in accepted set | High |
| Consistency | `order_total` = sum of line totals ± 0.01 | High |
| Referential integrity | Every `customer_id` exists in `dim_customer` | High |
| Freshness | Max `event_date` within 2 days | Medium |
| Volume | Row count within 40% of 7-day average | Medium |

Critical failures stop the workflow before Gold promotion. High/medium failures publish metrics and alerts but allow promotion with a `quality_status` flag. Results are written to DynamoDB and emitted as CloudWatch metrics (`Nexus/DataQuality`).

### 5. Silver → Gold

Gold is modeled as a star schema in Iceberg. Dimensions use SCD Type 2 with `valid_from`, `valid_to`, `is_current`, and a deterministic surrogate key. Facts are insert-only with a `_batch_id` for replay and deduplication. Aggregates are rebuilt incrementally from facts.

```text
silver/orders_clean  ─┐
silver/customers_clean├─→ dim_customer (SCD2)
silver/products_clean ├─→ dim_product  (SCD2)
silver/stores_clean   ├─→ dim_store
                      ├─→ dim_date
silver/order_lines    └─→ fact_sales ─→ agg_revenue_daily
silver/returns        ──→ fact_returns ─→ agg_return_rate
```

### 6. Warehouse load

A Lambda (or Glue Python shell job for larger volumes) runs `COPY` from Gold Parquet into Redshift staging tables, then executes set-based `MERGE` statements into `analytics`. Loads are wrapped in transactions; a failed load rolls back and leaves the previous snapshot intact. Redshift `ANALYZE`/`VACUUM` are scheduled after large loads.

### 7. Serving

QuickSight datasets refresh on a schedule or EventBridge trigger. The FastAPI backend caches catalog metadata for five minutes and reads live results from Redshift for assistant queries. A semantic-layer change triggers a Knowledge Base sync and cache invalidation.

## Streaming flow

```text
Web/app event
  → Kinesis Data Stream (partition key: session_id)
  → Lambda consumer (batch size 100, bisect-on-error)
      → validate envelope
      → write NDJSON micro-batch to s3://<lake>/bronze/web_events/...
      → update ledger
  → EventBridge schedule (every 5 min) starts incremental Glue job
  → Silver web_events_clean (Parquet, 5-minute partitions)
  → Gold fact_web_session / agg_funnel
```

The consumer is idempotent: each event carries an `event_id`, and the Silver merge deduplicates on it. Poison records are sent to an SQS DLQ with the raw payload and error, while the batch continues via partial batch response.

## Lineage

Lineage is captured at three levels:

1. **Object level** — manifests record source file, checksum, and ingestion identity.
2. **Job level** — Glue job parameters include `batch_id`, input prefixes, and output table; job bookmarks prevent reprocessing.
3. **Column level** — Gold table documentation maps each column to its Silver source and transformation; a future OpenLineage emitter can publish to DataHub/Marquez.

Every record carries `_batch_id` and `_source_file`, so any Gold row can be traced back to a Bronze object and the Step Functions execution that produced it.

## Replay and backfill

Backfills are first-class operations. `scripts/backfill.py --entity orders --start 2025-01-01 --end 2025-12-31` re-registers the selected Bronze prefixes and starts a Step Functions execution with `mode=backfill`. The state machine processes partitions in date order with a concurrency cap, writes to a staging prefix, validates, and atomically swaps the affected partitions. Replays use the same code path as normal runs, so no special-case logic can drift.

## Data retention

| Layer | Retention | Mechanism |
| --- | --- | --- |
| Bronze | 400 days | S3 lifecycle to Glacier Instant Retrieval after 90 days |
| Silver | 2 years | Lifecycle to Intelligent-Tiering; partition deletion job |
| Gold | Indefinite for facts/dims | Iceberg snapshot expiration after 30 days; orphan file cleanup weekly |
| Redshift staging | 7 days | `TRUNCATE` after successful merge |
| AI audit | 400 days | DynamoDB TTL |
| CloudWatch logs | 30–90 days by environment | Log group retention |

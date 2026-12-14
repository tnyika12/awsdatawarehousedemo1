# 04 — Warehouse design

- **Audience:** Analytics engineers, data modelers, BI developers
- **Scope:** Gold dimensional model, Redshift physical design, SCD2, loading, access patterns
- **Last reviewed:** 2026-12-14

Nexus uses a **Kimball-style star schema** in Amazon Redshift Serverless for
low-latency BI and governed NL2SQL, while Apache Iceberg in S3 remains the
system of record for history and replay. The warehouse is a serving layer, not
the only copy of the data.

## Logical model

```text
                 dim_date
                    │
dim_customer ── fact_sales ── dim_product
                    │
                dim_store

                 fact_returns
                    │
        dim_customer, dim_product, dim_date
```

| Table | Grain | Primary key | Notes |
| --- | --- | --- | --- |
| `fact_sales` | One row per order line | `order_item_id` | Additive measures: quantity, discount, line total, gross margin |
| `fact_returns` | One row per returned line | `return_id` | Refund amount, returned quantity, reason |
| `dim_customer` | One row per customer version | `customer_sk` | SCD2 on loyalty tier, location, marketing opt-in |
| `dim_product` | One row per product version | `product_sk` | SCD2 on price, category, active status |
| `dim_store` | One row per store | `store_sk` | Region, type, square footage |
| `dim_date` | One row per calendar date | `date_sk` (YYYYMMDD) | Fiscal attributes can be added without changing facts |
| `agg_revenue_daily` | One row per date, channel, store | composite | Pre-aggregated for dashboards |
| `agg_customer_segment` | One row per customer and segment | composite | RFM-style segmentation inputs |

The DDL is in [`data-engineering/warehouse/ddl`](../data-engineering/warehouse/ddl).
`00_schemas.sql` creates `analytics`, `staging`, and `semantic`; `01`–`03` create
dimensions, facts, and aggregates; `04_external_schema.sql` registers the Gold
Iceberg tables through Spectrum; `05_load_gold.sql` is the reference staging
load used by the warehouse loader.

## Physical design

| Decision | Implementation | Rationale |
| --- | --- | --- |
| Distribution | `DISTSTYLE AUTO` on all tables | Redshift Serverless chooses `ALL`/`EVEN`/`KEY` from workload; avoids premature tuning |
| Sort keys | `customer_id, valid_from`; `product_id, valid_from`; `order_date` on facts | Matches SCD2 lookups and time-range scans |
| Encoding | `zstd` for strings, `az64` for dates/integers/decimals | Strong compression with low CPU overhead |
| Surrogate keys | SHA-256 of natural key + snapshot date | Stable, deterministic, safe for idempotent reruns |
| SCD2 | `valid_from`, `valid_to`, `is_current`, `attribute_hash` | Full history, current-row lookup, change detection |
| Late-arriving facts | `customer_sk` resolved through the version valid at order time | Avoids attributing revenue to a future customer version |
| External tables | Redshift Spectrum over Gold Iceberg | Query lake history without duplicating it |

The physical design is intentionally conservative: `DISTSTYLE AUTO` and
`ENCODE AUTO` would also be valid, but explicit encodings make review and
cost reasoning easier. A production workload should validate sort keys with
`SVL_QUERY_SUMMARY` and adjust after representative queries exist.

## SCD Type 2

The Glue job builds an `incoming_dim` view with one row per natural key, the
latest snapshot, and a SHA-256 hash over the tracked attributes. It then:

1. **Closes changed current rows** with an Iceberg `MERGE`: sets `valid_to` to
   the snapshot date and `is_current = false`.
2. **Inserts new or changed versions** with a new surrogate key, `valid_from =
   snapshot_date`, `valid_to = NULL`, and `is_current = true`.
3. **Guards reruns** with `NOT EXISTS` on natural key + `valid_from`, so a
   retried batch does not create duplicate versions.

The SQL builders live in [`common/scd.py`](../data-engineering/transformations/common/scd.py)
and are unit-tested for DDL shape, hash expressions, merge predicates, and
idempotency guards. The Redshift dimension tables are rebuilt from the Gold
exports, which include all versions, so warehouse history matches the lake.

## Load path

```text
Bronze S3 → Glue BronzeToSilver → Glue DataQuality → Glue SilverToGold
   → Parquet exports under gold_exports/<table>/
   → Glue WarehouseLoad (Redshift Data API, staging + atomic swap)
   → ANALYZE → QuickSight / FastAPI / NL2SQL
```

`WarehouseLoad` is a Step Functions state after `SilverToGold`. It reads the
Redshift admin secret ARN from Terraform, calls `ExecuteStatement` through the
Data API, and polls until completion. No database password is placed in Glue
job arguments or Spark configuration.

Each table load is a transaction: create a staging clone, truncate it, `COPY`
the Parquet export, truncate the analytics table, insert from staging, commit,
then `ANALYZE`. Readers see the old snapshot or the new snapshot, never a
partially loaded table. The full-refresh pattern is appropriate because Gold
exports are complete snapshots; a high-volume production variant would use
merge/upsert and change data capture.

## Query patterns

The seven reviewed queries in [`data-engineering/warehouse/queries`](../data-engineering/warehouse/queries)
cover revenue trend, category performance, regional comparison, customer
cohorts, returns, margin, and daily active customers. The semantic layer in
[`semantic/metrics.yml`](../data-engineering/warehouse/semantic/metrics.yml)
adds descriptions, synonyms, PII flags, relationships, and metric expressions
for the AI assistant.

Typical query:

```sql
SELECT d.month_name,
       SUM(f.line_total) AS revenue
FROM analytics.fact_sales f
JOIN analytics.dim_date d ON f.date_sk = d.date_sk
WHERE f.order_status <> 'cancelled'
  AND d.year = 2026
GROUP BY d.month, d.month_name
ORDER BY d.month;
```

## Security and governance

- Analysts query through the application or QuickSight; they do not receive
  database passwords.
- The AI executor uses a read-only Redshift user and role. The NL2SQL guard
  rejects PII columns, DDL/DML, system catalogs, and multiple statements before
  the query reaches Redshift.
- Lake Formation grants and Redshift row-level/column-level policies are
  parameterized in Terraform; PII columns are tagged in the semantic layer and
  excluded from model prompts.
- `05_load_gold.sql` and the loader use the Redshift IAM role for `COPY`; the
  role can read only the lake and artifacts buckets.
- Query results are row-limited by the API and by the guarded SQL wrapper.

## Performance and cost

Redshift Serverless is configured with a small base capacity in development and
auto-stops when idle. The warehouse loader runs `ANALYZE` after each table and
uses Parquet to minimize COPY time. Dashboards read pre-aggregated tables where
possible. The platform does not use provisioned clusters, reserved nodes, or
NAT gateways in development; those choices keep the portfolio environment
inexpensive to run and easy to tear down.

## Known limitations

- Warehouse loading is full-refresh, not incremental merge; at high volume,
  replace with a merge strategy and a change-data feed.
- `DISTSTYLE AUTO` is a starting point, not a substitute for workload testing.
- The synthetic dataset does not exercise concurrency or skew at production
  scale; load tests are documented in the testing guide.
- QuickSight datasets and row-level security policies are described in
  Terraform/docs but are not deployed in the public demo.

# Data Engineering

This directory contains ingestion, transformation, validation, orchestration, and warehouse code. Python code targets 3.11 and is packaged for AWS Glue (PySpark) or Lambda (boto3) as appropriate.

## Layout

| Path | Contents |
| --- | --- |
| `ingestion/` | Lambda handlers, Kinesis producer, REST API pullers, source contracts, manifest utilities |
| `transformations/` | Glue PySpark jobs for Bronze→Silver and Silver→Gold, plus Iceberg maintenance |
| `validation/` | Data-quality engine, rule loader, rule YAML per entity, report writers |
| `orchestration/` | Step Functions ASL definitions, EventBridge schedules, SQS DLQ configuration |
| `warehouse/` | Redshift DDL, SCD2 procedures, `COPY`/`MERGE` SQL, analytical queries |

## Engineering standards

- Pure transformation logic lives in importable modules; Glue entry points are thin wrappers so logic can be unit-tested without Spark.
- Every job accepts `--batch_id`, `--env`, and explicit input/output prefixes; no hard-coded bucket names.
- Writes are idempotent: overwrite-by-partition for batch, deterministic merge for CDC.
- Errors are classified as retryable or terminal; terminal errors include the offending record and rule ID.
- Logging is structured JSON with `batch_id`, `entity`, `stage`, and `duration_ms` fields.

## Local development

```bash
make venv
make seed                 # generate synthetic data under data/generated
pytest data-engineering    # unit tests
```

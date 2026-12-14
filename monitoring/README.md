# Monitoring and Observability

Monitoring is defined as code alongside the infrastructure it observes. This directory holds CloudWatch dashboard bodies, metric math definitions, alarm specifications, and log metric filters that are deployed by the `cloudwatch` Terraform module.

## Signals

| Domain | Metrics | Source | Alarm |
| --- | --- | --- | --- |
| Ingestion | Files received, validation failures, duplicate idempotency keys | Lambda custom metrics | Failure rate > 2% for 10 min |
| Pipelines | Executions started/succeeded/failed, duration, retries | Step Functions | Any failed execution |
| Glue | Job success, DPU-seconds, skew, shuffle spill | Glue metrics | Job failure or runtime > 2× baseline |
| Data quality | Rules passed/failed by severity, quarantined rows | Custom `Nexus/DataQuality` | Critical failure > 0 |
| Redshift | Query duration p95, queue time, RPU usage, aborted queries | Redshift Serverless | p95 > 30 s or aborted > 5 |
| API | Request rate, 4xx/5xx, p95 latency | FastAPI + ALB/API Gateway | 5xx > 1% for 5 min |
| AI | Bedrock latency, input/output tokens, guardrail interventions | Custom `Nexus/AI` | Token spend > daily budget |
| Cost | Estimated charges, Bedrock spend, RPU hours | AWS Budgets + Cost Explorer | 80% and 100% of budget |

## Dashboards

- `nexus-<env>-platform` — pipeline health, data quality, warehouse performance, API and AI latency.
- `nexus-<env>-cost` — daily spend by service, Bedrock tokens, Redshift RPU hours.

Dashboard JSON is generated from templates with environment substitutions to avoid drift between environments.

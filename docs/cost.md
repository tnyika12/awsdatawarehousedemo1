# Cost model and optimization

- **Audience:** Finance, platform engineers, reviewers
- **Scope:** Development baseline, unit economics, controls, production sizing
- **Last reviewed:** 2026-12-14

Nexus is designed to be inexpensive when idle and to scale only when work
arrives. The development profile is deliberately small; production sizing is
parameterized and requires approval. Figures below are planning estimates, not
billing guarantees; use AWS Pricing Calculator and Cost Explorer for a real
quote.

## Development baseline (monthly, USD)

| Service | Configuration | Estimated cost |
| --- | --- | --- |
| S3 | < 10 GB lake + artifacts, lifecycle to Intelligent-Tiering | $1–3 |
| KMS | 8 customer-managed keys, low request volume | $8–12 |
| Redshift Serverless | 8 RPU base, auto-stop 60 min, light queries | $0–40 |
| Glue | 5 jobs, G.1X × 2 workers, a few runs/day | $5–25 |
| Lambda | Ingestion, low invocations | < $1 |
| Step Functions | Standard executions, low volume | < $1 |
| SQS/DynamoDB | On-demand, small payloads | $1–5 |
| OpenSearch Serverless | 2 OCUs minimum (vector collection) | $350+ |
| Bedrock | A few hundred thousand tokens/month | $5–30 |
| CloudWatch | Logs 30-day retention, dashboards, alarms | $5–15 |
| NAT Gateway | Disabled by default | $0 |
| **Total excluding OpenSearch** | | **~$25–130** |
| **Total including OpenSearch** | | **~$375–480** |

OpenSearch Serverless is the dominant fixed cost because it bills a minimum of
2 OCUs (one indexing, one search) even when idle. For a portfolio/demo
environment, options are:

1. Keep the collection but delete it when not demonstrating RAG; recreate with
   Terraform in minutes.
2. Use the local embedding/cosine fallback in `ai/embeddings/titan.py` for
   offline demos.
3. In a real organization, negotiate a committed-use discount or use a
   provisioned OpenSearch domain with smaller baseline cost at low scale.

The repository does not deploy anything automatically, so no cost is incurred
until an operator applies Terraform.

## Unit economics

| Driver | Unit | Control |
| --- | --- | --- |
| Redshift | RPU-hours | Base capacity 8, max 64, auto-stop, query row limits, pre-aggregates |
| Glue | DPU-hours | G.1X × 2 workers, job timeouts, partition pruning, bookmarks |
| Bedrock | Input/output tokens | Prompt size cap, max output tokens, temperature 0, result summaries only |
| OpenSearch | OCU-hours | Delete when idle, batch ingestion, small vector index |
| S3 | GB-month + requests | Lifecycle to Intelligent-Tiering, expire staging, Parquet compression |
| CloudWatch | GB ingested + storage | 30-day retention, structured logs, no debug in prod |
| NAT | GB processed + hours | Disabled; gateway/interface endpoints |
| SageMaker | Instance-hours | On-demand training, small instances, batch transform |

## Implemented controls

- Redshift Serverless `base_capacity = 8`, `max_capacity = 64` in dev, with
  `auto_stop_idle_seconds` configured by the module.
- Monthly AWS Budget with 80% and 100% notifications; `monthly_budget_usd = 150`
  in dev.
- S3 lifecycle rules for Bronze/Silver/Gold and log expiration.
- CloudWatch log retention 30 days in dev; no infinite retention.
- No NAT Gateway in dev; VPC endpoints for AWS services.
- Lambda/Glue timeouts and retries prevent runaway jobs.
- Bedrock max tokens, prompt cap, result row cap, and AI token metrics.
- SageMaker training uses small on-demand instances and short max runtime.
- `make destroy ENV=dev CONFIRM=yes` for teardown (prod blocked).

## Production sizing guidance

| Component | Starting point | Scale trigger |
| --- | --- | --- |
| Redshift base capacity | 32 RPU | Queue time or p95 > target at base |
| Redshift max capacity | 128 RPU | Sustained concurrency |
| Glue workers | 4–10 G.1X | Runtime > SLA or shuffle spill |
| OpenSearch | 2–4 OCUs | Index size/query latency |
| Bedrock | Sonnet for SQL, smaller model for summaries | Cost per answer |
| SageMaker | ml.m5.xlarge training, batch transform | Model size/latency |

## Monitoring spend

The `nexus-<env>-cost` dashboard (or Cost Explorer saved view) tracks daily spend
by service, Bedrock tokens, Redshift RPU-hours, Glue DPU-hours, and data transfer.
Budget alerts go to the SNS topic. Review the top three cost drivers weekly in
development and monthly in production.

## Cost anti-patterns to avoid

- Leaving OpenSearch Serverless running for a demo with no RAG traffic.
- Provisioning a NAT Gateway for S3/DynamoDB traffic that has a gateway endpoint.
- Running full-table scans on fact tables without date predicates.
- Logging full prompts/responses at DEBUG in production.
- Using provisioned Redshift for intermittent development workloads.
- Re-training SageMaker models on every pipeline run instead of on a schedule.

## Approval

Development apply is allowed after plan review. Staging and production require a
GitHub Environment approval and an explicit budget owner. No production
deployment is performed by this repository without that approval.

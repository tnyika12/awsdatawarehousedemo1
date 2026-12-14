# 02 — Architecture

- **Audience:** Solution architects, platform and data engineers
- **Scope:** Service selection, system planes, integration patterns, trade-offs
- **Last reviewed:** 2026-12-14

![Platform architecture](../architecture/diagrams/architecture.png)

## Architectural style

Nexus is an **event-driven lakehouse with a relational serving layer**. Durable data lives in S3 as Parquet and Iceberg; compute is ephemeral and independently scalable; Redshift Serverless provides a high-concurrency SQL surface for BI and AI. Services communicate through events (S3 notifications, EventBridge) and explicit workflow state (Step Functions), not through shared databases.

The platform is organized into six planes. Each plane has a single responsibility and a narrow interface to the next.

| Plane | Responsibility | Core services | Interface |
| --- | --- | --- | --- |
| Ingestion | Acquire and preserve source data | S3, Lambda, Kinesis, API Gateway | Bronze objects + manifests |
| Processing | Clean, validate, conform, model | Glue, Step Functions, SQS | Silver Parquet, Gold Iceberg |
| Warehouse | Serve low-latency SQL | Redshift Serverless, Spectrum | `analytics` schema |
| AI | Understand, generate, retrieve, predict | Bedrock, Knowledge Bases, OpenSearch Serverless, SageMaker | Assistant API, forecasts |
| Application | Authenticate and present | Cognito, FastAPI, React | HTTPS API |
| Governance | Protect, observe, audit | IAM, KMS, Lake Formation, CloudTrail, CloudWatch | Policies, logs, metrics |

## Service selection rationale

| Capability | Service | Why this service | Alternatives rejected |
| --- | --- | --- | --- |
| Durable lake storage | Amazon S3 | Virtually unlimited, cheap, integrates with every analytical engine, supports event notifications and lifecycle policies | EFS/EBS (not analytical), HDFS (operational burden) |
| Table format | Apache Iceberg on Glue Catalog | ACID, time travel, schema evolution, engine neutrality | Delta/Hudi (see ADR-0001) |
| Batch ETL | AWS Glue (PySpark) | Serverless Spark, native Glue Catalog and Lake Formation integration, job bookmarks | EMR (idle cost), Lambda (15-minute limit) |
| Lightweight ingestion | AWS Lambda | Event-driven, no servers, native S3/EventBridge triggers | Fargate (overkill for file validation) |
| Streaming | Amazon Kinesis Data Streams | Managed, ordered per partition, replay window, Lambda/KDF consumers | MSK (operational overhead) |
| Orchestration | AWS Step Functions | Visual state machine, retries, catch, parallel/map, native service integrations | Airflow/MWAA (cost, operations) |
| Scheduling and routing | Amazon EventBridge | Cron and pattern rules, schema registry, cross-service routing | Cron on EC2 (fragile) |
| Decoupling and DLQ | Amazon SQS | Durable buffers, redrive, visibility timeout | SNS-only (no buffering) |
| Serving warehouse | Redshift Serverless | Columnar MPP, PostgreSQL-compatible, Spectrum, IAM auth, QMR | Athena (latency), provisioned Redshift (idle cost) |
| BI | Amazon QuickSight | Native Redshift/Iceberg connectivity, row-level security, embedded analytics | Tableau/Power BI (external licensing) |
| Generation | Amazon Bedrock | Managed foundation models, Guardrails, private VPC endpoints, no data retention by default | Direct third-party APIs (data egress, keys) |
| RAG | Bedrock Knowledge Bases + OpenSearch Serverless | Managed chunking, embeddings, hybrid retrieval, citations | Self-managed vector DB (operations) |
| ML | Amazon SageMaker | Managed training, registry, batch transform, pipelines | Local sklearn only (no production path) |
| Identity | Amazon Cognito | Managed OIDC/OAuth2, groups, MFA, hosted UI | Custom auth (security risk) |
| Secrets | AWS Secrets Manager | Rotation, KMS encryption, fine-grained access | Parameter Store plaintext (weaker rotation) |
| Governance | Lake Formation | Central grants, column/row filtering, audit integration | Bucket policies only (no fine-grained control) |

## Key integration patterns

**Idempotent ingestion.** Every object carries an idempotency key derived from source, entity, logical date, and content checksum. Lambda writes a conditional item to the DynamoDB ingestion ledger; duplicate deliveries return the original execution ARN instead of starting a second workflow.

**Workflow with compensation.** Step Functions runs Bronze validation → Silver transform → quality gate → Gold build → warehouse load → index refresh. Each task has retries with exponential backoff; terminal failures route to an SQS DLQ and publish a CloudWatch metric. The state machine is idempotent at every step, so a retried execution overwrites the same partition rather than duplicating rows.

**Schema contracts.** Each source entity has a versioned JSON Schema in `data-engineering/ingestion/contracts/`. The ingestion Lambda rejects incompatible payloads before they reach Silver; compatible additions are handled by Iceberg schema evolution.

**Semantic layer.** The AI and BI layers consume a curated YAML catalog of tables, columns, metrics, synonyms, and joins. The catalog is generated from the Glue Data Catalog plus human-authored descriptions, validated in CI, and used to constrain NL2SQL.

**Read/write separation.** The AI executor uses a Redshift role that can only `SELECT` from `analytics` and `semantic`. Pipeline roles can write to staging schemas but cannot read PII columns. Human analysts use Lake Formation-filtered views.

## Environments

| Environment | Purpose | Redshift | Data | Approval |
| --- | --- | --- | --- | --- |
| `dev` | Feature development, integration tests | 8 RPU base, auto-stop 60 min | Synthetic, 10% sample | Automatic on merge |
| `staging` | Release candidate, performance tests | 32 RPU base, auto-stop 120 min | Synthetic, full volume | Automatic after CI |
| `prod` | Business workloads | Parameterized (32–128 RPU) | Real or approved data | Manual GitHub Environment approval |

Each environment has isolated VPCs, KMS keys, buckets, Cognito pools, and Terraform state. Cross-environment access is prohibited by SCPs and IAM boundaries in a real organization; this repository documents the policy and provides the Terraform hooks.

## Failure domains

| Failure | Detection | Recovery |
| --- | --- | --- |
| Malformed source file | Lambda validation, CloudWatch error metric | Reject to `bronze/rejected/`, notify source owner, keep original |
| Glue job failure | Step Functions catch, Glue metrics | Retry twice with backoff, then DLQ and page |
| Data-quality breach | Quality gate metric | Stop promotion, quarantine partition, alert data owner |
| Redshift unavailable | Health check, API 5xx | Queue queries, return retry-after, fail over to Athena/Spectrum read path |
| Bedrock throttling | SDK retry, CloudWatch | Exponential backoff, fall back to smaller model, return degraded answer |
| OpenSearch unavailable | Knowledge Base sync error | Serve cached glossary; disable RAG citations, keep NL2SQL available |

## Non-functional targets

| Attribute | Target |
| --- | --- |
| Availability (application) | 99.9% monthly |
| Gold freshness (batch) | ≤ 60 minutes after Bronze arrival |
| Gold freshness (streaming) | ≤ 15 minutes |
| NL2SQL p95 latency | ≤ 12 seconds excluding warehouse queue |
| Recovery point objective (lake) | 0 for Bronze (versioned, replicated); 15 minutes for Gold |
| Recovery time objective | 4 hours for full environment rebuild from Terraform |
| Encryption | TLS 1.2+ in transit; SSE-KMS at rest for all stores |

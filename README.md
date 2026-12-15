# AWS DATA WAREHOUSE DEMO 1

**An enterprise-grade, AI-native data warehouse on AWS — Medallion lakehouse, Redshift Serverless, and a governed natural-language analytics assistant.**

[![Terraform](https://img.shields.io/badge/IaC-Terraform%201.6%2B-7B42BC?logo=terraform)](infrastructure/terraform)
[![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python)](data-engineering)
[![React](https://img.shields.io/badge/React-18-61DAFB?logo=react)](application/frontend)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

Nexus is a reference implementation of a modern AWS data platform. It ingests batch and streaming data into a governed S3 lakehouse, refines it through **Bronze → Silver → Gold** layers with Apache Iceberg, models it as a star schema in **Amazon Redshift Serverless**, and exposes the warehouse through a secure **FastAPI + React** application with a **Bedrock-powered natural-language-to-SQL assistant**, RAG over business documentation, and **SageMaker** forecasting and anomaly detection.

The project is deliberately built as production-shaped engineering — not a toy demo. Every component is modular, tested, documented, and provisioned with Terraform.

---

## Table of contents

- [Business context](#business-context)
- [Architecture](#architecture)
- [Core capabilities](#core-capabilities)
- [Data layers](#data-layers)
- [AI assistant](#ai-assistant)
- [Repository layout](#repository-layout)
- [Technology stack](#technology-stack)
- [Quick start](#quick-start)
- [Configuration](#configuration)
- [Testing](#testing)
- [Security](#security)
- [Cost](#cost)
- [Documentation](#documentation)
- [Delivery roadmap](#delivery-roadmap)
- [License](#license)

---

## Business context

A mid-sized omnichannel retailer operates order management, e-commerce, marketing, and customer-support systems that produce data in incompatible formats. Analysts spend days reconciling extracts in spreadsheets, business users cannot self-serve trustworthy metrics, and leadership has no reliable way to forecast revenue or detect emerging anomalies.

Nexus solves this by providing:

| Problem | Nexus response |
| --- | --- |
| Fragmented batch and streaming sources | Event-driven ingestion with schema contracts, checksums, and replayable Bronze history |
| Untrusted, duplicated data | Automated Silver cleansing, quarantine, and declarative data-quality rules |
| Slow, inconsistent reporting | Governed Gold star schema with SCD Type 2 history and Redshift Serverless |
| Analysts as a bottleneck | Natural-language analytics with generated SQL, charts, and narratives |
| Uncontrolled AI risk | Read-only execution role, AST-level SQL validation, prompt-injection defenses, and full audit trail |
| Reactive planning | SageMaker revenue forecasts and anomaly detection surfaced in the dashboard |

The included **synthetic retail dataset** (customers, products, stores, orders, payments, returns, web events) makes the platform reproducible without exposing real customer data.

## Architecture

![Nexus platform architecture](architecture/diagrams/architecture.png)

The platform is organized into six planes:

1. **Ingestion** — presigned uploads and Kinesis producers land immutable records in Bronze; S3 events and EventBridge schedules start Step Functions workflows.
2. **Processing** — Glue PySpark jobs cleanse, deduplicate, validate, and conform data into Silver Parquet and Gold Iceberg tables registered in the Glue Data Catalog.
3. **Warehouse** — Redshift Serverless hosts the star schema and serves QuickSight and the application; Redshift Spectrum can query Gold Iceberg tables directly.
4. **AI** — Bedrock provides generation and embeddings; Bedrock Knowledge Bases with OpenSearch Serverless provide RAG; SageMaker trains and serves forecasting, segmentation, and anomaly models.
5. **Application** — Cognito-authenticated React dashboard and FastAPI backend, with presigned uploads, pipeline monitoring, and the analytics assistant.
6. **Governance** — KMS encryption, Lake Formation grants, least-privilege IAM, CloudTrail, CloudWatch dashboards, and Secrets Manager.

Detailed views: [platform architecture](architecture/diagrams/architecture.png) · [Medallion flow](architecture/diagrams/medallion.png) · [AI assistant](architecture/diagrams/ai-assistant.png) · [CI/CD](architecture/diagrams/cicd.png)

## Core capabilities

- **Multi-source ingestion** — CSV, JSON, NDJSON, REST API pulls, relational extracts, and Kinesis streaming, each with an ingestion manifest and idempotency key.
- **Medallion lakehouse** — immutable Bronze, validated Silver Parquet, and Gold Iceberg star schema with schema evolution.
- **Declarative data quality** — YAML rule sets (not-null, uniqueness, accepted values, referential integrity, freshness, volume) executed in Glue with quarantine routing and metrics.
- **Dimensional warehouse** — `fact_sales`, `fact_returns`, `dim_customer` (SCD2), `dim_product` (SCD2), `dim_store`, `dim_date`, and pre-aggregated marts in Redshift.
- **Orchestration** — Step Functions state machines with retries, exponential backoff, catch blocks, SQS dead-letter queues, and EventBridge schedules.
- **Governed NL2SQL** — schema-aware prompting, `sqlglot` AST validation, allow-listed relations, read-only credentials, row limits, statement timeouts, and result narratives.
- **RAG** — Bedrock Knowledge Base over metric definitions, business glossary, and operating policies, with citations returned to the user.
- **ML** — reproducible SageMaker training scripts for revenue forecasting (gradient boosting / linear baselines), customer segmentation (KMeans), and anomaly detection (Isolation Forest), with evaluation metrics and batch inference.
- **Observability** — CloudWatch dashboards for pipeline health, data quality, Redshift performance, API latency, Bedrock token usage, and estimated spend.
- **CI/CD** — GitHub Actions definitions for lint, tests, Terraform validation, security scanning, frontend builds, and OIDC deployments with manual approval. The definitions live in [`docs/ci-workflows/`](docs/ci-workflows/README.md) until a credential with workflow permission activates them under `.github/workflows/`.

## Data layers

| Layer | Storage | Format | Responsibility | Example datasets |
| --- | --- | --- | --- | --- |
| **Bronze** | `s3://<lake>/bronze/<source>/<entity>/` | Original CSV/JSON/NDJSON + `_manifest.json` | Immutable landing zone, replay, lineage, ingestion metadata | `orders/`, `customers/`, `web_events/` |
| **Silver** | `s3://<lake>/silver/<entity>/` | Parquet, partitioned | Typed, deduplicated, validated, conformed records; invalid rows quarantined | `orders_clean/`, `customers_clean/` |
| **Gold** | `s3://<lake>/gold/<domain>/<table>/` | Apache Iceberg | Dimensional model, SCD2 history, aggregates for BI and AI | `dim_customer/`, `fact_sales/`, `agg_revenue_daily/` |
| **Warehouse** | Redshift Serverless | Native tables + external schema | Low-latency BI, NL2SQL execution, QuickSight datasets | `analytics.fact_sales` |

![Medallion data flow](architecture/diagrams/medallion.png)

Every layer is encrypted with a dedicated KMS key, registered in Lake Formation, and queryable through the Glue Data Catalog. S3 lifecycle rules transition Silver and Gold to Intelligent-Tiering and expire raw staging data on a defined schedule.

## AI assistant

![AI assistant architecture](architecture/diagrams/ai-assistant.png)

The assistant answers questions such as *"What was total revenue last quarter?"* or *"Which regions have declining sales?"* through a guarded pipeline:

```text
question
  → intent + scope classification (Bedrock)
  → schema retrieval (Glue Data Catalog + curated semantic layer)
  → RAG context (Bedrock Knowledge Base / OpenSearch Serverless)
  → SQL generation (Bedrock, structured prompt + few-shot examples)
  → AST validation (sqlglot: single SELECT, allow-listed tables/columns, no DDL/DML)
  → EXPLAIN dry run + row limit + statement timeout (Redshift, read-only role)
  → execution and result profiling
  → narrative summary + Vega-Lite chart specification (Bedrock)
  → audit record (DynamoDB: user, prompt, SQL, latency, tokens, row count)
```

The LLM never receives credentials and never executes SQL directly. See [ADR-0003](architecture/adr/0003-nl2sql-safety.md) for the threat model and control mapping.

## Repository layout

```text
awsdatawarehousedemo1/
├── architecture/              # Diagrams and architecture decision records
│   ├── adr/
│   └── diagrams/
├── infrastructure/
│   └── terraform/
│       ├── modules/           # Reusable modules (network, lake, redshift, glue, AI, ...)
│       ├── environments/      # dev / staging / prod root modules
│       └── bootstrap/         # Remote state bucket + lock table
├── data-engineering/
│   ├── ingestion/             # Lambda handlers, Kinesis producer, API pullers
│   ├── transformations/       # Glue PySpark Bronze→Silver→Gold jobs
│   ├── validation/            # Data-quality engine and rule definitions
│   ├── orchestration/         # Step Functions ASL and EventBridge rules
│   └── warehouse/             # Redshift DDL, SCD procedures, analytical queries
├── ai/
│   ├── nl2sql/                # Schema retrieval, prompting, SQL guard, execution
│   ├── rag/                   # Knowledge-base ingestion and retrieval
│   └── embeddings/            # Embedding generation utilities
├── ml/                        # SageMaker training, evaluation, and inference
├── application/
│   ├── backend/               # FastAPI service
│   └── frontend/              # React + TypeScript + Tailwind dashboard
├── monitoring/                # CloudWatch dashboards, alarms, log metric filters
├── tests/                     # Cross-cutting integration and end-to-end tests
├── scripts/                   # Bootstrap, synthetic data, deployment helpers
├── docs/                      # Architecture, security, operations, cost, CI templates
└── .github/                   # Issue and pull-request templates
```

## Technology stack

| Domain | Technologies |
| --- | --- |
| Storage | Amazon S3, Apache Iceberg, AWS Glue Data Catalog, Amazon DynamoDB |
| Warehouse | Amazon Redshift Serverless, Redshift Spectrum, SQL |
| Processing | AWS Glue (PySpark), AWS Lambda (Python 3.12), Amazon Kinesis, Step Functions, EventBridge, SQS |
| AI | Amazon Bedrock (Claude / Titan embeddings), Bedrock Knowledge Bases, OpenSearch Serverless, Amazon SageMaker |
| Application | FastAPI, Pydantic v2, boto3, React 18, TypeScript, Vite, Tailwind CSS, Recharts |
| Identity | Amazon Cognito (OIDC / JWT) |
| Security | IAM, KMS, Secrets Manager, Lake Formation, CloudTrail, VPC endpoints |
| Observability | CloudWatch (metrics, logs, dashboards, alarms), EMF custom metrics |
| IaC / DevOps | Terraform 1.6+, GitHub Actions, pytest, Ruff, mypy, ESLint |

## Quick start

### Prerequisites

- AWS account with Bedrock model access enabled (Claude 3.5 Sonnet and Titan Embeddings V2 in your region)
- Terraform ≥ 1.6, AWS CLI v2, Python 3.11, Node.js 20+, Make
- GitHub CLI (optional, for repository automation)

### 1. Clone and configure

```bash
git clone https://github.com/tnyika12/awsdatawarehousedemo1.git
cd awsdatawarehousedemo1
cp infrastructure/terraform/environments/dev/terraform.tfvars.example \
   infrastructure/terraform/environments/dev/terraform.tfvars
make bootstrap ENV=dev          # creates S3 state bucket + DynamoDB lock table
make init ENV=dev
```

### 2. Validate and plan

```bash
make fmt
make validate ENV=dev
make plan ENV=dev
```

### 3. Deploy the development environment

```bash
make apply ENV=dev              # explicit confirmation required
```

### 4. Generate and load synthetic data

```bash
make seed ENV=dev               # writes 24 months of retail data to Bronze
make run-pipeline ENV=dev       # starts the Bronze→Silver→Gold state machine
```

### 5. Run the application locally

```bash
make backend-dev                # FastAPI on http://localhost:8000
make frontend-dev               # Vite on http://localhost:5173
```

Production deployment to `staging` or `prod` is gated: the CD workflow requires a GitHub Environment approval, and `make apply ENV=prod` prompts for confirmation.

## Configuration

All configuration is environment-driven; **no credentials are committed**. Copy the provided examples:

| File | Purpose |
| --- | --- |
| `infrastructure/terraform/environments/<env>/terraform.tfvars.example` | Account, region, CIDRs, capacity, retention |
| `application/backend/.env.example` | API settings, Cognito pool, Redshift workgroup, Bedrock model IDs |
| `application/frontend/.env.example` | API base URL, Cognito domain/client ID |

Secrets such as database passwords are generated by Terraform and stored in **AWS Secrets Manager**; applications retrieve them at runtime through IAM roles. GitHub Actions authenticates to AWS with **OIDC** — no long-lived access keys.

For the bootstrap, module contracts, composition order, state isolation, and the
dev/staging/prod differences, see the
[Terraform infrastructure guide](infrastructure/terraform/README.md).

## Testing

```bash
make test              # Python unit tests (pytest + coverage)
make test-integration  # moto-backed AWS integration tests
make test-frontend     # TypeScript build + Vite production bundle
make lint              # Ruff + mypy
make lint-frontend     # ESLint
make validate ENV=dev  # terraform fmt -check + validate
make security          # bandit, pip-audit, npm audit, gitleaks
```

The suite covers ingestion idempotency, data-quality rules, SCD2 SQL, SQL-guard bypass attempts, prompt-injection cases, API authorization, pipeline recovery, ML inference, telemetry, and Terraform validation; the frontend is validated by ESLint and a production TypeScript build. See [docs/testing.md](docs/testing.md).

## Security

Security is a first-class design constraint:

- Least-privilege IAM roles per service and per workload; no wildcard `Action: *` in application roles.
- KMS customer-managed keys with rotation for S3, Redshift, Glue, DynamoDB, SQS, and CloudWatch Logs.
- S3 Block Public Access, TLS-only bucket policies, versioning, and access logging.
- Private subnets with VPC endpoints for S3, Glue, Redshift, Bedrock, KMS, Secrets Manager, and CloudWatch; NAT is optional and off by default in development.
- Lake Formation column- and row-level grants; PII columns tagged and masked for non-privileged Cognito groups.
- Redshift read-only role for the AI executor; destructive statements rejected before execution.
- Bedrock Guardrails plus application-level prompt-injection defenses; no sensitive rows are sent to external models — only schema, aggregates, and user-approved result samples.
- CloudTrail data events on the lake buckets and audit records for every AI query.

See [SECURITY.md](SECURITY.md) and [docs/security.md](docs/security.md).

## Cost

Development defaults are intentionally small: Redshift Serverless base capacity of 8 RPUs with an auto-stop delay, on-demand Glue jobs, no NAT Gateway, short CloudWatch retention, and S3 lifecycle transitions. The estimated development cost is documented in [docs/cost.md](docs/cost.md), including Bedrock token budgets and SageMaker on-demand guidance. Production sizing is parameterized and requires approval.

## Documentation

| Document | Contents |
| --- | --- |
| [Business problem](docs/01-business-problem.md) | Stakeholders, personas, success metrics |
| [Architecture](docs/02-architecture.md) | Service selection, planes, trade-offs |
| [Data flow](docs/03-data-flow.md) | End-to-end batch and streaming flows |
| [Warehouse design](docs/04-warehouse-design.md) | Star schema, SCD2, distribution keys |
| [AI architecture](docs/05-ai-architecture.md) | NL2SQL, RAG, guardrails, evaluation |
| [Security](docs/security.md) | Controls, threat model, compliance mapping |
| [Deployment](docs/deployment.md) | Bootstrap, environments, CI/CD, rollback |
| [Testing](docs/testing.md) | Test pyramid, fixtures, AI evaluation |
| [Cost](docs/cost.md) | Unit economics and monthly estimates |
| [Operations](docs/operations.md) | Runbooks, on-call, incident response |
| [Roadmap](docs/roadmap.md) | Future enhancements |
| [Phase log](docs/PHASES.md) | What was built and validated per phase |
| [ADRs](architecture/adr/) | Key architecture decisions |

## Delivery roadmap

| Phase | Scope | Status |
| --- | --- | --- |
| 1 | Repository foundation, architecture diagrams, ADRs, documentation skeleton | ✅ Complete |
| 2 | Terraform modules, networking, IAM, KMS, Lake Formation, remote state | ✅ Complete (local validate) |
| 3 | S3 lakehouse, Bronze/Silver/Gold conventions, synthetic data | ✅ Complete |
| 4 | Glue ETL, data quality, Step Functions, EventBridge, DLQs | ✅ Complete |
| 5 | Redshift Serverless, star schema, SCD2, warehouse load | ✅ Complete |
| 6 | Bedrock integration, Knowledge Base, RAG, guardrails | ✅ Complete |
| 7 | NL2SQL assistant with SQL validation and audit | ✅ Complete |
| 8 | FastAPI backend and React dashboard | ✅ Complete |
| 9 | SageMaker forecasting, segmentation, anomaly detection | ✅ Complete |
| 10 | CI/CD, monitoring, testing hardening, production documentation | ✅ Complete |

Phase-by-phase validation results and outstanding issues are recorded in [docs/PHASES.md](docs/PHASES.md).

## License

Released under the [MIT License](LICENSE). The synthetic data generator produces fictitious records only; no real customer data is included.

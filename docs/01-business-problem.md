# 01 — Business Problem

- **Audience:** Product owners, business stakeholders, solution architects
- **Scope:** Why Nexus exists, who it serves, and how success is measured
- **Last reviewed:** 2026-12-14

## The situation

Northwind Retail Group (a composite, fictional retailer used for this project) sells through 24 physical stores, a Shopify-style e-commerce storefront, and a marketplace. Five operational systems produce the data that leadership depends on:

| System | Data | Cadence | Format |
| --- | --- | --- | --- |
| Order management (PostgreSQL) | Orders, order lines, payments | Hourly extract | CSV |
| Product information management | Products, categories, costs | Daily extract | JSON |
| CRM | Customers, loyalty tiers, addresses | Daily extract | CSV |
| Web analytics | Sessions, product views, add-to-cart events | Streaming | NDJSON via Kinesis |
| Returns portal | Return requests, reasons, refunds | Daily extract | CSV |

Each system has its own identifiers, date conventions, and quality problems. Finance, merchandising, marketing, and store operations each maintain a separate spreadsheet that reconciles these sources differently. The result is predictable:

- Month-end reporting takes **six analyst-days** and still produces at least two versions of revenue.
- Customer lifetime value cannot be calculated because customer records are duplicated across CRM and order management.
- Product margin is unreliable because cost changes are overwritten rather than historized.
- Regional performance reviews rely on last quarter's data.
- Leadership asks for forecasts and anomaly explanations that the team cannot produce with spreadsheets.

## Who the platform serves

| Persona | Primary need | How Nexus helps |
| --- | --- | --- |
| **Chief Revenue Officer** | A trusted monthly revenue and margin view with trend explanations | Governed Gold marts, AI narrative summaries, forecast bands |
| **Merchandising manager** | Product and category performance, margin, and return rates | `fact_sales`, `dim_product` SCD2, return-rate aggregates |
| **Marketing analyst** | Customer segments, acquisition channels, retention | Customer dimensions, segmentation outputs, cohort queries |
| **Store operations lead** | Store-level sales, labor-adjusted productivity | `dim_store`, daily store aggregates |
| **Data analyst** | Fast, safe access to modeled data without writing boilerplate SQL | Semantic layer, NL2SQL assistant with generated SQL review |
| **Data engineer** | Reliable, observable pipelines with replay and lineage | Bronze manifests, Step Functions, data-quality metrics |
| **Security/compliance** | Proof that PII is protected and access is auditable | Lake Formation grants, KMS, CloudTrail, AI audit log |

## Goals

1. **One trusted number.** Revenue, orders, margin, and returns are defined once in a governed semantic layer and reconciled to source systems.
2. **Self-service without SQL.** At least 70% of routine business questions are answered through the assistant without analyst intervention.
3. **Freshness.** Batch data is available in Gold within 60 minutes of arrival; streaming events within 15 minutes.
4. **History.** Customer and product attributes are historized with SCD Type 2 so past performance is never rewritten.
5. **Safety.** No unauthorized user or external model can read PII or execute destructive SQL.
6. **Operability.** A failed pipeline is detected, retried, and, if still failing, routed to a dead-letter queue with an actionable alert within five minutes.

## Non-goals

Nexus is not a transactional system, a replacement for source-system master data management, or a general-purpose ML platform. It does not ingest real customer data in this repository; the synthetic generator is the default data source.

## Success metrics

| Metric | Baseline | Target |
| --- | --- | --- |
| Month-end close effort | 6 analyst-days | ≤ 1 analyst-day |
| Revenue definition conflicts | 2–3 versions | 1 governed definition |
| Gold data freshness (batch) | Next business day | ≤ 60 minutes |
| Assistant answer acceptance rate | n/a | ≥ 80% rated helpful |
| Unsafe SQL executions | n/a | 0 |
| Pipeline mean time to detect | Unknown | ≤ 5 minutes |
| Cost per 1,000 queries | n/a | Tracked and budgeted |

## Constraints

The solution must run on AWS, use the services named in the project brief, be deployable with Terraform, and remain inexpensive enough for a development account. It must be buildable by a small team, which rules out bespoke distributed systems and heavy Kubernetes operations.

## Risks and assumptions

| Risk | Impact | Mitigation |
| --- | --- | --- |
| Source schemas change without notice | Pipeline failures, bad data | Schema registry, contract tests, quarantine, alerting |
| Business definitions are disputed | Distrust in dashboards | Semantic layer owned by analytics, versioned in Git |
| LLM produces unsafe or wrong SQL | Security incident, bad decisions | AST validation, read-only role, evaluation suite, human review for sensitive groups |
| Cloud cost grows unexpectedly | Budget overrun | Serverless defaults, budgets, token caps, lifecycle policies |
| Key-person dependency | Slow recovery | Runbooks, IaC, documented ADRs, automated tests |

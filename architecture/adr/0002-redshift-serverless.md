# ADR-0002: Amazon Redshift Serverless for the serving warehouse

- **Status:** Accepted
- **Date:** 2026-12-14
- **Deciders:** Data Platform Architecture, Analytics
- **Consulted:** Finance, Security

## Context

Business intelligence, the NL2SQL assistant, and QuickSight require a low-latency SQL warehouse with strong PostgreSQL compatibility, concurrency handling, and fine-grained access control. Workloads are bursty: dashboards run during business hours, pipelines load at night, and ad hoc AI queries arrive unpredictably. The team wants to avoid capacity planning and idle-cluster cost.

## Decision

Use **Amazon Redshift Serverless** with:

- A namespace per environment and a workgroup with configurable base capacity (development: 8 RPUs; production: parameterized, typically 32–128 RPUs).
- Auto-stop after 60 minutes of inactivity in development; longer or disabled in production based on SLA.
- A dedicated read-only IAM role and database user for the AI executor, with `SELECT` only on `analytics` and `semantic` schemas.
- Native star-schema tables loaded via `COPY` from Gold Parquet for hot BI queries, plus an external schema over Gold Iceberg for exploratory queries.
- Query monitoring rules (QMR) to abort runaway queries and log them to CloudWatch.
- Secrets Manager for the admin credential; application and AI access use IAM authentication where possible.

## Alternatives considered

| Alternative | Why not chosen |
| --- | --- |
| Redshift provisioned RA3 | Predictable performance but pays for idle capacity; overkill for a portfolio/dev environment |
| Athena only | Serverless and cheap, but higher latency and weaker concurrency for interactive dashboards |
| Snowflake / BigQuery | Excellent products but outside the AWS-native constraint and the stated service list |
| Aurora PostgreSQL | Not a columnar MPP warehouse; poor fit for large fact-table scans |

## Consequences

**Positive**

- No cluster sizing or patching; scales automatically with concurrency.
- Pay-per-use RPU-hours align cost with actual analytical demand.
- Native integration with Glue Data Catalog, Lake Formation, QuickSight, and IAM.
- Read-only AI role plus QMR materially reduces blast radius.

**Negative / mitigations**

- Cold-start latency after auto-stop; acceptable in development, tuned in production.
- RPU-hour cost can spike with runaway queries; QMR, statement timeouts, and row limits bound it.
- Serverless feature parity can lag provisioned clusters; required features are validated in CI and documented.

## References

- [Redshift Serverless overview](https://docs.aws.amazon.com/redshift/latest/mgmt/serverless-whatis.html)
- [Query monitoring rules](https://docs.aws.amazon.com/redshift/latest/dg/cm-c-wlm-query-monitoring-rules.html)
- [IAM authentication for Redshift](https://docs.aws.amazon.com/redshift/latest/mgmt/redshift-iam-authentication-access-control.html)

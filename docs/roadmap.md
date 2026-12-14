# Roadmap and Future Enhancements

- **Audience:** Maintainers, reviewers, prospective users
- **Last reviewed:** 2026-12-14

The ten delivery phases in the project brief define the build sequence. This document captures deliberate extensions that are valuable but outside the initial scope, roughly ordered by impact-to-effort ratio.

## Near-term (next 1–2 quarters)

| Enhancement | Value | Approach |
| --- | --- | --- |
| dbt-style transformation tests | Stronger Silver/Gold correctness guarantees | Add dbt Core with Redshift adapter, or extend the existing PySpark test harness with fixture-based assertions |
| OpenLineage emission | Column-level lineage visible in a catalog UI | Emit events from Glue jobs and Step Functions to Marquez/DataHub |
| Multi-turn assistant memory | Follow-up questions like "and by region?" | Store conversation state in DynamoDB with TTL; pass summarized history to the model |
| Query result caching | Lower Redshift and Bedrock cost | Hash normalized SQL + user scope; cache in ElastiCache or DynamoDB with short TTL |
| Embedded QuickSight | Analytics inside the React app | QuickSight embedding SDK with Cognito identity federation |
| Data contract CI | Catch upstream schema breaks before ingestion | JSON Schema compatibility checks in pull requests and at the ingestion Lambda |

## Medium-term (3–6 quarters)

| Enhancement | Value | Approach |
| --- | --- | --- |
| Real-time Gold with Apache Flink | Sub-minute streaming metrics | Managed Flink on Kinesis Data Analytics writing Iceberg |
| Semantic-layer authoring UI | Business users maintain metric definitions | React editor backed by versioned YAML in S3 with approval workflow |
| Automated anomaly explanations | Root-cause hints, not just alerts | Combine SageMaker anomaly scores with dimension drill-down prompts |
| Cost allocation by team | Chargeback and budget accountability | Tag-based cost allocation, CUR 2.0 ingestion into the lake, QuickSight cost dashboard |
| Multi-region disaster recovery | RPO/RTO for regulated workloads | S3 Cross-Region Replication, Redshift cross-region snapshot copy, Route 53 failover |
| Bring-your-own-model | Model choice and vendor diversification | Bedrock custom models and model evaluation harness |

## Longer-term

| Enhancement | Value | Approach |
| --- | --- | --- |
| Federated governance | Query data across business units without copying | Lake Formation cross-account shares, AWS Data Exchange |
| Agentic analytics workflows | Multi-step investigations with tool use | Bedrock Agents with NL2SQL, RAG, and forecasting as tools, bounded by the same guardrails |
| Synthetic data generation at scale | Safer demos and test coverage | Generative models with differential-privacy constraints |
| Active-active application | Higher availability | Multi-AZ ECS/Fargate behind ALB, DynamoDB global tables, Cognito multi-region |

## Explicitly out of scope

Nexus will not become a general-purpose transactional database, a replacement for source-system MDM, or a host for real customer PII in the public demo. Those boundaries keep the portfolio project safe to share and focused on the data-platform problem.

# Architecture

This directory contains the architectural views and decision records for Nexus AI Data Warehouse. Diagrams are authored in Mermaid and rendered to PNG so they display consistently on GitHub and in documentation sites.

## Diagram index

| Diagram | Source | Description |
| --- | --- | --- |
| Platform architecture | [`diagrams/architecture.mmd`](diagrams/architecture.mmd) | All six planes and their principal data/control flows |
| Medallion flow | [`diagrams/medallion.mmd`](diagrams/medallion.mmd) | Bronze, Silver, Gold, and serving layers |
| AI assistant | [`diagrams/ai-assistant.mmd`](diagrams/ai-assistant.mmd) | NL2SQL sequence, RAG retrieval, SQL validation, audit |
| CI/CD | [`diagrams/cicd.mmd`](diagrams/cicd.mmd) | GitHub Actions promotion path and approval gate |

Regenerate all diagrams with:

```bash
make diagrams
```

## Design principles

1. **Immutability at the edge.** Bronze stores original bytes and a manifest; every downstream transformation is reproducible from Bronze.
2. **Contracts over convention.** Schema versions and data-quality rules are explicit, versioned artifacts, not implicit assumptions.
3. **Separation of compute and storage.** S3 and Iceberg hold the durable lakehouse; Glue, Lambda, Redshift, and SageMaker are replaceable compute.
4. **Least privilege by default.** Every workload has a dedicated IAM role; human access is federated through Cognito and Lake Formation.
5. **Deterministic AI boundaries.** Models propose; deterministic code validates and executes. No model ever holds database credentials.
6. **Observability is part of the product.** Every pipeline stage emits metrics, logs, and lineage metadata.

## Decision records

| ADR | Decision | Status |
| --- | --- | --- |
| [0001](adr/0001-medallion-lakehouse.md) | Medallion lakehouse with Parquet and Apache Iceberg | Accepted |
| [0002](adr/0002-redshift-serverless.md) | Redshift Serverless for the serving warehouse | Accepted |
| [0003](adr/0003-nl2sql-safety.md) | Guarded NL2SQL with AST validation and read-only execution | Accepted |
| [0004](adr/0004-terraform-modules.md) | Modular Terraform with per-environment root modules | Accepted |

New decisions follow the template in [`adr/TEMPLATE.md`](adr/TEMPLATE.md).

# Documentation

This directory is the single source of truth for how Nexus AI Data Warehouse is designed, deployed, secured, tested, and operated.

| # | Document | Audience | Status |
| --- | --- | --- | --- |
| 01 | [Business problem](01-business-problem.md) | Product, stakeholders | Complete |
| 02 | [Architecture](02-architecture.md) | Architects, engineers | Complete |
| 03 | [Data flow](03-data-flow.md) | Data engineers, analysts | Complete |
| 04 | [Warehouse design](04-warehouse-design.md) | Analytics engineers | Complete |
| 05 | [AI architecture](05-ai-architecture.md) | AI/ML engineers, security | Complete |
| — | [Security](security.md) | Security, platform | Complete (local validation) |
| — | [Deployment](deployment.md) | DevOps, platform | Complete (no live deploy) |
| — | [Testing](testing.md) | All engineers | Complete |
| — | [Cost](cost.md) | Finance, platform | Complete |
| — | [Operations](operations.md) | On-call, SRE | Complete |
| — | [CI workflow templates](ci-workflows/README.md) | DevOps | Ready to activate |
| — | [Roadmap](roadmap.md) | Everyone | Living |
| — | [Phase log](PHASES.md) | Reviewers | Living |

## Documentation standards

Every document states its audience, scope, and last-reviewed date. Architecture decisions are captured as ADRs in [`architecture/adr`](../architecture/adr). Commands are copy-pasteable and tested in CI where practical. Screenshots and diagrams are stored alongside the document that uses them and include alt text.

## Reading paths

**New engineer:** README → 01 business problem → 02 architecture → 03 data flow → deployment → operations.

**Security reviewer:** 02 architecture → [ADR-0003](../architecture/adr/0003-nl2sql-safety.md) → security → SECURITY.md.

**Data analyst:** 03 data flow → 04 warehouse design → 05 AI architecture → query examples.

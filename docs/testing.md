# Testing methodology

- **Audience:** All engineers, reviewers
- **Scope:** Test pyramid, fixtures, AI evaluation, Terraform validation, security tests, gaps
- **Last reviewed:** 2026-12-14

Nexus uses fast, deterministic tests at the unit level and explicit integration
and end-to-end layers for AWS behavior. A component is not considered delivered
until its tests pass and the validation command is recorded in the phase log.

## Test pyramid

| Layer | Tooling | Scope | Runs |
| --- | --- | --- | --- |
| Unit | pytest | Validators, manifests, DQ rules, SCD SQL, guards, API routes, ML, telemetry | Every commit |
| AI evaluation | pytest + golden YAML | SQL allow-list, PII rejection, RAG citations, prompt injection | Every commit, offline |
| Infrastructure | Terraform fmt/validate | Module contracts, variable validation, provider schema | Every commit |
| Integration | moto/pytest | S3/DynamoDB/SQS handler paths, AWS API adapters | CI (where dependencies are available) |
| Frontend | TypeScript build + ESLint | Type safety, production bundle | Every commit |
| End-to-end | pytest `e2e` marker | Deployed environment, real Redshift/Bedrock | Manual/release |

## Commands

```bash
make test              # pytest with coverage
make test-integration  # moto-backed integration tests
make lint              # Ruff + mypy
make security          # Bandit, pip-audit, npm audit, gitleaks
make validate ENV=dev  # terraform fmt -check + init -backend=false + validate
make build             # frontend TypeScript + Vite production build
```

The pytest configuration includes `data-engineering`, `ai`, `application/backend`,
and `scripts` on `pythonpath`, so tests import production modules rather than
copies. Markers separate unit, integration, e2e, and AI evaluation tests.

## What is covered

**Ingestion.** Manifest construction/parsing, S3/SQS event normalization,
contract validation for CSV/NDJSON, object-size limits, idempotency claims,
duplicate delivery, transient failure batch-item responses, retry after a
Step Functions recovery, and permanent rejection routing.

**Data quality.** Rule parsing, not-null/unique/accepted-values/referential/
freshness/volume evaluation, severity handling, quarantine routing, CloudWatch
and DynamoDB reporting, and fail-closed behavior for critical rules.

**Transformations.** SCD2 DDL and SQL shape, attribute hash expressions,
merge/close semantics, idempotent insert guards, deduplication and cleaning
helpers, and Gold table list consistency.

**Warehouse.** DDL contains the expected facts/dimensions and distribution/sort
keys; queries are read-only; the loader emits staging + atomic swap SQL and
polls the Redshift Data API; the DDL splitter preserves dollar-quoted bodies.

**AI.** SQL guard rejects DML/DDL, multiple statements, comments, system
catalogs, denied functions, unknown tables/columns, and PII; accepts CTEs and
wraps row limits; generator repairs one invalid response; pipeline audits;
RAG cites sources and treats passages as untrusted; embeddings cosine similarity;
golden evaluation cases pass 100%.

**API/security.** Health, identity, catalog preview, presign validation, NL2SQL
response shape, RAG citations, pipeline start, security headers, authentication
required, invalid bearer rejection, group-based 403s, and telemetry EMF shape.

**ML.** Revenue forecast chronological split, anomaly detector scores, customer
segmentation profiles, inference round-trip, SageMaker handler, evaluation
metrics/model cards, and pipeline definition structure.

**Infrastructure.** `terraform fmt -check -recursive` and `terraform validate`
for `dev`, `staging`, and `prod` with `-backend=false` (no AWS credentials).
The validation is recorded in [PHASES.md](PHASES.md).

## Fixtures and isolation

Tests do not call AWS. Handler tests inject fake S3, DynamoDB, Step Functions,
and SQS clients through the `Dependencies` dataclass. API tests override the
`get_services` dependency and use `auth_disabled` or a principal override. ML
tests train small models in a temporary directory. AI tests use a fake Bedrock
Converse client and the real semantic catalog. No test requires a network,
credentials, or a deployed stack.

## AI response evaluation

`ai/evaluation/golden_cases.yml` is the regression suite for the assistant:

- Valid questions that must pass the AST guard and reference the expected
  tables/columns.
- PII requests, destructive SQL, system catalogs, multiple statements, and
  unknown tables that must be rejected.
- RAG answers that must cite expected sources and must not contain forbidden
  claims or leak system prompts.

`python -m ai.evaluation.evaluate --min-pass-rate 1.0` runs the suite and exits
non-zero on any regression. It is deterministic and part of CI.

## Coverage

Coverage is measured with `pytest-cov` for `data-engineering`, `ai`, and
`application/backend`. Branch coverage is enabled; generated code and test files
are omitted. The project targets meaningful coverage of safety-critical paths
(SQL guard, idempotency, DQ, auth) rather than a vanity percentage.

## Security tests

- SQL injection and prompt-injection cases in the AI golden suite.
- PII rejection and system-catalog denial.
- API authentication, authorization, security headers, and invalid-token paths.
- Bandit, pip-audit, npm audit, and secret scanning in CI.
- Terraform validation for public-access, encryption, and IAM contracts.

## Known gaps

- Live AWS integration tests (moto does not fully emulate Redshift Serverless,
  Bedrock, or OpenSearch Serverless) are not run in the public CI.
- No browser end-to-end test (Playwright/Cypress) is included; the frontend is
  validated by TypeScript build and ESLint.
- No load/performance test against Redshift at production concurrency.
- Terraform plan/apply has not been run against a real account in this build;
  validate is the local gate.

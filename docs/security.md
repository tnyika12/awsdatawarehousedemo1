# Security and governance

- **Audience:** Security reviewers, platform engineers, data owners
- **Scope:** Identity, encryption, network, data governance, AI security, CI/CD, incident response
- **Last reviewed:** 2026-12-14

Security is a design constraint, not a later hardening step. Nexus uses
defense in depth: separate identities per workload, least-privilege policies,
customer-managed encryption keys, private networking, layered data governance,
and deterministic controls around the language model.

## Threat model

| Asset | Threat | Impact | Primary controls |
| --- | --- | --- | --- |
| Bronze/Silver/Gold data | Public bucket or overly broad role | Data exposure | Block Public Access, TLS-only policies, scoped IAM, Lake Formation |
| Customer PII | Analyst or model reads raw PII | Privacy breach | PII tagging, column filters, prompt exclusion, AST rejection |
| Redshift warehouse | Destructive SQL or credential theft | Data loss | Read-only AI role, Secrets Manager, guard rejects DDL/DML |
| AI assistant | Prompt injection or data exfiltration | Unsafe output | No model tools, SQL guard, Guardrails, untrusted-context RAG prompt |
| CI/CD | Compromised dependency or leaked key | Supply-chain compromise | OIDC, pinned actions, dependency scanning, no long-lived keys |
| Audit trail | Tampering or deletion | Loss of accountability | DynamoDB PITR, CloudTrail, restricted delete permissions |
| Infrastructure | Drift or accidental public exposure | Compliance failure | Terraform, plan review, policy checks, manual prod approval |

## Identity and access

Workloads use distinct IAM roles: Glue, ingestion Lambda, Step Functions,
Redshift, Bedrock Knowledge Base, API task, and SageMaker. Each role trusts only
its AWS service principal and receives an inline policy scoped to the resources
it needs. Human access is federated through Cognito and, in a real deployment,
AWS IAM Identity Center; no human uses the application task role.

| Principal | Allowed | Explicitly not allowed |
| --- | --- | --- |
| Ingestion Lambda | Read Bronze, write manifests, DynamoDB ledger, SQS send, Step Functions start | Read PII columns, write Gold, modify IAM |
| Glue | Lake/artifacts read-write, Glue Catalog, Redshift Data API load, secret read | IAM changes, public bucket policy |
| Step Functions | Start Glue jobs, publish SNS | Direct data access |
| API task | Redshift Data API read, S3 presign, Step Functions describe, Bedrock invoke | Write warehouse tables, delete buckets |
| AI executor | `SELECT` on `analytics` and `semantic` | DDL, DML, system catalogs, PII columns |
| GitHub Actions | OIDC-assumed deploy role, environment-scoped | Long-lived access keys |

GitHub Actions uses OIDC with a repository and branch/environment condition.
The deploy role is created by Terraform with `create_github_oidc_role`; the
workflow requests a short-lived token. No AWS access key is stored in GitHub.

## Encryption

| Store | At rest | In transit |
| --- | --- | --- |
| S3 lake/artifacts/logs | SSE-KMS, bucket key enabled, versioning | TLS-only bucket policy, `aws:SecureTransport` deny |
| Redshift Serverless | KMS key, encrypted namespace | TLS endpoint, private subnets |
| Glue | KMS for jobs and catalog | TLS to S3/Glue/Redshift |
| DynamoDB | KMS key, PITR on audit/ledger | TLS |
| SQS | KMS key, encrypted queue | TLS |
| CloudWatch Logs | KMS key | TLS |
| Secrets Manager | KMS key, rotation configured | TLS |
| Bedrock/OpenSearch | Service encryption + KMS where supported | Private VPC endpoints |

KMS keys are per purpose (lake, Redshift, Glue, DynamoDB, SQS, logs, secrets,
Bedrock) and per environment. Key policies grant only the relevant service
principals and account administration. Key rotation is enabled.

## Network

The VPC has three private subnets across three AZs and no public subnets for
data services. Development disables NAT by default; S3, DynamoDB, Glue,
Redshift, Bedrock, KMS, Secrets Manager, CloudWatch, and STS use VPC endpoints.
Redshift is not publicly accessible. Security groups allow only the application
and Glue security groups to reach Redshift; egress is restricted to endpoints
and required AWS APIs. Flow logs are encrypted with the lake key.

Production can enable NAT for dependencies that lack endpoints, but the
default posture is endpoint-first to reduce cost and exposure.

## Data governance

Lake Formation is the catalog-level authorization layer. Terraform registers
the lake bucket, creates the Glue databases, and grants the Glue and Redshift
roles access. Column-level PII tags and row-level filters are defined for
customer email, name, postal code, and phone. Analysts access curated views or
the application, not raw Bronze.

Data classification:

| Class | Examples | Handling |
| --- | --- | --- |
| Public | Product catalog, store names | Standard access |
| Internal | Aggregated revenue, pipeline metrics | Authenticated analysts |
| Confidential | Customer identifiers, order detail | Need-to-know, column filters |
| Restricted | Email, name, postal code, payment token | PII; excluded from AI prompts; masked |

The synthetic generator produces fictitious data; no real customer records are
committed. The classification tags are still applied so the controls can be
tested and demonstrated.

## Application security

- Cognito access tokens are verified as RS256 JWTs against the pool JWKS with
  issuer and audience checks.
- Group-based authorization: analysts read; engineers start pipelines and
  upload; admins manage. The API returns 403 for insufficient groups.
- Security headers: `nosniff`, `DENY` framing, `no-referrer`, `no-store`, and a
  restrictive CSP. CORS allows only configured origins and methods.
- Uploads are presigned for a generated Bronze key, with content-type and size
  limits; the browser never receives AWS credentials.
- Preview endpoints validate schema/table identifiers and apply a row limit;
  raw SQL from the browser is never executed.
- Secrets are read from Secrets Manager at runtime; `.env` files are ignored by
  git and examples contain placeholders only.

## AI security

The model has no tools, credentials, or direct database connection. It receives
schema metadata without PII, returns JSON, and its SQL is parsed by `sqlglot`
against an allow-list. The guard rejects DML/DDL, comments, multiple statements,
system catalogs, denied functions, unknown tables/columns, and PII columns. The
executor uses a read-only Redshift user, a statement timeout, and a row limit.

RAG passages are treated as untrusted data; the system prompt forbids following
instructions inside them and requires citations. Audit records store a SHA-256
hash of the question rather than raw text, plus SQL, status, row count, tokens,
and latency. CloudWatch logs are encrypted and retained for 30 days in dev.

Residual risk remains: a sufficiently novel prompt could produce a valid but
misleading query, and guardrails are probabilistic. Human review, golden-case
evaluation, least privilege, and read-only execution bound the impact.

## CI/CD and supply chain

CI runs Ruff, mypy, pytest, AI golden cases, Terraform fmt/validate, frontend
build, Bandit, pip-audit, npm audit, and secret scanning. GitHub Actions are
pinned to major versions and use minimal permissions. Dependabot monitors pip,
npm, GitHub Actions, and Terraform providers. The CD workflow requires a
successful CI run and a GitHub Environment approval for production.

`bandit.yaml` suppresses B608 (string-built SQL) after review. The affected
statements interpolate only static table definitions, the approved semantic
catalog, or API identifiers that pass a strict regex and are double-quoted.
No user value is interpolated into SQL; the SQL guard tests cover destructive
statements, unknown tables, multiple statements, and PII columns. Script-level
suppressions for `subprocess` and synthetic randomness are limited to fixed
argument lists and fictitious test data.

## Logging and monitoring

CloudTrail records management events and S3 data events for the lake buckets.
CloudWatch alarms cover DLQs, Lambda errors, pipeline failures, Glue failed
tasks, DQ critical failures, Redshift duration, API 5xx/latency, AI errors/
latency, and budget thresholds. Alarms publish to an encrypted SNS topic.
Runbooks are in [monitoring/runbooks.md](../monitoring/runbooks.md).

## Incident response

1. **Detect** — alarm, GuardDuty finding, or user report.
2. **Contain** — disable the affected route/role, rotate credentials, block the
   principal; do not delete evidence.
3. **Preserve** — export CloudTrail, CloudWatch, audit-table, and S3 access logs.
4. **Eradicate** — patch the control, add a regression test, redeploy.
5. **Recover** — restore from versioned S3/PITR, verify DQ and access.
6. **Learn** — blameless post-incident review, update ADRs and runbooks.

## Compliance mapping

| Control area | Evidence |
| --- | --- |
| Access control | IAM policies, Cognito groups, Lake Formation grants |
| Encryption | KMS key policies, bucket policies, Terraform |
| Audit | CloudTrail, DynamoDB AI audit, CloudWatch logs |
| Change management | Git history, PR template, Terraform plan, environment approvals |
| Vulnerability management | Dependabot, pip-audit, npm audit, Bandit |
| Incident response | Runbooks, on-call escalation, post-incident template |
| Data minimization | PII tags, prompt filtering, synthetic demo data |

## Known gaps

- No live AWS deployment has been performed in this repository; controls are
  validated locally with Terraform format/validate and unit tests, not audited
  in a running account.
- SCPs, GuardDuty, Security Hub, and IAM Identity Center are documented hooks,
  not provisioned by the current Terraform.
- Penetration testing and a formal threat-model workshop are recommended before
  production use.

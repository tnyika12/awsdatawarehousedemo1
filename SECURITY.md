# Security Policy

## Supported versions

| Version | Supported |
| --- | --- |
| `main` | Yes |
| Tagged releases | Latest minor only |

## Reporting a vulnerability

Please report suspected vulnerabilities privately through GitHub Security Advisories ("Report a vulnerability" on the repository Security tab). Include a description, reproduction steps, affected component, and any suggested remediation. Do not open a public issue.

We aim to acknowledge reports within 3 business days and provide a remediation plan within 10 business days. Please allow reasonable time for a fix before public disclosure.

## Security model

Nexus handles potentially sensitive business data and natural-language input. The primary threats are unauthorized data access, SQL injection through generated queries, prompt injection through documents or user text, credential leakage, and cost abuse.

| Threat | Control |
| --- | --- |
| Unauthorized API access | Cognito JWT validation, group-based authorization, short token lifetimes, TLS only |
| SQL injection / destructive SQL | AST validation, single SELECT only, allow-listed relations, read-only Redshift role, statement timeout |
| Prompt injection | Instruction hierarchy, delimited untrusted context, Bedrock Guardrails, output validation |
| PII exposure to models | Column-level deny-lists, aggregation-only result summaries, no row samples by default |
| Credential leakage | IAM roles and OIDC, Secrets Manager, no long-lived keys, gitleaks in CI |
| Data at rest exposure | SSE-KMS with customer-managed keys, bucket policies denying unencrypted access |
| Network interception | TLS 1.2+, private subnets, VPC endpoints, no public warehouse endpoint |
| Privilege escalation | Least-privilege roles, permission boundaries, Lake Formation grants, CloudTrail |
| Cost abuse | Per-user rate limits, token budgets, Redshift QMR, AWS Budgets alarms |

## Secrets policy

Never commit AWS access keys, API keys, database passwords, Terraform state, or real customer data. Use `.env.example` files for documentation and GitHub OIDC for CI. If a secret is accidentally committed, rotate it immediately, remove it from history, and document the incident.

## Dependency and supply chain

Dependencies are pinned in lock files, scanned by Dependabot, `pip-audit`, `npm audit`, and CodeQL. Container images are built from minimal base images and scanned before release. Third-party GitHub Actions are pinned to commit SHAs in production workflows.

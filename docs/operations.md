# Operations

- **Audience:** On-call engineers, SRE, data platform operators
- **Scope:** SLOs, daily operations, incident response, backups, change management
- **Last reviewed:** 2026-12-14

This guide describes how to operate Nexus after deployment. Alarm-specific
triage steps are in [monitoring/runbooks.md](../monitoring/runbooks.md).

## Service level objectives

| SLO | Target | Measurement |
| --- | --- | --- |
| API availability | 99.9% monthly | Successful health/read requests / total |
| API p95 latency | < 2 s (non-AI), < 12 s (AI) | `Nexus/API LatencyMs`, AI audit latency |
| Bronze-to-Gold freshness | < 60 min | Step Functions execution duration |
| DQ gate integrity | 100% critical rules enforced | DQ results and Gold publish state |
| AI safety | 0 PII/destructive SQL executions | Audit table and guard tests |
| Backup restore | RPO 15 min Gold, 0 Bronze | Versioning/PITR test quarterly |

## Daily checks

1. Dashboard: failed executions, DLQ depth, DQ critical failures, API 5xx,
   AI errors, Redshift queue/duration, budget burn.
2. Step Functions: any `FAILED` execution in the last 24 hours.
3. Glue: job duration trend, failed tasks, shuffle spill, DPU-hours.
4. Redshift: slow queries, aborted queries, RPU usage, storage.
5. Bedrock: token spend and guardrail interventions.
6. Cost Explorer: top service deltas versus the previous day.

## Weekly checks

- Review DQ rule failures and quarantine volume; update rules with data-owner
  approval.
- Review access changes, new Cognito users/groups, and IAM policy diffs.
- Check S3 lifecycle transitions and storage growth.
- Review AI audit records for unusual SQL patterns or repeated failures.
- Run `terraform plan` against each environment to detect drift (read-only).
- Verify backups: S3 versioning, DynamoDB PITR, Redshift snapshots.

## Monthly checks

- Restore test: recover a sample S3 object and a DynamoDB table to a temporary
  location; document RTO/RPO.
- Dependency updates: merge Dependabot PRs after CI.
- Cost review and budget forecast.
- Rotate secrets if policy requires; Redshift admin secret rotation is managed
  by Secrets Manager where configured.
- Review runbooks and on-call contacts.

## Incident management

| Severity | Definition | Response |
| --- | --- | --- |
| SEV-1 | Data breach, public bucket, destructive SQL, prod down | Page security + platform immediately; incident commander |
| SEV-2 | Pipeline unavailable, critical DQ failure, widespread API 5xx | Page on-call; 15-minute acknowledgment |
| SEV-3 | Degraded performance, non-critical alarm | Next business day |
| SEV-4 | Cosmetic or documentation issue | Backlog |

The incident commander opens a channel, assigns roles (comms, ops, scribe),
preserves evidence, and communicates every 30 minutes for SEV-1/2. Do not delete
logs, Bronze objects, or audit records during an incident.

## Backup and recovery

| Asset | Backup | Restore |
| --- | --- | --- |
| Bronze/Silver/Gold S3 | Versioning, lifecycle, optional replication | Restore object version or replay from Bronze |
| DynamoDB ledger/audit | PITR | Restore table to a new name; update app config |
| Redshift | Automatic snapshots (configured by module) | Restore namespace; reload Gold if needed |
| Terraform state | S3 versioning + DynamoDB lock | Recover previous state version; never hand-edit |
| Glue/Lambda code | S3 versioning + Git | Redeploy previous artifact/commit |

Recovery order: identity/network → storage → catalog → warehouse → pipelines →
API → AI. Validate DQ and access before reopening the API.

## Change management

- All changes go through a pull request with CI green.
- Terraform changes include a plan output in the PR description.
- Production changes require a GitHub Environment approval and a rollback plan.
- Destructive changes (bucket deletion, key deletion, table drop) require a
  second reviewer and a backup.
- Emergency changes are allowed with an incident ticket and a follow-up PR.

## Access management

- Joiners/movers/leavers are managed in Cognito groups; remove access on the
  leaver's last day.
- Human AWS access uses IAM Identity Center (documented hook), not shared keys.
- Break-glass roles are time-bound and audited by CloudTrail.
- The AI read-only role is never granted write access, even temporarily.

## Capacity and performance

- Scale Redshift base capacity only after query tuning and workload review.
- Increase Glue workers when runtime exceeds the freshness SLO or spill is high.
- Partition Bronze by ingest date and Silver/Gold by event date; avoid small
  files (compact Iceberg metadata regularly).
- Use `ANALYZE` after loads; review `SVL_QUERY_SUMMARY` for scan and join costs.
- Keep API instances stateless; scale horizontally behind a load balancer.

## Documentation and handover

Update [PHASES.md](PHASES.md), runbooks, and the README when behavior changes.
Record architecture decisions in ADRs. The phase log is the source of truth for
what was actually validated versus what remains planned.

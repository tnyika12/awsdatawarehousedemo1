# Incident runbooks

These runbooks assume the operator has read-only production access, with
write access only through the approved break-glass role. Never delete audit
records, Bronze objects, or CloudTrail evidence during an incident.

## 1. Ingestion DLQ depth

1. Inspect the queue attributes and a sample message:
   `aws sqs receive-message --queue-url <dlq-url> --max-number-of-messages 5`
2. Correlate the S3 object key with the Lambda log stream. Look for
   `PermanentIngestionError` (contract/schema) versus transient AWS errors.
3. Fix the contract or source file. Replay by moving the object back through
   the ingestion path or invoking the Lambda with the original SQS record.
4. Confirm the ingestion ledger has no duplicate batch IDs before replay.
5. Delete the DLQ message only after a successful replay; record the incident.

## 2. Failed medallion execution

1. Open the Step Functions execution and identify the failed state.
2. Check the Glue job run's `ErrorMessage`, Spark UI, and shuffle spill.
3. If the failure is transient (throttling, concurrent runs), retry the
   execution from the failed state. The workflow is idempotent at batch level.
4. If the failure is data-related, quarantine the batch, fix the Silver rule or
   contract, then rerun Bronze → Silver → DQ → Gold for that batch.
5. Do not manually promote partial Gold data. Verify row counts and DQ status.

## 3. Critical data-quality failure

1. Read the latest item in the `nexus-<env>-dq-results` table (hash key
   `entity`, range key `batch_id`) or run `make dq-report ENV=<env>`.
2. Inspect the failed rule and sample rejected rows in the quarantine prefix.
3. Determine whether the source or the rule is wrong. Never weaken a critical
   rule without a reviewed change and a data-owner approval.
4. After correction, rerun the DQ job and confirm `CriticalFailures = 0`.
5. Gold publication remains blocked until the batch passes.

## 4. Redshift performance regression

1. Check the Redshift Serverless workgroup dashboard: RPU usage, queue time,
   and query duration.
2. Find the slow query in `STL_QUERY`/`SYS_QUERY_HISTORY` and inspect the plan
   with `EXPLAIN`.
3. Verify distribution and sort keys, statistics freshness, and whether a
   full-table scan is caused by a missing predicate.
4. Increase the base capacity only with approval; prefer query fixes and
   workload management first.
5. Record the query fingerprint and the corrective action.

## 5. API 5xx or latency

1. Check the API deployment logs for stack traces and dependency timeouts.
2. Verify Cognito JWKS reachability and clock skew if requests fail at auth.
3. For AI routes, check Bedrock throttling, guardrail interventions, and the
   audit table's error field.
4. Roll back the API image to the previous immutable tag if the defect is in
   application code. Do not disable authentication to restore service.
5. Confirm the health endpoint and a read-only dataset request after rollback.

## 6. AI incident or suspected prompt injection

1. Preserve the audit record (`request_id`, SQL, status, latency, tokens).
2. Determine whether the SQL guard rejected the request or whether a response
   contained sensitive content. Do not execute any SQL copied from a model
   response outside the guarded pipeline.
3. If a new bypass is suspected, disable the assistant route via the feature
   flag or API deployment, rotate the Bedrock guardrail if credentials may have
   leaked, and open a security incident.
4. Add a regression case to `ai/evaluation/golden_cases.yml` before re-enabling.

## 7. Cost anomaly

1. Review Cost Explorer by service, tag, and usage type.
2. Check Redshift RPU hours, Glue DPU-hours, Bedrock token spend, NAT data
   processing, and CloudWatch log ingestion.
3. Pause non-critical schedules, reduce Redshift base capacity, and tighten
   lifecycle rules with approval.
4. Confirm the monthly budget notification recipients and document the change.

## Escalation

| Severity | Example | Response |
| --- | --- | --- |
| SEV-1 | Data breach, public bucket, destructive SQL executed | Security on-call immediately; preserve evidence |
| SEV-2 | Production pipeline down, critical DQ failure | Data platform on-call within 15 minutes |
| SEV-3 | Degraded performance, non-critical alarm | Next business day |
| SEV-4 | Cosmetic dashboard issue | Backlog |

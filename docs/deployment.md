# Deployment

- **Audience:** DevOps, platform engineers
- **Scope:** Bootstrap, environments, artifacts, CI/CD, rollback, troubleshooting
- **Last reviewed:** 2026-12-14

Nexus deploys with Terraform and GitHub Actions. The repository contains three
root modules (`dev`, `staging`, `prod`) that share versioned modules under
`infrastructure/terraform/modules`. State is remote in S3 with DynamoDB locking.

> **Status:** the Terraform has been formatted and locally validated; no live
> AWS account was used in this build. Commands below are the intended deployment
> path and require an AWS account, Bedrock model access, and explicit approval
> for staging/production.

## Prerequisites

- Terraform ≥ 1.6, AWS CLI v2, Python 3.11+, Node.js 20+, Make
- An AWS account and region with Bedrock model access (Claude 3.5 Sonnet and
  Titan Embeddings V2)
- A GitHub repository with OIDC configured if using the CD workflow
- Permission to create IAM roles, VPCs, KMS keys, S3 buckets, Redshift
  Serverless, Glue, Lambda, Step Functions, EventBridge, SQS, DynamoDB,
  OpenSearch Serverless, Cognito, and CloudWatch resources

## 1. Bootstrap remote state

```bash
make bootstrap ENV=dev
```

This creates the S3 state bucket (versioned, encrypted, public access blocked)
and the DynamoDB lock table. The bootstrap module is intentionally separate so
it can be applied once with local state or a dedicated admin role.

## 2. Configure the environment

```bash
cp infrastructure/terraform/environments/dev/terraform.tfvars.example \
   infrastructure/terraform/environments/dev/terraform.tfvars
```

Set at minimum `aws_account_id`, `aws_region`, `project`, `environment`,
`alarm_email`, and `monthly_budget_usd`. Do not commit `terraform.tfvars`.
Backend configuration is supplied with `-backend-config=backend.hcl`; copy the
example and replace the bucket/table names.

## 3. Initialize and validate

```bash
make init ENV=dev
make fmt
make validate ENV=dev
make plan ENV=dev
```

`terraform validate` checks module contracts, variable types, and provider
schemas without creating resources. `terraform plan` shows the full change set;
review IAM, public access, encryption, and destructive changes before applying.

## 4. Apply development

```bash
make apply ENV=dev CONFIRM=yes
```

The first apply creates the VPC, KMS keys, buckets, DynamoDB tables, SQS queues,
IAM roles, Glue databases/jobs, Redshift Serverless namespace/workgroup,
OpenSearch collection, Bedrock Knowledge Base/guardrail, Cognito pool, Lambda,
Step Functions, EventBridge rules, and CloudWatch dashboard/alarms. It does not
load data or deploy the API/frontend.

## 5. Build and upload artifacts

```bash
.venv/bin/python scripts/build_artifacts.py --upload --bucket "$(terraform -chdir=infrastructure/terraform/environments/dev output -raw artifacts_bucket_name)"
```

Artifacts are written to `dist/` (git-ignored):

- `dist/lambda/ingestion.zip` — handler, manifest, validator, ledger, contracts,
  and the `jsonschema` dependency.
- `dist/glue/nexus_glue_common.zip` — shared Spark helpers, DQ rules, and the
  warehouse loader module.
- `dist/glue/<job>.py` — Bronze-to-Silver, DQ, Silver-to-Gold, Iceberg
  maintenance, and warehouse load entry points.

The Lambda artifact key is controlled by `lambda_ingestion_artifact_key`
(default `lambda/ingestion.zip`). Upload before the first S3 notification, or
the Lambda invocation will fail with `AccessDenied`/`NoSuchKey`.

## 6. Initialize the warehouse

```bash
.venv/bin/python scripts/init_warehouse.py \
  --workgroup "$(terraform -chdir=infrastructure/terraform/environments/dev output -raw redshift_workgroup_name 2>/dev/null || echo nexus-dev-wg)" \
  --database analytics \
  --secret-arn "$(terraform -chdir=infrastructure/terraform/environments/dev output -raw redshift_admin_secret_arn)"
```

This applies the DDL files through the Redshift Data API. The script splits
statements on semicolons while preserving dollar-quoted procedure bodies. For a
dry run, add `--dry-run`.

## 7. Seed and run the pipeline

```bash
make seed ENV=dev
make run-pipeline ENV=dev
make dq-report ENV=dev
```

`seed` generates 24 months of synthetic retail data and uploads Bronze objects
plus manifests. `run-pipeline` starts the medallion state machine manually for
a backfill; normal S3 uploads trigger it automatically through SQS and Lambda.
`dq-report` reads the DynamoDB DQ results table.

## 8. Run the application locally

```bash
cp application/backend/.env.example application/backend/.env
cp application/frontend/.env.example application/frontend/.env
make backend-dev
make frontend-dev
```

For a local demo without Cognito, set `NEXUS_AUTH_DISABLED=true` in the backend
`.env`. Never enable this in a deployed environment. The frontend runs in demo
mode when `VITE_API_URL` is empty; set it to the API URL to use live data.

## 9. CI/CD

The CI workflow (`.github/workflows/ci.yml`) runs on every pull request:

- Python: Ruff, mypy, pytest, coverage, AI golden cases, Bandit, pip-audit.
- Terraform: `fmt -check`, `init -backend=false`, `validate` for all three envs.
- Frontend: `npm ci`, ESLint, `npm run build`.
- Security: secret scanning, dependency review, npm audit.

The CD workflow (`.github/workflows/cd.yml`) runs after CI on `main`:

1. Builds and uploads artifacts to the environment bucket.
2. Assumes the GitHub OIDC role with a short-lived token.
3. Runs `terraform plan`; posts the plan summary to the workflow log.
4. Applies only after a GitHub Environment approval for staging/production.

Production deployment is never automatic. The workflow uses the `production`
GitHub Environment with required reviewers.

## Rollback

| Layer | Rollback |
| --- | --- |
| Application | Redeploy the previous immutable image/tag; keep the API backward compatible |
| Glue scripts | Re-upload the previous artifact version from S3 versioning |
| Lambda | Update the function to the previous S3 object version |
| Infrastructure | `terraform plan` with the previous commit; apply only reviewed changes |
| Data | Replay from Bronze; never delete Bronze or audit records |
| Warehouse | Reload the previous Gold export snapshot; verify DQ first |

Terraform state is versioned in S3; enable bucket versioning and restrict
`DeleteObject` on the state bucket. Do not edit state by hand.

## Troubleshooting

| Symptom | Likely cause | Fix |
| --- | --- | --- |
| `terraform init` cannot download provider | Network/proxy or registry rate limit | Use a plugin cache/mirror; retry |
| `NoSuchKey` from Lambda | Artifact not uploaded | Run `build_artifacts.py --upload` |
| S3 notification not triggering | Bucket notification conflict or wrong suffix | Check `aws_s3_bucket_notification`, only one notification config per bucket |
| Glue job `ModuleNotFoundError` | Common zip not on `--extra-py-files` | Upload the zip and check the Glue job argument |
| Redshift COPY access denied | Redshift IAM role cannot read the lake or KMS | Check role policy and KMS grant |
| API 401 | Cognito issuer/audience mismatch or expired token | Check `NEXUS_COGNITO_*`, clock, token type |
| NL2SQL rejected | Guard detected PII/DML/unknown object | Read the validation reason; add a golden case if legitimate |

## Cost guardrails before apply

Set `monthly_budget_usd` (default 150 in dev), `redshift_base_capacity` (8),
`redshift_max_capacity` (64), `log_retention_days` (30), and keep `enable_nat`
false. Review the plan for Redshift RPU-hours, OpenSearch OCU-hours, NAT, and
CloudWatch log volume. Destroy development environments when not in use.

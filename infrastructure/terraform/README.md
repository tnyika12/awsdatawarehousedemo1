# Terraform infrastructure

This directory provisions the AWS account-level bootstrap and the three Nexus
environments. The environment roots are deliberately identical in structure;
only inputs, state keys, and a small number of environment-specific defaults
differ.

```text
infrastructure/terraform/
├── bootstrap/                 # Applied once per AWS account/region
│   ├── main.tf                # KMS key, state bucket, lock table
│   └── terraform.tfstate      # Local state for bootstrap only
├── modules/                   # 16 reusable, provider-agnostic modules
│   ├── networking/
│   ├── kms/
│   ├── s3-data-lake/
│   ├── dynamodb/
│   ├── sqs/
│   ├── iam/
│   ├── glue/
│   ├── lakeformation/
│   ├── lambda/
│   ├── step-functions/
│   ├── eventbridge/
│   ├── redshift-serverless/
│   ├── opensearch-serverless/
│   ├── bedrock/
│   ├── cognito/
│   └── cloudwatch/
└── environments/
    ├── dev/                   # Root module, state key env/dev/terraform.tfstate
    ├── staging/               # Root module, state key env/staging/terraform.tfstate
    └── prod/                  # Root module, state key env/prod/terraform.tfstate
```

## 1. Bootstrap once per account and region

`bootstrap/` is a separate root module. It creates the encrypted, versioned S3
bucket and DynamoDB lock table that every environment uses for remote state.
It runs with local state because the backend it configures does not exist yet.

```bash
cd infrastructure/terraform/bootstrap
cp terraform.tfvars.example terraform.tfvars
terraform init
terraform apply
```

The bootstrap outputs feed each environment's `backend.hcl`:

```hcl
bucket         = "nexus-terraform-state-<account-id>"
key            = "env/dev/terraform.tfstate"
region         = "us-east-1"
encrypt        = true
kms_key_id     = "alias/nexus-terraform-state"
dynamodb_table = "nexus-terraform-locks"
```

All environments share the bucket and lock table but use different state keys,
so plans in different environments do not contend for the same lock.

## 2. Reusable modules

Every module follows the same contract: `main.tf`, `variables.tf`,
`outputs.tf`, `versions.tf`, and `README.md`. Modules do not declare providers
or backends; the environment root supplies them. The full input/output
contract is in [CONVENTIONS.md](CONVENTIONS.md).

| Layer | Modules | Responsibility |
| --- | --- | --- |
| Foundation | `kms`, `networking` | Customer-managed keys, VPC, three private subnets, gateway and interface endpoints, security groups, flow logs |
| Storage | `s3-data-lake`, `dynamodb`, `sqs` | Lake/artifacts/logs buckets, ingestion ledger and metadata tables, ingestion/pipeline/AI queues with DLQs |
| Access | `iam`, `lakeformation` | Workload roles, GitHub OIDC deploy role, Lake Formation registration and grants |
| Processing | `glue`, `lambda`, `step-functions`, `eventbridge` | Glue catalog/jobs/security configuration, ingestion function, medallion state machine, schedules |
| Warehouse | `redshift-serverless` | Namespace, workgroup, admin secret, RPU limits, private subnet placement |
| AI | `opensearch-serverless`, `bedrock`, `cognito` | Vector collection, guardrail, Knowledge Base, user pool and groups |
| Operations | `cloudwatch` | Log groups, alarms, SNS alerts, dashboard, AWS Budget |

## 3. Composition order inside every environment

The environment root in `main.tf` wires modules in dependency order:

```text
KMS
 ├─→ Networking ──────────────────────────────┐
 ├─→ S3 ──→ SQS ──→ IAM ──→ Glue ──→ Lake Formation
 ├─→ DynamoDB ────────┘          │
 └─→ Redshift ← Networking ──────┤
     OpenSearch ← KMS ───────────┤
     Bedrock ← OpenSearch/S3/IAM┤
     Cognito                    │
     CloudWatch ← KMS ──────────┘

ingestion.tf
  S3 notifications ──→ SQS ──→ Lambda ──→ Step Functions ──→ Glue jobs
```

The important data flows are:

1. **KMS** is created first because every other module receives a key ARN.
2. **S3, DynamoDB, and SQS** create the durable resources.
3. **IAM** receives those ARNs and creates least-privilege workload roles.
4. **Glue and Lake Formation** register the lake databases and grant access.
5. **Redshift** is placed in the private subnets with its own KMS key, security
   group, IAM role, admin secret, and monthly RPU limit.
6. **OpenSearch and Bedrock** form the RAG path; Cognito supplies application
   identity.
7. **CloudWatch** receives every log group name and alarm definition.
8. **ingestion.tf** connects the modules: S3 CSV/NDJSON notifications fan into
   the ingestion SQS queue, the Lambda validates and starts the medallion
   workflow, and Step Functions runs the five Glue jobs.

The medallion ASL file is read at plan time and its job-name placeholders are
replaced with the Glue job names and SNS topic ARN. This keeps the workflow
definition versioned outside Terraform without hard-coding physical names.

## 4. What differs between dev, staging, and prod

`main.tf`, `locals.tf`, `ingestion.tf`, `outputs.tf`, and `versions.tf` are
identical across the three environments. The differences are inputs in
`variables.tf` and `terraform.tfvars`, plus conditional behavior driven by
`var.environment`.

| Setting | Dev | Staging | Prod |
| --- | --- | --- | --- |
| State key | `env/dev/terraform.tfstate` | `env/staging/terraform.tfstate` | `env/prod/terraform.tfstate` |
| Redshift base RPU | 8 | 32 | 64 |
| Redshift max RPU | 64 | 128 | 256 |
| Monthly RPU limit | 100 | 400 | 1000 |
| Monthly AWS budget | $150 | $400 | $1500 |
| Log retention | 30 days | 60 days | 90 days |
| NAT Gateway | Off | Off | Off |
| Bedrock invocation logging | Off | Off | On |
| Lake Formation data-lake settings | Managed | Managed | Not overwritten |
| Cognito deletion protection | Off | Off | On |
| Cognito MFA | Optional | Optional | Required |

`var.environment` also flows into names (`nexus-dev-*`), tags, Glue database
names (`nexus_dev_lake`, `nexus_staging_lake`, `nexus_prod_lake`), and the
workflow definition. The `project` input remains `nexus` for resource naming;
the GitHub repository name is independent.

## 5. State and deployment workflow

Each environment has its own state object, IAM role, VPC, lake, Redshift
workgroup, and Bedrock resources. A plan in one environment cannot modify
another environment's state.

```bash
# From the repository root
make bootstrap ENV=dev                 # once per account/region
make init ENV=dev                      # reads environments/dev/backend.hcl
make plan ENV=dev
make apply ENV=dev CONFIRM=yes         # explicit approval

make validate ENV=staging              # init -backend=false + validate
```

The CD workflow uses the same layout with GitHub OIDC: it assumes a per-environment
role, supplies the state bucket and lock table through `-backend-config`, and
requires a protected GitHub Environment approval before apply.

## 6. Adding a module or environment

To add a module:

1. Create `modules/<name>/{main,variables,outputs,versions}.tf` and `README.md`.
2. Follow the naming, tagging, typed-variable, and validation rules in
   [CONVENTIONS.md](CONVENTIONS.md).
3. Add a `module "<name>"` block to `environments/dev/main.tf`.
4. Mirror the block into staging and prod, adding only input differences.
5. Run `terraform fmt -recursive` and `terraform validate` in all three roots.

To add an environment, copy the `environments/dev` directory, change the
`environment` default, create a new `backend.hcl` with a unique state key, and
add it to the CI/CD matrix. Keep `main.tf`, `locals.tf`, and `ingestion.tf`
identical to the other environments.

## 7. Validation performed

```bash
terraform -chdir=infrastructure/terraform fmt -check -recursive
for env in dev staging prod; do
  terraform -chdir=infrastructure/terraform/environments/$env init -backend=false -input=false
  terraform -chdir=infrastructure/terraform/environments/$env validate
done
```

All three environments pass. No `terraform apply` has been run against AWS;
runtime behavior still requires a live deployment and smoke test.

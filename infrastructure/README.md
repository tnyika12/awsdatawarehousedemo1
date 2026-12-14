# Infrastructure

All AWS infrastructure is defined with Terraform. Nothing in this directory is applied automatically by the repository; deployment requires an AWS account, a configured backend, and explicit approval.

## Layout

```text
terraform/
├── bootstrap/          # One-time state bucket and DynamoDB lock table
├── modules/            # Reusable, environment-agnostic modules
└── environments/
    ├── dev/            # Development root module
    ├── staging/        # Staging root module
    └── prod/           # Production root module
```

Each environment directory contains `main.tf`, `variables.tf`, `outputs.tf`, `providers.tf`, `backend.hcl.example`, and `terraform.tfvars.example`. Copy the examples before running `make init`.

## Conventions

- Resource names follow `nexus-<env>-<component>`.
- Every resource receives the standard tags from the `default_tags` provider block.
- Modules never create providers or backends; they receive configured providers from the root.
- No credentials, account IDs, or state files are committed. Account IDs are passed as variables or discovered through data sources.
- KMS keys, IAM roles, and log groups are created per environment, never shared across environments.

## Validation

```bash
make fmt
make validate ENV=dev
make validate ENV=staging
make validate ENV=prod
```

Validation runs `terraform fmt -check`, `terraform init -backend=false`, and `terraform validate`. It does not contact AWS beyond downloading providers.

## Deployment order

1. `make bootstrap ENV=dev` creates the remote state bucket and lock table.
2. `make init ENV=dev` configures the backend.
3. `make plan ENV=dev` produces a reviewable plan.
4. `make apply ENV=dev CONFIRM=yes` applies it.
5. Repeat for staging and production; production requires a GitHub Environment approval in CI.

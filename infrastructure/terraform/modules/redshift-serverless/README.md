# Redshift Serverless module

Creates an Amazon Redshift Serverless namespace, workgroup, admin credential, and monthly usage limit for the Nexus serving warehouse. The workgroup runs in private subnets with enhanced VPC routing, exports audit logs to CloudWatch Logs, and enforces a 15-minute statement timeout so runaway AI-generated SQL cannot consume unlimited RPUs.

## Resources created

| Resource | Name | Notes |
| --- | --- | --- |
| `random_password.admin` | n/a | 32-character password; special characters restricted to the Redshift-safe set `!#$%^&*()-_=+[]{}|;:,.<>?~`. |
| `aws_secretsmanager_secret.admin` | `<project>-<environment>-redshift-admin` | Encrypted with the supplied KMS key. |
| `aws_secretsmanager_secret_version.admin` | n/a | JSON with `username`, `password`, `engine`, `port`, and `dbname`. |
| `aws_redshiftserverless_namespace.this` | `<prefix>-ns` | Database, admin user, IAM roles, KMS key, and user/connection/user-activity log exports. |
| `aws_redshiftserverless_workgroup.this` | `<prefix>-wg` | Base and maximum RPU capacity, private subnets, enhanced VPC routing, and query monitoring parameters. |
| `aws_redshiftserverless_usage_limit.monthly` | n/a | `serverless-compute` usage capped per month. |

The first ARN in `iam_role_arns` is set as both a namespace IAM role and the namespace `default_iam_role_arn`. Put the read/write pipeline role first if `COPY` and `UNLOAD` statements rely on the default role.

## Workgroup parameters

| Parameter | Value | Reason |
| --- | --- | --- |
| `require_ssl` | `true` | Rejects unencrypted client connections. |
| `enable_user_activity_logging` | `true` | Records user-level activity in `useractivitylog`. |
| `max_query_execution_time` | `900` | Aborts statements after 15 minutes. |
| `auto_mv` | `true` | Allows automatic materialized-view refresh. |
| `search_path` | `analytics` | Unqualified tables resolve to the serving schema. |

`max_capacity` is supported by the AWS provider 5.x series (5.70 and later). Environment roots must use a provider version at or above that release.

## Usage

```hcl
module "redshift" {
  source = "../../modules/redshift-serverless"

  project     = "nexus"
  environment = "dev"

  kms_key_arn        = module.kms.key_arns["redshift"]
  subnet_ids         = module.networking.private_subnet_ids
  security_group_ids = [module.networking.redshift_security_group_id]
  iam_role_arns      = [module.iam.role_arns["redshift"], module.iam.role_arns["glue"]]

  base_capacity      = 8
  max_capacity       = 64
  publicly_accessible = false
  database_name      = "analytics"
  admin_username     = "nexus_admin"
  monthly_rpu_limit  = 100

  tags = local.tags
}
```

## Inputs

| Name | Type | Default | Description |
| --- | --- | --- | --- |
| `project` | `string` | required | First segment of resource names. |
| `environment` | `string` | required | Second segment of resource names. |
| `kms_key_arn` | `string` | required | KMS key for the namespace, admin secret, and log exports. |
| `subnet_ids` | `list(string)` | required | At least three private subnets in three Availability Zones. |
| `security_group_ids` | `list(string)` | required | Security groups attached to the workgroup. |
| `iam_role_arns` | `list(string)` | required | IAM roles for the namespace; the first is the default role. |
| `base_capacity` | `number` | `8` | Base capacity in RPUs (8–512, multiples of 8). |
| `max_capacity` | `number` | `128` | Maximum capacity in RPUs (8–512, multiples of 8, at least `base_capacity`). |
| `publicly_accessible` | `bool` | `false` | Whether the endpoint is publicly reachable. |
| `database_name` | `string` | `"analytics"` | First database in the namespace. |
| `admin_username` | `string` | `"nexus_admin"` | Namespace admin username. |
| `monthly_rpu_limit` | `number` | `100` | Monthly compute limit in RPU-hours. |
| `tags` | `map(string)` | `{}` | Additional tags; overrides the default `Owner` and `CostCenter`. |

## Outputs

| Name | Description |
| --- | --- |
| `namespace_arn` | ARN of the namespace. |
| `namespace_name` | Name of the namespace. |
| `workgroup_arn` | ARN of the workgroup. |
| `workgroup_name` | Name of the workgroup. |
| `workgroup_endpoint` | DNS address of the workgroup endpoint (empty until provisioned). |
| `database_name` | Name of the first database. |
| `admin_secret_arn` | ARN of the admin credential secret. |

## Prerequisites

1. **Three subnets in three Availability Zones.** Redshift Serverless rejects a workgroup with fewer than three subnets. The networking module creates exactly three private subnets.
2. **KMS key policy.** The key must grant `kms:Decrypt`, `kms:GenerateDataKey*`, and `kms:ReEncrypt*` to `redshift-serverless.amazonaws.com` with `kms:ViaService = redshift-serverless.<region>.amazonaws.com`. The KMS module's default `redshift` key only lists `redshift.amazonaws.com`; add `redshift-serverless.amazonaws.com` to that key's `service_principals` in the environment root.
3. **IAM role.** The roles in `iam_role_arns` must be assumable by `redshift-serverless.amazonaws.com` and carry the S3, Glue Data Catalog, and CloudWatch Logs permissions the warehouse needs. The IAM module's `redshift` role already trusts both `redshift.amazonaws.com` and `redshift-serverless.amazonaws.com`.
4. **Enhanced VPC routing.** `COPY` and `UNLOAD` traffic uses the VPC. The private route table needs the S3 gateway endpoint (created by the networking module) and interface endpoints for Glue, CloudWatch Logs, Secrets Manager, KMS, and STS, or a NAT gateway.
5. **Security groups.** Allow TCP 5439 from the application/Lambda security group to the Redshift security group. The networking module creates `redshift_security_group_id` for this purpose.
6. **Secrets Manager access.** Applications read `admin_secret_arn` with `secretsmanager:GetSecretValue` and must also be able to decrypt with the KMS key.

## Cost notes

Redshift Serverless is billed per **RPU-hour** while the workgroup is active, not per query. In `us-east-1` the on-demand rate is approximately **$0.375 per RPU-hour** (verify the current [Redshift Serverless pricing](https://aws.amazon.com/redshift/pricing/)). With the development default of 8 RPUs, an active workgroup costs about **$3.00 per hour**; the 100 RPU-hour monthly limit caps compute at roughly **$37.50 per month**, excluding storage.

- The workgroup scales between `base_capacity` and `max_capacity` in 8-RPU increments. `max_capacity` bounds a single busy period; `monthly_rpu_limit` bounds the month.
- Redshift Serverless stops after 60 minutes without queries or connections and does not charge for compute while stopped. The first query after idle incurs a cold-start delay.
- Redshift-managed storage is billed separately (approximately $0.024 per GB-month in `us-east-1`). Snapshots and cross-region copies add storage cost.
- The usage limit's default breach action is `log`, so the limit produces an alert and a system-table record but does not stop queries. Change `breach_action` to `deactivate` in the resource if a hard stop is required.
- CloudWatch Logs ingestion and retention for the three log exports are billed by CloudWatch Logs.

## Security notes

The generated password exists in **Terraform state** (`random_password.admin.result` and the namespace's `admin_user_password`) and in **Secrets Manager** as a KMS-encrypted JSON secret. State must use the encrypted, access-controlled S3 backend described in `infrastructure/terraform/bootstrap`; anyone who can read state or run `terraform output -json` with state access can read the password. Rotate by tainting `random_password.admin` and applying, which updates both the namespace and the secret version. Prefer IAM database authentication for applications where possible; the password is intended for bootstrap and break-glass access.

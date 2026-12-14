# Terraform bootstrap

Creates the account-level resources that every environment root module uses for remote state: an S3 bucket, a DynamoDB lock table, and a KMS key that encrypts both.

This is a root module, not a reusable module. It is applied once per AWS account and region, before any environment. It uses local state because the remote backend it configures does not exist yet. Keep the resulting `terraform.tfstate` file in a secure location, such as a password manager or an encrypted administrative bucket.

## Resources

| Resource | Configuration |
| --- | --- |
| KMS key | Rotation enabled, 30-day deletion window, alias `alias/<project>-terraform-state`, key policy grants account root administration plus S3 and DynamoDB access through their regional service endpoints |
| S3 state bucket | Versioning, SSE-KMS with bucket keys, Block Public Access, bucket-owner-enforced ownership, TLS-only bucket policy |
| DynamoDB lock table | Hash key `LockID`, on-demand billing, point-in-time recovery, SSE-KMS |

The bucket does not set `force_destroy`, so Terraform refuses to delete it while it contains state files. Empty the bucket deliberately if you decommission it.

## Usage

```bash
cd infrastructure/terraform/bootstrap
cp terraform.tfvars.example terraform.tfvars
# Edit state_bucket_name with a globally unique name.
terraform init
terraform plan
terraform apply
```

Use the outputs to fill in `environments/<env>/backend.hcl`:

```hcl
bucket         = "nexus-terraform-state-<account-id>"
key            = "env/dev/terraform.tfstate"
region         = "us-east-1"
encrypt        = true
kms_key_id     = "alias/nexus-terraform-state"
dynamodb_table = "nexus-terraform-locks"
```

Each environment uses a different `key` in the same bucket. The KMS alias is project-scoped, not environment-scoped, because the bucket and key are shared.

## Inputs

| Name | Type | Default | Description |
| --- | --- | --- | --- |
| `project` | `string` | `"nexus"` | Short project identifier used in names and tags. |
| `environment` | `string` | `"dev"` | Environment label applied to resource tags. The bucket and table are shared by all environments. |
| `aws_region` | `string` | `"us-east-1"` | Region for the bucket, table, and key. |
| `state_bucket_name` | `string` | required | Globally unique S3 bucket name for remote state. |
| `lock_table_name` | `string` | `"nexus-terraform-locks"` | DynamoDB table used for state locking. |
| `tags` | `map(string)` | `{}` | Additional tags. Overrides the default `Owner` and `CostCenter` values. |

## Outputs

| Name | Description |
| --- | --- |
| `state_bucket_name` | S3 bucket that stores Terraform remote state. |
| `lock_table_name` | DynamoDB table used for state locking. |
| `kms_key_arn` | ARN of the KMS key that encrypts the state bucket and lock table. |

## Notes

- S3 bucket names are globally unique. The example uses an account ID suffix placeholder to reduce collisions; replace it with your account ID before applying.
- State locking requires DynamoDB permissions in addition to S3 permissions for the principal running Terraform.
- The principal running Terraform needs `kms:GenerateDataKey`, `kms:Decrypt`, `kms:DescribeKey`, and `kms:CreateGrant` on the bootstrap key. The key policy delegates these actions to the account; the principal still needs an IAM policy that allows them.
- The lock table is shared by all environments. Terraform locks a specific state object, not the whole table, so concurrent plans in different environments do not block each other.
- Bootstrap resources carry `Project`, `Environment`, `ManagedBy`, `Owner`, and `CostCenter` tags through the provider `default_tags` block.

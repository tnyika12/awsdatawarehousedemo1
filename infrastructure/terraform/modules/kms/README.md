# KMS module

Creates one customer-managed KMS key per entry in the `keys` map. Each key has rotation enabled, a 30-day deletion window, an alias named `alias/<project>-<environment>-<key>`, and a key policy that allows the account root to administer the key and allows the listed AWS services to use it.

## Key policy

Every key policy contains two kinds of statements.

1. **Account administration.** The account root principal receives `kms:*`. This lets IAM policies in the account delegate key usage to roles and users. Without this statement, the key cannot be used by any principal other than those named directly in the policy.
2. **Service access.** Each principal in `service_principals` receives `kms:Decrypt`, `kms:GenerateDataKey*`, and `kms:ReEncrypt*`. The statement is restricted to requests made through the service by two conditions:
   - `kms:ViaService` equals the service endpoint in the current region, for example `logs.us-east-1.amazonaws.com` for `logs.amazonaws.com`.
   - `kms:CallerAccount` equals the current account, which prevents another account from using the key through a confused-deputy request.

The module strips the `.amazonaws.com` suffix from the principal and appends the region. `logs.amazonaws.com` therefore becomes `logs.<region>.amazonaws.com`, and China partition principals ending in `.amazonaws.com.cn` become `<service>.<region>.amazonaws.com.cn`.

## Usage

```hcl
module "kms" {
  source = "../../modules/kms"

  project     = "nexus"
  environment = "dev"
  aws_region  = "us-east-1"

  keys = {
    lake = {
      description        = "S3 data lake encryption"
      service_principals = ["s3.amazonaws.com"]
    }
    logs = {
      description        = "CloudWatch Logs encryption"
      service_principals = ["logs.amazonaws.com"]
    }
    dynamodb = {
      description        = "DynamoDB table encryption"
      service_principals = ["dynamodb.amazonaws.com"]
    }
  }

  tags = local.tags
}

resource "aws_s3_bucket_server_side_encryption_configuration" "example" {
  bucket = aws_s3_bucket.example.id

  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm     = "aws:kms"
      kms_master_key_id = module.kms.key_arns["lake"]
    }
  }
}
```

## Inputs

| Name | Type | Default | Description |
| --- | --- | --- | --- |
| `project` | `string` | required | First segment of key aliases and resource names. |
| `environment` | `string` | required | Second segment of key aliases and resource names. |
| `aws_region` | `string` | `null` | Region used for `kms:ViaService` values. Falls back to the provider region. |
| `keys` | `map(object({ description = string, service_principals = list(string) }))` | `{}` | Keys to create, keyed by short name. |
| `tags` | `map(string)` | `{}` | Additional tags. Overrides the default `Owner` and `CostCenter` values. |

## Outputs

| Name | Description |
| --- | --- |
| `key_arns` | Map of key name to key ARN. |
| `key_ids` | Map of key name to key ID. |
| `aliases` | Map of key name to alias name. |

## Notes

- Service principals must be regional service principals such as `glue.amazonaws.com`, not IAM ARNs.
- A key with an empty `service_principals` list is valid. It can still be used through IAM policies because the account root statement delegates administration.
- KMS key policies do not grant permissions to IAM roles directly. Roles still need `kms:Decrypt`, `kms:GenerateDataKey`, and related actions in their IAM policies, and the key policy must allow the account to delegate those actions.
- The module reads the current account, partition, and region with data sources. No account ID is hard-coded.
- Aliases are not unique across regions. Apply the module once per region.

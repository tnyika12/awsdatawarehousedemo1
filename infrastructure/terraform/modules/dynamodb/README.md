# DynamoDB module

Creates on-demand DynamoDB tables from a map. Every table uses SSE-KMS with the supplied key, point-in-time recovery by default, and an optional TTL attribute. Table names follow `<project>-<environment>-<purpose>`, with underscores in map keys converted to hyphens.

## Usage

```hcl
module "dynamodb" {
  source = "../../modules/dynamodb"

  project     = "nexus"
  environment = "dev"
  kms_key_arn = module.kms.key_arns["dynamodb"]

  tables = {
    ingestion_ledger = {
      hash_key               = "idempotency_key"
      ttl_attribute          = "expires_at"
      point_in_time_recovery = true
    }
    pipeline_runs = {
      hash_key  = "pipeline_name"
      range_key = "run_id"
    }
    app_metadata = {
      hash_key               = "pk"
      range_key              = "sk"
      point_in_time_recovery = false
    }
  }

  tags = local.tags
}
```

This creates `nexus-dev-ingestion-ledger`, `nexus-dev-pipeline-runs`, and `nexus-dev-app-metadata`. The output maps remain keyed by the input keys (`ingestion_ledger`, `pipeline_runs`, `app_metadata`) so callers can look up ARNs without repeating the name transformation.

## Inputs

| Name | Type | Default | Description |
| --- | --- | --- | --- |
| `project` | `string` | required | Project identifier used in table names. |
| `environment` | `string` | required | Environment used in table names. |
| `kms_key_arn` | `string` | required | KMS key for server-side encryption. |
| `tables` | `map(object({ hash_key = string, range_key = optional(string), ttl_attribute = optional(string), point_in_time_recovery = optional(bool, true) }))` | `{}` | Tables to create, keyed by purpose. |
| `tags` | `map(string)` | `{}` | Additional tags. Overrides the default `Owner` and `CostCenter` values. |

## Outputs

| Name | Description |
| --- | --- |
| `table_names` | Map of input key to table name. |
| `table_arns` | Map of input key to table ARN. |

## Notes

- **Key types.** Every hash key and range key is a string attribute (`S`). The platform uses string identifiers such as idempotency keys, run IDs, and composite `pk`/`sk` values.
- **Empty strings.** `range_key` and `ttl_attribute` may be `null` or an empty string. Both mean "not configured", which keeps `terraform.tfvars` files readable.
- **Billing.** All tables use `PAY_PER_REQUEST`. There is no provisioned capacity input.
- **Point-in-time recovery.** Defaults to `true`. Set it to `false` for small, rebuildable metadata tables to reduce cost.
- **TTL.** TTL is enabled only when `ttl_attribute` is set. DynamoDB deletes expired items asynchronously, usually within 48 hours.
- **Encryption.** The KMS key policy must allow the DynamoDB service principal through `kms:ViaService = dynamodb.<region>.amazonaws.com`. The KMS module creates that statement for a key with `service_principals = ["dynamodb.amazonaws.com"]`.

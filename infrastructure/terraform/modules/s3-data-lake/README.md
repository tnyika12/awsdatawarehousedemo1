# S3 data lake module

Creates the three buckets that hold the platform's data and audit records:

| Bucket | Name | Purpose |
| --- | --- | --- |
| Lake | `<project>-<environment>-lake-<account_id>` | Bronze, Silver, and Gold medallion data |
| Artifacts | `<project>-<environment>-artifacts-<account_id>` | Glue scripts, Lambda packages, and deployment artifacts |
| Logs | `<project>-<environment>-logs-<account_id>` | S3 server access logs and CloudTrail logs |

All three buckets use versioning, SSE-KMS with the supplied key and bucket keys, Block Public Access, bucket-owner-enforced ownership, and a TLS-only bucket policy. The lake and artifacts buckets deliver server access logs to the logs bucket.

## Lifecycle rules

**Lake bucket**

| Rule | Scope | Action |
| --- | --- | --- |
| Bronze archive | `bronze/` | Transition to `GLACIER_IR` after 90 days, expire after 400 days |
| Silver archive | `silver/` | Transition to `STANDARD_IA` after 30 days, expire after 730 days |
| Gold tiering | `gold/` | Transition to `INTELLIGENT_TIERING` after 90 days |
| Incomplete uploads | Whole bucket | Abort after 7 days |
| Noncurrent versions | Whole bucket | Expire after 30 days |

**Artifacts bucket**

| Rule | Scope | Action |
| --- | --- | --- |
| Noncurrent versions | Whole bucket | Expire after 90 days |
| Incomplete uploads | Whole bucket | Abort after 7 days |

**Logs bucket**

| Rule | Scope | Action |
| --- | --- | --- |
| Archive and expire | Whole bucket | Transition to `GLACIER_IR` after 30 days, expire after 365 days |
| Incomplete uploads | Whole bucket | Abort after 7 days |
| Noncurrent versions | Whole bucket | Expire after 30 days |

Objects smaller than 128 KB do not transition to Glacier Instant Retrieval under the default lifecycle minimum object size. Access log objects are often small, so many of them remain in their current storage class until they expire.

## Bucket policies

The lake and artifacts buckets have a single policy statement that denies every S3 action when `aws:SecureTransport` is false.

The logs bucket policy contains that TLS statement plus two service statements:

- `cloudtrail.amazonaws.com` can call `s3:PutObject` on the bucket. The statement requires `aws:SourceArn` to match the trail ARN and `aws:SourceAccount` to match the account. When `cloudtrail_trail_arn` is null, the SourceArn condition matches any trail in the current account and region (`...:trail/*`).
- `logging.s3.amazonaws.com` can call `s3:PutObject` under `access-logs/`. The statement requires `aws:SourceArn` to match the lake or artifacts bucket ARN and `aws:SourceAccount` to match the account. Server access logging identifies the source bucket in `aws:SourceArn`; there is no separate `s3:SourceBucket` condition key.

The logs bucket does not log to itself. S3 writes access log records for deliveries into the target bucket, so enabling self-logging would create recursive log growth.

## Usage

```hcl
module "s3" {
  source = "../../modules/s3-data-lake"

  project     = "nexus"
  environment = "dev"
  account_id  = data.aws_caller_identity.current.account_id
  kms_key_arn = module.kms.key_arns["lake"]

  # Optional: restrict CloudTrail delivery to a specific trail.
  cloudtrail_trail_arn = module.cloudtrail.trail_arn

  tags = local.tags
}
```

## Inputs

| Name | Type | Default | Description |
| --- | --- | --- | --- |
| `project` | `string` | required | Project identifier used in bucket names. |
| `environment` | `string` | required | Environment used in bucket names. |
| `account_id` | `string` | required | 12-digit AWS account ID appended to bucket names. |
| `kms_key_arn` | `string` | required | KMS key for default encryption on all buckets. |
| `cloudtrail_trail_arn` | `string` | `null` | Optional trail ARN allowed to write CloudTrail logs. |
| `tags` | `map(string)` | `{}` | Additional tags. Overrides the default `Owner` and `CostCenter` values. |

## Outputs

| Name | Description |
| --- | --- |
| `lake_bucket_name` | Name of the data lake bucket. |
| `lake_bucket_arn` | ARN of the data lake bucket. |
| `artifacts_bucket_name` | Name of the artifacts bucket. |
| `artifacts_bucket_arn` | ARN of the artifacts bucket. |
| `logs_bucket_name` | Name of the logs bucket. |
| `logs_bucket_arn` | ARN of the logs bucket. |

## Notes

- Bucket names include the account ID because S3 names are globally unique and the project and environment alone may collide.
- Bucket policies are applied after the public access block to avoid S3 rejecting a policy that would make the bucket public.
- Access logging is enabled after the logs bucket policy exists, because S3 validates the target bucket permissions when logging is configured.
- Lifecycle configuration depends on versioning so that S3 accepts noncurrent version rules without a race.
- The module creates no IAM resources. Workload roles receive bucket permissions from the IAM module.

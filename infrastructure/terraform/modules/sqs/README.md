# SQS module

Creates SQS queues from a map, with an optional dead-letter queue per queue. Every queue uses SSE-KMS with the supplied key, a 14-day retention default, and a TLS-only queue policy.

## Usage

```hcl
module "sqs" {
  source = "../../modules/sqs"

  project     = "nexus"
  environment = "dev"
  kms_key_arn = module.kms.key_arns["sqs"]

  queues = {
    ingestion = {
      visibility_timeout_seconds = 300
      message_retention_seconds  = 1209600
      max_receive_count          = 5
      create_dlq                 = true
    }
    pipeline_events = {
      visibility_timeout_seconds = 600
      max_receive_count          = 3
    }
    notifications = {
      create_dlq = false
    }
  }

  tags = local.tags
}
```

This creates `nexus-dev-ingestion`, `nexus-dev-ingestion-dlq`, `nexus-dev-pipeline-events`, `nexus-dev-pipeline-events-dlq`, and `nexus-dev-notifications`. Underscores in map keys become hyphens in queue names.

## Dead-letter queues

When `create_dlq` is true, the module creates `<queue-name>-dlq` with the same visibility timeout and retention period as the main queue. The main queue's redrive policy sets `deadLetterTargetArn` to that DLQ and `maxReceiveCount` to the configured value.

The DLQ is defined before the main queue in the configuration. The main queue references the DLQ ARN, so Terraform creates the DLQ first even when the graph is built from scratch. DLQs also receive the same encryption and TLS-only policy as main queues.

## Inputs

| Name | Type | Default | Description |
| --- | --- | --- | --- |
| `project` | `string` | required | Project identifier used in queue names. |
| `environment` | `string` | required | Environment used in queue names. |
| `kms_key_arn` | `string` | required | KMS key for queue encryption. |
| `queues` | `map(object({ visibility_timeout_seconds = optional(number, 30), message_retention_seconds = optional(number, 1209600), max_receive_count = optional(number, 5), create_dlq = optional(bool, true) }))` | `{}` | Queues to create, keyed by purpose. |
| `tags` | `map(string)` | `{}` | Additional tags. Overrides the default `Owner` and `CostCenter` values. |

## Outputs

| Name | Description |
| --- | --- |
| `queue_urls` | Map of input key to main queue URL. |
| `queue_arns` | Map of input key to main queue ARN. |
| `dlq_urls` | Map of input key to DLQ URL for queues with `create_dlq = true`. |
| `dlq_arns` | Map of input key to DLQ ARN for queues with `create_dlq = true`. |

The DLQ outputs are keyed by the main queue's input key, not by the DLQ name. A lookup such as `module.sqs.dlq_arns["ingestion"]` returns the ARN of `nexus-dev-ingestion-dlq`.

## Notes

- **Retention.** `message_retention_seconds` defaults to `1209600` (14 days), the SQS maximum. Lower values reduce storage cost for short-lived events.
- **Encryption.** Queues set `kms_master_key_id` and disable SQS-managed encryption. The KMS key policy must allow the SQS service principal through `kms:ViaService = sqs.<region>.amazonaws.com`; the KMS module creates that statement for a key with `service_principals = ["sqs.amazonaws.com"]`.
- **Data key reuse.** `kms_data_key_reuse_period_seconds` is 300 seconds, which reduces KMS request volume while keeping key rotation effects bounded.
- **Policies.** Each queue and DLQ has a queue policy that denies every `sqs:*` action when `aws:SecureTransport` is false. Additional grants, such as allowing SNS to publish or S3 to send notifications, must be merged into this policy by the caller. SQS supports one queue policy per queue, so extend the module rather than attaching a second policy.
- **Name length.** Queue keys are limited to 40 characters so that `<prefix>-<name>-dlq` stays within the 80-character SQS limit for typical project and environment names.
- **FIFO queues.** The module creates standard queues only. Add `fifo_queue` and `content_based_deduplication` inputs if an ordered workload needs a FIFO queue.

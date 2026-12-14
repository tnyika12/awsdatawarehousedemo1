# EventBridge Module

Creates EventBridge rules from a map, with one or more targets per rule. Rules can be schedule-based, event-pattern-based, or both. Targets are flattened into a single map so each target is tracked and updated independently.

## What it creates

| Resource | Purpose |
| --- | --- |
| `aws_cloudwatch_event_rule.this` | One rule per entry in `rules`, named `<project>-<environment>-<key>` with underscores replaced by hyphens. |
| `aws_cloudwatch_event_target.this` | One target per entry in each rule's `targets` list. |

Each target receives a deterministic `target_id` of `<rule-key>-<index>`, so reordering targets changes the target that Terraform manages at each position. Append new targets instead of reordering when you need to avoid replacing existing targets.

For each target:

- `arn` is required.
- `role_arn` is optional and omitted when empty. EventBridge requires a role for targets such as Step Functions state machines, Kinesis streams, and cross-account event buses.
- `input` and `input_path` are mutually exclusive. `input` must be valid JSON when set.
- When neither is set, the matched event is passed through unchanged.

## Usage

```hcl
module "eventbridge" {
  source = "../../modules/eventbridge"

  project     = var.project
  environment = var.environment

  rules = {
    nightly_pipeline = {
      description         = "Start the Bronze to Gold pipeline every night."
      schedule_expression = "cron(0 2 * * ? *)"
      state               = "ENABLED"
      targets = [{
        arn = module.step_functions.state_machine_arns["pipeline"]
        # EventBridge needs a role that trusts events.amazonaws.com and allows
        # states:StartExecution. Create it in the root module.
        role_arn = "arn:aws:iam::${var.account_id}:role/${var.project}-${var.environment}-events"
        input    = jsonencode({ trigger = "schedule", pipeline = "bronze-to-gold" })
      }]
    }

    bronze_object_created = {
      description   = "Validate newly landed Bronze objects."
      event_pattern = jsonencode({
        source      = ["aws.s3"]
        detail-type = ["Object Created"]
        detail = {
          bucket = { name = [module.s3.lake_bucket_name] }
          object = { key = [{ prefix = "bronze/" }] }
        }
      })
      targets = [{
        arn = module.lambda.function_arns["ingest_upload"]
      }]
    }

    pipeline_failures = {
      event_pattern = jsonencode({
        source      = ["aws.states"]
        detail-type = ["Step Functions Execution Status Change"]
        detail = {
          status = ["FAILED", "TIMED_OUT"]
        }
      })
      targets = [{
        arn        = module.sqs.queue_arns["ingestion"]
        input_path = "$.detail.executionArn"
      }]
    }
  }

  tags = local.tags
}
```

The Step Functions target needs a role that trusts `events.amazonaws.com` and allows `states:StartExecution` on the state machine. The IAM module does not create an EventBridge invocation role; add one in the root module or extend the IAM module when the platform starts scheduling Step Functions directly.

## Inputs

| Name | Type | Required | Description |
| --- | --- | --- | --- |
| `project` | `string` | yes | Project name. |
| `environment` | `string` | yes | Deployment environment. |
| `rules` | `map(object)` | no | Rules keyed by stable name. Defaults to `{}`. |
| `tags` | `map(string)` | no | Additional tags merged over the module defaults. Defaults to `{}`. |

Each `rules` object:

```hcl
{
  description         = optional(string, "")
  schedule_expression = optional(string)
  event_pattern       = optional(string)
  state               = optional(string, "ENABLED")
  targets = optional(list(object({
    arn        = string
    role_arn   = optional(string)
    input      = optional(string)
    input_path = optional(string)
  })), [])
}
```

Rule names are limited to 64 characters and may contain only letters, numbers, periods, hyphens, and underscores. Keep map keys short.

## Outputs

| Name | Type | Description |
| --- | --- | --- |
| `rule_arns` | `map(string)` | Rule ARNs keyed by input rule key. |
| `rule_names` | `map(string)` | Rule names keyed by input rule key. |

## Notes and assumptions

- The module creates rules and targets, not the resource policies that allow EventBridge to invoke targets. Lambda targets need an `aws_lambda_permission` with `principal = "events.amazonaws.com"` and a source ARN condition; SNS targets need a topic policy. Create those in the root module.
- `schedule_expression` is only valid on the default event bus. This module does not expose `event_bus_name`; add it if you need custom buses.
- `state = "ENABLED_WITH_ALL_CLOUDTRAIL_MANAGEMENT_EVENTS"` cannot be combined with `schedule_expression`. Use it only for CloudTrail event patterns.
- EventBridge target input is limited to 8,192 characters. Large payloads should use `input_path` to pass a compact reference.
- Dead-letter queues and retry policies are not modeled. Add `dead_letter_config` and `retry_policy` blocks if the root module needs them.

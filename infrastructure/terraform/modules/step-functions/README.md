# Step Functions Module

Creates Step Functions state machines from a map of Amazon States Language definitions, with optional CloudWatch logging for Express workflows and optional X-Ray tracing.

## What it creates

For every entry in `state_machines`:

| Setting | Behavior |
| --- | --- |
| Name | `<project>-<environment>-<key>`, with underscores in the key replaced by hyphens. |
| Type | `STANDARD` (default) or `EXPRESS`. |
| Definition | The caller's ASL JSON string, passed through unchanged. |
| Role | The caller's `role_arn`. |
| Logging | `logging_configuration` is emitted only for `EXPRESS` workflows when `log_group_arn` is set. |
| Log destination | `log_group_arn`, with `:*` appended if it is missing. |
| Execution data | `include_execution_data` from the state machine definition. |
| Log level | `ALL`, `ERROR`, `FATAL`, or `OFF`. |
| X-Ray | `tracing_configuration` is emitted only when `tracing_enabled = true`. |

> **Important:** AWS only supports `logging_configuration` on `EXPRESS` state machines. Standard workflows record execution history in Step Functions and reject the logging block. The module therefore ignores `log_group_arn` for `STANDARD` workflows instead of failing the apply. If you need persistent logs for a Standard workflow, use CloudWatch Logs subscription filters on the state machine's execution history through EventBridge, or switch the workflow to Express where the 5-minute duration limit is acceptable.

## Usage

```hcl
module "step_functions" {
  source = "../../modules/step-functions"

  project     = var.project
  environment = var.environment

  # Optional: only used by EXPRESS state machines. Create a log group named
  # "<project>-<environment>-step-functions" in the CloudWatch module and
  # construct its ARN here.
  log_group_arn = "arn:aws:logs:${var.region}:${var.account_id}:log-group:${var.project}-${var.environment}-step-functions"

  state_machines = {
    pipeline = {
      type          = "STANDARD"
      role_arn      = module.iam.role_arns["sfn"]
      tracing_enabled = true
      definition = jsonencode({
        Comment = "Bronze to Gold pipeline"
        StartAt = "BronzeToSilver"
        States = {
          BronzeToSilver = {
            Type     = "Task"
            Resource = "arn:aws:states:::glue:startJobRun.sync"
            Parameters = {
              JobName = module.glue.job_names["bronze_to_silver"]
            }
            Retry = [{
              ErrorEquals     = ["States.TaskFailed"]
              IntervalSeconds = 30
              MaxAttempts     = 2
              BackoffRate     = 2.0
            }]
            Catch = [{
              ErrorEquals = ["States.ALL"]
              Next        = "NotifyFailure"
            }]
            Next = "SilverToGold"
          }
          SilverToGold = {
            Type     = "Task"
            Resource = "arn:aws:states:::glue:startJobRun.sync"
            Parameters = {
              JobName = module.glue.job_names["silver_to_gold"]
            }
            End = true
          }
          NotifyFailure = {
            Type     = "Task"
            Resource = "arn:aws:states:::sns:publish"
            Parameters = {
              TopicArn = module.cloudwatch.alarm_topic_arn
              Message  = "Pipeline failed"
            }
            End = true
          }
        }
      })
    }

    api_query = {
      type                   = "EXPRESS"
      role_arn               = module.iam.role_arns["api_task"]
      logging_level          = "ALL"
      include_execution_data = false
      definition = jsonencode({
        Comment = "Short-lived API query workflow"
        StartAt = "Done"
        States = {
          Done = {
            Type = "Succeed"
          }
        }
      })
    }
  }

  tags = local.tags
}
```

## Inputs

| Name | Type | Required | Description |
| --- | --- | --- | --- |
| `project` | `string` | yes | Project name. |
| `environment` | `string` | yes | Deployment environment. |
| `state_machines` | `map(object)` | no | State machines keyed by stable name. Defaults to `{}`. |
| `log_group_arn` | `string` | no | CloudWatch log group ARN for Express logging. Defaults to `null`. |
| `tags` | `map(string)` | no | Additional tags merged over the module defaults. Defaults to `{}`. |

Each `state_machines` object:

```hcl
{
  definition             = string
  role_arn               = string
  type                   = optional(string, "STANDARD")
  logging_level          = optional(string, "ERROR")
  include_execution_data = optional(bool, false)
  tracing_enabled        = optional(bool, false)
}
```

## Outputs

| Name | Type | Description |
| --- | --- | --- |
| `state_machine_arns` | `map(string)` | State machine ARNs keyed by input key. |
| `state_machine_names` | `map(string)` | State machine names keyed by input key. |

## Notes and assumptions

- The module does not create the CloudWatch log group. Create it in the CloudWatch module and pass its ARN, so retention and KMS encryption stay under the observability module's control.
- The state machine role must allow `logs:CreateLogStream` and `logs:PutLogEvents` on the log group, plus `xray:PutTraceSegments` and `xray:PutTelemetryRecords` when tracing is enabled. The IAM module's `sfn` role grants logging for `/aws/vendedlogs/states/<prefix>-*` and `<prefix>-*` log groups.
- State machine names must be 80 characters or fewer and may contain only letters, numbers, hyphens, and underscores.
- Definitions are validated as JSON at plan time. The module does not validate that every `Resource` ARN exists or that the ASL is semantically correct; Step Functions validates the definition on create.
- The module does not publish versions or aliases. Set `publish = true` in the root module if you need immutable versions.

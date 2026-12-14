# CloudWatch module

Creates the platform observability baseline: KMS-encrypted CloudWatch log groups from a map, an SNS alert topic with an optional email subscription, a CloudWatch dashboard covering the six critical workload signals, generic metric alarms from a map, and an optional monthly AWS Budgets budget with 80% and 100% notifications.

## Resources created

| Resource | Name | Notes |
| --- | --- | --- |
| `aws_cloudwatch_log_group.this` | map keys | One group per entry in `log_groups`, encrypted with `kms_key_arn`. |
| `aws_sns_topic.alerts` | `<prefix>-alerts` | Receives alarm and budget notifications. |
| `aws_sns_topic_policy.alerts` | n/a | Allows CloudWatch alarms and AWS Budgets to publish; account root administers the topic. |
| `aws_sns_topic_subscription.email` | n/a | Created only when `alarm_email` is non-empty. |
| `aws_cloudwatch_metric_alarm.this` | `<prefix>-<alarm key>` | One alarm per entry in `alarms`; always publishes to the alert topic. |
| `aws_cloudwatch_dashboard.this` | `<prefix>-observability` (default) | JSON body with eight widgets. |
| `aws_budgets_budget.monthly` | `<prefix>-monthly` | Created only when `monthly_budget_usd > 0`. |

## Dashboard

The dashboard body is built with `jsonencode` and uses CloudWatch `SEARCH` expressions instead of hard-coded resource names, so new functions, state machines, jobs, stages, models, and workgroups appear automatically when they start reporting metrics.

| Widget | Signal | Expression |
| --- | --- | --- |
| Text | Dashboard description | n/a |
| Lambda errors | `AWS/Lambda` `Errors` | `SEARCH('{AWS/Lambda} MetricName="Errors"', 'Sum', 300)` |
| Step Functions failures | `AWS/States` `ExecutionsFailed` | `SEARCH('{AWS/States} MetricName="ExecutionsFailed"', 'Sum', 300)` |
| Glue job failures | `Glue` `glue.driver.aggregate.numFailedTasks` | `SEARCH('{Glue} MetricName="glue.driver.aggregate.numFailedTasks"', 'Sum', 300)` |
| Redshift Serverless | `AWS/Redshift-Serverless` `ComputeCapacity` and `QueryDuration` | `SEARCH('{"AWS/Redshift-Serverless"} MetricName="ComputeCapacity"', ...)` and `QueryDuration` |
| API Gateway | `AWS/ApiGateway` `5XXError` and `Latency` | `SEARCH('{AWS/ApiGateway} MetricName="5XXError"', ...)` and `Latency` |
| Bedrock | `AWS/Bedrock` `Invocations`, `InputTokenCount`, `OutputTokenCount` | `SEARCH('{AWS/Bedrock} MetricName="Invocations"', ...)` and token metrics |
| Alarm status | All module alarms in `ALARM` or `INSUFFICIENT_DATA` | Alarm widget with ARNs from `aws_cloudwatch_metric_alarm.this` |

Redshift Serverless does not publish a `CPUUtilization` metric. `ComputeCapacity` (the current RPU count) is the compute-utilization signal for a serverless workgroup, so it is graphed on the left axis against `QueryDuration` on the right axis.

`SEARCH` only returns metrics that have reported data in the last two weeks. A widget is empty until the corresponding workload has run at least once in the Region.

## Usage

```hcl
module "cloudwatch" {
  source = "../../modules/cloudwatch"

  project     = "nexus"
  environment = "dev"
  kms_key_arn = module.kms.key_arns["logs"]

  log_groups = {
    "/aws/lambda/nexus-dev-api"            = 30
    "/aws/states/nexus-dev-ingestion"      = 30
    "/aws/glue/nexus-dev-bronze-to-silver" = 30
  }

  alarm_email = "platform-alerts@example.com"

  alarms = {
    api-5xx = {
      description         = "API Gateway 5xx rate is above the error budget."
      namespace           = "AWS/ApiGateway"
      metric_name         = "5XXError"
      dimensions          = { ApiName = "nexus-dev-api", Stage = "prod" }
      statistic           = "Sum"
      period              = 300
      evaluation_periods  = 2
      datapoints_to_alarm = 2
      threshold           = 5
      comparison_operator = "GreaterThanOrEqualToThreshold"
      treat_missing_data  = "notBreaching"
      alarm_actions       = []
    }
    redshift-query-duration = {
      namespace           = "AWS/Redshift-Serverless"
      metric_name         = "QueryDuration"
      dimensions          = { Workgroup = "nexus-dev-wg" }
      statistic           = "Average"
      period              = 300
      evaluation_periods  = 3
      threshold           = 900000000
      comparison_operator = "GreaterThanThreshold"
      treat_missing_data  = "notBreaching"
      unit                = "Microseconds"
    }
  }

  dashboard_name     = "nexus-dev-observability"
  monthly_budget_usd = 500

  tags = local.tags
}
```

## Inputs

| Name | Type | Default | Description |
| --- | --- | --- | --- |
| `project` | `string` | required | First segment of resource names. |
| `environment` | `string` | required | Second segment of resource names. |
| `kms_key_arn` | `string` | required | KMS key for every log group. |
| `log_groups` | `map(number)` | `{}` | Full log group name to retention in days (0 = never expire). |
| `alarm_email` | `string` | `""` | Optional email subscription for alarms and budgets. |
| `alarms` | `map(object)` | `{}` | Generic metric alarm definitions. |
| `dashboard_name` | `string` | `""` | Dashboard name; defaults to `<prefix>-observability`. |
| `monthly_budget_usd` | `number` | `0` | Monthly cost budget in USD; 0 disables it. |
| `tags` | `map(string)` | `{}` | Additional tags; overrides the default `Owner` and `CostCenter`. |

Each `alarms` entry supports `description`, `namespace`, `metric_name`, `dimensions`, `statistic`, `period`, `evaluation_periods`, `datapoints_to_alarm`, `threshold`, `comparison_operator`, `treat_missing_data`, `unit`, `alarm_actions`, and `ok_actions`. The module prepends its own SNS topic to `alarm_actions`.

## Outputs

| Name | Description |
| --- | --- |
| `alarm_topic_arn` | ARN of the SNS alert topic. |
| `dashboard_name` | Name of the dashboard. |
| `log_group_names` | Sorted list of created log group names. |
| `budget_name` | Budget name, or an empty string when the budget is disabled. |

## Prerequisites

1. **Logs KMS key.** `kms_key_arn` must be a key whose policy allows `logs.<region>.amazonaws.com` to call `kms:Encrypt`, `kms:Decrypt`, and `kms:GenerateDataKey*`. The KMS module's `logs` key is designed for this.
2. **Log group names.** Keys must exactly match the names that Lambda, Step Functions, Glue, API Gateway, and Bedrock use. Creating a group before the service does lets the module control retention and encryption; a mismatch leaves the service-created group unmanaged.
3. **Email confirmation.** AWS sends a confirmation link to `alarm_email`. Alarms and budgets are not delivered until the subscription is confirmed.
4. **Cost Explorer.** AWS Budgets cost budgets use Cost Explorer data. Enable Cost Explorer in the account before relying on budget notifications.
5. **Alarm dimensions.** Dimension names and values must match the metric exactly. A wrong dimension creates an alarm that stays in `INSUFFICIENT_DATA`; use `treat_missing_data = "notBreaching"` for sparse metrics.
6. **Bedrock invocation logging.** The Bedrock module creates and owns its invocation log group when `manage_model_invocation_logging = true`. Do not add that log group name to `log_groups`, because two Terraform resources must not manage the same log group. The dashboard reads Bedrock metrics regardless of which module owns the group.

## Cost notes

- CloudWatch Logs charges for ingestion (approximately $0.50 per GB) and storage (approximately $0.03 per GB-month). Retention and the set of log groups are the main cost controls; the module encrypts groups but does not create subscription filters.
- Custom dashboards are free for the first three per account; additional dashboards cost approximately $3 per dashboard-month. The dashboard itself does not charge per widget.
- Standard-resolution metric alarms cost approximately $0.10 per alarm-month. High-resolution alarms, anomaly-detection alarms, and composite alarms have different prices.
- SNS email notifications have no per-message charge for the email protocol; SMS and mobile push have charges and are not configured here.
- AWS Budgets includes the first two budgets free; additional budgets are charged per day. Budget notifications through SNS are free, but the SNS topic itself follows SNS pricing.
- KMS requests for log group encryption are billed per 10,000 requests; the volume is negligible for typical log traffic.

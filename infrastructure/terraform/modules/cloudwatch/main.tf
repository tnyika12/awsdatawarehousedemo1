data "aws_caller_identity" "current" {}

data "aws_partition" "current" {}

data "aws_region" "current" {}

locals {
  prefix     = "${var.project}-${var.environment}"
  account_id = data.aws_caller_identity.current.account_id
  partition  = data.aws_partition.current.partition
  region     = data.aws_region.current.name

  dashboard_name = var.dashboard_name != "" ? var.dashboard_name : "${local.prefix}-observability"

  tags = merge(
    {
      Owner      = "data-platform"
      CostCenter = "analytics"
    },
    var.tags,
    {
      Project     = var.project
      Environment = var.environment
      ManagedBy   = "terraform"
    }
  )

  # Every widget uses a SEARCH expression rather than a hard-coded resource
  # dimension, so new Lambda functions, state machines, Glue jobs, API stages,
  # models, and workgroups appear automatically. Each SEARCH expression is a
  # one-element array, as required by the dashboard metrics format.
  dashboard_widgets = [
    {
      type   = "text"
      x      = 0
      y      = 0
      width  = 24
      height = 2

      properties = {
        markdown = "# ${local.prefix} platform health\nLambda errors, Step Functions failures, Glue job failures, Redshift Serverless capacity and query duration, API Gateway 5xx/latency, and Bedrock usage. The alarm widget shows only alarms in ALARM or INSUFFICIENT_DATA state."
      }
    },
    {
      type   = "metric"
      x      = 0
      y      = 2
      width  = 8
      height = 6

      properties = {
        title   = "Lambda errors"
        region  = local.region
        view    = "timeSeries"
        stacked = false
        stat    = "Sum"
        period  = 300
        metrics = [
          [{
            expression = "SEARCH('{AWS/Lambda} MetricName=\"Errors\"', 'Sum', 300)"
            id         = "lambda_errors"
            label      = "Errors by function"
            region     = local.region
          }]
        ]
        yAxis  = { left = { min = 0 } }
        legend = { position = "bottom" }
      }
    },
    {
      type   = "metric"
      x      = 8
      y      = 2
      width  = 8
      height = 6

      properties = {
        title   = "Step Functions failures"
        region  = local.region
        view    = "timeSeries"
        stacked = false
        stat    = "Sum"
        period  = 300
        metrics = [
          [{
            expression = "SEARCH('{AWS/States} MetricName=\"ExecutionsFailed\"', 'Sum', 300)"
            id         = "sfn_failures"
            label      = "Failed executions by state machine"
            region     = local.region
          }]
        ]
        yAxis  = { left = { min = 0 } }
        legend = { position = "bottom" }
      }
    },
    {
      type   = "metric"
      x      = 16
      y      = 2
      width  = 8
      height = 6

      properties = {
        title   = "Glue job failures"
        region  = local.region
        view    = "timeSeries"
        stacked = false
        stat    = "Sum"
        period  = 300
        metrics = [
          [{
            expression = "SEARCH('{Glue} MetricName=\"glue.driver.aggregate.numFailedTasks\"', 'Sum', 300)"
            id         = "glue_failures"
            label      = "Failed tasks by job run"
            region     = local.region
          }]
        ]
        yAxis  = { left = { min = 0 } }
        legend = { position = "bottom" }
      }
    },
    {
      type   = "metric"
      x      = 0
      y      = 8
      width  = 12
      height = 6

      properties = {
        title   = "Redshift Serverless compute and query duration"
        region  = local.region
        view    = "timeSeries"
        stacked = false
        period  = 300
        metrics = [
          [{
            expression = "SEARCH('{\"AWS/Redshift-Serverless\"} MetricName=\"ComputeCapacity\"', 'Average', 300)"
            id         = "redshift_capacity"
            label      = "Compute capacity (RPU)"
            region     = local.region
          }],
          [{
            expression = "SEARCH('{\"AWS/Redshift-Serverless\"} MetricName=\"QueryDuration\"', 'Average', 300)"
            id         = "redshift_query_duration"
            label      = "Query duration (microseconds)"
            region     = local.region
            yAxis      = "right"
          }]
        ]
        yAxis  = { left = { min = 0 }, right = { min = 0 } }
        legend = { position = "bottom" }
      }
    },
    {
      type   = "metric"
      x      = 12
      y      = 8
      width  = 12
      height = 6

      properties = {
        title   = "API Gateway 5xx and latency"
        region  = local.region
        view    = "timeSeries"
        stacked = false
        period  = 300
        metrics = [
          [{
            expression = "SEARCH('{AWS/ApiGateway} MetricName=\"5XXError\"', 'Sum', 300)"
            id         = "api_5xx"
            label      = "5xx errors"
            region     = local.region
          }],
          [{
            expression = "SEARCH('{AWS/ApiGateway} MetricName=\"Latency\"', 'Average', 300)"
            id         = "api_latency"
            label      = "Latency (milliseconds)"
            region     = local.region
            yAxis      = "right"
          }]
        ]
        yAxis  = { left = { min = 0 }, right = { min = 0 } }
        legend = { position = "bottom" }
      }
    },
    {
      type   = "metric"
      x      = 0
      y      = 14
      width  = 12
      height = 6

      properties = {
        title   = "Bedrock invocations and token usage"
        region  = local.region
        view    = "timeSeries"
        stacked = false
        period  = 300
        metrics = [
          [{
            expression = "SEARCH('{AWS/Bedrock} MetricName=\"Invocations\"', 'Sum', 300)"
            id         = "bedrock_invocations"
            label      = "Invocations"
            region     = local.region
          }],
          [{
            expression = "SEARCH('{AWS/Bedrock} MetricName=\"InputTokenCount\"', 'Sum', 300)"
            id         = "bedrock_input_tokens"
            label      = "Input tokens"
            region     = local.region
            yAxis      = "right"
          }],
          [{
            expression = "SEARCH('{AWS/Bedrock} MetricName=\"OutputTokenCount\"', 'Sum', 300)"
            id         = "bedrock_output_tokens"
            label      = "Output tokens"
            region     = local.region
            yAxis      = "right"
          }]
        ]
        yAxis  = { left = { min = 0 }, right = { min = 0 } }
        legend = { position = "bottom" }
      }
    },
    {
      type   = "alarm"
      x      = 12
      y      = 14
      width  = 12
      height = 6

      properties = {
        title  = "Active alarms"
        alarms = [for alarm in aws_cloudwatch_metric_alarm.this : alarm.arn]
        sortBy = "stateUpdatedTimestamp"
        states = ["ALARM", "INSUFFICIENT_DATA"]
      }
    },
  ]

  dashboard_body = jsonencode({
    start          = "-P1D"
    periodOverride = "inherit"
    widgets        = local.dashboard_widgets
  })
}

# -----------------------------------------------------------------------------
# Log groups
#
# The map key is the full log group name. Retention is configurable per group;
# 0 means never expire.
# -----------------------------------------------------------------------------
resource "aws_cloudwatch_log_group" "this" {
  for_each = var.log_groups

  name              = each.key
  retention_in_days = each.value
  kms_key_id        = var.kms_key_arn

  tags = merge(local.tags, {
    Name = each.key
  })
}

# -----------------------------------------------------------------------------
# Alert topic
# -----------------------------------------------------------------------------
resource "aws_sns_topic" "alerts" {
  name = "${local.prefix}-alerts"

  tags = merge(local.tags, {
    Name = "${local.prefix}-alerts"
  })
}

data "aws_iam_policy_document" "alerts" {
  statement {
    sid    = "AllowCloudWatchAlarmsToPublish"
    effect = "Allow"

    principals {
      type        = "Service"
      identifiers = ["cloudwatch.amazonaws.com"]
    }

    actions   = ["sns:Publish"]
    resources = [aws_sns_topic.alerts.arn]

    condition {
      test     = "StringEquals"
      variable = "aws:SourceAccount"
      values   = [local.account_id]
    }

    condition {
      test     = "ArnLike"
      variable = "aws:SourceArn"
      values   = ["arn:${local.partition}:cloudwatch:${local.region}:${local.account_id}:alarm:*"]
    }
  }

  statement {
    sid    = "AllowBudgetsToPublish"
    effect = "Allow"

    principals {
      type        = "Service"
      identifiers = ["budgets.amazonaws.com"]
    }

    actions   = ["sns:Publish"]
    resources = [aws_sns_topic.alerts.arn]

    condition {
      test     = "StringEquals"
      variable = "aws:SourceAccount"
      values   = [local.account_id]
    }
  }

  statement {
    sid    = "AllowAccountOwner"
    effect = "Allow"

    principals {
      type        = "AWS"
      identifiers = ["arn:${local.partition}:iam::${local.account_id}:root"]
    }

    actions = [
      "sns:GetTopicAttributes",
      "sns:SetTopicAttributes",
      "sns:AddPermission",
      "sns:RemovePermission",
      "sns:DeleteTopic",
      "sns:Subscribe",
      "sns:ListSubscriptionsByTopic",
      "sns:Publish",
    ]

    resources = [aws_sns_topic.alerts.arn]
  }
}

resource "aws_sns_topic_policy" "alerts" {
  arn    = aws_sns_topic.alerts.arn
  policy = data.aws_iam_policy_document.alerts.json
}

resource "aws_sns_topic_subscription" "email" {
  count = var.alarm_email != "" ? 1 : 0

  topic_arn = aws_sns_topic.alerts.arn
  protocol  = "email"
  endpoint  = var.alarm_email
}

# -----------------------------------------------------------------------------
# Generic metric alarms
#
# The module adds the platform alert topic to every alarm's actions and leaves
# the caller free to add further actions (Lambda, PagerDuty, another SNS topic).
# -----------------------------------------------------------------------------
resource "aws_cloudwatch_metric_alarm" "this" {
  for_each = var.alarms

  alarm_name          = "${local.prefix}-${each.key}"
  alarm_description   = each.value.description
  namespace           = each.value.namespace
  metric_name         = each.value.metric_name
  dimensions          = each.value.dimensions
  statistic           = each.value.statistic
  period              = each.value.period
  evaluation_periods  = each.value.evaluation_periods
  datapoints_to_alarm = each.value.datapoints_to_alarm
  threshold           = each.value.threshold
  comparison_operator = each.value.comparison_operator
  treat_missing_data  = each.value.treat_missing_data
  unit                = each.value.unit

  alarm_actions = concat([aws_sns_topic.alerts.arn], each.value.alarm_actions)
  ok_actions    = each.value.ok_actions

  tags = merge(local.tags, {
    Name = "${local.prefix}-${each.key}"
  })
}

# -----------------------------------------------------------------------------
# Dashboard
# -----------------------------------------------------------------------------
resource "aws_cloudwatch_dashboard" "this" {
  dashboard_name = local.dashboard_name
  dashboard_body = local.dashboard_body
}

# -----------------------------------------------------------------------------
# Optional monthly cost budget
#
# 80% is an ACTUAL-spend early warning; 100% is a FORECASTED warning so the team
# hears about a full-month overrun before it happens.
# -----------------------------------------------------------------------------
resource "aws_budgets_budget" "monthly" {
  count = var.monthly_budget_usd > 0 ? 1 : 0

  name         = "${local.prefix}-monthly"
  budget_type  = "COST"
  limit_amount = format("%.2f", var.monthly_budget_usd)
  limit_unit   = "USD"
  time_unit    = "MONTHLY"

  notification {
    comparison_operator        = "GREATER_THAN"
    threshold                  = 80
    threshold_type             = "PERCENTAGE"
    notification_type          = "ACTUAL"
    subscriber_sns_topic_arns  = [aws_sns_topic.alerts.arn]
    subscriber_email_addresses = var.alarm_email != "" ? [var.alarm_email] : []
  }

  notification {
    comparison_operator        = "GREATER_THAN"
    threshold                  = 100
    threshold_type             = "PERCENTAGE"
    notification_type          = "FORECASTED"
    subscriber_sns_topic_arns  = [aws_sns_topic.alerts.arn]
    subscriber_email_addresses = var.alarm_email != "" ? [var.alarm_email] : []
  }

  tags = merge(local.tags, {
    Name = "${local.prefix}-monthly"
  })
}

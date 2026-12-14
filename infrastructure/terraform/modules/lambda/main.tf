locals {
  name_prefix = "${var.project}-${var.environment}"

  common_tags = merge(
    {
      Owner      = "data-platform"
      CostCenter = "analytics"
    },
    var.tags,
    {
      Project     = var.project
      Environment = var.environment
      ManagedBy   = "terraform"
    },
  )

  # Single source of truth so each function and its log group always share a
  # name.
  function_names = {
    for function_key in keys(var.functions) :
    function_key => "${local.name_prefix}-${replace(function_key, "_", "-")}"
  }
}

resource "aws_cloudwatch_log_group" "this" {
  for_each = local.function_names

  name              = "/aws/lambda/${each.value}"
  retention_in_days = var.log_retention_days

  tags = merge(local.common_tags, {
    Name = "/aws/lambda/${each.value}"
  })
}

resource "aws_lambda_function" "this" {
  for_each = var.functions

  function_name = local.function_names[each.key]
  description   = each.value.description != "" ? each.value.description : null
  runtime       = each.value.runtime
  handler       = each.value.handler

  s3_bucket         = each.value.s3_bucket
  s3_key            = each.value.s3_key
  s3_object_version = each.value.s3_object_version

  memory_size                    = each.value.memory_size
  timeout                        = each.value.timeout
  reserved_concurrent_executions = each.value.reserved_concurrency
  role                           = each.value.role_arn

  layers        = length(each.value.layers) > 0 ? each.value.layers : null
  publish       = true
  architectures = ["arm64"]

  dynamic "environment" {
    for_each = length(each.value.environment) > 0 ? [1] : []

    content {
      variables = each.value.environment
    }
  }

  dynamic "dead_letter_config" {
    for_each = each.value.dead_letter_arn != null ? [1] : []

    content {
      target_arn = each.value.dead_letter_arn
    }
  }

  dynamic "vpc_config" {
    for_each = length(each.value.vpc_subnet_ids) > 0 ? [1] : []

    content {
      subnet_ids         = each.value.vpc_subnet_ids
      security_group_ids = each.value.vpc_security_group_ids
    }
  }

  tags = merge(local.common_tags, {
    Name = local.function_names[each.key]
  })

  depends_on = [aws_cloudwatch_log_group.this]
}

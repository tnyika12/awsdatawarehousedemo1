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

  # aws_sfn_state_machine requires the log destination to end in ":*".
  log_destination = (
    var.log_group_arn == null || var.log_group_arn == "" ? null :
    endswith(var.log_group_arn, ":*") ? var.log_group_arn : "${var.log_group_arn}:*"
  )
}

resource "aws_sfn_state_machine" "this" {
  for_each = var.state_machines

  name       = "${local.name_prefix}-${replace(each.key, "_", "-")}"
  role_arn   = each.value.role_arn
  type       = each.value.type
  definition = each.value.definition

  # Logging configuration is only supported for Express workflows. Standard
  # workflows record execution history automatically and reject this block.
  dynamic "logging_configuration" {
    for_each = each.value.type == "EXPRESS" && local.log_destination != null ? [1] : []

    content {
      log_destination        = local.log_destination
      include_execution_data = each.value.include_execution_data
      level                  = each.value.logging_level
    }
  }

  dynamic "tracing_configuration" {
    for_each = each.value.tracing_enabled ? [1] : []

    content {
      enabled = true
    }
  }

  tags = merge(local.common_tags, {
    Name = "${local.name_prefix}-${replace(each.key, "_", "-")}"
  })
}

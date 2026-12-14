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

  rule_names = {
    for rule_key in keys(var.rules) :
    rule_key => "${local.name_prefix}-${replace(rule_key, "_", "-")}"
  }

  # Flatten nested targets into one map so Terraform tracks each target
  # independently. The key is stable for a given rule key and list position.
  targets = {
    for target in flatten([
      for rule_key, rule in var.rules : [
        for index, definition in rule.targets : {
          key        = "${rule_key}-${index}"
          rule_key   = rule_key
          target_id  = "${replace(rule_key, "_", "-")}-${index}"
          arn        = definition.arn
          role_arn   = definition.role_arn
          input      = definition.input
          input_path = definition.input_path
        }
      ]
    ]) : target.key => target
  }
}

resource "aws_cloudwatch_event_rule" "this" {
  for_each = var.rules

  name                = local.rule_names[each.key]
  description         = each.value.description != "" ? each.value.description : null
  schedule_expression = each.value.schedule_expression
  event_pattern       = each.value.event_pattern
  state               = each.value.state

  tags = merge(local.common_tags, {
    Name = local.rule_names[each.key]
  })
}

resource "aws_cloudwatch_event_target" "this" {
  for_each = local.targets

  rule      = aws_cloudwatch_event_rule.this[each.value.rule_key].name
  target_id = each.value.target_id
  arn       = each.value.arn
  role_arn  = each.value.role_arn != null && each.value.role_arn != "" ? each.value.role_arn : null

  input      = each.value.input_path == null || each.value.input_path == "" ? (each.value.input != null && each.value.input != "" ? each.value.input : null) : null
  input_path = each.value.input_path != null && each.value.input_path != "" ? each.value.input_path : null
}

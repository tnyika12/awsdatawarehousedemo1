locals {
  prefix = "${var.project}-${var.environment}"

  # Treat empty strings from tfvars files as "not configured".
  tables = {
    for name, table in var.tables : name => merge(table, {
      range_key     = table.range_key == "" ? null : table.range_key
      ttl_attribute = table.ttl_attribute == "" ? null : table.ttl_attribute
    })
  }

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
}

resource "aws_dynamodb_table" "this" {
  for_each = local.tables

  name         = "${local.prefix}-${replace(each.key, "_", "-")}"
  billing_mode = "PAY_PER_REQUEST"
  hash_key     = each.value.hash_key
  range_key    = each.value.range_key

  attribute {
    name = each.value.hash_key
    type = "S"
  }

  dynamic "attribute" {
    for_each = each.value.range_key == null ? [] : [each.value.range_key]

    content {
      name = attribute.value
      type = "S"
    }
  }

  point_in_time_recovery {
    enabled = each.value.point_in_time_recovery
  }

  server_side_encryption {
    enabled     = true
    kms_key_arn = var.kms_key_arn
  }

  dynamic "ttl" {
    for_each = each.value.ttl_attribute == null ? [] : [each.value.ttl_attribute]

    content {
      attribute_name = ttl.value
      enabled        = true
    }
  }

  tags = merge(local.tags, {
    Name    = "${local.prefix}-${replace(each.key, "_", "-")}"
    Purpose = each.key
  })
}

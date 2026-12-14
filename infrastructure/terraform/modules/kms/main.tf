data "aws_caller_identity" "current" {}

data "aws_partition" "current" {}

data "aws_region" "current" {}

locals {
  account_id = data.aws_caller_identity.current.account_id
  partition  = data.aws_partition.current.partition
  region     = coalesce(var.aws_region, data.aws_region.current.name)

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

  # Map each service principal to its kms:ViaService value. For example,
  # logs.amazonaws.com becomes logs.<region>.amazonaws.com.
  via_service = {
    for key_name, key in var.keys : key_name => {
      for principal in key.service_principals : principal => format(
        "%s.%s.%s",
        split(".", principal)[0],
        local.region,
        endswith(principal, ".amazonaws.com.cn") ? "amazonaws.com.cn" : "amazonaws.com",
      )
    }
  }
}

data "aws_iam_policy_document" "this" {
  for_each = var.keys

  statement {
    sid    = "EnableAccountAdministration"
    effect = "Allow"

    principals {
      type        = "AWS"
      identifiers = ["arn:${local.partition}:iam::${local.account_id}:root"]
    }

    actions   = ["kms:*"]
    resources = ["*"]
  }

  dynamic "statement" {
    for_each = toset(each.value.service_principals)

    content {
      sid    = "Allow${replace(title(split(".", statement.value)[0]), "/[^A-Za-z0-9]/", "")}ViaService"
      effect = "Allow"

      principals {
        type        = "Service"
        identifiers = [statement.value]
      }

      actions = [
        "kms:Decrypt",
        "kms:GenerateDataKey*",
        "kms:ReEncrypt*",
      ]

      resources = ["*"]

      condition {
        test     = "StringEquals"
        variable = "kms:ViaService"
        values   = [local.via_service[each.key][statement.value]]
      }

      condition {
        test     = "StringEquals"
        variable = "kms:CallerAccount"
        values   = [local.account_id]
      }
    }
  }
}

resource "aws_kms_key" "this" {
  for_each = var.keys

  description             = each.value.description
  deletion_window_in_days = 30
  enable_key_rotation     = true
  policy                  = data.aws_iam_policy_document.this[each.key].json

  tags = merge(local.tags, {
    Name    = "${var.project}-${var.environment}-${each.key}"
    Purpose = each.key
  })
}

resource "aws_kms_alias" "this" {
  for_each = var.keys

  name          = "alias/${var.project}-${var.environment}-${each.key}"
  target_key_id = aws_kms_key.this[each.key].key_id
}

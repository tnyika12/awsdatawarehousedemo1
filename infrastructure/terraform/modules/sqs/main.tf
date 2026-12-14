data "aws_caller_identity" "current" {}

locals {
  prefix = "${var.project}-${var.environment}"

  queue_names = {
    for name, queue in var.queues : name => replace(name, "_", "-")
  }

  queues_with_dlq = {
    for name, queue in var.queues : name => queue if queue.create_dlq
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

# Dead-letter queues are created first. The main queue references the DLQ ARN
# in its redrive policy, which gives Terraform the dependency edge it needs.
resource "aws_sqs_queue" "dlq" {
  for_each = local.queues_with_dlq

  name                              = "${local.prefix}-${local.queue_names[each.key]}-dlq"
  visibility_timeout_seconds        = each.value.visibility_timeout_seconds
  message_retention_seconds         = each.value.message_retention_seconds
  kms_master_key_id                 = var.kms_key_arn
  kms_data_key_reuse_period_seconds = 300
  sqs_managed_sse_enabled           = false

  tags = merge(local.tags, {
    Name      = "${local.prefix}-${local.queue_names[each.key]}-dlq"
    Purpose   = each.key
    QueueType = "dead-letter"
  })
}

resource "aws_sqs_queue" "this" {
  for_each = var.queues

  name                              = "${local.prefix}-${local.queue_names[each.key]}"
  visibility_timeout_seconds        = each.value.visibility_timeout_seconds
  message_retention_seconds         = each.value.message_retention_seconds
  kms_master_key_id                 = var.kms_key_arn
  kms_data_key_reuse_period_seconds = 300
  sqs_managed_sse_enabled           = false

  redrive_policy = each.value.create_dlq ? jsonencode({
    deadLetterTargetArn = aws_sqs_queue.dlq[each.key].arn
    maxReceiveCount     = each.value.max_receive_count
  }) : null

  tags = merge(local.tags, {
    Name      = "${local.prefix}-${local.queue_names[each.key]}"
    Purpose   = each.key
    QueueType = "primary"
  })
}

# -----------------------------------------------------------------------------
# TLS-only queue policies
# -----------------------------------------------------------------------------
data "aws_iam_policy_document" "this" {
  for_each = var.queues

  statement {
    sid    = "DenyInsecureTransport"
    effect = "Deny"

    principals {
      type        = "*"
      identifiers = ["*"]
    }

    actions   = ["sqs:*"]
    resources = [aws_sqs_queue.this[each.key].arn]

    condition {
      test     = "Bool"
      variable = "aws:SecureTransport"
      values   = ["false"]
    }
  }

  # S3 bucket notifications publish directly to the ingestion queue. The
  # conditions pin the source account and bucket so another account cannot use
  # this queue as a notification target.
  dynamic "statement" {
    for_each = each.key == "ingestion" && length(var.s3_source_bucket_arns) > 0 ? [1] : []

    content {
      sid    = "AllowS3BucketNotifications"
      effect = "Allow"

      principals {
        type        = "Service"
        identifiers = ["s3.amazonaws.com"]
      }

      actions   = ["sqs:SendMessage"]
      resources = [aws_sqs_queue.this[each.key].arn]

      condition {
        test     = "ArnLike"
        variable = "aws:SourceArn"
        values   = var.s3_source_bucket_arns
      }

      condition {
        test     = "StringEquals"
        variable = "aws:SourceAccount"
        values   = [data.aws_caller_identity.current.account_id]
      }
    }
  }
}

data "aws_iam_policy_document" "dlq" {
  for_each = local.queues_with_dlq

  statement {
    sid    = "DenyInsecureTransport"
    effect = "Deny"

    principals {
      type        = "*"
      identifiers = ["*"]
    }

    actions   = ["sqs:*"]
    resources = [aws_sqs_queue.dlq[each.key].arn]

    condition {
      test     = "Bool"
      variable = "aws:SecureTransport"
      values   = ["false"]
    }
  }
}

resource "aws_sqs_queue_policy" "this" {
  for_each = var.queues

  queue_url = aws_sqs_queue.this[each.key].id
  policy    = data.aws_iam_policy_document.this[each.key].json
}

resource "aws_sqs_queue_policy" "dlq" {
  for_each = local.queues_with_dlq

  queue_url = aws_sqs_queue.dlq[each.key].id
  policy    = data.aws_iam_policy_document.dlq[each.key].json
}

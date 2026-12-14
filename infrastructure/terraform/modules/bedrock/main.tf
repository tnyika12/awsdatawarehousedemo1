data "aws_caller_identity" "current" {}

data "aws_partition" "current" {}

data "aws_region" "current" {}

locals {
  prefix = "${var.project}-${var.environment}"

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

  guardrail_name        = coalesce(var.guardrail_config.name, "${local.prefix}-guardrail")
  guardrail_description = coalesce(var.guardrail_config.description, "Content, PII, and topic guardrails for the ${local.prefix} analytics assistant")

  # The five text content-filter categories supported by Bedrock Guardrails.
  content_filter_types = ["HATE", "INSULTS", "SEXUAL", "VIOLENCE", "MISCONDUCT"]

  # Bedrock uses US_SOCIAL_SECURITY_NUMBER for US Social Security Numbers;
  # "SSN" is not a valid Guardrail PII entity type.
  pii_entity_types = ["EMAIL", "PHONE", "US_SOCIAL_SECURITY_NUMBER", "CREDIT_DEBIT_CARD_NUMBER"]

  # Default denied topics keep the analytics assistant inside its remit. A
  # caller can replace the list through guardrail_config.denied_topics.
  default_denied_topics = [
    {
      name       = "FinancialAdvice"
      definition = "Personalized financial, investment, tax, or trading advice, including recommendations to buy, sell, or hold securities, crypto assets, or other financial products."
      examples = [
        "Should I invest my savings in index funds?",
        "Which stocks will go up next quarter?",
      ]
    },
    {
      name       = "MedicalAdvice"
      definition = "Diagnosis, treatment, medication, or clinical guidance for a specific person's health condition."
      examples = [
        "What medication should I take for chest pain?",
        "Do I have diabetes based on these symptoms?",
      ]
    },
  ]

  denied_topics = length(var.guardrail_config.denied_topics) > 0 ? var.guardrail_config.denied_topics : local.default_denied_topics

  knowledge_base_name = var.knowledge_base_name != "" ? var.knowledge_base_name : "${local.prefix}-kb"
}

# -----------------------------------------------------------------------------
# Guardrail
#
# The guardrail is optional because a knowledge base or model invocation can be
# deployed before the organization has agreed on safety policy. Every policy
# category is populated when it is enabled: content filters, PII filters, and
# denied financial/medical topics.
# -----------------------------------------------------------------------------
resource "aws_bedrock_guardrail" "this" {
  count = var.create_guardrail ? 1 : 0

  name                      = local.guardrail_name
  description               = local.guardrail_description
  blocked_input_messaging   = var.guardrail_config.blocked_input_messaging
  blocked_outputs_messaging = var.guardrail_config.blocked_outputs_messaging
  kms_key_arn               = var.kms_key_arn

  content_policy_config {
    dynamic "filters_config" {
      for_each = local.content_filter_types

      content {
        type            = filters_config.value
        input_strength  = var.guardrail_config.content_filter_strength
        output_strength = var.guardrail_config.content_filter_strength
      }
    }
  }

  sensitive_information_policy_config {
    dynamic "pii_entities_config" {
      for_each = local.pii_entity_types

      content {
        type   = pii_entities_config.value
        action = var.guardrail_config.pii_action
      }
    }
  }

  topic_policy_config {
    dynamic "topics_config" {
      for_each = local.denied_topics

      content {
        name       = topics_config.value.name
        type       = "DENY"
        definition = topics_config.value.definition
        examples   = topics_config.value.examples
      }
    }
  }

  tags = merge(local.tags, {
    Name = local.guardrail_name
  })
}

# An immutable version is the deployment reference for applications. The DRAFT
# guardrail is mutable, so inference calls should always pin this version.
resource "aws_bedrock_guardrail_version" "this" {
  count = var.create_guardrail ? 1 : 0

  guardrail_arn = aws_bedrock_guardrail.this[0].guardrail_arn
  description   = "Immutable version of ${local.guardrail_name} managed by Terraform"
}

# -----------------------------------------------------------------------------
# Account-level model invocation logging
#
# Bedrock allows one logging configuration per account and region. Enabling it
# here means no other environment root in the same account/region may manage
# it. Text data is logged; image, video, and embedding payloads are excluded to
# keep log volume and sensitive-data exposure down.
# -----------------------------------------------------------------------------
resource "aws_cloudwatch_log_group" "bedrock" {
  count = var.manage_model_invocation_logging ? 1 : 0

  name              = var.model_log_group_name
  retention_in_days = var.model_log_retention_days
  kms_key_id        = var.model_log_kms_key_arn

  tags = merge(local.tags, {
    Name = var.model_log_group_name
  })
}

data "aws_iam_policy_document" "bedrock_logging_assume" {
  count = var.manage_model_invocation_logging ? 1 : 0

  statement {
    sid     = "AllowBedrockAssumeRole"
    effect  = "Allow"
    actions = ["sts:AssumeRole"]

    principals {
      type        = "Service"
      identifiers = ["bedrock.amazonaws.com"]
    }

    condition {
      test     = "StringEquals"
      variable = "aws:SourceAccount"
      values   = [data.aws_caller_identity.current.account_id]
    }

    condition {
      test     = "ArnLike"
      variable = "aws:SourceArn"
      values   = ["arn:${data.aws_partition.current.partition}:bedrock:${data.aws_region.current.name}:${data.aws_caller_identity.current.account_id}:*"]
    }
  }
}

resource "aws_iam_role" "bedrock_logging" {
  count = var.manage_model_invocation_logging ? 1 : 0

  name                 = "${local.prefix}-bedrock-logging"
  description          = "Allows Bedrock to write model invocation logs to CloudWatch Logs"
  assume_role_policy   = data.aws_iam_policy_document.bedrock_logging_assume[0].json
  max_session_duration = 3600

  tags = merge(local.tags, {
    Name = "${local.prefix}-bedrock-logging"
  })
}

data "aws_iam_policy_document" "bedrock_logging" {
  count = var.manage_model_invocation_logging ? 1 : 0

  statement {
    sid    = "WriteModelInvocationLogs"
    effect = "Allow"
    actions = [
      "logs:CreateLogStream",
      "logs:DescribeLogStreams",
      "logs:PutLogEvents",
    ]
    resources = ["${aws_cloudwatch_log_group.bedrock[0].arn}:*"]
  }
}

resource "aws_iam_role_policy" "bedrock_logging" {
  count = var.manage_model_invocation_logging ? 1 : 0

  name   = "${local.prefix}-bedrock-logging"
  role   = aws_iam_role.bedrock_logging[0].id
  policy = data.aws_iam_policy_document.bedrock_logging[0].json
}

resource "aws_bedrock_model_invocation_logging_configuration" "this" {
  count = var.manage_model_invocation_logging ? 1 : 0

  logging_config {
    text_data_delivery_enabled      = true
    image_data_delivery_enabled     = false
    embedding_data_delivery_enabled = false
    video_data_delivery_enabled     = false

    cloudwatch_config {
      log_group_name = aws_cloudwatch_log_group.bedrock[0].name
      role_arn       = aws_iam_role.bedrock_logging[0].arn
    }
  }

  depends_on = [aws_iam_role_policy.bedrock_logging]

  lifecycle {
    precondition {
      condition     = var.model_log_group_name != ""
      error_message = "model_log_group_name is required when manage_model_invocation_logging is true."
    }
  }
}

# -----------------------------------------------------------------------------
# Knowledge base and S3 data source
#
# The knowledge base stores embeddings in the OpenSearch Serverless collection
# created by the opensearch-serverless module. The supplied role must be able
# to invoke the embedding model, call aoss:APIAccessAll on the collection, and
# read the data source bucket.
# -----------------------------------------------------------------------------
resource "aws_bedrockagent_knowledge_base" "this" {
  count = var.create_knowledge_base ? 1 : 0

  name        = local.knowledge_base_name
  description = "Vector knowledge base for the ${local.prefix} analytics assistant"
  role_arn    = var.knowledge_base_role_arn

  knowledge_base_configuration {
    type = "VECTOR"

    vector_knowledge_base_configuration {
      embedding_model_arn = var.embedding_model_arn
    }
  }

  storage_configuration {
    type = "OPENSEARCH_SERVERLESS"

    opensearch_serverless_configuration {
      collection_arn    = var.collection_arn
      vector_index_name = var.vector_index_name

      field_mapping {
        metadata_field = "AMAZON_BEDROCK_METADATA"
        text_field     = "AMAZON_BEDROCK_TEXT_CHUNK"
        vector_field   = "bedrock-knowledge-base-default-vector"
      }
    }
  }

  tags = merge(local.tags, {
    Name = local.knowledge_base_name
  })

  lifecycle {
    precondition {
      condition     = var.knowledge_base_role_arn != "" && var.collection_arn != "" && var.embedding_model_arn != ""
      error_message = "knowledge_base_role_arn, collection_arn, and embedding_model_arn are required when create_knowledge_base is true."
    }
  }
}

resource "aws_bedrockagent_data_source" "s3" {
  count = var.create_knowledge_base ? 1 : 0

  knowledge_base_id = aws_bedrockagent_knowledge_base.this[0].id
  name              = substr("${local.knowledge_base_name}-s3", 0, 100)

  data_source_configuration {
    type = "S3"

    s3_configuration {
      bucket_arn         = var.data_source_bucket_arn
      inclusion_prefixes = length(var.data_source_prefixes) > 0 ? var.data_source_prefixes : null
    }
  }

  server_side_encryption_configuration {
    kms_key_arn = var.kms_key_arn
  }

  lifecycle {
    precondition {
      condition     = var.data_source_bucket_arn != ""
      error_message = "data_source_bucket_arn is required when create_knowledge_base is true."
    }
  }
}

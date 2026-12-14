locals {
  prefix = "${var.project}-${var.environment}"

  # OpenSearch Serverless policy names are limited to 32 characters. The
  # collection name can be up to 32 characters on its own, so the policy prefix
  # is truncated and suffixed with a short hash to avoid collisions.
  policy_prefix = "${substr("${local.prefix}-${var.collection_name}", 0, 23)}-${substr(md5("${local.prefix}-${var.collection_name}"), 0, 4)}"

  collection_resource = "collection/${var.collection_name}"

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

# -----------------------------------------------------------------------------
# Encryption policy
#
# A collection cannot be created until an encryption policy matches its name.
# The customer-managed key must allow aoss.amazonaws.com in its key policy.
# -----------------------------------------------------------------------------
resource "aws_opensearchserverless_security_policy" "encryption" {
  name        = "${local.policy_prefix}-enc"
  type        = "encryption"
  description = "Encryption at rest for ${var.collection_name} with the platform KMS key"

  policy = jsonencode({
    Rules = [
      {
        ResourceType = "collection"
        Resource     = [local.collection_resource]
      }
    ]
    AWSOwnedKey = false
    KmsARN      = var.kms_key_arn
  })
}

# -----------------------------------------------------------------------------
# Network policy
#
# Public and private access are separate resources because the AWS API rejects
# SourceVPCEs/SourceServices alongside AllowFromPublic = true (public access
# overrides and ignores the private sources). Exactly one resource exists for a
# given apply.
# -----------------------------------------------------------------------------
resource "aws_opensearchserverless_security_policy" "network_public" {
  count = var.allow_public ? 1 : 0

  name        = "${local.policy_prefix}-net"
  type        = "network"
  description = "Public access to the ${var.collection_name} collection endpoint"

  policy = jsonencode([
    {
      Description = "Public access to the collection endpoint. Data access policies still control which principals can read or write."
      Rules = [
        {
          ResourceType = "collection"
          Resource     = [local.collection_resource]
        }
      ]
      AllowFromPublic = true
    }
  ])
}

resource "aws_opensearchserverless_security_policy" "network_private" {
  count = var.allow_public ? 0 : 1

  name        = "${local.policy_prefix}-net"
  type        = "network"
  description = "VPC endpoint and Bedrock private access to the ${var.collection_name} collection endpoint"

  policy = jsonencode([
    {
      Description = "Private access from the platform VPC endpoint and the Amazon Bedrock service."
      Rules = [
        {
          ResourceType = "collection"
          Resource     = [local.collection_resource]
        }
      ]
      AllowFromPublic = false
      SourceVPCEs     = [var.vpc_endpoint_id]
      SourceServices  = ["bedrock.amazonaws.com"]
    }
  ])

  lifecycle {
    precondition {
      condition     = var.vpc_endpoint_id != ""
      error_message = "vpc_endpoint_id is required when allow_public is false."
    }
  }
}

# -----------------------------------------------------------------------------
# Data access policy
#
# Grants each principal full collection-item and index read/write permissions.
# The Bedrock knowledge base role must be included here so it can create the
# vector index and write embeddings.
# -----------------------------------------------------------------------------
resource "aws_opensearchserverless_access_policy" "data" {
  name        = "${local.policy_prefix}-pol"
  type        = "data"
  description = "Read and write access to ${var.collection_name} for the configured principals"

  policy = jsonencode([
    {
      Rules = [
        {
          ResourceType = "index"
          Resource     = ["index/${var.collection_name}/*"]
          Permission = [
            "aoss:CreateIndex",
            "aoss:DeleteIndex",
            "aoss:UpdateIndex",
            "aoss:DescribeIndex",
            "aoss:ReadDocument",
            "aoss:WriteDocument",
          ]
        },
        {
          ResourceType = "collection"
          Resource     = [local.collection_resource]
          Permission = [
            "aoss:CreateCollectionItems",
            "aoss:DeleteCollectionItems",
            "aoss:UpdateCollectionItems",
            "aoss:DescribeCollectionItems",
          ]
        },
      ]
      Principal = var.data_access_principals
    }
  ])
}

# -----------------------------------------------------------------------------
# Vector search collection
#
# Standby replicas are disabled to avoid paying for a second copy of every OCU
# in development. Enable them for production collections that need higher
# availability during AZ failures.
# -----------------------------------------------------------------------------
resource "aws_opensearchserverless_collection" "this" {
  name             = var.collection_name
  type             = "VECTORSEARCH"
  description      = "Vector store for the ${local.prefix} Bedrock knowledge base"
  standby_replicas = "DISABLED"

  tags = merge(local.tags, {
    Name = var.collection_name
  })

  depends_on = [
    aws_opensearchserverless_security_policy.encryption,
    aws_opensearchserverless_security_policy.network_public,
    aws_opensearchserverless_security_policy.network_private,
    aws_opensearchserverless_access_policy.data,
  ]
}

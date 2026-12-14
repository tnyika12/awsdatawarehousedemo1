# -----------------------------------------------------------------------------
# Glue: lake/artifacts read-write, KMS, Glue Data Catalog, CloudWatch Logs, and
# EC2 network interfaces for Glue connections.
# -----------------------------------------------------------------------------

data "aws_iam_policy_document" "glue" {
  statement {
    sid    = "LakeAndArtifactsReadWrite"
    effect = "Allow"
    actions = [
      "s3:AbortMultipartUpload",
      "s3:DeleteObject",
      "s3:GetObject",
      "s3:GetObjectAttributes",
      "s3:ListMultipartUploadParts",
      "s3:PutObject",
    ]
    resources = [
      "${var.lake_bucket_arn}/*",
      "${var.artifacts_bucket_arn}/*",
    ]
  }

  statement {
    sid    = "LakeAndArtifactsList"
    effect = "Allow"
    actions = [
      "s3:GetBucketLocation",
      "s3:ListBucket",
      "s3:ListBucketMultipartUploads",
    ]
    resources = [var.lake_bucket_arn, var.artifacts_bucket_arn]
  }

  dynamic "statement" {
    for_each = length(local.glue_kms_key_arns) > 0 ? [1] : []

    content {
      sid    = "KmsForLakeGlueAndLogs"
      effect = "Allow"
      actions = [
        "kms:Decrypt",
        "kms:DescribeKey",
        "kms:Encrypt",
        "kms:GenerateDataKey*",
        "kms:ReEncrypt*",
      ]
      resources = local.glue_kms_key_arns
    }
  }

  statement {
    sid    = "GlueCatalogReadWrite"
    effect = "Allow"
    actions = [
      "glue:BatchCreatePartition",
      "glue:BatchDeletePartition",
      "glue:CreateDatabase",
      "glue:CreatePartition",
      "glue:CreateTable",
      "glue:CreateUserDefinedFunction",
      "glue:DeletePartition",
      "glue:DeleteTable",
      "glue:DeleteUserDefinedFunction",
      "glue:GetConnection",
      "glue:GetConnections",
      "glue:GetDatabase",
      "glue:GetDatabases",
      "glue:GetPartition",
      "glue:GetPartitions",
      "glue:GetTable",
      "glue:GetTables",
      "glue:GetTableVersion",
      "glue:GetTableVersions",
      "glue:GetUserDefinedFunction",
      "glue:GetUserDefinedFunctions",
      "glue:UpdatePartition",
      "glue:UpdateTable",
      "glue:UpdateUserDefinedFunction",
    ]
    resources = [
      "arn:${local.partition}:glue:${var.region}:${var.account_id}:catalog",
      "arn:${local.partition}:glue:${var.region}:${var.account_id}:database/*",
      "arn:${local.partition}:glue:${var.region}:${var.account_id}:table/*",
      "arn:${local.partition}:glue:${var.region}:${var.account_id}:userDefinedFunction/*",
      "arn:${local.partition}:glue:${var.region}:${var.account_id}:connection/*",
    ]
  }

  statement {
    sid    = "GlueConnectionNetworkInterfaces"
    effect = "Allow"
    actions = [
      "ec2:CreateNetworkInterface",
      "ec2:DeleteNetworkInterface",
      "ec2:ModifyNetworkInterfaceAttribute",
    ]
    resources = ["arn:${local.partition}:ec2:${var.region}:${var.account_id}:network-interface/*"]
  }

  statement {
    sid    = "GlueConnectionDescribe"
    effect = "Allow"
    actions = [
      "ec2:DescribeAvailabilityZones",
      "ec2:DescribeNetworkInterfaces",
      "ec2:DescribeRouteTables",
      "ec2:DescribeSecurityGroups",
      "ec2:DescribeSubnets",
      "ec2:DescribeVpcs",
    ]
    resources = ["*"]
  }

  statement {
    sid       = "LakeFormationDataAccess"
    effect    = "Allow"
    actions   = ["lakeformation:GetDataAccess"]
    resources = ["*"]
  }

  statement {
    sid    = "CloudWatchLogs"
    effect = "Allow"
    actions = [
      "logs:CreateLogGroup",
      "logs:CreateLogStream",
      "logs:PutLogEvents",
    ]
    resources = [
      local.log_group_arns.glue,
      "${local.log_group_arns.glue}:*",
    ]
  }

  statement {
    sid    = "RedshiftDataApiLoad"
    effect = "Allow"
    actions = [
      "redshift-data:CancelStatement",
      "redshift-data:DescribeStatement",
      "redshift-data:ExecuteStatement",
      "redshift-data:GetStatementResult",
      "redshift-serverless:GetWorkgroup",
    ]
    resources = ["*"]
  }

  statement {
    sid       = "ReadRedshiftAdminSecret"
    effect    = "Allow"
    actions   = ["secretsmanager:GetSecretValue"]
    resources = ["arn:${local.partition}:secretsmanager:${var.region}:${var.account_id}:secret:${local.name_prefix}-redshift-*"]
  }
}

resource "aws_iam_role_policy" "glue" {
  name   = "${local.name_prefix}-glue-inline"
  role   = aws_iam_role.workload["glue"].id
  policy = data.aws_iam_policy_document.glue.json
}

# -----------------------------------------------------------------------------
# Ingestion Lambda: Bronze read-write, artifacts read, DynamoDB ledger,
# Step Functions StartExecution, SQS SendMessage, KMS, and CloudWatch Logs.
# -----------------------------------------------------------------------------

data "aws_iam_policy_document" "ingest_lambda" {
  statement {
    sid    = "BronzeReadWrite"
    effect = "Allow"
    actions = [
      "s3:AbortMultipartUpload",
      "s3:DeleteObject",
      "s3:GetObject",
      "s3:GetObjectAttributes",
      "s3:PutObject",
    ]
    resources = ["${var.lake_bucket_arn}/bronze/*"]
  }

  statement {
    sid       = "BronzeList"
    effect    = "Allow"
    actions   = ["s3:ListBucket"]
    resources = [var.lake_bucket_arn]

    condition {
      test     = "StringLike"
      variable = "s3:prefix"
      values   = ["bronze/", "bronze/*"]
    }
  }

  statement {
    sid       = "ArtifactsRead"
    effect    = "Allow"
    actions   = ["s3:GetObject"]
    resources = ["${var.artifacts_bucket_arn}/*"]
  }

  dynamic "statement" {
    for_each = length(local.ingestion_ledger_table_arns) > 0 ? [1] : []

    content {
      sid    = "IngestionLedgerReadWrite"
      effect = "Allow"
      actions = [
        "dynamodb:BatchWriteItem",
        "dynamodb:ConditionCheckItem",
        "dynamodb:DescribeTable",
        "dynamodb:GetItem",
        "dynamodb:PutItem",
        "dynamodb:Query",
        "dynamodb:UpdateItem",
      ]
      resources = concat(
        local.ingestion_ledger_table_arns,
        [for arn in local.ingestion_ledger_table_arns : "${arn}/index/*"],
      )
    }
  }

  statement {
    sid       = "StartIngestionStateMachine"
    effect    = "Allow"
    actions   = ["states:StartExecution"]
    resources = ["arn:${local.partition}:states:${var.region}:${var.account_id}:stateMachine:${local.name_prefix}-*"]
  }

  dynamic "statement" {
    for_each = length(local.sqs_queue_arns) > 0 ? [1] : []

    content {
      sid    = "SendToQueues"
      effect = "Allow"
      actions = [
        "sqs:GetQueueAttributes",
        "sqs:GetQueueUrl",
        "sqs:SendMessage",
      ]
      resources = local.sqs_queue_arns
    }
  }

  # The ingestion function is the only SQS consumer. Receiving and deleting
  # messages is scoped to the ingestion queue and its DLQ; every other queue is
  # produce-only for this workload.
  statement {
    sid    = "ConsumeIngestionQueue"
    effect = "Allow"
    actions = [
      "sqs:ChangeMessageVisibility",
      "sqs:DeleteMessage",
      "sqs:GetQueueAttributes",
      "sqs:GetQueueUrl",
      "sqs:ReceiveMessage",
    ]
    resources = [
      "arn:${local.partition}:sqs:${var.region}:${var.account_id}:${local.name_prefix}-ingestion",
      "arn:${local.partition}:sqs:${var.region}:${var.account_id}:${local.name_prefix}-ingestion-dlq",
    ]
  }

  dynamic "statement" {
    for_each = length(local.ingest_kms_key_arns) > 0 ? [1] : []

    content {
      sid    = "KmsForLakeDynamoDbAndSqs"
      effect = "Allow"
      actions = [
        "kms:Decrypt",
        "kms:DescribeKey",
        "kms:Encrypt",
        "kms:GenerateDataKey*",
        "kms:ReEncrypt*",
      ]
      resources = local.ingest_kms_key_arns
    }
  }

  statement {
    sid    = "CloudWatchLogs"
    effect = "Allow"
    actions = [
      "logs:CreateLogGroup",
      "logs:CreateLogStream",
      "logs:PutLogEvents",
    ]
    resources = [
      local.log_group_arns.lambda,
      "${local.log_group_arns.lambda}:*",
    ]
  }
}

resource "aws_iam_role_policy" "ingest_lambda" {
  name   = "${local.name_prefix}-ingest-lambda-inline"
  role   = aws_iam_role.workload["ingest_lambda"].id
  policy = data.aws_iam_policy_document.ingest_lambda.json
}

# -----------------------------------------------------------------------------
# Step Functions: Lambda invoke, Glue jobs, nested state machines, SNS, SQS,
# CloudWatch metrics, and KMS.
# -----------------------------------------------------------------------------

data "aws_iam_policy_document" "sfn" {
  statement {
    sid    = "InvokeLambdaFunctions"
    effect = "Allow"
    actions = [
      "lambda:InvokeFunction",
    ]
    resources = [
      "arn:${local.partition}:lambda:${var.region}:${var.account_id}:function:${local.name_prefix}-*",
      "arn:${local.partition}:lambda:${var.region}:${var.account_id}:function:${local.name_prefix}-*:*",
    ]
  }

  statement {
    sid    = "RunGlueJobs"
    effect = "Allow"
    actions = [
      "glue:BatchStopJobRun",
      "glue:GetJobRun",
      "glue:GetJobRuns",
      "glue:StartJobRun",
    ]
    resources = ["arn:${local.partition}:glue:${var.region}:${var.account_id}:job/${local.name_prefix}-*"]
  }

  statement {
    sid       = "StartNestedStateMachines"
    effect    = "Allow"
    actions   = ["states:StartExecution"]
    resources = ["arn:${local.partition}:states:${var.region}:${var.account_id}:stateMachine:${local.name_prefix}-*"]
  }

  statement {
    sid    = "DescribeNestedExecutions"
    effect = "Allow"
    actions = [
      "states:DescribeExecution",
      "states:StopExecution",
    ]
    resources = ["arn:${local.partition}:states:${var.region}:${var.account_id}:execution:${local.name_prefix}-*:*"]
  }

  statement {
    sid       = "PublishAlerts"
    effect    = "Allow"
    actions   = ["sns:Publish"]
    resources = ["arn:${local.partition}:sns:${var.region}:${var.account_id}:${local.name_prefix}-*"]
  }

  dynamic "statement" {
    for_each = length(local.sqs_queue_arns) > 0 ? [1] : []

    content {
      sid       = "SendToQueues"
      effect    = "Allow"
      actions   = ["sqs:SendMessage"]
      resources = local.sqs_queue_arns
    }
  }

  statement {
    sid       = "PublishPipelineMetrics"
    effect    = "Allow"
    actions   = ["cloudwatch:PutMetricData"]
    resources = ["*"]
  }

  statement {
    sid    = "WorkflowLogging"
    effect = "Allow"
    actions = [
      "logs:CreateLogStream",
      "logs:PutLogEvents",
    ]
    resources = [
      "${local.log_group_arns.sfn}:*",
      "${local.log_group_arns.workload}:*",
    ]
  }

  statement {
    sid    = "XRayTracing"
    effect = "Allow"
    actions = [
      "xray:PutTelemetryRecords",
      "xray:PutTraceSegments",
    ]
    resources = ["*"]
  }

  dynamic "statement" {
    for_each = length(local.sfn_kms_key_arns) > 0 ? [1] : []

    content {
      sid    = "KmsForLakeGlueAndLogs"
      effect = "Allow"
      actions = [
        "kms:Decrypt",
        "kms:DescribeKey",
        "kms:GenerateDataKey*",
      ]
      resources = local.sfn_kms_key_arns
    }
  }
}

resource "aws_iam_role_policy" "sfn" {
  name   = "${local.name_prefix}-sfn-inline"
  role   = aws_iam_role.workload["sfn"].id
  policy = data.aws_iam_policy_document.sfn.json
}

# -----------------------------------------------------------------------------
# Redshift: read-only S3 access to the medallion prefixes, Glue catalog read,
# Lake Formation data access, and KMS decrypt for query and Spectrum reads.
# -----------------------------------------------------------------------------

data "aws_iam_policy_document" "redshift" {
  statement {
    sid    = "LakeMedallionRead"
    effect = "Allow"
    actions = [
      "s3:GetBucketLocation",
      "s3:GetObject",
      "s3:GetObjectAttributes",
      "s3:ListBucket",
    ]
    resources = [
      var.lake_bucket_arn,
      "${var.lake_bucket_arn}/bronze/*",
      "${var.lake_bucket_arn}/silver/*",
      "${var.lake_bucket_arn}/gold/*",
    ]
  }

  statement {
    sid    = "GlueCatalogRead"
    effect = "Allow"
    actions = [
      "glue:GetDatabase",
      "glue:GetDatabases",
      "glue:GetPartition",
      "glue:GetPartitions",
      "glue:GetTable",
      "glue:GetTables",
      "glue:GetTableVersion",
      "glue:GetTableVersions",
    ]
    resources = [
      "arn:${local.partition}:glue:${var.region}:${var.account_id}:catalog",
      "arn:${local.partition}:glue:${var.region}:${var.account_id}:database/*",
      "arn:${local.partition}:glue:${var.region}:${var.account_id}:table/*",
    ]
  }

  statement {
    sid       = "LakeFormationDataAccess"
    effect    = "Allow"
    actions   = ["lakeformation:GetDataAccess"]
    resources = ["*"]
  }

  dynamic "statement" {
    for_each = length(local.redshift_kms_key_arns) > 0 ? [1] : []

    content {
      sid    = "KmsForLake"
      effect = "Allow"
      actions = [
        "kms:Decrypt",
        "kms:DescribeKey",
        "kms:GenerateDataKey*",
      ]
      resources = local.redshift_kms_key_arns
    }
  }
}

resource "aws_iam_role_policy" "redshift" {
  name   = "${local.name_prefix}-redshift-inline"
  role   = aws_iam_role.workload["redshift"].id
  policy = data.aws_iam_policy_document.redshift.json
}

# -----------------------------------------------------------------------------
# Bedrock Knowledge Base: model invocation, retrieval, OpenSearch Serverless
# data access, lake reads, and KMS.
# -----------------------------------------------------------------------------

data "aws_iam_policy_document" "bedrock_kb" {
  statement {
    sid    = "InvokeEmbeddingModels"
    effect = "Allow"
    actions = [
      "bedrock:InvokeModel",
    ]
    resources = [
      "arn:${local.partition}:bedrock:${var.region}::foundation-model/*",
      "arn:${local.partition}:bedrock:${var.region}:${var.account_id}:inference-profile/*",
    ]
  }

  statement {
    sid    = "RetrieveFromKnowledgeBases"
    effect = "Allow"
    actions = [
      "bedrock:Retrieve",
      "bedrock:RetrieveAndGenerate",
    ]
    resources = ["arn:${local.partition}:bedrock:${var.region}:${var.account_id}:knowledge-base/*"]
  }

  statement {
    sid       = "OpenSearchServerlessAccess"
    effect    = "Allow"
    actions   = ["aoss:APIAccessAll"]
    resources = ["arn:${local.partition}:aoss:${var.region}:${var.account_id}:collection/*"]
  }

  statement {
    sid    = "LakeRead"
    effect = "Allow"
    actions = [
      "s3:GetBucketLocation",
      "s3:GetObject",
      "s3:GetObjectAttributes",
      "s3:ListBucket",
    ]
    resources = [
      var.lake_bucket_arn,
      "${var.lake_bucket_arn}/*",
    ]
  }

  dynamic "statement" {
    for_each = length(local.bedrock_kms_key_arns) > 0 ? [1] : []

    content {
      sid    = "KmsForLakeAndBedrock"
      effect = "Allow"
      actions = [
        "kms:Decrypt",
        "kms:DescribeKey",
        "kms:GenerateDataKey*",
      ]
      resources = local.bedrock_kms_key_arns
    }
  }
}

resource "aws_iam_role_policy" "bedrock_kb" {
  name   = "${local.name_prefix}-bedrock-kb-inline"
  role   = aws_iam_role.workload["bedrock_kb"].id
  policy = data.aws_iam_policy_document.bedrock_kb.json
}

# -----------------------------------------------------------------------------
# API task: Bedrock generation/retrieval, Redshift Data API, Glue metadata,
# Step Functions control, DynamoDB audit, presigned S3 uploads, Secrets Manager,
# and CloudWatch Logs.
# -----------------------------------------------------------------------------

data "aws_iam_policy_document" "api_task" {
  statement {
    sid    = "InvokeBedrockModels"
    effect = "Allow"
    actions = [
      "bedrock:InvokeModel",
      "bedrock:InvokeModelWithResponseStream",
    ]
    resources = [
      "arn:${local.partition}:bedrock:${var.region}::foundation-model/*",
      "arn:${local.partition}:bedrock:${var.region}:${var.account_id}:inference-profile/*",
    ]
  }

  statement {
    sid    = "RetrieveFromKnowledgeBases"
    effect = "Allow"
    actions = [
      "bedrock:Retrieve",
      "bedrock:RetrieveAndGenerate",
    ]
    resources = ["arn:${local.partition}:bedrock:${var.region}:${var.account_id}:knowledge-base/*"]
  }

  statement {
    sid     = "ExecuteRedshiftStatements"
    effect  = "Allow"
    actions = ["redshift-data:ExecuteStatement"]
    resources = [
      "arn:${local.partition}:redshift:${var.region}:${var.account_id}:cluster/*",
      "arn:${local.partition}:redshift-serverless:${var.region}:${var.account_id}:workgroup/*",
    ]
  }

  # DescribeStatement and GetStatementResult do not support resource-level
  # permissions in the Redshift Data API service authorization model.
  statement {
    sid    = "ReadRedshiftStatementResults"
    effect = "Allow"
    actions = [
      "redshift-data:DescribeStatement",
      "redshift-data:GetStatementResult",
    ]
    resources = ["*"]
  }

  statement {
    sid    = "ReadGlueCatalog"
    effect = "Allow"
    actions = [
      "glue:GetDatabase",
      "glue:GetTable",
      "glue:GetTables",
    ]
    resources = [
      "arn:${local.partition}:glue:${var.region}:${var.account_id}:catalog",
      "arn:${local.partition}:glue:${var.region}:${var.account_id}:database/*",
      "arn:${local.partition}:glue:${var.region}:${var.account_id}:table/*",
    ]
  }

  statement {
    sid    = "ControlPipelineStateMachines"
    effect = "Allow"
    actions = [
      "states:DescribeExecution",
      "states:ListExecutions",
      "states:StartExecution",
    ]
    resources = [
      "arn:${local.partition}:states:${var.region}:${var.account_id}:stateMachine:${local.name_prefix}-*",
      "arn:${local.partition}:states:${var.region}:${var.account_id}:execution:${local.name_prefix}-*:*",
    ]
  }

  dynamic "statement" {
    for_each = length(local.audit_table_arns) > 0 ? [1] : []

    content {
      sid    = "AuditTableReadWrite"
      effect = "Allow"
      actions = [
        "dynamodb:BatchGetItem",
        "dynamodb:BatchWriteItem",
        "dynamodb:DescribeTable",
        "dynamodb:GetItem",
        "dynamodb:PutItem",
        "dynamodb:Query",
        "dynamodb:UpdateItem",
      ]
      resources = concat(
        local.audit_table_arns,
        [for arn in local.audit_table_arns : "${arn}/index/*"],
      )
    }
  }

  statement {
    sid    = "PresignedUploadAccess"
    effect = "Allow"
    actions = [
      "s3:GetObject",
      "s3:PutObject",
    ]
    resources = ["${var.lake_bucket_arn}/uploads/*"]
  }

  statement {
    sid       = "ReadApplicationSecrets"
    effect    = "Allow"
    actions   = ["secretsmanager:GetSecretValue"]
    resources = ["arn:${local.partition}:secretsmanager:${var.region}:${var.account_id}:secret:${local.name_prefix}-*"]
  }

  statement {
    sid    = "CloudWatchLogs"
    effect = "Allow"
    actions = [
      "logs:CreateLogGroup",
      "logs:CreateLogStream",
      "logs:PutLogEvents",
    ]
    resources = [
      local.log_group_arns.workload,
      "${local.log_group_arns.workload}:*",
      local.log_group_arns.ecs,
      "${local.log_group_arns.ecs}:*",
    ]
  }

  dynamic "statement" {
    for_each = length(local.api_kms_key_arns) > 0 ? [1] : []

    content {
      sid    = "KmsForLakeAndSecrets"
      effect = "Allow"
      actions = [
        "kms:Decrypt",
        "kms:DescribeKey",
        "kms:GenerateDataKey*",
      ]
      resources = local.api_kms_key_arns
    }
  }
}

resource "aws_iam_role_policy" "api_task" {
  name   = "${local.name_prefix}-api-task-inline"
  role   = aws_iam_role.workload["api_task"].id
  policy = data.aws_iam_policy_document.api_task.json
}

# -----------------------------------------------------------------------------
# SageMaker: lake/artifacts read-write, ECR pull, CloudWatch Logs, KMS, and
# training/processing job control. PassRole is constrained to the project roles
# and the SageMaker service principal.
# -----------------------------------------------------------------------------

data "aws_iam_policy_document" "sagemaker" {
  statement {
    sid    = "LakeAndArtifactsReadWrite"
    effect = "Allow"
    actions = [
      "s3:AbortMultipartUpload",
      "s3:DeleteObject",
      "s3:GetObject",
      "s3:GetObjectAttributes",
      "s3:ListMultipartUploadParts",
      "s3:PutObject",
    ]
    resources = [
      "${var.lake_bucket_arn}/*",
      "${var.artifacts_bucket_arn}/*",
    ]
  }

  statement {
    sid    = "LakeAndArtifactsList"
    effect = "Allow"
    actions = [
      "s3:GetBucketLocation",
      "s3:ListBucket",
    ]
    resources = [var.lake_bucket_arn, var.artifacts_bucket_arn]
  }

  statement {
    sid       = "EcrAuthorization"
    effect    = "Allow"
    actions   = ["ecr:GetAuthorizationToken"]
    resources = ["*"]
  }

  statement {
    sid    = "EcrImagePull"
    effect = "Allow"
    actions = [
      "ecr:BatchCheckLayerAvailability",
      "ecr:BatchGetImage",
      "ecr:GetDownloadUrlForLayer",
    ]
    resources = ["arn:${local.partition}:ecr:${var.region}:${var.account_id}:repository/*"]
  }

  statement {
    sid    = "SageMakerTrainingAndProcessingJobs"
    effect = "Allow"
    actions = [
      "sagemaker:CreateProcessingJob",
      "sagemaker:CreateTrainingJob",
      "sagemaker:DescribeProcessingJob",
      "sagemaker:DescribeTrainingJob",
      "sagemaker:StopProcessingJob",
      "sagemaker:StopTrainingJob",
    ]
    resources = [
      "arn:${local.partition}:sagemaker:${var.region}:${var.account_id}:processing-job/*",
      "arn:${local.partition}:sagemaker:${var.region}:${var.account_id}:training-job/*",
    ]
  }

  statement {
    sid       = "PassProjectRolesToSageMaker"
    effect    = "Allow"
    actions   = ["iam:PassRole"]
    resources = ["arn:${local.partition}:iam::${var.account_id}:role/${local.name_prefix}-*"]

    condition {
      test     = "StringEquals"
      variable = "iam:PassedToService"
      values   = ["sagemaker.amazonaws.com"]
    }
  }

  statement {
    sid    = "CloudWatchLogs"
    effect = "Allow"
    actions = [
      "logs:CreateLogGroup",
      "logs:CreateLogStream",
      "logs:PutLogEvents",
    ]
    resources = [
      local.log_group_arns.sagemaker,
      "${local.log_group_arns.sagemaker}:*",
    ]
  }

  dynamic "statement" {
    for_each = length(local.sagemaker_kms_key_arns) > 0 ? [1] : []

    content {
      sid    = "KmsForLakeAndArtifacts"
      effect = "Allow"
      actions = [
        "kms:Decrypt",
        "kms:DescribeKey",
        "kms:Encrypt",
        "kms:GenerateDataKey*",
        "kms:ReEncrypt*",
      ]
      resources = local.sagemaker_kms_key_arns
    }
  }
}

resource "aws_iam_role_policy" "sagemaker" {
  name   = "${local.name_prefix}-sagemaker-inline"
  role   = aws_iam_role.workload["sagemaker"].id
  policy = data.aws_iam_policy_document.sagemaker.json
}

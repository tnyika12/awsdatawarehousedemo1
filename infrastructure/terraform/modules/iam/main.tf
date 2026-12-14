data "aws_partition" "current" {}

locals {
  name_prefix = "${var.project}-${var.environment}"
  partition   = data.aws_partition.current.partition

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

  # Workload name => AWS service principals allowed to assume the role.
  # Keys are stable output keys; role names replace underscores with hyphens.
  workload_principals = {
    glue          = ["glue.amazonaws.com"]
    ingest_lambda = ["lambda.amazonaws.com"]
    sfn           = ["states.amazonaws.com"]
    redshift      = ["redshift.amazonaws.com", "redshift-serverless.amazonaws.com"]
    bedrock_kb    = ["bedrock.amazonaws.com"]
    api_task      = ["ecs-tasks.amazonaws.com"]
    sagemaker     = ["sagemaker.amazonaws.com"]
  }

  # Select optional keys by presence in the input map rather than by testing
  # ARN values. Map keys are known at plan time even when the ARNs themselves
  # are computed by other modules, which keeps dynamic policy statements and
  # their lengths resolvable during plan.
  kms_key_names = keys(var.kms_key_arns)

  glue_kms_key_arns = [
    for key in ["lake", "glue", "logs"] : try(var.kms_key_arns[key], "")
    if contains(local.kms_key_names, key)
  ]

  ingest_kms_key_arns = [
    for key in ["lake", "dynamodb", "sqs"] : try(var.kms_key_arns[key], "")
    if contains(local.kms_key_names, key)
  ]

  sfn_kms_key_arns = [
    for key in ["lake", "glue", "logs"] : try(var.kms_key_arns[key], "")
    if contains(local.kms_key_names, key)
  ]

  redshift_kms_key_arns = [
    for key in ["lake"] : try(var.kms_key_arns[key], "")
    if contains(local.kms_key_names, key)
  ]

  bedrock_kms_key_arns = [
    for key in ["lake", "bedrock"] : try(var.kms_key_arns[key], "")
    if contains(local.kms_key_names, key)
  ]

  api_kms_key_arns = [
    for key in ["lake", "secrets"] : try(var.kms_key_arns[key], "")
    if contains(local.kms_key_names, key)
  ]

  sagemaker_kms_key_arns = [
    for key in ["lake"] : try(var.kms_key_arns[key], "")
    if contains(local.kms_key_names, key)
  ]

  # Prefer purpose-named tables; fall back to every supplied table so the
  # module remains usable while the root module adopts the documented keys.
  # Both branches have a known length even when the ARNs are unknown.
  dynamodb_table_names = keys(var.dynamodb_table_arns)

  ingestion_ledger_table_arns = (
    contains(local.dynamodb_table_names, "ingestion_ledger")
    ? [var.dynamodb_table_arns["ingestion_ledger"]]
    : values(var.dynamodb_table_arns)
  )

  audit_table_arns = (
    contains(local.dynamodb_table_names, "ai_audit")
    ? [var.dynamodb_table_arns["ai_audit"]]
    : values(var.dynamodb_table_arns)
  )

  sqs_queue_arns = values(var.sqs_queue_arns)

  log_group_arns = {
    ecs       = "arn:${local.partition}:logs:${var.region}:${var.account_id}:log-group:/ecs/${local.name_prefix}-*"
    glue      = "arn:${local.partition}:logs:${var.region}:${var.account_id}:log-group:/aws-glue/*"
    lambda    = "arn:${local.partition}:logs:${var.region}:${var.account_id}:log-group:/aws/lambda/${local.name_prefix}-*"
    sfn       = "arn:${local.partition}:logs:${var.region}:${var.account_id}:log-group:/aws/vendedlogs/states/${local.name_prefix}-*"
    workload  = "arn:${local.partition}:logs:${var.region}:${var.account_id}:log-group:${local.name_prefix}-*"
    sagemaker = "arn:${local.partition}:logs:${var.region}:${var.account_id}:log-group:/aws/sagemaker/*"
  }

  github_managed_policy_arns = {
    power_user    = "arn:${local.partition}:iam::aws:policy/PowerUserAccess"
    iam_full      = "arn:${local.partition}:iam::aws:policy/IAMFullAccess"
    lakeformation = "arn:${local.partition}:iam::aws:policy/LakeFormationFullAccess"
  }
}

data "aws_iam_policy_document" "workload_assume_role" {
  for_each = local.workload_principals

  statement {
    sid     = "AllowAwsServiceAssumeRole"
    effect  = "Allow"
    actions = ["sts:AssumeRole"]

    principals {
      type        = "Service"
      identifiers = each.value
    }
  }
}

resource "aws_iam_role" "workload" {
  for_each = local.workload_principals

  name                 = "${local.name_prefix}-${replace(each.key, "_", "-")}"
  description          = "Least-privilege execution role for the ${each.key} workload in ${var.environment}."
  assume_role_policy   = data.aws_iam_policy_document.workload_assume_role[each.key].json
  max_session_duration = 3600

  tags = merge(local.common_tags, {
    Name     = "${local.name_prefix}-${replace(each.key, "_", "-")}"
    Workload = each.key
  })
}

# =============================================================================
# Nexus AI Data Warehouse — development environment
# =============================================================================

module "kms" {
  source = "../../modules/kms"

  project     = var.project
  environment = var.environment
  aws_region  = local.region
  keys        = local.kms_keys
  tags        = local.tags
}

module "networking" {
  source = "../../modules/networking"

  project              = var.project
  environment          = var.environment
  vpc_cidr             = var.vpc_cidr
  availability_zones   = local.azs
  private_subnet_cidrs = var.private_subnet_cidrs
  interface_endpoints  = var.interface_endpoints
  enable_nat_gateway   = var.enable_nat_gateway
  tags                 = local.tags
}

module "s3" {
  source = "../../modules/s3-data-lake"

  project     = var.project
  environment = var.environment
  account_id  = local.account_id
  kms_key_arn = module.kms.key_arns["lake"]
  tags        = local.tags
}

module "dynamodb" {
  source = "../../modules/dynamodb"

  project     = var.project
  environment = var.environment
  kms_key_arn = module.kms.key_arns["dynamodb"]
  tables      = local.dynamodb_tables
  tags        = local.tags
}

module "sqs" {
  source = "../../modules/sqs"

  project               = var.project
  environment           = var.environment
  kms_key_arn           = module.kms.key_arns["sqs"]
  queues                = local.sqs_queues
  s3_source_bucket_arns = [module.s3.lake_bucket_arn]
  tags                  = local.tags
}

module "iam" {
  source = "../../modules/iam"

  project                 = var.project
  environment             = var.environment
  account_id              = local.account_id
  region                  = local.region
  lake_bucket_arn         = module.s3.lake_bucket_arn
  artifacts_bucket_arn    = module.s3.artifacts_bucket_arn
  kms_key_arns            = module.kms.key_arns
  dynamodb_table_arns     = module.dynamodb.table_arns
  sqs_queue_arns          = module.sqs.queue_arns
  github_repo             = var.github_repo
  create_github_oidc_role = var.create_github_oidc_role
  tags                    = local.tags
}

module "glue" {
  source = "../../modules/glue"

  project               = var.project
  environment           = var.environment
  glue_role_arn         = module.iam.role_arns["glue"]
  kms_key_arn           = module.kms.key_arns["glue"]
  artifacts_bucket_name = module.s3.artifacts_bucket_name
  lake_bucket_name      = module.s3.lake_bucket_name
  databases             = local.glue_databases
  jobs                  = local.glue_jobs
  tags                  = local.tags
}

module "lakeformation" {
  source = "../../modules/lakeformation"

  project                      = var.project
  environment                  = var.environment
  create_data_lake_settings    = var.environment != "prod" ? true : false
  admins                       = [data.aws_caller_identity.current.arn]
  create_resource_registration = true
  resource_arn                 = module.s3.lake_bucket_arn
  role_arn                     = module.iam.role_arns["glue"]
  permissions = {
    glue_lake_database = {
      principal_arn = module.iam.role_arns["glue"]
      database_name = module.glue.database_names[0]
      permissions   = ["CREATE_TABLE", "ALTER", "DROP", "DESCRIBE"]
    }
    redshift_analytics_database = {
      principal_arn = module.iam.role_arns["redshift"]
      database_name = module.glue.database_names[1]
      permissions   = ["DESCRIBE"]
    }
  }
  tags = local.tags
}

module "lambda" {
  source = "../../modules/lambda"

  project            = var.project
  environment        = var.environment
  log_retention_days = var.log_retention_days
  functions          = local.lambda_functions
  tags               = local.tags
}

module "step_functions" {
  source = "../../modules/step-functions"

  project        = var.project
  environment    = var.environment
  state_machines = local.state_machines
  tags           = local.tags
}

module "eventbridge" {
  source = "../../modules/eventbridge"

  project     = var.project
  environment = var.environment
  rules       = local.eventbridge_rules
  tags        = local.tags
}

module "redshift" {
  source = "../../modules/redshift-serverless"

  project             = var.project
  environment         = var.environment
  kms_key_arn         = module.kms.key_arns["redshift"]
  subnet_ids          = module.networking.private_subnet_ids
  security_group_ids  = [module.networking.redshift_security_group_id]
  iam_role_arns       = [module.iam.role_arns["redshift"]]
  base_capacity       = var.redshift_base_capacity
  max_capacity        = var.redshift_max_capacity
  publicly_accessible = false
  database_name       = "analytics"
  admin_username      = "nexusadmin"
  monthly_rpu_limit   = var.monthly_rpu_limit
  tags                = local.tags
}

module "opensearch" {
  source = "../../modules/opensearch-serverless"

  project         = var.project
  environment     = var.environment
  kms_key_arn     = module.kms.key_arns["lake"]
  collection_name = "${local.name_prefix}-vectors"
  allow_public    = true
  data_access_principals = [
    module.iam.role_arns["bedrock_kb"],
    module.iam.role_arns["api_task"],
  ]
  tags = local.tags
}

module "bedrock" {
  source = "../../modules/bedrock"

  project                         = var.project
  environment                     = var.environment
  kms_key_arn                     = module.kms.key_arns["bedrock"]
  create_guardrail                = true
  guardrail_config                = local.bedrock_guardrail
  create_knowledge_base           = true
  knowledge_base_name             = "${local.name_prefix}-knowledge-base"
  knowledge_base_role_arn         = module.iam.role_arns["bedrock_kb"]
  collection_arn                  = module.opensearch.collection_arn
  embedding_model_arn             = "arn:aws:bedrock:${local.region}::foundation-model/amazon.titan-embed-text-v2:0"
  vector_index_name               = "nexus-vectors"
  data_source_bucket_arn          = module.s3.lake_bucket_arn
  data_source_prefixes            = ["docs/"]
  manage_model_invocation_logging = var.manage_model_invocation_logging
  model_log_group_name            = "/aws/bedrock/${local.name_prefix}"
  tags                            = local.tags
}

module "cognito" {
  source = "../../modules/cognito"

  project             = var.project
  environment         = var.environment
  callback_urls       = concat(var.frontend_urls, ["https://${local.name_prefix}.example.com/auth/callback"])
  logout_urls         = concat(var.frontend_urls, ["https://${local.name_prefix}.example.com"])
  domain_prefix       = "${local.name_prefix}-${local.account_id}"
  deletion_protection = var.environment == "prod"
  mfa_configuration   = var.environment == "prod" ? "ON" : "OPTIONAL"
  tags                = local.tags
}

module "cloudwatch" {
  source = "../../modules/cloudwatch"

  project            = var.project
  environment        = var.environment
  kms_key_arn        = module.kms.key_arns["logs"]
  log_groups         = { for group in local.log_groups : group.name => group.retention_days }
  alarm_email        = var.alert_email
  alarms             = local.alarms
  dashboard_name     = "${local.name_prefix}-platform"
  monthly_budget_usd = var.monthly_budget_usd
  tags               = local.tags
}

output "environment" {
  description = "Deployment environment name."
  value       = var.environment
}

output "aws_account_id" {
  description = "AWS account ID where the environment is deployed."
  value       = local.account_id
}

output "lake_bucket_name" {
  description = "S3 data lake bucket name."
  value       = module.s3.lake_bucket_name
}

output "artifacts_bucket_name" {
  description = "S3 bucket for Glue scripts and Lambda packages."
  value       = module.s3.artifacts_bucket_name
}

output "vpc_id" {
  description = "Platform VPC ID."
  value       = module.networking.vpc_id
}

output "private_subnet_ids" {
  description = "Private subnet IDs used by Redshift and VPC-attached workloads."
  value       = module.networking.private_subnet_ids
}

output "redshift_workgroup_endpoint" {
  description = "Redshift Serverless workgroup endpoint."
  value       = module.redshift.workgroup_endpoint
}

output "redshift_workgroup_name" {
  description = "Redshift Serverless workgroup name."
  value       = module.redshift.workgroup_name
}

output "redshift_database_name" {
  description = "Redshift database name."
  value       = module.redshift.database_name
}

output "redshift_admin_secret_arn" {
  description = "Secrets Manager ARN for the Redshift admin credential."
  value       = module.redshift.admin_secret_arn
  sensitive   = true
}

output "cognito_issuer" {
  description = "Cognito user pool issuer URL for JWT validation."
  value       = module.cognito.issuer
}

output "cognito_client_id" {
  description = "Cognito SPA app client ID."
  value       = module.cognito.client_id
}

output "cognito_domain" {
  description = "Cognito hosted UI domain."
  value       = module.cognito.domain
}

output "glue_database_names" {
  description = "Glue catalog database names."
  value       = module.glue.database_names
}

output "glue_job_names" {
  description = "Glue job names."
  value       = module.glue.job_names
}

output "lambda_function_names" {
  description = "Deployed Lambda function names."
  value       = module.lambda.function_names
}

output "state_machine_names" {
  description = "Deployed Step Functions state machine names."
  value       = module.step_functions.state_machine_names
}

output "knowledge_base_id" {
  description = "Bedrock Knowledge Base ID."
  value       = module.bedrock.knowledge_base_id
}

output "guardrail_arn" {
  description = "Bedrock guardrail ARN."
  value       = module.bedrock.guardrail_arn
}

output "dashboard_name" {
  description = "CloudWatch platform dashboard name."
  value       = module.cloudwatch.dashboard_name
}

output "alarm_topic_arn" {
  description = "SNS topic ARN for platform alerts."
  value       = module.cloudwatch.alarm_topic_arn
}

output "kms_key_aliases" {
  description = "Map of KMS key aliases."
  value       = module.kms.aliases
}

output "github_deploy_role_arn" {
  description = "IAM role ARN assumed by GitHub Actions via OIDC."
  value       = module.iam.github_oidc_role_arn
}

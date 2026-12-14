output "role_arns" {
  description = "Map of workload role ARNs keyed by workload name (glue, ingest_lambda, sfn, redshift, bedrock_kb, api_task, sagemaker, and github_deploy when enabled)."
  value = {
    for workload, role_arn in merge(
      { for workload, role in aws_iam_role.workload : workload => role.arn },
      { github_deploy = one(aws_iam_role.github_deploy[*].arn) },
    ) : workload => role_arn if role_arn != null
  }
}

output "role_names" {
  description = "Map of workload role names keyed by workload name. Keys match role_arns."
  value = {
    for workload, role_name in merge(
      { for workload, role in aws_iam_role.workload : workload => role.name },
      { github_deploy = one(aws_iam_role.github_deploy[*].name) },
    ) : workload => role_name if role_name != null
  }
}

output "github_oidc_role_arn" {
  description = "ARN of the GitHub Actions OIDC deployment role, or null when create_github_oidc_role is false."
  value       = one(aws_iam_role.github_deploy[*].arn)
}

output "namespace_arn" {
  description = "ARN of the Redshift Serverless namespace."
  value       = aws_redshiftserverless_namespace.this.arn
}

output "namespace_name" {
  description = "Name of the Redshift Serverless namespace."
  value       = aws_redshiftserverless_namespace.this.namespace_name
}

output "workgroup_arn" {
  description = "ARN of the Redshift Serverless workgroup."
  value       = aws_redshiftserverless_workgroup.this.arn
}

output "workgroup_name" {
  description = "Name of the Redshift Serverless workgroup."
  value       = aws_redshiftserverless_workgroup.this.workgroup_name
}

output "workgroup_endpoint" {
  description = "DNS address of the workgroup endpoint, or an empty string while the endpoint is being provisioned."
  value       = try(aws_redshiftserverless_workgroup.this.endpoint[0].address, "")
}

output "database_name" {
  description = "Name of the first database in the namespace."
  value       = aws_redshiftserverless_namespace.this.db_name
}

output "admin_secret_arn" {
  description = "ARN of the Secrets Manager secret holding the admin username and password as JSON."
  value       = aws_secretsmanager_secret.admin.arn
}

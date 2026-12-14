output "database_names" {
  description = "Sorted list of created Glue Data Catalog database names."
  value       = sort([for database in aws_glue_catalog_database.this : database.name])
}

output "database_arns" {
  description = "Sorted list of created Glue Data Catalog database ARNs. Order matches database_names."
  value       = sort([for database in aws_glue_catalog_database.this : database.arn])
}

output "job_names" {
  description = "Map of Glue job names keyed by the input job key."
  value       = { for job_key, job in aws_glue_job.this : job_key => job.name }
}

output "job_arns" {
  description = "Map of Glue job ARNs keyed by the input job key."
  value       = { for job_key, job in aws_glue_job.this : job_key => job.arn }
}

output "security_configuration_name" {
  description = "Name of the Glue security configuration applied to jobs and crawlers."
  value       = aws_glue_security_configuration.this.name
}

output "crawler_names" {
  description = "Map of Glue crawler names keyed by the input crawler key."
  value       = { for crawler_key, crawler in aws_glue_crawler.this : crawler_key => crawler.name }
}

output "crawler_arns" {
  description = "Map of Glue crawler ARNs keyed by the input crawler key."
  value       = { for crawler_key, crawler in aws_glue_crawler.this : crawler_key => crawler.arn }
}

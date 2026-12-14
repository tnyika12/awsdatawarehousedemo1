output "data_lake_settings_id" {
  description = "Identifier of the managed Lake Formation data lake settings, or null when create_data_lake_settings is false."
  value       = one(aws_lakeformation_data_lake_settings.this[*].id)
}

output "resource_registration_id" {
  description = "Identifier of the registered Lake Formation S3 resource, or null when create_resource_registration is false."
  value       = one(aws_lakeformation_resource.this[*].id)
}

output "permission_ids" {
  description = "Map of Lake Formation permission resource IDs keyed by the input grant name."
  value       = { for grant_name, grant in aws_lakeformation_permissions.this : grant_name => grant.id }
}

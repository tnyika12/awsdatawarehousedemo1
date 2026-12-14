output "key_arns" {
  description = "Map of key name to KMS key ARN, keyed by the input map keys."
  value       = { for name, key in aws_kms_key.this : name => key.arn }
}

output "key_ids" {
  description = "Map of key name to KMS key ID, keyed by the input map keys."
  value       = { for name, key in aws_kms_key.this : name => key.key_id }
}

output "aliases" {
  description = "Map of key name to KMS alias name, keyed by the input map keys."
  value       = { for name, alias in aws_kms_alias.this : name => alias.name }
}

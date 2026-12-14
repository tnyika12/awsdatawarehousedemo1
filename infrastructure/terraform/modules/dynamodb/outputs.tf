output "table_names" {
  description = "Map of table purpose to DynamoDB table name, keyed by the input map keys."
  value       = { for name, table in aws_dynamodb_table.this : name => table.name }
}

output "table_arns" {
  description = "Map of table purpose to DynamoDB table ARN, keyed by the input map keys."
  value       = { for name, table in aws_dynamodb_table.this : name => table.arn }
}

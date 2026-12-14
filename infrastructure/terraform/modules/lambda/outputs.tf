output "function_names" {
  description = "Map of Lambda function names keyed by the input function key."
  value       = { for function_key, function in aws_lambda_function.this : function_key => function.function_name }
}

output "function_arns" {
  description = "Map of published Lambda function ARNs keyed by the input function key."
  value       = { for function_key, function in aws_lambda_function.this : function_key => function.arn }
}

output "invoke_arns" {
  description = "Map of Lambda invoke ARNs keyed by the input function key, suitable for API Gateway integrations."
  value       = { for function_key, function in aws_lambda_function.this : function_key => function.invoke_arn }
}

output "log_group_names" {
  description = "Map of CloudWatch log group names keyed by the input function key."
  value       = { for function_key, log_group in aws_cloudwatch_log_group.this : function_key => log_group.name }
}
